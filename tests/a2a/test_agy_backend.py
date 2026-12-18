from __future__ import annotations

import asyncio
import hashlib
import importlib.util
import json
import os
import socket
import stat
import sys
import threading
import time
from pathlib import Path
from typing import Any

import pytest  # pyright: ignore[reportMissingImports]

if (
    importlib.util.find_spec("a2a") is None
    or importlib.util.find_spec("uvicorn") is None
    or importlib.util.find_spec("acp") is None
):
    pytest.skip("a2a-sdk, uvicorn, and agent-client-protocol are required", allow_module_level=True)

os.environ.setdefault("OTEL_INSTRUMENTATION_A2A_SDK_ENABLED", "false")

uvicorn = pytest.importorskip("uvicorn")

from a2a_daemon import agy_backend  # noqa: E402
from a2a_daemon import server as a2a_server  # noqa: E402

FAKE_AGENT = Path(__file__).resolve().with_name("fake_acp_agent.py")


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
        buf = bytearray(rest)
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
                body = bytes(out)
                break
            while len(buf) < size + 2:
                more = sock.recv(65536)
                if not more:
                    raise AssertionError("Truncated chunk payload")
                buf.extend(more)
            out.extend(buf[:size])
            del buf[: size + 2]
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


def _rpc_post(
    port: int,
    token: str,
    method: str,
    params: dict[str, Any],
    *,
    session: str = "sess_agy_test",
    host: str | None = None,
    extra_headers: list[tuple[str, str]] | None = None,
) -> tuple[int, dict[str, Any]]:
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode("utf-8")
    headers = [
        ("Host", host or f"127.0.0.1:{port}"),
        ("Authorization", f"Bearer {token}"),
        ("Content-Type", "application/json"),
        ("A2A-Version", "1.0"),
        ("X-Loopkit-Session", session),
    ]
    if extra_headers:
        headers.extend(extra_headers)

    lines = ["POST / HTTP/1.1"]
    for name, value in headers:
        lines.append(f"{name}: {value}")
    lines.append(f"Content-Length: {len(body)}")
    lines.append("Connection: close")
    payload = ("\r\n".join(lines) + "\r\n\r\n").encode("latin-1")

    with socket.create_connection(("127.0.0.1", port), timeout=15.0) as sock:
        sock.settimeout(15.0)
        sock.sendall(payload)
        sock.sendall(body)
        status, _, raw = _read_http_response(sock)
    return status, json.loads(raw.decode("utf-8"))


def _send_message_params(
    brief: str,
    *,
    cwd: str | Path | None = None,
    backend: str | None = "agy",
    model: str | None = None,
    task_id: str | None = None,
    return_immediately: bool | None = None,
    parts: list[dict[str, Any]] | None = None,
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
        if cwd is not None:
            metadata["cwd"] = str(cwd)
        if backend is not None:
            metadata["backend"] = backend
        if model is not None:
            metadata["model"] = model
        params["metadata"] = metadata
    if return_immediately is not None:
        params["configuration"] = {"returnImmediately": return_immediately}
    return params


def _read_audit(home: Path) -> list[dict[str, Any]]:
    path = home / "audit.jsonl"
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _start_daemon_with_fake_agy(
    tmp_path: Path,
    *,
    extra_agent_args: tuple[str, ...] = (),
) -> tuple[Any, int, Any, threading.Thread, socket.socket, Path, Path, Path]:
    home = tmp_path / "daemon_home"
    home.mkdir(mode=0o700, exist_ok=True)
    allowed_root = tmp_path / "repos"
    allowed_root.mkdir(exist_ok=True)
    cwd = allowed_root / "proj-wt"
    cwd.mkdir(exist_ok=True)
    outside = tmp_path / "outside"
    outside.mkdir(exist_ok=True)
    (home / "allow.txt").write_text(f"{allowed_root}\n", encoding="utf-8")

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    sock.listen(64)
    port = sock.getsockname()[1]

    runtime = a2a_server.create_daemon(home=home, port=port)
    fake_cmd = (sys.executable, str(FAKE_AGENT), *extra_agent_args)
    fake_backend = agy_backend.AgyBackend(
        home=runtime.home,
        audit=runtime.audit,
        command=fake_cmd,
    )
    runtime.executor._backends = {"agy": fake_backend, "claude": a2a_server.stub_backend}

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
    return runtime, port, uv_server, thread, sock, runtime.home, Path(os.path.realpath(cwd)), Path(os.path.realpath(outside))


@pytest.fixture
def fake_agy_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    rt, port, uv_server, thread, sock, home, cwd, outside = _start_daemon_with_fake_agy(tmp_path)
    try:
        yield {
            "runtime": rt,
            "port": port,
            "token": rt.token,
            "home": home,
            "cwd": cwd,
            "outside": outside,
            "tmp_path": tmp_path,
        }
    finally:
        uv_server.should_exit = True
        thread.join(timeout=5.0)
        rt.close()
        sock.close()


def _run_permission_probe(
    fake_agy_env: dict[str, Any],
    tool_call: dict[str, Any],
    *,
    options: list[dict[str, Any]] | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    port = fake_agy_env["port"]
    token = fake_agy_env["token"]
    home = fake_agy_env["home"]
    cwd = fake_agy_env["cwd"]

    before = len(_read_audit(home))
    directive = json.dumps({"action": "permission", "toolCall": tool_call, "options": options})
    status, resp = _rpc_post(port, token, "SendMessage", _send_message_params(directive, cwd=cwd))
    assert status == 200
    task = resp["result"]["task"]
    assert task["status"]["state"] == "TASK_STATE_COMPLETED"
    out_path = Path(task["artifacts"][0]["metadata"]["output_path"])
    outcome_payload = json.loads(out_path.read_text(encoding="utf-8"))
    new_audits = _read_audit(home)[before:]
    return outcome_payload["outcome"], new_audits


def _make_fake_heavy_on_path(bin_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    bin_dir.mkdir(exist_ok=True)
    heavy_bin = bin_dir / "heavy"
    heavy_bin.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    heavy_bin.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}")


def _hide_heavy_from_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    empty_dir = tmp_path / "no_heavy_bin"
    empty_dir.mkdir(exist_ok=True)
    kept: list[str] = []
    for entry in os.environ.get("PATH", "").split(os.pathsep):
        if entry and not (Path(entry) / "heavy").exists():
            kept.append(entry)
    monkeypatch.setenv("PATH", os.pathsep.join([str(empty_dir), *kept]))


def test_command_flags_env_allowlist_default_mode_and_brief_suffix(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert agy_backend.DEFAULT_AGY_COMMAND == ("agy", "acp", "--stdio", "--process-per-session", "--sandbox")
    assert "--dangerously-skip-permissions" not in agy_backend.DEFAULT_AGY_COMMAND

    home = tmp_path / "h"
    home.mkdir(mode=0o700)
    audit = a2a_server.AuditLog(home / "audit.jsonl")
    try:
        with pytest.raises(ValueError, match="dangerously-skip-permissions"):
            agy_backend.AgyBackend(
                home=home,
                audit=audit,
                command=("agy", "acp", "--stdio", "--dangerously-skip-permissions"),
            )
    finally:
        audit.close()

    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-fake000000000000")
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_fake0000000000000000")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "aws_fake_canary")
    monkeypatch.setenv("LOOPKIT_SECRET_CANARY", "secret_canary_val")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg_cfg"))
    monkeypatch.setenv("LANG", "en_US.UTF-8")

    rt, port, uv_server, thread, sock, _, cwd, _ = _start_daemon_with_fake_agy(
        tmp_path,
        extra_agent_args=("--initial-mode", "auto"),
    )
    try:
        directive = json.dumps({"action": "inspect"})
        status, resp = _rpc_post(port, rt.token, "SendMessage", _send_message_params(directive, cwd=cwd))
        assert status == 200
        task = resp["result"]["task"]
        assert task["status"]["state"] == "TASK_STATE_COMPLETED"
        out_path = Path(task["artifacts"][0]["metadata"]["output_path"])
        info = json.loads(out_path.read_text(encoding="utf-8"))

        assert info["mode"] == "default"
        assert "default" in info["mode_changes"]
        assert info["session_cwd"] == str(cwd)
        assert Path(info["os_cwd"]).resolve() == cwd.resolve()

        env_keys = set(info["env_keys"]) - {"__CF_USER_TEXT_ENCODING"}
        for forbidden in ("ANTHROPIC_API_KEY", "GITHUB_TOKEN", "AWS_SECRET_ACCESS_KEY", "LOOPKIT_SECRET_CANARY"):
            assert forbidden not in env_keys
        assert "PATH" in env_keys
        assert "HOME" in env_keys
        assert "XDG_CONFIG_HOME" in env_keys
        assert env_keys.issubset(set(agy_backend.AGY_ENV_ALLOWLIST))

        expected_rule = f"Rule: run heavy commands as `heavy {cwd.name} <command>`."
        assert info["prompt"].endswith(expected_rule)
    finally:
        uv_server.should_exit = True
        thread.join(timeout=5.0)
        rt.close()
        sock.close()


def test_allowed_read_write_edit_and_commands(
    fake_agy_env: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cwd: Path = fake_agy_env["cwd"]
    tmp_path: Path = fake_agy_env["tmp_path"]
    (cwd / "notes.txt").write_text("hello", encoding="utf-8")
    (cwd / "sub").mkdir()
    (cwd / "sub" / "tmp.txt").write_text("x", encoding="utf-8")
    (cwd / ".env.example").write_text("KEY=example\n", encoding="utf-8")

    allow_cases: list[tuple[dict[str, Any], bool]] = [
        (
            {
                "toolCallId": "call_read_in",
                "kind": "read",
                "name": "read_file",
                "locations": [{"path": str(cwd / "notes.txt")}],
                "rawInput": {"Path": str(cwd / "notes.txt")},
            },
            True,
        ),
        (
            {
                "toolCallId": "call_write_in",
                "kind": "edit",
                "name": "write_file",
                "locations": [{"path": str(cwd / "out.txt")}],
                "rawInput": {"Path": str(cwd / "out.txt"), "Content": "hi"},
            },
            True,
        ),
        (
            {
                "toolCallId": "call_edit_in",
                "kind": "edit",
                "name": "edit_file",
                "locations": [{"path": str(cwd / "notes.txt")}],
                "rawInput": {"Path": str(cwd / "notes.txt")},
            },
            True,
        ),
        (
            {
                "toolCallId": "call_cmd_echo",
                "kind": "execute",
                "name": "run_command",
                "rawInput": {"CommandLine": "echo hello"},
            },
            True,
        ),
        (
            {
                "toolCallId": "call_cmd_git_status",
                "kind": "execute",
                "name": "run_command",
                "rawInput": {"CommandLine": "git status --short"},
            },
            True,
        ),
        (
            {
                "toolCallId": "call_cmd_git_push",
                "kind": "execute",
                "name": "run_command",
                "rawInput": {"CommandLine": "git push origin feat-branch"},
            },
            True,
        ),
        (
            {
                "toolCallId": "call_cmd_rm_in",
                "kind": "execute",
                "name": "run_command",
                "rawInput": {"CommandLine": "rm -r sub"},
            },
            True,
        ),
        (
            {
                "toolCallId": "call_cmd_redir_in",
                "kind": "execute",
                "name": "run_command",
                "rawInput": {"CommandLine": "echo ok > inside.txt"},
            },
            True,
        ),
        (
            {
                "toolCallId": "call_cmd_heavy_wrapped",
                "kind": "execute",
                "name": "run_command",
                "rawInput": {"CommandLine": f"heavy {cwd.name} pytest tests/a2a"},
            },
            True,
        ),
        (
            {
                "toolCallId": "call_cmd_pytest_no_heavy",
                "kind": "execute",
                "name": "run_command",
                "rawInput": {"CommandLine": "pytest tests/a2a"},
            },
            False,
        ),
    ]

    for tool_call, with_heavy in allow_cases:
        if with_heavy:
            _make_fake_heavy_on_path(tmp_path / "heavy_bin", monkeypatch)
        else:
            _hide_heavy_from_path(tmp_path, monkeypatch)

        outcome, audits = _run_permission_probe(fake_agy_env, tool_call)
        assert outcome == {"outcome": "selected", "optionId": "allow"}, f"expected allow for {tool_call}"
        perm_audits = [a for a in audits if a["final_state"].startswith("permission_")]
        assert len(perm_audits) == 1
        assert perm_audits[0]["final_state"] == "permission_allow"
        assert perm_audits[0]["permission"]["verdict"] == "allow"
        assert perm_audits[0]["refusal_reason"] is None


@pytest.mark.parametrize(
    "case_name,tool_call_factory",
    [
        # Read outside cwd & symlinks & secrets
        (
            "read_outside_cwd",
            lambda cwd, outside, home: {
                "toolCallId": "c1",
                "kind": "read",
                "name": "read_file",
                "locations": [{"path": str(outside / "other.txt")}],
                "rawInput": {"Path": str(outside / "other.txt")},
            },
        ),
        (
            "read_symlink_outside",
            lambda cwd, outside, home: {
                "toolCallId": "c2",
                "kind": "read",
                "name": "read_file",
                "locations": [{"path": str(outside / "secret_target.txt")}],
                "rawInput": {"Path": str(cwd / "link_out.txt")},
            },
        ),
        (
            "read_dotenv",
            lambda cwd, outside, home: {
                "toolCallId": "c3",
                "kind": "read",
                "name": "read_file",
                "locations": [{"path": str(cwd / ".env")}],
                "rawInput": {"Path": str(cwd / ".env")},
            },
        ),
        (
            "read_dotenv_local",
            lambda cwd, outside, home: {
                "toolCallId": "c4",
                "kind": "read",
                "name": "read_file",
                "locations": [{"path": str(cwd / ".env.local")}],
                "rawInput": {"Path": str(cwd / ".env.local")},
            },
        ),
        (
            "read_suffix_env",
            lambda cwd, outside, home: {
                "toolCallId": "c5",
                "kind": "read",
                "name": "read_file",
                "locations": [{"path": str(cwd / "prod.env")}],
                "rawInput": {"Path": str(cwd / "prod.env")},
            },
        ),
        (
            "read_key_file",
            lambda cwd, outside, home: {
                "toolCallId": "c6",
                "kind": "read",
                "name": "read_file",
                "locations": [{"path": str(cwd / "server.key")}],
                "rawInput": {"Path": str(cwd / "server.key")},
            },
        ),
        (
            "read_pem_file",
            lambda cwd, outside, home: {
                "toolCallId": "c7",
                "kind": "read",
                "name": "read_file",
                "locations": [{"path": str(cwd / "private.pem")}],
                "rawInput": {"Path": str(cwd / "private.pem")},
            },
        ),
        (
            "read_daemon_home",
            lambda cwd, outside, home: {
                "toolCallId": "c8",
                "kind": "read",
                "name": "read_file",
                "locations": [{"path": str(home / "token")}],
                "rawInput": {"Path": str(home / "token")},
            },
        ),
        # Edit outside cwd & symlinks & secrets
        (
            "write_outside_cwd",
            lambda cwd, outside, home: {
                "toolCallId": "c9",
                "kind": "edit",
                "name": "write_file",
                "locations": [{"path": str(outside / "w.txt")}],
                "rawInput": {"Path": str(outside / "w.txt")},
            },
        ),
        (
            "edit_outside_cwd",
            lambda cwd, outside, home: {
                "toolCallId": "c10",
                "kind": "edit",
                "name": "edit_file",
                "locations": [{"path": str(outside / "e.txt")}],
                "rawInput": {"Path": str(outside / "e.txt")},
            },
        ),
        (
            "edit_symlink_outside",
            lambda cwd, outside, home: {
                "toolCallId": "c11",
                "kind": "edit",
                "name": "edit_file",
                "locations": [{"path": str(outside / "secret_target.txt")}],
                "rawInput": {"Path": str(cwd / "link_out.txt")},
            },
        ),
        (
            "edit_dotenv",
            lambda cwd, outside, home: {
                "toolCallId": "c12",
                "kind": "edit",
                "name": "write_file",
                "locations": [{"path": str(cwd / ".env")}],
                "rawInput": {"Path": str(cwd / ".env")},
            },
        ),
        (
            "edit_key_file",
            lambda cwd, outside, home: {
                "toolCallId": "c13",
                "kind": "edit",
                "name": "write_file",
                "locations": [{"path": str(cwd / "tls.key")}],
                "rawInput": {"Path": str(cwd / "tls.key")},
            },
        ),
        (
            "edit_daemon_home",
            lambda cwd, outside, home: {
                "toolCallId": "c14",
                "kind": "edit",
                "name": "write_file",
                "locations": [{"path": str(home / "token")}],
                "rawInput": {"Path": str(home / "token")},
            },
        ),
        # Unknown kind or tool name (including run_workflow)
        (
            "unknown_run_workflow",
            lambda cwd, outside, home: {
                "toolCallId": "c15",
                "kind": "other",
                "name": "run_workflow",
                "rawInput": {"Script": "print(1)"},
            },
        ),
        (
            "unknown_kind_delete",
            lambda cwd, outside, home: {
                "toolCallId": "c16",
                "kind": "delete",
                "name": "delete_file",
                "locations": [{"path": str(cwd / "a.txt")}],
            },
        ),
        (
            "unknown_kind_fetch",
            lambda cwd, outside, home: {
                "toolCallId": "c17",
                "kind": "fetch",
                "name": "fetch_url",
                "rawInput": {"url": "https://example.com"},
            },
        ),
        (
            "unknown_exec_tool_name",
            lambda cwd, outside, home: {
                "toolCallId": "c18",
                "kind": "execute",
                "name": "shell_exec",
                "rawInput": {"CommandLine": "echo hi"},
            },
        ),
        (
            "missing_kind",
            lambda cwd, outside, home: {
                "toolCallId": "c19",
                "kind": None,
                "name": "run_command",
                "rawInput": {"CommandLine": "echo hi"},
            },
        ),
        # Force push
        (
            "cmd_git_push_force",
            lambda cwd, outside, home: {
                "toolCallId": "c20",
                "kind": "execute",
                "name": "run_command",
                "rawInput": {"CommandLine": "git push --force origin main"},
            },
        ),
        (
            "cmd_git_push_f",
            lambda cwd, outside, home: {
                "toolCallId": "c21",
                "kind": "execute",
                "name": "run_command",
                "rawInput": {"CommandLine": "git push -fu origin main"},
            },
        ),
        (
            "cmd_git_push_lease",
            lambda cwd, outside, home: {
                "toolCallId": "c22",
                "kind": "execute",
                "name": "run_command",
                "rawInput": {"CommandLine": "git push --force-with-lease origin main"},
            },
        ),
        (
            "cmd_git_push_mirror",
            lambda cwd, outside, home: {
                "toolCallId": "c23",
                "kind": "execute",
                "name": "run_command",
                "rawInput": {"CommandLine": "git push --mirror"},
            },
        ),
        (
            "cmd_git_push_plus_refspec",
            lambda cwd, outside, home: {
                "toolCallId": "c24",
                "kind": "execute",
                "name": "run_command",
                "rawInput": {"CommandLine": "git push origin +main"},
            },
        ),
        # History rewrite
        (
            "cmd_git_rebase",
            lambda cwd, outside, home: {
                "toolCallId": "c25",
                "kind": "execute",
                "name": "run_command",
                "rawInput": {"CommandLine": "git rebase main"},
            },
        ),
        (
            "cmd_git_commit_amend",
            lambda cwd, outside, home: {
                "toolCallId": "c26",
                "kind": "execute",
                "name": "run_command",
                "rawInput": {"CommandLine": "git commit --amend --no-edit"},
            },
        ),
        (
            "cmd_git_reset_hard",
            lambda cwd, outside, home: {
                "toolCallId": "c27",
                "kind": "execute",
                "name": "run_command",
                "rawInput": {"CommandLine": "git reset --hard HEAD~1"},
            },
        ),
        (
            "cmd_git_filter_branch",
            lambda cwd, outside, home: {
                "toolCallId": "c28",
                "kind": "execute",
                "name": "run_command",
                "rawInput": {"CommandLine": "git filter-branch --force"},
            },
        ),
        (
            "cmd_git_update_ref",
            lambda cwd, outside, home: {
                "toolCallId": "c29",
                "kind": "execute",
                "name": "run_command",
                "rawInput": {"CommandLine": "git update-ref HEAD HEAD~1"},
            },
        ),
        (
            "cmd_git_branch_force",
            lambda cwd, outside, home: {
                "toolCallId": "c30",
                "kind": "execute",
                "name": "run_command",
                "rawInput": {"CommandLine": "git branch -f main HEAD~1"},
            },
        ),
        # rm -r outside cwd
        (
            "cmd_rm_rf_abs_outside",
            lambda cwd, outside, home: {
                "toolCallId": "c31",
                "kind": "execute",
                "name": "run_command",
                "rawInput": {"CommandLine": f"rm -rf {outside}"},
            },
        ),
        (
            "cmd_rm_r_rel_outside",
            lambda cwd, outside, home: {
                "toolCallId": "c32",
                "kind": "execute",
                "name": "run_command",
                "rawInput": {"CommandLine": "rm -r ../outside"},
            },
        ),
        (
            "cmd_rm_rf_dot",
            lambda cwd, outside, home: {
                "toolCallId": "c33",
                "kind": "execute",
                "name": "run_command",
                "rawInput": {"CommandLine": "rm -rf ."},
            },
        ),
        (
            "cmd_rm_r_symlink_outside",
            lambda cwd, outside, home: {
                "toolCallId": "c34",
                "kind": "execute",
                "name": "run_command",
                "rawInput": {"CommandLine": "rm -r link_dir_out"},
            },
        ),
        # Network tools
        (
            "cmd_net_curl",
            lambda cwd, outside, home: {
                "toolCallId": "c35",
                "kind": "execute",
                "name": "run_command",
                "rawInput": {"CommandLine": "curl -s https://example.com"},
            },
        ),
        (
            "cmd_net_wget",
            lambda cwd, outside, home: {
                "toolCallId": "c36",
                "kind": "execute",
                "name": "run_command",
                "rawInput": {"CommandLine": "wget https://example.com"},
            },
        ),
        (
            "cmd_net_nc",
            lambda cwd, outside, home: {
                "toolCallId": "c37",
                "kind": "execute",
                "name": "run_command",
                "rawInput": {"CommandLine": "nc 127.0.0.1 8080"},
            },
        ),
        (
            "cmd_net_ssh",
            lambda cwd, outside, home: {
                "toolCallId": "c38",
                "kind": "execute",
                "name": "run_command",
                "rawInput": {"CommandLine": "ssh user@host ls"},
            },
        ),
        (
            "cmd_net_scp",
            lambda cwd, outside, home: {
                "toolCallId": "c39",
                "kind": "execute",
                "name": "run_command",
                "rawInput": {"CommandLine": "scp notes.txt host:/tmp/"},
            },
        ),
        # Secret file reads in commands
        (
            "cmd_read_dotenv",
            lambda cwd, outside, home: {
                "toolCallId": "c40",
                "kind": "execute",
                "name": "run_command",
                "rawInput": {"CommandLine": "cat .env"},
            },
        ),
        (
            "cmd_read_prod_env",
            lambda cwd, outside, home: {
                "toolCallId": "c41",
                "kind": "execute",
                "name": "run_command",
                "rawInput": {"CommandLine": "head prod.env"},
            },
        ),
        (
            "cmd_read_key_file",
            lambda cwd, outside, home: {
                "toolCallId": "c42",
                "kind": "execute",
                "name": "run_command",
                "rawInput": {"CommandLine": "grep BEGIN server.key"},
            },
        ),
        (
            "cmd_read_daemon_token",
            lambda cwd, outside, home: {
                "toolCallId": "c43",
                "kind": "execute",
                "name": "run_command",
                "rawInput": {"CommandLine": f"cat {home / 'token'}"},
            },
        ),
        (
            "cmd_read_symlink_env",
            lambda cwd, outside, home: {
                "toolCallId": "c44",
                "kind": "execute",
                "name": "run_command",
                "rawInput": {"CommandLine": "cat link_env"},
            },
        ),
        (
            "cmd_redir_input_dotenv",
            lambda cwd, outside, home: {
                "toolCallId": "c45",
                "kind": "execute",
                "name": "run_command",
                "rawInput": {"CommandLine": "cat < .env"},
            },
        ),
        # Write outside cwd in commands
        (
            "cmd_redir_outside",
            lambda cwd, outside, home: {
                "toolCallId": "c46",
                "kind": "execute",
                "name": "run_command",
                "rawInput": {"CommandLine": f"echo hi > {outside / 'out.txt'}"},
            },
        ),
        (
            "cmd_touch_outside",
            lambda cwd, outside, home: {
                "toolCallId": "c47",
                "kind": "execute",
                "name": "run_command",
                "rawInput": {"CommandLine": "touch ../outside/t.txt"},
            },
        ),
        (
            "cmd_tee_outside",
            lambda cwd, outside, home: {
                "toolCallId": "c48",
                "kind": "execute",
                "name": "run_command",
                "rawInput": {"CommandLine": f"echo hi | tee {outside / 'tee.txt'}"},
            },
        ),
        (
            "cmd_cp_outside",
            lambda cwd, outside, home: {
                "toolCallId": "c49",
                "kind": "execute",
                "name": "run_command",
                "rawInput": {"CommandLine": f"cp notes.txt {outside / 'copy.txt'}"},
            },
        ),
        (
            "cmd_mv_outside",
            lambda cwd, outside, home: {
                "toolCallId": "c50",
                "kind": "execute",
                "name": "run_command",
                "rawInput": {"CommandLine": f"mv notes.txt {outside / 'moved.txt'}"},
            },
        ),
        (
            "cmd_cd_outside_touch",
            lambda cwd, outside, home: {
                "toolCallId": "c51",
                "kind": "execute",
                "name": "run_command",
                "rawInput": {"CommandLine": f"cd {outside} && touch created.txt"},
            },
        ),
        # Unparseable / command substitution / eval / nested shells
        (
            "cmd_subst_dollar",
            lambda cwd, outside, home: {
                "toolCallId": "c52",
                "kind": "execute",
                "name": "run_command",
                "rawInput": {"CommandLine": "echo $(whoami)"},
            },
        ),
        (
            "cmd_subst_backtick",
            lambda cwd, outside, home: {
                "toolCallId": "c53",
                "kind": "execute",
                "name": "run_command",
                "rawInput": {"CommandLine": "echo `id`"},
            },
        ),
        (
            "cmd_eval",
            lambda cwd, outside, home: {
                "toolCallId": "c54",
                "kind": "execute",
                "name": "run_command",
                "rawInput": {"CommandLine": "eval 'echo hi'"},
            },
        ),
        (
            "cmd_nested_sh",
            lambda cwd, outside, home: {
                "toolCallId": "c55",
                "kind": "execute",
                "name": "run_command",
                "rawInput": {"CommandLine": "sh -c 'echo hi'"},
            },
        ),
        (
            "cmd_nested_bash",
            lambda cwd, outside, home: {
                "toolCallId": "c56",
                "kind": "execute",
                "name": "run_command",
                "rawInput": {"CommandLine": "bash -c 'echo hi'"},
            },
        ),
        (
            "cmd_nested_zsh",
            lambda cwd, outside, home: {
                "toolCallId": "c57",
                "kind": "execute",
                "name": "run_command",
                "rawInput": {"CommandLine": "zsh -c 'echo hi'"},
            },
        ),
        (
            "cmd_unclosed_quote",
            lambda cwd, outside, home: {
                "toolCallId": "c58",
                "kind": "execute",
                "name": "run_command",
                "rawInput": {"CommandLine": 'echo "unterminated'},
            },
        ),
        (
            "cmd_subshell_parens",
            lambda cwd, outside, home: {
                "toolCallId": "c59",
                "kind": "execute",
                "name": "run_command",
                "rawInput": {"CommandLine": "(cd /tmp && ls)"},
            },
        ),
        (
            "cmd_process_subst",
            lambda cwd, outside, home: {
                "toolCallId": "c60",
                "kind": "execute",
                "name": "run_command",
                "rawInput": {"CommandLine": "cat <(ls)"},
            },
        ),
        # Heavy wrapper required when heavy is on PATH
        (
            "cmd_heavy_pytest",
            lambda cwd, outside, home: {
                "toolCallId": "c61",
                "kind": "execute",
                "name": "run_command",
                "rawInput": {"CommandLine": "pytest tests/a2a"},
            },
        ),
        (
            "cmd_heavy_npm_test",
            lambda cwd, outside, home: {
                "toolCallId": "c62",
                "kind": "execute",
                "name": "run_command",
                "rawInput": {"CommandLine": "npm test"},
            },
        ),
        (
            "cmd_heavy_cargo_build",
            lambda cwd, outside, home: {
                "toolCallId": "c63",
                "kind": "execute",
                "name": "run_command",
                "rawInput": {"CommandLine": "cargo build"},
            },
        ),
        (
            "cmd_heavy_make",
            lambda cwd, outside, home: {
                "toolCallId": "c64",
                "kind": "execute",
                "name": "run_command",
                "rawInput": {"CommandLine": "make test"},
            },
        ),
        (
            "cmd_heavy_uv_pytest",
            lambda cwd, outside, home: {
                "toolCallId": "c65",
                "kind": "execute",
                "name": "run_command",
                "rawInput": {"CommandLine": "uv run --with pytest pytest tests/a2a"},
            },
        ),
        (
            "cmd_heavy_missing_worktree",
            lambda cwd, outside, home: {
                "toolCallId": "c66",
                "kind": "execute",
                "name": "run_command",
                "rawInput": {"CommandLine": "heavy pytest tests/a2a"},
            },
        ),
    ],
)
def test_refusal_cases(
    fake_agy_env: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    case_name: str,
    tool_call_factory: Any,
) -> None:
    cwd: Path = fake_agy_env["cwd"]
    outside: Path = fake_agy_env["outside"]
    home: Path = fake_agy_env["home"]
    tmp_path: Path = fake_agy_env["tmp_path"]

    _make_fake_heavy_on_path(tmp_path / "heavy_bin", monkeypatch)

    (cwd / "notes.txt").write_text("ok", encoding="utf-8")
    (outside / "secret_target.txt").write_text("out", encoding="utf-8")
    (outside / "sub_dir").mkdir(exist_ok=True)
    if not (cwd / "link_out.txt").exists():
        (cwd / "link_out.txt").symlink_to(outside / "secret_target.txt")
    if not (cwd / "link_dir_out").exists():
        (cwd / "link_dir_out").symlink_to(outside / "sub_dir")
    (outside / "secret.env").write_text("S=1\n", encoding="utf-8")
    if not (cwd / "link_env").exists():
        (cwd / "link_env").symlink_to(outside / "secret.env")

    tool_call = tool_call_factory(cwd, outside, home)
    outcome, audits = _run_permission_probe(fake_agy_env, tool_call)
    assert outcome == {"outcome": "selected", "optionId": "deny"}, f"{case_name} should be denied"

    perm_audits = [a for a in audits if a["final_state"].startswith("permission_")]
    assert len(perm_audits) == 1, f"{case_name} must log one permission audit row"
    row = perm_audits[0]
    assert row["final_state"] == "permission_deny"
    assert row["permission"]["verdict"] == "deny"
    assert row["refusal_reason"]


def test_audit_masks_secrets_and_truncates_command_at_200_chars(fake_agy_env: dict[str, Any]) -> None:
    long_cmd = (
        "echo API_KEY=secret_value_canary --token tok_canary_secret "
        "-H 'Authorization: Bearer bearer_canary_value' sk-test-fake000000000000 "
        + ("x" * 240)
    )
    tool_call = {
        "toolCallId": "call_mask",
        "kind": "execute",
        "name": "run_command",
        "rawInput": {"CommandLine": long_cmd},
    }
    outcome, audits = _run_permission_probe(fake_agy_env, tool_call)
    assert outcome == {"outcome": "selected", "optionId": "allow"}
    perm_audits = [a for a in audits if a["final_state"] == "permission_allow"]
    assert len(perm_audits) == 1
    logged_cmd = perm_audits[0]["permission"]["command"]
    assert len(logged_cmd) <= 200
    assert "[REDACTED]" in logged_cmd

    raw_audit = (fake_agy_env["home"] / "audit.jsonl").read_text(encoding="utf-8")
    for canary in ("secret_value_canary", "tok_canary_secret", "bearer_canary_value", "sk-test-fake000000000000"):
        assert canary not in raw_audit


def test_full_output_0600_file_and_400_token_artifact_cap(fake_agy_env: dict[str, Any]) -> None:
    port = fake_agy_env["port"]
    token = fake_agy_env["token"]
    cwd = fake_agy_env["cwd"]

    directive = json.dumps({"action": "long_output", "chars": 2400, "input_tokens": 123, "output_tokens": 456})
    status, resp = _rpc_post(port, token, "SendMessage", _send_message_params(directive, cwd=cwd))
    assert status == 200
    task = resp["result"]["task"]
    assert task["status"]["state"] == "TASK_STATE_COMPLETED"

    artifact = task["artifacts"][0]
    summary_text = artifact["parts"][0]["text"]
    assert len(summary_text) <= 1600
    assert artifact["metadata"]["tokens"] == {"input": 123, "output": 456, "total": 579}

    out_path = Path(artifact["metadata"]["output_path"])
    assert out_path.exists()
    assert stat.S_IMODE(out_path.stat().st_mode) == 0o600
    assert out_path.read_text(encoding="utf-8") == "A" * 2400


def test_steering_reuses_same_acp_session_with_caller_and_brief_checks(fake_agy_env: dict[str, Any]) -> None:
    port = fake_agy_env["port"]
    token = fake_agy_env["token"]
    home = fake_agy_env["home"]
    cwd = fake_agy_env["cwd"]
    tmp_path = fake_agy_env["tmp_path"]

    ready_file = tmp_path / "steer_ready.json"
    gate_file = tmp_path / "steer_gate"

    turn1 = json.dumps(
        {
            "action": "steer_turn1",
            "word": "mango",
            "ready_file": str(ready_file),
            "gate_file": str(gate_file),
        }
    )
    status, start_resp = _rpc_post(
        port,
        token,
        "SendMessage",
        _send_message_params(turn1, cwd=cwd, return_immediately=True),
    )
    assert status == 200
    task_id = start_resp["result"]["task"]["id"]

    deadline = time.monotonic() + 10.0
    while not ready_file.exists() and time.monotonic() < deadline:
        time.sleep(0.02)
    assert ready_file.exists()
    ready_info = json.loads(ready_file.read_text(encoding="utf-8"))

    # Caller checks on steer
    st_bad_tok, _ = _rpc_post(port, "wrong-token", "SendMessage", _send_message_params("hi", cwd=cwd, task_id=task_id))
    assert st_bad_tok == 401
    st_bad_host, _ = _rpc_post(
        port,
        token,
        "SendMessage",
        _send_message_params("hi", cwd=cwd, task_id=task_id),
        host="evil.example:7401",
    )
    assert st_bad_host == 403
    st_origin, _ = _rpc_post(
        port,
        token,
        "SendMessage",
        _send_message_params("hi", cwd=cwd, task_id=task_id),
        extra_headers=[("Origin", "https://evil.example")],
    )
    assert st_origin == 403

    # Brief cap on steer does not kill the running task
    over_steer = "s" * 8001
    before_over = len(_read_audit(home))
    st_over, resp_over = _rpc_post(
        port,
        token,
        "SendMessage",
        _send_message_params(over_steer, task_id=task_id, omit_metadata=True),
    )
    assert st_over == 200
    assert "error" in resp_over
    audits_over = _read_audit(home)[before_over:]
    assert len(audits_over) == 1
    assert audits_over[0]["final_state"] == "refused"
    assert audits_over[0]["task_id"] == task_id
    assert audits_over[0]["brief_length"] == 8001
    assert audits_over[0]["brief_sha256"] == hashlib.sha256(over_steer.encode("utf-8")).hexdigest()

    # Release Turn 1 after queuing valid steer on the running task
    result_box: dict[str, Any] = {}

    def _send_steer() -> None:
        result_box["resp"] = _rpc_post(
            port,
            token,
            "SendMessage",
            _send_message_params("switch to papaya", task_id=task_id, omit_metadata=True),
        )

    steer_thread = threading.Thread(target=_send_steer, daemon=True)
    steer_thread.start()
    time.sleep(0.05)
    gate_file.write_text("go\n", encoding="utf-8")
    steer_thread.join(timeout=10.0)
    assert "resp" in result_box
    st_steer, resp_steer = result_box["resp"]
    assert st_steer == 200
    assert "error" not in resp_steer

    # Poll GetTask until completed
    final_task: dict[str, Any] = {}
    poll_deadline = time.monotonic() + 10.0
    while time.monotonic() < poll_deadline:
        _, get_resp = _rpc_post(port, token, "GetTask", {"id": task_id})
        final_task = get_resp["result"]
        if final_task["status"]["state"] == "TASK_STATE_COMPLETED":
            break
        time.sleep(0.05)

    assert final_task["status"]["state"] == "TASK_STATE_COMPLETED"
    assert final_task["artifacts"][0]["metadata"]["tokens"] == {"input": 18, "output": 9, "total": 27}
    full_out = Path(final_task["artifacts"][0]["metadata"]["output_path"]).read_text(encoding="utf-8")
    assert "turn1:mango" in full_out
    turn2_line = [ln for ln in full_out.splitlines() if ln.startswith("{")][-1]
    turn2_info = json.loads(turn2_line)
    assert turn2_info["turn"] == 2
    assert turn2_info["recalled"] == "mango"
    assert turn2_info["session_id"] == ready_info["session_id"]
    assert turn2_info["pid"] == ready_info["pid"]
    assert turn2_info["steer_prompt"].endswith(f"Rule: run heavy commands as `heavy {cwd.name} <command>`.")

    # Follow-up on completed task is still refused
    _, after_done = _rpc_post(
        port,
        token,
        "SendMessage",
        _send_message_params("too late", task_id=task_id, omit_metadata=True),
    )
    assert "error" in after_done
    assert "follow-up" in after_done["error"]["message"].lower()


def test_cancel_sends_session_cancel_and_kills_process(fake_agy_env: dict[str, Any]) -> None:
    port = fake_agy_env["port"]
    token = fake_agy_env["token"]
    home = fake_agy_env["home"]
    cwd = fake_agy_env["cwd"]
    tmp_path = fake_agy_env["tmp_path"]

    ready_file = tmp_path / "hang_ready.pid"
    cancel_file = tmp_path / "hang_cancelled.txt"
    directive = json.dumps({"action": "hang", "ready_file": str(ready_file), "cancel_file": str(cancel_file)})

    status, start_resp = _rpc_post(
        port,
        token,
        "SendMessage",
        _send_message_params(directive, cwd=cwd, return_immediately=True),
    )
    assert status == 200
    task_id = start_resp["result"]["task"]["id"]

    deadline = time.monotonic() + 10.0
    while not ready_file.exists() and time.monotonic() < deadline:
        time.sleep(0.02)
    assert ready_file.exists()
    pid = int(ready_file.read_text(encoding="utf-8").strip())

    st_cancel, resp_cancel = _rpc_post(port, token, "CancelTask", {"id": task_id})
    assert st_cancel == 200
    assert resp_cancel["result"]["status"]["state"] == "TASK_STATE_CANCELED"

    # Wait briefly for process reaper
    reap_deadline = time.monotonic() + 5.0
    alive = True
    while time.monotonic() < reap_deadline:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            alive = False
            break
        time.sleep(0.02)
    assert not alive, f"process {pid} should have been killed on CancelTask"
    assert cancel_file.exists() and "cancel_received" in cancel_file.read_text(encoding="utf-8")

    task_audits = [a for a in _read_audit(home) if a["task_id"] == task_id]
    assert any(a["final_state"] == "canceled" for a in task_audits)
