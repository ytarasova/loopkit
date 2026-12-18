from __future__ import annotations

import asyncio
import hashlib
import importlib
import importlib.util
import json
import logging
import os
import socket
import stat
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest  # pyright: ignore[reportMissingImports]  # dev-only test runner; pyright runs without it installed

if importlib.util.find_spec("a2a") is None or importlib.util.find_spec("uvicorn") is None:
    pytest.skip("a2a-sdk and uvicorn not installed", allow_module_level=True)

os.environ.setdefault("OTEL_INSTRUMENTATION_A2A_SDK_ENABLED", "false")

uvicorn = pytest.importorskip("uvicorn")

from a2a.server.context import ServerCallContext  # pyright: ignore[reportMissingImports]  # optional a2a-sdk dep; skipped above when absent
from starlette.requests import Request  # pyright: ignore[reportMissingImports]  # optional a2a-sdk[http-server] dep; skipped above when absent

from a2a_daemon import server as a2a_server  # noqa: E402


def _read_http_response(sock: socket.socket) -> tuple[int, dict[str, list[str]], bytes]:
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
        body = _read_chunked_body(sock, rest)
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


def _read_chunked_body(sock: socket.socket, initial: bytes) -> bytes:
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


def _raw_http(
    port: int,
    method: str,
    path: str,
    headers: list[tuple[str, str]],
    body: bytes = b"",
    *,
    chunked: bool = False,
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

    with socket.create_connection(("127.0.0.1", port), timeout=10.0) as sock:
        sock.settimeout(10.0)
        sock.sendall(payload)
        if chunked:
            step = 16384
            for idx in range(0, len(body), step):
                chunk = body[idx : idx + step]
                sock.sendall(f"{len(chunk):x}\r\n".encode("ascii") + chunk + b"\r\n")
            sock.sendall(b"0\r\n\r\n")
        elif body:
            sock.sendall(body)
        return _read_http_response(sock)


def _rpc_post(
    port: int,
    token: str,
    method: str,
    params: dict[str, Any],
    *,
    rpc_id: int | str = 1,
    session: str = "session_alpha",
    host: str | None = None,
) -> tuple[int, dict[str, Any]]:
    body = json.dumps({"jsonrpc": "2.0", "id": rpc_id, "method": method, "params": params}).encode("utf-8")
    headers = [
        ("Host", host or f"127.0.0.1:{port}"),
        ("Authorization", f"Bearer {token}"),
        ("Content-Type", "application/json"),
        ("A2A-Version", "1.0"),
        ("X-Loopkit-Session", session),
    ]
    status, _, raw = _raw_http(port, "POST", "/", headers, body)
    return status, json.loads(raw.decode("utf-8"))


def _send_message_params(
    brief: str,
    *,
    cwd: str | Path,
    backend: str | None = "agy",
    model: Any = None,
    caller_has_api_key: Any = None,
    task_id: str | None = None,
    push_url: str | None = None,
    parts: list[dict[str, Any]] | None = None,
    extra_metadata: dict[str, Any] | None = None,
    omit_cwd: bool = False,
) -> dict[str, Any]:
    msg: dict[str, Any] = {
        "messageId": f"msg_{int(time.time() * 1000000)}",
        "role": "ROLE_USER",
        "parts": parts if parts is not None else [{"text": brief}],
    }
    if task_id is not None:
        msg["taskId"] = task_id

    metadata: dict[str, Any] = {}
    if not omit_cwd:
        metadata["cwd"] = str(cwd)
    if backend is not None:
        metadata["backend"] = backend
    if model is not None:
        metadata["model"] = model
    if caller_has_api_key is not None:
        metadata["caller_has_api_key"] = caller_has_api_key
    if extra_metadata:
        metadata.update(extra_metadata)

    params: dict[str, Any] = {"message": msg, "metadata": metadata}
    if push_url is not None:
        params["configuration"] = {"taskPushNotificationConfig": {"url": push_url}}
    return params


def _read_audit(home: Path) -> list[dict[str, Any]]:
    path = home / "audit.jsonl"
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _start_live_daemon(
    home: Path,
    *,
    backends: dict[str, Any] | None = None,
    queue_timeout: float = 600.0,
) -> tuple[Any, int, Any, threading.Thread, socket.socket]:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    sock.listen(64)
    port = sock.getsockname()[1]

    runtime = a2a_server.create_daemon(
        home=home,
        port=port,
        backends=backends,
        queue_timeout=queue_timeout,
    )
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


@pytest.fixture
def daemon_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    home = tmp_path / "loopkit_home"
    allowed_root = tmp_path / "repos"
    allowed_root.mkdir()
    work_dir = allowed_root / "proj"
    work_dir.mkdir()

    home.mkdir(mode=0o700)
    (home / "allow.txt").write_text(f"{allowed_root}\n", encoding="utf-8")

    runtime, port, uv_server, thread, sock = _start_live_daemon(home)
    try:
        yield {
            "runtime": runtime,
            "port": port,
            "token": runtime.token,
            "home": home,
            "allowed_root": allowed_root,
            "cwd": work_dir,
            "tmp_path": tmp_path,
        }
    finally:
        uv_server.should_exit = True
        thread.join(timeout=5.0)
        runtime.close()
        sock.close()


def test_package_layout_does_not_shadow_sdk() -> None:
    sdk_a2a = importlib.import_module("a2a")
    assert "site-packages" in (sdk_a2a.__file__ or "")
    assert hasattr(a2a_server, "create_daemon")


def test_startup_creates_secure_home_token_and_audit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    home = tmp_path / "fresh_home"
    monkeypatch.setenv("LOOPKIT_A2A_HOME", str(home))
    assert a2a_server.resolve_home() == Path(os.path.realpath(home))

    runtime = a2a_server.create_daemon(port=7401)
    try:
        assert stat.S_IMODE(os.lstat(home).st_mode) == 0o700
        assert stat.S_IMODE(os.lstat(home / "out").st_mode) == 0o700

        token_path = home / "token"
        assert stat.S_IMODE(os.lstat(token_path).st_mode) == 0o600
        token1 = token_path.read_text(encoding="utf-8").strip()
        assert len(token1) == 64
        assert len(bytes.fromhex(token1)) == 32
        assert token1 == runtime.token

        audit_path = home / "audit.jsonl"
        assert stat.S_IMODE(os.lstat(audit_path).st_mode) == 0o600
    finally:
        runtime.close()

    runtime2 = a2a_server.create_daemon(port=7401)
    try:
        token2 = (home / "token").read_text(encoding="utf-8").strip()
        assert token2 != token1
        assert len(bytes.fromhex(token2)) == 32
    finally:
        runtime2.close()


def test_startup_refuses_insecure_home_token_and_audit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    bad_home = tmp_path / "bad_home"
    bad_home.mkdir(mode=0o755)
    os.chmod(bad_home, 0o755)
    with pytest.raises(RuntimeError):
        a2a_server.create_daemon(home=bad_home, port=7401)

    target_dir = tmp_path / "target_dir"
    target_dir.mkdir(mode=0o700)
    link_home = tmp_path / "link_home"
    link_home.symlink_to(target_dir)
    with pytest.raises(RuntimeError):
        a2a_server.create_daemon(home=link_home, port=7401)

    wrong_owner_home = tmp_path / "wrong_owner_home"
    wrong_owner_home.mkdir(mode=0o700)
    monkeypatch.setattr(os, "getuid", lambda: os.stat(wrong_owner_home).st_uid + 1)
    with pytest.raises(RuntimeError):
        a2a_server.create_daemon(home=wrong_owner_home, port=7401)
    monkeypatch.undo()

    # Token cannot be made 0600 (directory at token path)
    dir_token_home = tmp_path / "dir_token_home"
    dir_token_home.mkdir(mode=0o700)
    (dir_token_home / "token").mkdir(mode=0o700)
    with pytest.raises(OSError):
        a2a_server.create_daemon(home=dir_token_home, port=7401)

    # fchmod failure during token write refuses start
    fchmod_fail_home = tmp_path / "fchmod_fail_home"
    fchmod_fail_home.mkdir(mode=0o700)
    real_fchmod = os.fchmod

    def _fail_fchmod(fd: int, mode: int) -> None:
        raise OSError("chmod refused")

    monkeypatch.setattr(os, "fchmod", _fail_fchmod)
    with pytest.raises(OSError):
        a2a_server.create_daemon(home=fchmod_fail_home, port=7401)
    monkeypatch.setattr(os, "fchmod", real_fchmod)

    # audit.jsonl wrong mode
    bad_audit_mode = tmp_path / "bad_audit_mode"
    bad_audit_mode.mkdir(mode=0o700)
    audit_file = bad_audit_mode / "audit.jsonl"
    audit_file.write_text("", encoding="utf-8")
    os.chmod(audit_file, 0o644)
    with pytest.raises(RuntimeError):
        a2a_server.create_daemon(home=bad_audit_mode, port=7401)

    # audit.jsonl symlink
    bad_audit_link = tmp_path / "bad_audit_link"
    bad_audit_link.mkdir(mode=0o700)
    real_audit = tmp_path / "real_audit.jsonl"
    real_audit.write_text("", encoding="utf-8")
    os.chmod(real_audit, 0o600)
    (bad_audit_link / "audit.jsonl").symlink_to(real_audit)
    with pytest.raises(OSError):
        a2a_server.create_daemon(home=bad_audit_link, port=7401)


def test_uvicorn_config_loopback_and_proxy_headers_off(tmp_path: Path) -> None:
    home = tmp_path / "cfg_home"
    runtime = a2a_server.create_daemon(home=home, port=7401)
    try:
        cfg = a2a_server.build_uvicorn_config(runtime.app, host="127.0.0.1", port=7401)
        assert cfg.host == "127.0.0.1"
        assert cfg.port == 7401
        assert cfg.proxy_headers is False

        with pytest.raises(ValueError):
            a2a_server.build_uvicorn_config(runtime.app, host="0.0.0.0", port=7401)
        with pytest.raises(ValueError):
            a2a_server.build_uvicorn_config(runtime.app, host="localhost", port=7401)
    finally:
        runtime.close()


def test_middleware_guards_all_routes_against_live_server(daemon_env: dict[str, Any]) -> None:
    port = daemon_env["port"]
    token = daemon_env["token"]
    home = daemon_env["home"]
    rpc_body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "GetTask", "params": {"id": "missing"}}).encode("utf-8")

    # Valid GET agent card via 127.0.0.1 and localhost
    for valid_host in (f"127.0.0.1:{port}", f"localhost:{port}"):
        status, _, body = _raw_http(
            port,
            "GET",
            "/.well-known/agent-card.json",
            [("Host", valid_host), ("Authorization", f"Bearer {token}")],
        )
        assert status == 200
        card = json.loads(body.decode("utf-8"))
        assert card["capabilities"]["pushNotifications"] is False

    # Every edge refusal tested on both GET agent-card and POST /
    cases = [
        ("missing_auth", 401, [("Host", f"127.0.0.1:{port}"), ("X-Loopkit-Session", "caller_a")]),
        (
            "wrong_auth",
            401,
            [("Host", f"127.0.0.1:{port}"), ("Authorization", "Bearer wrong_secret_canary"), ("X-Loopkit-Session", "caller_b")],
        ),
        (
            "duplicate_auth",
            401,
            [
                ("Host", f"127.0.0.1:{port}"),
                ("Authorization", f"Bearer {token}"),
                ("Authorization", f"Bearer {token}"),
                ("X-Loopkit-Session", "caller_c"),
            ],
        ),
        (
            "foreign_host",
            403,
            [("Host", f"evil.example:{port}"), ("Authorization", f"Bearer {token}"), ("X-Loopkit-Session", "caller_d")],
        ),
        (
            "non_empty_origin",
            403,
            [
                ("Host", f"127.0.0.1:{port}"),
                ("Authorization", f"Bearer {token}"),
                ("Origin", "http://evil.example"),
                ("X-Loopkit-Session", "caller_e"),
            ],
        ),
        (
            "empty_origin",
            403,
            [
                ("Host", f"127.0.0.1:{port}"),
                ("Authorization", f"Bearer {token}"),
                ("Origin", ""),
                ("X-Loopkit-Session", "caller_f"),
            ],
        ),
    ]

    for label, expected_status, hdrs in cases:
        for method, path, body in (("GET", "/.well-known/agent-card.json", b""), ("POST", "/", rpc_body)):
            before = len(_read_audit(home))
            status, _, resp_body = _raw_http(port, method, path, hdrs + [("A2A-Version", "1.0")], body)
            assert status == expected_status, f"{label} {method} {path}: got {status}"
            assert "wrong_secret_canary" not in resp_body.decode("utf-8", errors="replace")
            assert token not in resp_body.decode("utf-8", errors="replace")
            audits = _read_audit(home)
            assert len(audits) == before + 1
            assert audits[-1]["refusal_reason"]
            assert audits[-1]["final_state"] == "refused"
            assert "wrong_secret_canary" not in json.dumps(audits[-1])

    # Duplicate Host header over TCP (h11 may reject at HTTP parse or ASGI rejects with 403)
    status, _, _ = _raw_http(
        port,
        "GET",
        "/.well-known/agent-card.json",
        [("Host", f"127.0.0.1:{port}"), ("Host", f"127.0.0.1:{port}"), ("Authorization", f"Bearer {token}")],
    )
    assert status in (400, 403)

    # Body > 64 KiB via Content-Length and via chunked encoding (no Content-Length)
    oversized = b"{" + (b" " * 65536) + b"}"
    assert len(oversized) > 65536
    for mode, chunked in (("content_length", False), ("chunked", True)):
        before = len(_read_audit(home))
        status, _, _ = _raw_http(
            port,
            "POST",
            "/",
            [
                ("Host", f"127.0.0.1:{port}"),
                ("Authorization", f"Bearer {token}"),
                ("Content-Type", "application/json"),
                ("A2A-Version", "1.0"),
                ("X-Loopkit-Session", f"oversized_{mode}"),
            ],
            oversized,
            chunked=chunked,
        )
        assert status == 413, f"{mode}: expected 413, got {status}"
        audits = _read_audit(home)
        assert len(audits) == before + 1
        assert audits[-1]["refusal_reason"]


def test_middleware_never_reads_body_on_auth_host_origin_failure(tmp_path: Path) -> None:
    home = tmp_path / "asgi_home"
    home.mkdir(mode=0o700)
    runtime = a2a_server.create_daemon(home=home, port=7401)
    try:
        async def _check() -> None:
            receive_called = False

            async def _receive() -> dict[str, Any]:
                nonlocal receive_called
                receive_called = True
                return {"type": "http.request", "body": b"", "more_body": False}

            async def _run_case(headers: list[tuple[bytes, bytes]]) -> int:
                nonlocal receive_called
                receive_called = False
                statuses: list[int] = []

                async def _send(msg: dict[str, Any]) -> None:
                    if msg["type"] == "http.response.start":
                        statuses.append(msg["status"])

                scope = {
                    "type": "http",
                    "asgi": {"version": "3.0"},
                    "http_version": "1.1",
                    "method": "POST",
                    "path": "/",
                    "raw_path": b"/",
                    "query_string": b"",
                    "headers": headers,
                }
                await runtime.app(scope, _receive, _send)
                assert receive_called is False
                return statuses[0]

            tok = runtime.token.encode("ascii")
            assert await _run_case([(b"host", b"127.0.0.1:7401"), (b"authorization", b"Bearer " + tok), (b"origin", b"")]) == 403
            assert await _run_case([(b"host", b"127.0.0.1:7401"), (b"host", b"localhost:7401"), (b"authorization", b"Bearer " + tok)]) == 403
            assert await _run_case([(b"host", b"127.0.0.1:7401"), (b"authorization", b"Bearer " + tok), (b"authorization", b"Bearer " + tok)]) == 401
            assert await _run_case([(b"host", b"127.0.0.1:7401")]) == 401

        asyncio.run(_check())
    finally:
        runtime.close()


def test_sdk_privacy_no_secrets_no_history_and_no_debug_logs(
    daemon_env: dict[str, Any],
    caplog: pytest.LogCaptureFixture,
) -> None:
    port = daemon_env["port"]
    token = daemon_env["token"]
    home = daemon_env["home"]
    cwd = daemon_env["cwd"]
    runtime = daemon_env["runtime"]

    # SanitizingServerCallContextBuilder strips authorization header
    builder = a2a_server.SanitizingServerCallContextBuilder()
    scope = {
        "type": "http",
        "method": "POST",
        "path": "/",
        "headers": [
            (b"authorization", f"Bearer {token}".encode("ascii")),
            (b"a2a-version", b"1.0"),
            (b"x-loopkit-session", b"sess_clean"),
        ],
    }
    req = Request(scope)
    call_ctx = builder.build(req)
    headers_dict = call_ctx.state["headers"]
    assert all(k.lower() != "authorization" for k in headers_dict)
    assert headers_dict.get("a2a-version") == "1.0"
    assert headers_dict.get("x-loopkit-session") == "sess_clean"

    brief_canary = "canary_secret_brief_phrase_xyz"
    caplog.set_level(logging.DEBUG)
    logging.getLogger("a2a").setLevel(logging.DEBUG)
    a2a_server.configure_logging()
    assert logging.getLogger("a2a").level >= logging.INFO

    status, resp = _rpc_post(
        port,
        token,
        "SendMessage",
        _send_message_params(brief_canary, cwd=cwd, backend="agy"),
    )
    assert status == 200
    task_dict = resp["result"]["task"]
    assert task_dict["status"]["state"] == "TASK_STATE_COMPLETED"
    assert "history" not in task_dict
    assert brief_canary not in json.dumps(task_dict)

    task_id = task_dict["id"]
    stored = asyncio.run(runtime.task_store.get(task_id, ServerCallContext()))
    assert stored is not None
    assert len(stored.history) == 0

    status_get, resp_get = _rpc_post(port, token, "GetTask", {"id": task_id})
    assert status_get == 200
    assert "history" not in resp_get["result"]

    # Neither token nor brief canary appears anywhere in logs or audit.jsonl
    for rec in caplog.records:
        msg = rec.getMessage()
        assert not (rec.name.startswith("a2a.") and rec.levelno < logging.INFO)
        assert token not in msg
        assert brief_canary not in msg

    audit_text = (home / "audit.jsonl").read_text(encoding="utf-8")
    assert token not in audit_text
    assert brief_canary not in audit_text


def test_strict_schema_parts_brief_cap_push_followup_opus_and_api_key(
    daemon_env: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    port = daemon_env["port"]
    token = daemon_env["token"]
    home = daemon_env["home"]
    cwd = daemon_env["cwd"]

    def _expect_failed_task(params: dict[str, Any], canary: str | None = None) -> dict[str, Any]:
        before = len(_read_audit(home))
        status, resp = _rpc_post(port, token, "SendMessage", params)
        assert status == 200
        task = resp["result"]["task"]
        assert task["status"]["state"] == "TASK_STATE_FAILED"
        assert "history" not in task
        if canary:
            assert canary not in json.dumps(resp)
            assert canary not in (home / "audit.jsonl").read_text(encoding="utf-8")
        audits = _read_audit(home)
        assert len(audits) == before + 1
        assert audits[-1]["refusal_reason"]
        return audits[-1]

    # Metadata schema checks
    _expect_failed_task(
        _send_message_params("hello", cwd=cwd, extra_metadata={"extra_key_canary": "yes"}),
        canary="extra_key_canary",
    )
    _expect_failed_task(
        _send_message_params("hello", cwd=cwd, backend="unknown_backend_canary"),
        canary="unknown_backend_canary",
    )
    _expect_failed_task(_send_message_params("hello", cwd=cwd, model=123))
    _expect_failed_task(_send_message_params("hello", cwd=cwd, model=""))
    _expect_failed_task(_send_message_params("hello", cwd=cwd, model="bad model canary"), canary="bad model canary")
    _expect_failed_task(_send_message_params("hello", cwd=cwd, caller_has_api_key="true"))
    _expect_failed_task(_send_message_params("hello", cwd=cwd, caller_has_api_key=1))
    _expect_failed_task(_send_message_params("hello", cwd=cwd, omit_cwd=True))

    # Non-text / empty parts
    before = len(_read_audit(home))
    status, empty_parts_resp = _rpc_post(port, token, "SendMessage", _send_message_params("hello", cwd=cwd, parts=[]))
    assert status == 200
    assert "error" in empty_parts_resp
    assert _read_audit(home)[-1]["refusal_reason"]
    assert len(_read_audit(home)) == before + 1

    _expect_failed_task(_send_message_params("hello", cwd=cwd, parts=[{"url": "https://example.com"}]))
    _expect_failed_task(_send_message_params("hello", cwd=cwd, parts=[{"data": {"x": 1}}]))
    _expect_failed_task(_send_message_params("hello", cwd=cwd, parts=[{"raw": "YWJj"}]))

    # Brief length cap: 8001 refused (with sha256 + length recorded, text never logged), 8000 allowed
    over_brief = "a" * 8001
    audit_over = _expect_failed_task(_send_message_params(over_brief, cwd=cwd))
    assert audit_over["brief_length"] == 8001
    assert audit_over["brief_sha256"] == hashlib.sha256(over_brief.encode("utf-8")).hexdigest()

    exact_brief = "b" * 8000
    status, ok_resp = _rpc_post(port, token, "SendMessage", _send_message_params(exact_brief, cwd=cwd))
    assert status == 200
    assert ok_resp["result"]["task"]["status"]["state"] == "TASK_STATE_COMPLETED"
    existing_task_id = ok_resp["result"]["task"]["id"]

    # Push notification config in SendMessage refused + audited
    before = len(_read_audit(home))
    status, push_resp = _rpc_post(
        port,
        token,
        "SendMessage",
        _send_message_params("hello", cwd=cwd, push_url="http://127.0.0.1:9999/hook"),
    )
    assert status == 200
    assert "error" in push_resp
    audits = _read_audit(home)
    assert len(audits) == before + 1
    assert audits[-1]["refusal_reason"]

    # CreateTaskPushNotificationConfig RPC refused + audited
    before = len(_read_audit(home))
    status, push_rpc_resp = _rpc_post(
        port,
        token,
        "CreateTaskPushNotificationConfig",
        {"taskId": existing_task_id, "url": "http://127.0.0.1:9999/hook"},
    )
    assert status == 200
    assert "error" in push_rpc_resp
    assert len(_read_audit(home)) == before + 1

    # Follow-up message on an existing task id refused + audited, task unchanged
    before = len(_read_audit(home))
    status, follow_resp = _rpc_post(
        port,
        token,
        "SendMessage",
        _send_message_params("follow up", cwd=cwd, task_id=existing_task_id),
    )
    assert status == 200
    assert "error" in follow_resp
    audits = _read_audit(home)
    assert len(audits) == before + 1
    assert audits[-1]["refusal_reason"]
    _, stored_after = _rpc_post(port, token, "GetTask", {"id": existing_task_id})
    assert stored_after["result"]["status"]["state"] == "TASK_STATE_COMPLETED"

    # ANTHROPIC_API_KEY in daemon env refuses claude but allows agy
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-dummy")
    _expect_failed_task(_send_message_params("Review this", cwd=cwd, backend="claude"))
    status, agy_resp = _rpc_post(port, token, "SendMessage", _send_message_params("hello", cwd=cwd, backend="agy"))
    assert status == 200
    assert agy_resp["result"]["task"]["status"]["state"] == "TASK_STATE_COMPLETED"
    monkeypatch.delenv("ANTHROPIC_API_KEY")

    # caller_has_api_key=True refuses claude
    _expect_failed_task(_send_message_params("Review this", cwd=cwd, backend="claude", caller_has_api_key=True))

    # Opus rule (case-insensitive)
    for bad_model in ("opus", "OPUS", "Claude-Opus-4"):
        _expect_failed_task(_send_message_params("Implement feature", cwd=cwd, backend="claude", model=bad_model))

    for prefix in ("Review", "Verify", "Design", "Diagnose"):
        status, opus_ok = _rpc_post(
            port,
            token,
            "SendMessage",
            _send_message_params(f"{prefix} the module", cwd=cwd, backend="claude", model="Claude-Opus-4"),
        )
        assert status == 200
        assert opus_ok["result"]["task"]["status"]["state"] == "TASK_STATE_COMPLETED"


def test_cwd_allowlist_home_overlap_and_env_scanning(daemon_env: dict[str, Any]) -> None:
    port = daemon_env["port"]
    token = daemon_env["token"]
    home = daemon_env["home"]
    allowed_root = daemon_env["allowed_root"]
    cwd = daemon_env["cwd"]
    tmp_path = daemon_env["tmp_path"]

    def _expect_failed(target_cwd: str | Path) -> None:
        before = len(_read_audit(home))
        status, resp = _rpc_post(port, token, "SendMessage", _send_message_params("hello", cwd=target_cwd))
        assert status == 200
        assert resp["result"]["task"]["status"]["state"] == "TASK_STATE_FAILED"
        audits = _read_audit(home)
        assert len(audits) == before + 1
        assert audits[-1]["refusal_reason"]

    # Outside allowed root
    outside = tmp_path / "outside"
    outside.mkdir()
    _expect_failed(outside)

    # Symlink inside allowed root pointing outside
    sym_out = allowed_root / "escape_link"
    sym_out.symlink_to(outside)
    _expect_failed(sym_out)

    # Non-existent and file cwd
    _expect_failed(allowed_root / "missing_dir")
    reg_file = allowed_root / "plain_file.txt"
    reg_file.write_text("hi", encoding="utf-8")
    _expect_failed(reg_file)

    # Overlapping <home>: home itself, child of home, parent of home even if listed in allow.txt
    (home / "sub").mkdir()
    (home / "allow.txt").write_text(f"{allowed_root}\n{home}\n{home.parent}\n", encoding="utf-8")
    _expect_failed(home)
    _expect_failed(home / "sub")
    _expect_failed(home.parent)

    # Restore allow.txt
    (home / "allow.txt").write_text(f"{allowed_root}\n", encoding="utf-8")

    # Allowed exceptions + skipped dirs + unfollowed dir symlink with .env
    (cwd / ".env.example").touch()
    (cwd / ".env.sample").touch()
    for skipped in (".git", "node_modules", ".venv"):
        d = cwd / skipped
        d.mkdir()
        (d / ".env").touch()
    ext_secret_dir = tmp_path / "ext_secret_dir"
    ext_secret_dir.mkdir()
    (ext_secret_dir / ".env").touch()
    (cwd / "linked_ext").symlink_to(ext_secret_dir)

    status, ok = _rpc_post(port, token, "SendMessage", _send_message_params("hello", cwd=cwd))
    assert status == 200
    assert ok["result"]["task"]["status"]["state"] == "TASK_STATE_COMPLETED"

    # Forbidden env files anywhere below cwd
    for rel in (".env", ".env.local", "prod.env", "nested/sub/.env", "nested/sub/app.env"):
        p = cwd / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.touch()
        _expect_failed(cwd)
        p.unlink()

    # Empty / blank allow.txt and missing allow.txt
    (home / "allow.txt").write_text("\n   \n# comment\n", encoding="utf-8")
    _expect_failed(cwd)
    (home / "allow.txt").unlink()
    _expect_failed(cwd)


def test_queues_concurrency_caps_timeout_and_post_queue_rechecks(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    home = tmp_path / "queue_home"
    home.mkdir(mode=0o700)
    allowed_root = tmp_path / "repos"
    allowed_root.mkdir()
    cwd = allowed_root / "proj"
    cwd.mkdir()
    (home / "allow.txt").write_text(f"{allowed_root}\n", encoding="utf-8")

    state_lock = threading.Lock()
    active = {"claude": 0, "agy": 0}
    max_seen = {"claude": 0, "agy": 0}
    calls: list[str] = []
    started_events = {"claude": threading.Event(), "agy": threading.Event()}
    release_events = {"claude": threading.Event(), "agy": threading.Event()}

    async def _blocking_backend(*, backend: str, cwd: str, model: str | None, brief: str) -> a2a_server.BackendResult:
        with state_lock:
            calls.append(f"{backend}:{brief}")
            active[backend] += 1
            if active[backend] > max_seen[backend]:
                max_seen[backend] = active[backend]
            if active[backend] == a2a_server.CONCURRENCY_CAPS[backend]:
                started_events[backend].set()
        try:
            await asyncio.to_thread(release_events[backend].wait, 5.0)
            return a2a_server.BackendResult(output=f"done {backend}", input_tokens=5, output_tokens=7)
        finally:
            with state_lock:
                active[backend] -= 1

    runtime, port, uv_server, thread, sock = _start_live_daemon(
        home,
        backends={"claude": _blocking_backend, "agy": _blocking_backend},
        queue_timeout=0.3,
    )
    token = runtime.token
    try:
        # 1. Claude concurrency cap == 2
        with ThreadPoolExecutor(max_workers=6) as pool:
            futs = [
                pool.submit(_rpc_post, port, token, "SendMessage", _send_message_params(f"c{i}", cwd=cwd, backend="claude"))
                for i in range(3)
            ]
            assert started_events["claude"].wait(timeout=5.0)
            time.sleep(0.1)
            assert max_seen["claude"] == 2
            release_events["claude"].set()
            results = [f.result(timeout=5.0) for f in futs]
            assert all(r[1]["result"]["task"]["status"]["state"] == "TASK_STATE_COMPLETED" for r in results)

        # 2. Agy concurrency cap == 4
        with ThreadPoolExecutor(max_workers=6) as pool:
            futs = [
                pool.submit(_rpc_post, port, token, "SendMessage", _send_message_params(f"a{i}", cwd=cwd, backend="agy"))
                for i in range(5)
            ]
            assert started_events["agy"].wait(timeout=5.0)
            time.sleep(0.1)
            assert max_seen["agy"] == 4
            release_events["agy"].set()
            results = [f.result(timeout=5.0) for f in futs]
            assert all(r[1]["result"]["task"]["status"]["state"] == "TASK_STATE_COMPLETED" for r in results)

        # 3. Queue timeout fails waiting task with reason + audit line
        started_events["claude"].clear()
        release_events["claude"].clear()
        with ThreadPoolExecutor(max_workers=4) as pool:
            holders = [
                pool.submit(_rpc_post, port, token, "SendMessage", _send_message_params(f"hold{i}", cwd=cwd, backend="claude"))
                for i in range(2)
            ]
            assert started_events["claude"].wait(timeout=5.0)
            waiter = pool.submit(_rpc_post, port, token, "SendMessage", _send_message_params("waiter", cwd=cwd, backend="claude"))
            _, w_resp = waiter.result(timeout=5.0)
            assert w_resp["result"]["task"]["status"]["state"] == "TASK_STATE_FAILED"
            assert "queue" in w_resp["result"]["task"]["status"]["message"]["parts"][0]["text"].lower()
            waiter_id = w_resp["result"]["task"]["id"]
            release_events["claude"].set()
            for h in holders:
                h.result(timeout=5.0)
        waiter_audits = [a for a in _read_audit(home) if a["task_id"] == waiter_id]
        assert len(waiter_audits) == 1
        assert waiter_audits[0]["refusal_reason"]

        # 4. Post-queue re-checks: .env, allow.txt, ANTHROPIC_API_KEY
        def _test_post_queue_mutation(backend: str, mutate_fn: Any, canary: str) -> None:
            started_events[backend].clear()
            release_events[backend].clear()
            cap = a2a_server.CONCURRENCY_CAPS[backend]
            other_cwd = allowed_root / f"other_{canary}"
            other_cwd.mkdir(exist_ok=True)
            with ThreadPoolExecutor(max_workers=cap + 2) as pool:
                holders = [
                    pool.submit(
                        _rpc_post,
                        port,
                        token,
                        "SendMessage",
                        _send_message_params(f"h_{canary}_{i}", cwd=cwd, backend=backend),
                    )
                    for i in range(cap)
                ]
                assert started_events[backend].wait(timeout=5.0)
                queued = pool.submit(
                    _rpc_post,
                    port,
                    token,
                    "SendMessage",
                    _send_message_params(f"q_{canary}", cwd=other_cwd, backend=backend),
                )
                time.sleep(0.08)
                mutate_fn(other_cwd)
                release_events[backend].set()
                _, q_resp = queued.result(timeout=5.0)
                assert q_resp["result"]["task"]["status"]["state"] == "TASK_STATE_FAILED"
                queued_id = q_resp["result"]["task"]["id"]
                for h in holders:
                    h.result(timeout=5.0)
            assert f"{backend}:q_{canary}" not in calls
            q_audits = [a for a in _read_audit(home) if a["task_id"] == queued_id]
            assert len(q_audits) == 1
            assert q_audits[0]["refusal_reason"]

        _test_post_queue_mutation("claude", lambda d: (d / ".env").touch(), "env_post")
        _test_post_queue_mutation("agy", lambda _d: (home / "allow.txt").write_text("", encoding="utf-8"), "allow_post")
        (home / "allow.txt").write_text(f"{allowed_root}\n", encoding="utf-8")
        _test_post_queue_mutation("claude", lambda _d: monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-late"), "apikey_post")
    finally:
        release_events["claude"].set()
        release_events["agy"].set()
        uv_server.should_exit = True
        thread.join(timeout=5.0)
        runtime.close()
        sock.close()


def test_happy_path_output_file_summary_cap_and_audit_fields(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    home = tmp_path / "happy_home"
    home.mkdir(mode=0o700)
    allowed_root = tmp_path / "repos"
    allowed_root.mkdir()
    cwd = allowed_root / "proj"
    cwd.mkdir()
    (home / "allow.txt").write_text(f"{allowed_root}\n", encoding="utf-8")

    long_output = "Z" * 2400

    async def _long_stub(*, backend: str, cwd: str, model: str | None, brief: str) -> a2a_server.BackendResult:
        return a2a_server.BackendResult(output=long_output, input_tokens=11, output_tokens=22)

    runtime, port, uv_server, thread, sock = _start_live_daemon(
        home,
        backends={"agy": _long_stub, "claude": _long_stub},
    )
    try:
        brief = "Verify output handling"
        status, resp = _rpc_post(
            port,
            runtime.token,
            "SendMessage",
            _send_message_params(brief, cwd=cwd, backend=None),
            session="sess_happy",
        )
        assert status == 200
        task = resp["result"]["task"]
        assert task["status"]["state"] == "TASK_STATE_COMPLETED"
        artifact = task["artifacts"][0]
        assert len(artifact["parts"][0]["text"]) == 1600
        out_path = Path(artifact["metadata"]["output_path"])
        assert out_path.parent == Path(os.path.realpath(home)) / "out"
        assert stat.S_IMODE(os.lstat(out_path).st_mode) == 0o600
        assert out_path.read_text(encoding="utf-8") == long_output
        assert artifact["metadata"]["tokens"] == {"input": 11, "output": 22, "total": 33}

        # Claude defaults model to sonnet
        status_c, resp_c = _rpc_post(
            port,
            runtime.token,
            "SendMessage",
            _send_message_params(brief, cwd=cwd, backend="claude"),
            session="sess_claude",
        )
        assert status_c == 200
        assert resp_c["result"]["task"]["status"]["state"] == "TASK_STATE_COMPLETED"

        audits = _read_audit(home)
        assert len(audits) == 2
        first, second = audits
        expected_keys = {
            "time",
            "caller",
            "task_id",
            "backend",
            "model",
            "cwd",
            "brief_sha256",
            "brief_length",
            "final_state",
            "duration",
            "tokens",
            "output_path",
            "refusal_reason",
        }
        assert expected_keys.issubset(first.keys())
        assert first["caller"] == "sess_happy"
        assert first["backend"] == "agy"
        assert first["brief_sha256"] == hashlib.sha256(brief.encode("utf-8")).hexdigest()
        assert first["brief_length"] == len(brief)
        assert first["final_state"] == "completed"
        assert first["tokens"] == {"input": 11, "output": 22, "total": 33}
        assert first["output_path"] == str(out_path)
        assert first["refusal_reason"] is None

        assert second["caller"] == "sess_claude"
        assert second["backend"] == "claude"
        assert second["model"] == "sonnet"
    finally:
        uv_server.should_exit = True
        thread.join(timeout=5.0)
        runtime.close()
        sock.close()
