from __future__ import annotations

import asyncio
import json
import os
import socket
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest  # pyright: ignore[reportMissingImports]  # dev-only test runner; pyright runs without it installed
import uvicorn  # pyright: ignore[reportMissingImports]

from a2a_daemon import claude_backend, server as a2a_server

FORBIDDEN_ENV_VALUES: dict[str, str] = {
    "ANTHROPIC_API_KEY": "sk-ant-dummy",
    "ANTHROPIC_AUTH_TOKEN": "tok-dummy",
    "ANTHROPIC_BASE_URL": "https://proxy.example.invalid",
    "ANTHROPIC_UNIX_SOCKET": "/tmp/claude.sock",
    "ANTHROPIC_CUSTOM_HEADERS": "X-Test: 1",
    "ANTHROPIC_FOUNDRY_API_KEY": "foundry-dummy",
    "ANTHROPIC_FOUNDRY_AUTH_TOKEN": "foundry-tok",
    "ANTHROPIC_FOUNDRY_BASE_URL": "https://foundry.example.invalid",
    "ANTHROPIC_AWS_API_KEY": "aws-dummy",
    "ANTHROPIC_BEDROCK_BASE_URL": "https://bedrock.example.invalid",
    "ANTHROPIC_VERTEX_BASE_URL": "https://vertex.example.invalid",
    "ANTHROPIC_MANTLE_BASE_URL": "https://mantle.example.invalid",
    "ANTHROPIC_MODEL": "claude-fable-5-2",
    "ANTHROPIC_SMALL_FAST_MODEL": "claude-fable-5-2",
    "ANTHROPIC_DEFAULT_SONNET_MODEL": "claude-fable-5-2",
    "ANTHROPIC_DEFAULT_OPUS_MODEL": "claude-fable-5-2",
    "ANTHROPIC_DEFAULT_HAIKU_MODEL": "claude-fable-5-2",
    "AWS_BEARER_TOKEN_BEDROCK": "bedrock-dummy",
    "CLAUDE_CODE_USE_BEDROCK": "1",
    "CLAUDE_CODE_USE_VERTEX": "1",
    "CLAUDE_CODE_USE_FOUNDRY": "1",
    "CLAUDE_CODE_USE_MANTLE": "1",
    "CLAUDE_CODE_USE_ANTHROPIC_AWS": "1",
    "CLAUDE_CODE_USE_ANTHROPIC_GOOGLE_CLOUD": "1",
    "CLAUDE_CODE_USE_GATEWAY": "1",
    "CLAUDE_CODE_API_KEY_FILE_DESCRIPTOR": "3",
    "CLAUDE_CODE_OAUTH_TOKEN": "oauth-dummy",
    "CLAUDE_CODE_OAUTH_TOKEN_FILE_DESCRIPTOR": "4",
    "CLAUDE_CODE_GATEWAY_TOKEN_FILE_DESCRIPTOR": "5",
    "CLAUDE_CODE_PROVIDER_MANAGED_BY_HOST": "1",
    "CLAUDE_CODE_SUBAGENT_MODEL": "claude-fable-5-2",
    "CLAUDE_CODE_SAFE_MODE": "1",
}

FORBIDDEN_ENV_CASES: tuple[tuple[str, str], ...] = tuple(
    (name, FORBIDDEN_ENV_VALUES.get(name, "1")) for name in claude_backend.FORBIDDEN_ENV_VARS
) + (
    ("CLAUDE_CODE_USE_CUSTOM", "1"),
    ("ANTHROPIC_CUSTOM_API_KEY", "sk-custom"),
    ("CLAUDE_CODE_CUSTOM_FILE_DESCRIPTOR", "6"),
    ("CLAUDE_CODE_STREAM_CLOSE_TIMEOUT", "not-an-int"),
)


def clear_claude_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for var_name in claude_backend.FORBIDDEN_ENV_VARS:
        monkeypatch.delenv(var_name, raising=False)
    for key, val in list(os.environ.items()):
        if claude_backend.check_claude_env({key: val}) is not None:
            monkeypatch.delenv(key, raising=False)
    timeout_val = os.environ.get("CLAUDE_CODE_STREAM_CLOSE_TIMEOUT")
    if timeout_val is not None:
        try:
            int(timeout_val)
        except ValueError:
            monkeypatch.delenv("CLAUDE_CODE_STREAM_CLOSE_TIMEOUT", raising=False)


def read_chunked_body(sock: socket.socket, initial: bytes) -> bytes:
    buf = bytearray(initial)
    out = bytearray()
    while True:
        while b"\r\n" not in buf:
            more = sock.recv(65536)
            if not more:
                raise AssertionError("Truncated chunked response")
            buf.extend(more)
        line, _, remainder = bytes(buf).partition(b"\r\n")
        buf = bytearray(remainder)
        size = int(line.split(b";", 1)[0], 16)
        if size == 0:
            return bytes(out)
        while len(buf) < size + 2:
            more = sock.recv(65536)
            if not more:
                raise AssertionError("Truncated chunk payload")
            buf.extend(more)
        out.extend(buf[:size])
        del buf[: size + 2]


def read_http_response(sock: socket.socket) -> tuple[int, dict[str, list[str]], bytes]:
    chunks: list[bytes] = []
    while b"\r\n\r\n" not in b"".join(chunks):
        part = sock.recv(65536)
        if not part:
            break
        chunks.append(part)
    raw = b"".join(chunks)
    if b"\r\n\r\n" not in raw:
        raise AssertionError(f"Incomplete HTTP response: {raw!r}")
    head, rest = raw.split(b"\r\n\r\n", 1)
    lines = head.decode("latin-1").split("\r\n")
    status = int(lines[0].split(" ", 2)[1])
    headers: dict[str, list[str]] = {}
    for line in lines[1:]:
        name, value = line.split(":", 1)
        headers.setdefault(name.strip().lower(), []).append(value.strip())

    transfer = ",".join(headers.get("transfer-encoding", [])).lower()
    if "chunked" in transfer:
        body = read_chunked_body(sock, rest)
    elif "content-length" in headers:
        length = int(headers["content-length"][0])
        buf = bytearray(rest)
        while len(buf) < length:
            more = sock.recv(65536)
            if not more:
                break
            buf.extend(more)
        body = bytes(buf[:length])
    else:
        buf = bytearray(rest)
        while True:
            more = sock.recv(65536)
            if not more:
                break
            buf.extend(more)
        body = bytes(buf)
    return status, headers, body


def raw_http(
    port: int,
    method: str,
    path: str,
    headers: list[tuple[str, str]],
    body: bytes = b"",
    *,
    chunked: bool = False,
    timeout: float = 15.0,
) -> tuple[int, dict[str, list[str]], bytes]:
    lines = [f"{method} {path} HTTP/1.1"]
    for name, value in headers:
        lines.append(f"{name}: {value}")
    if chunked:
        lines.append("Transfer-Encoding: chunked")
    elif body or method == "POST":
        has_cl = any(n.lower() == "content-length" for n, _ in headers)
        if not has_cl:
            lines.append(f"Content-Length: {len(body)}")
    lines.append("Connection: close")
    payload = ("\r\n".join(lines) + "\r\n\r\n").encode("latin-1")

    with socket.create_connection(("127.0.0.1", port), timeout=timeout) as sock:
        sock.settimeout(timeout)
        sock.sendall(payload)
        if chunked:
            step = 16384
            for idx in range(0, len(body), step):
                chunk = body[idx : idx + step]
                sock.sendall(f"{len(chunk):x}\r\n".encode("ascii") + chunk + b"\r\n")
            sock.sendall(b"0\r\n\r\n")
        elif body:
            sock.sendall(body)
        return read_http_response(sock)


def rpc_post(
    port: int,
    token: str,
    method: str,
    params: dict[str, Any],
    *,
    rpc_id: int | str = 1,
    session: str = "session_alpha",
    host: str | None = None,
    a2a_version: str = "1.0",
    extra_headers: list[tuple[str, str]] | None = None,
) -> tuple[int, dict[str, Any]]:
    body = json.dumps({"jsonrpc": "2.0", "id": rpc_id, "method": method, "params": params}).encode("utf-8")
    headers = [
        ("Host", host or f"127.0.0.1:{port}"),
        ("Authorization", f"Bearer {token}"),
        ("Content-Type", "application/json"),
        ("A2A-Version", a2a_version),
        ("X-Loopkit-Session", session),
    ]
    if extra_headers:
        headers.extend(extra_headers)
    status, _, raw = raw_http(port, "POST", "/", headers, body)
    return status, json.loads(raw.decode("utf-8"))


def send_message_params(
    brief: str,
    *,
    cwd: str | Path | None = None,
    backend: str | None = "agy",
    model: Any = None,
    caller_has_api_key: Any = None,
    task_id: str | None = None,
    push_url: str | None = None,
    return_immediately: bool | None = None,
    parts: list[dict[str, Any]] | None = None,
    extra_metadata: dict[str, Any] | None = None,
    omit_cwd: bool = False,
    omit_metadata: bool = False,
) -> dict[str, Any]:
    msg: dict[str, Any] = {
        "messageId": f"msg_{int(time.time() * 1000000)}",
        "role": "ROLE_USER",
        "parts": parts if parts is not None else [{"text": brief}],
    }
    if task_id is not None:
        msg["taskId"] = task_id

    params: dict[str, Any] = {"message": msg}
    if not omit_metadata:
        metadata: dict[str, Any] = {}
        if not omit_cwd and cwd is not None:
            metadata["cwd"] = str(cwd)
        if backend is not None:
            metadata["backend"] = backend
        if model is not None:
            metadata["model"] = model
        if caller_has_api_key is not None:
            metadata["caller_has_api_key"] = caller_has_api_key
        if extra_metadata:
            metadata.update(extra_metadata)
        params["metadata"] = metadata

    cfg: dict[str, Any] = {}
    if push_url is not None:
        cfg["taskPushNotificationConfig"] = {"url": push_url}
    if return_immediately is not None:
        cfg["returnImmediately"] = return_immediately
    if cfg:
        params["configuration"] = cfg
    return params


def read_audit(home: Path) -> list[dict[str, Any]]:
    path = home / "audit.jsonl"
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def start_live_daemon(
    home: Path,
    *,
    backends: dict[str, Any] | None = None,
    backend_factory: Callable[[a2a_server.DaemonRuntime], dict[str, Any]] | None = None,
    queue_timeout: float = 600.0,
    claude_disable_hooks: bool = False,
) -> tuple[a2a_server.DaemonRuntime, int, Any, threading.Thread, socket.socket]:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    sock.listen(64)
    port = sock.getsockname()[1]

    runtime = a2a_server.create_daemon(
        home=home,
        port=port,
        backends=backends
        if backends is not None
        else {"agy": a2a_server.stub_backend, "claude": a2a_server.stub_backend},
        queue_timeout=queue_timeout,
        claude_disable_hooks=claude_disable_hooks,
    )
    if backend_factory is not None:
        runtime.executor._backends = backend_factory(runtime)
    config = a2a_server.build_uvicorn_config(runtime.app, host="127.0.0.1", port=port)
    uv_server = uvicorn.Server(config)

    def _run() -> None:
        asyncio.run(uv_server.serve(sockets=[sock]))

    thread = threading.Thread(target=_run, daemon=True)
    thread.start()

    deadline = time.monotonic() + 10.0
    while not uv_server.started and time.monotonic() < deadline:
        if not thread.is_alive():
            runtime.close()
            sock.close()
            raise RuntimeError("uvicorn server thread exited before starting")
        time.sleep(0.02)
    if not uv_server.started:
        uv_server.should_exit = True
        thread.join(timeout=5.0)
        runtime.close()
        sock.close()
        raise RuntimeError("uvicorn server did not start in time")
    return runtime, port, uv_server, thread, sock


def make_daemon_dirs(tmp_path: Path) -> tuple[Path, Path, Path]:
    home = tmp_path / "loopkit_home"
    home.mkdir(mode=0o700)
    allowed_root = tmp_path / "repos"
    allowed_root.mkdir()
    cwd = allowed_root / "proj"
    cwd.mkdir()
    (home / "allow.txt").write_text(f"{allowed_root}\n", encoding="utf-8")
    return home, allowed_root, cwd
