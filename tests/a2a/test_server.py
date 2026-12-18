from __future__ import annotations

import asyncio
import errno
import hashlib
import importlib
import importlib.util
import json
import logging
import os
import shutil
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

from a2a_daemon import server as a2a_server  # noqa: E402
from tests.a2a.helpers import (  # noqa: E402
    clear_claude_env,
    make_daemon_dirs,
    raw_http as _raw_http,
    read_audit as _read_audit,
    rpc_post as _rpc_post,
    send_message_params as _send_message_params,
    start_live_daemon as _start_live_daemon,
)


def _wait_for_audit(home: Path, task_id: str, *, timeout: float = 5.0) -> list[dict[str, Any]]:
    deadline = time.monotonic() + timeout
    while True:
        matches = [a for a in _read_audit(home) if a["task_id"] == task_id]
        if matches or time.monotonic() >= deadline:
            return matches
        time.sleep(0.01)


@pytest.fixture(autouse=True)
def _isolate_claude_user_config(tmp_path: Path) -> Any:
    cfg_dir = tmp_path / "isolated_claude_cfg"
    cfg_dir.mkdir(exist_ok=True)
    with pytest.MonkeyPatch.context() as mp:
        clear_claude_env(mp)
        mp.setenv("CLAUDE_CONFIG_DIR", str(cfg_dir))
        yield


@pytest.fixture
def daemon_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    clear_claude_env(monkeypatch)
    home, allowed_root, work_dir = make_daemon_dirs(tmp_path)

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
        assert cfg.ws == "none"
        assert runtime.token not in repr(runtime)

        with pytest.raises(ValueError):
            a2a_server.build_uvicorn_config(runtime.app, host="0.0.0.0", port=7401)
        with pytest.raises(ValueError):
            a2a_server.build_uvicorn_config(runtime.app, host="localhost", port=7401)
    finally:
        runtime.close()


def test_serve_binds_before_token_write_and_handles_live_requests(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Part A: busy port fails with EADDRINUSE without clobbering existing token
    busy_home = tmp_path / "busy_home"
    busy_home.mkdir(mode=0o700)
    token_path = busy_home / "token"
    sentinel = "original_live_token_sentinel\n"
    token_path.write_text(sentinel, encoding="utf-8")
    os.chmod(token_path, 0o600)

    blocker = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    blocker.bind(("127.0.0.1", 0))
    blocker.listen(8)
    busy_port = blocker.getsockname()[1]
    try:
        with pytest.raises(OSError) as exc_info:
            a2a_server.serve(home=busy_home, port=busy_port)
        assert exc_info.value.errno == errno.EADDRINUSE
        assert token_path.read_text(encoding="utf-8") == sentinel
    finally:
        blocker.close()

    # Part B: live serve() binds and serves authenticated requests
    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    probe.bind(("127.0.0.1", 0))
    free_port = probe.getsockname()[1]
    probe.close()

    live_home = tmp_path / "live_serve_home"
    servers: list[Any] = []
    orig_server_cls = uvicorn.Server

    class _CaptureServer(orig_server_cls):  # type: ignore[misc]
        def __init__(self, config: Any) -> None:
            super().__init__(config)
            servers.append(self)

    monkeypatch.setattr(uvicorn, "Server", _CaptureServer)
    err_box: list[BaseException] = []

    def _run_serve() -> None:
        try:
            a2a_server.serve(home=live_home, port=free_port)
        except BaseException as exc:
            err_box.append(exc)

    thread = threading.Thread(target=_run_serve, daemon=True)
    thread.start()
    try:
        deadline = time.monotonic() + 10.0
        while (not servers or not servers[0].started) and time.monotonic() < deadline:
            assert not err_box, f"serve() failed early: {err_box[0]!r}"
            time.sleep(0.02)
        assert servers and servers[0].started, "serve() did not start in time"

        live_token = (live_home / "token").read_text(encoding="utf-8").strip()
        status, _, body = _raw_http(
            free_port,
            "GET",
            "/.well-known/agent-card.json",
            [("Host", f"127.0.0.1:{free_port}"), ("Authorization", f"Bearer {live_token}")],
        )
        assert status == 200
        assert json.loads(body.decode("utf-8"))["name"] == "loopkit-a2a"
    finally:
        if servers:
            servers[0].should_exit = True
        thread.join(timeout=5.0)
    assert not err_box


def test_secure_file_ops_no_chmod_fifo_nonblock_and_short_writes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # ensure_secure_dir uses fchmod on pinned fd, never symlink-following os.chmod
    monkeypatch.setattr(
        os,
        "chmod",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("must use fchmod")),
    )
    sec_dir = a2a_server.ensure_secure_dir(tmp_path / "new_sec_dir")
    assert stat.S_IMODE(os.lstat(sec_dir).st_mode) == 0o700
    monkeypatch.undo()

    # AuditLog on FIFO must fail immediately (O_NONBLOCK) without hanging
    fifo_home = tmp_path / "fifo_home"
    fifo_home.mkdir(mode=0o700)
    fifo = fifo_home / "audit.jsonl"
    os.mkfifo(fifo, 0o600)
    exc_box: list[BaseException] = []

    def _open_fifo() -> None:
        try:
            log = a2a_server.AuditLog(fifo)
            log.close()
        except BaseException as exc:
            exc_box.append(exc)

    t = threading.Thread(target=_open_fifo, daemon=True)
    t.start()
    t.join(timeout=0.5)
    if t.is_alive():
        rd_fd = os.open(fifo, os.O_RDONLY | os.O_NONBLOCK)
        try:
            t.join(timeout=1.0)
        finally:
            os.close(rd_fd)
        pytest.fail("AuditLog hung on FIFO instead of failing immediately")
    assert len(exc_box) == 1
    assert isinstance(exc_box[0], (OSError, RuntimeError))

    # Short os.write calls must loop until entire buffer is written
    real_write = os.write

    def _short_write(fd: int, data: Any) -> int:
        return real_write(fd, bytes(data)[:5])

    monkeypatch.setattr(os, "write", _short_write)
    sw_home = tmp_path / "short_write_home"
    sw_home.mkdir(mode=0o700)
    tok = a2a_server.write_token_file(sw_home)
    assert (sw_home / "token").read_text(encoding="ascii") == f"{tok}\n"

    out_dir = sw_home / "out"
    out_dir.mkdir(mode=0o700)
    payload = "Z" * 120
    out_path = a2a_server._write_output_file(out_dir, "task_short_write", payload)
    assert out_path.read_text(encoding="utf-8") == payload

    audit = a2a_server.AuditLog(sw_home / "audit.jsonl")
    try:
        audit.write(caller="sess_short", task_id="task_short_write", final_state="completed")
    finally:
        audit.close()
    rows = _read_audit(sw_home)
    assert len(rows) == 1
    assert rows[0]["task_id"] == "task_short_write"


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
            for hdrs, expected in (
                ([(b"host", b"127.0.0.1:7401"), (b"authorization", b"Bearer " + tok), (b"origin", b"")], 403),
                ([(b"host", b"127.0.0.1:7401"), (b"host", b"localhost:7401"), (b"authorization", b"Bearer " + tok)], 403),
                ([(b"host", b"127.0.0.1:7401"), (b"authorization", b"Bearer " + tok), (b"authorization", b"Bearer " + tok)], 401),
                ([(b"host", b"127.0.0.1:7401")], 401),
            ):
                before = len(_read_audit(home))
                assert await _run_case(hdrs) == expected
                audits = _read_audit(home)
                assert len(audits) == before + 1
                assert audits[-1]["final_state"] == "refused"

            # Non-HTTP/lifespan scopes (e.g. websocket) are rejected and audited without reaching inner app
            inner_called = False
            ws_sent: list[dict[str, Any]] = []

            async def _spy_app(scope: dict[str, Any], _recv: Any, _snd: Any) -> None:
                nonlocal inner_called
                inner_called = True

            async def _ws_send(msg: dict[str, Any]) -> None:
                ws_sent.append(msg)

            guard = a2a_server.GuardMiddleware(_spy_app, port=7401, token=runtime.token, audit=runtime.audit)
            before = len(_read_audit(home))
            await guard({"type": "websocket", "path": "/", "headers": []}, _receive, _ws_send)
            assert inner_called is False
            assert ws_sent == [{"type": "websocket.close", "code": 1008}]
            audits = _read_audit(home)
            assert len(audits) == before + 1
            assert audits[-1]["final_state"] == "refused"

            # GuardMiddleware strips authorization, proxy-authorization, and cookie before forwarding
            captured_scope: dict[str, Any] = {}

            async def _capture_app(scope: dict[str, Any], recv: Any, snd: Any) -> None:
                captured_scope.update(scope)
                msg = await recv()
                assert msg["body"] == b"{}"
                await snd({"type": "http.response.start", "status": 200, "headers": []})
                await snd({"type": "http.response.body", "body": b"{}", "more_body": False})

            async def _body_receive() -> dict[str, Any]:
                return {"type": "http.request", "body": b"{}", "more_body": False}

            async def _noop_send(_msg: dict[str, Any]) -> None:
                pass

            guard_hdr = a2a_server.GuardMiddleware(_capture_app, port=7401, token=runtime.token, audit=runtime.audit)
            await guard_hdr(
                {
                    "type": "http",
                    "method": "POST",
                    "path": "/",
                    "headers": [
                        (b"host", b"127.0.0.1:7401"),
                        (b"authorization", b"Bearer " + tok),
                        (b"proxy-authorization", b"Basic secret_proxy"),
                        (b"cookie", b"sid=secret_cookie"),
                        (b"a2a-version", b"1.0"),
                        (b"x-loopkit-session", b"sess_hdr"),
                    ],
                },
                _body_receive,
                _noop_send,
            )
            forwarded_names = {k.lower() for k, _ in captured_scope["headers"]}
            assert b"authorization" not in forwarded_names
            assert b"proxy-authorization" not in forwarded_names
            assert b"cookie" not in forwarded_names
            assert b"a2a-version" in forwarded_names
            assert b"x-loopkit-session" in forwarded_names

        asyncio.run(_check())
    finally:
        runtime.close()


def test_sdk_privacy_no_secrets_no_history_and_no_debug_logs(
    daemon_env: dict[str, Any],
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    port = daemon_env["port"]
    token = daemon_env["token"]
    home = daemon_env["home"]
    cwd = daemon_env["cwd"]
    runtime = daemon_env["runtime"]

    seen_headers: list[dict[str, Any]] = []
    orig_execute = runtime.executor.execute

    async def _spy_execute(context: Any, event_queue: Any) -> None:
        hdrs = context.call_context.state.get("headers")
        seen_headers.append(dict(hdrs) if isinstance(hdrs, dict) else {})
        await orig_execute(context, event_queue)

    monkeypatch.setattr(runtime.executor, "execute", _spy_execute)

    brief_canary = "canary_secret_brief_phrase_xyz"
    proxy_canary = "secret_proxy_canary"
    cookie_canary = "secret_cookie_canary"
    caplog.set_level(logging.DEBUG)
    child_log = logging.getLogger("a2a.server.routes.jsonrpc_dispatcher")
    child_log.setLevel(logging.DEBUG)
    logging.getLogger("a2a").setLevel(logging.DEBUG)
    a2a_server.configure_logging()
    assert logging.getLogger("a2a").level >= logging.INFO
    assert child_log.level >= logging.INFO
    # Even if a child logger is later set back to DEBUG, the filter blocks < INFO records
    child_log.setLevel(logging.DEBUG)

    before_audits = len(_read_audit(home))
    status, resp = _rpc_post(
        port,
        token,
        "SendMessage",
        _send_message_params(brief_canary, cwd=cwd, backend="agy"),
        session="sess_clean",
        extra_headers=[
            ("Proxy-Authorization", f"Basic {proxy_canary}"),
            ("Cookie", f"sid={cookie_canary}"),
        ],
    )
    assert status == 200
    task_dict = resp["result"]["task"]
    assert task_dict["status"]["state"] == "TASK_STATE_COMPLETED"
    assert "history" not in task_dict
    assert brief_canary not in json.dumps(task_dict)

    assert len(seen_headers) == 1
    lowered_keys = {k.lower() for k in seen_headers[0]}
    assert "authorization" not in lowered_keys
    assert "proxy-authorization" not in lowered_keys
    assert "cookie" not in lowered_keys
    assert seen_headers[0].get("a2a-version") == "1.0"
    assert seen_headers[0].get("x-loopkit-session") == "sess_clean"

    task_id = task_dict["id"]
    stored_tasks = [
        tasks[task_id]
        for tasks in runtime.task_store._impl.tasks.values()
        if task_id in tasks
    ]
    assert len(stored_tasks) == 1
    assert len(stored_tasks[0].history) == 0

    status_get, resp_get = _rpc_post(port, token, "GetTask", {"id": task_id})
    assert status_get == 200
    assert "history" not in resp_get["result"]

    status_list, resp_list = _rpc_post(port, token, "ListTasks", {})
    assert status_list == 200
    assert all("history" not in t for t in resp_list["result"].get("tasks", []))

    # Neither token nor brief/header canaries appear anywhere in logs or audit.jsonl
    for rec in caplog.records:
        msg = rec.getMessage()
        assert not ((rec.name == "a2a" or rec.name.startswith("a2a.")) and rec.levelno < logging.INFO)
        for secret in (token, brief_canary, proxy_canary, cookie_canary):
            assert secret not in msg

    audits = _read_audit(home)
    assert len(audits) == before_audits + 1
    assert audits[-1]["task_id"] == task_id
    assert audits[-1]["final_state"] == "completed"
    audit_text = (home / "audit.jsonl").read_text(encoding="utf-8")
    for secret in (token, brief_canary, proxy_canary, cookie_canary):
        assert secret not in audit_text


def test_strict_schema_parts_brief_cap_push_followup_opus_and_api_key(
    daemon_env: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    port = daemon_env["port"]
    token = daemon_env["token"]
    home = daemon_env["home"]
    cwd = daemon_env["cwd"]

    def _expect_failed_task(
        params: dict[str, Any],
        expected_reason: str,
        canary: str | None = None,
        final_state: str = "refused",
    ) -> dict[str, Any]:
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
        assert audits[-1]["final_state"] == final_state
        assert expected_reason in audits[-1]["refusal_reason"].lower()
        return audits[-1]

    # Metadata schema checks
    _expect_failed_task(
        _send_message_params("hello", cwd=cwd, extra_metadata={"extra_key_canary": "yes"}),
        "unknown metadata key",
        canary="extra_key_canary",
    )
    _expect_failed_task(
        _send_message_params("hello", cwd=cwd, backend="unknown_backend_canary"),
        "invalid backend",
        canary="unknown_backend_canary",
    )
    _expect_failed_task(_send_message_params("hello", cwd=cwd, model=123), "invalid model")
    _expect_failed_task(_send_message_params("hello", cwd=cwd, model=""), "invalid model")
    _expect_failed_task(
        _send_message_params("hello", cwd=cwd, model="bad model canary"),
        "invalid model",
        canary="bad model canary",
    )
    _expect_failed_task(_send_message_params("hello", cwd=cwd, model="sonnet\n"), "invalid model")
    _expect_failed_task(_send_message_params("hello", cwd=cwd, model="-flag"), "invalid model")
    _expect_failed_task(_send_message_params("hello", cwd=cwd, model="--bad"), "invalid model")
    _expect_failed_task(_send_message_params("hello", cwd=cwd, caller_has_api_key="true"), "boolean")
    _expect_failed_task(_send_message_params("hello", cwd=cwd, caller_has_api_key=1), "boolean")
    _expect_failed_task(_send_message_params("hello", cwd=cwd, omit_cwd=True), "cwd is required")

    with pytest.raises(ValueError):
        a2a_server._write_output_file(home / "out", "bad_task_id\n", "hi")

    # Non-text / empty parts
    before = len(_read_audit(home))
    status, empty_parts_resp = _rpc_post(port, token, "SendMessage", _send_message_params("hello", cwd=cwd, parts=[]))
    assert status == 200
    assert "error" in empty_parts_resp
    audits = _read_audit(home)
    assert len(audits) == before + 1
    assert audits[-1]["final_state"] == "refused"
    assert "text part" in audits[-1]["refusal_reason"].lower()

    _expect_failed_task(_send_message_params("hello", cwd=cwd, parts=[{"url": "https://example.com"}]), "only text parts")
    _expect_failed_task(_send_message_params("hello", cwd=cwd, parts=[{"data": {"x": 1}}]), "only text parts")
    _expect_failed_task(_send_message_params("hello", cwd=cwd, parts=[{"raw": "YWJj"}]), "only text parts")

    # Brief length cap: 8001 refused (with sha256 + length recorded, text never logged), 8000 allowed
    over_brief = "a" * 8001
    audit_over = _expect_failed_task(_send_message_params(over_brief, cwd=cwd), "8000")
    assert audit_over["brief_length"] == 8001
    assert audit_over["brief_sha256"] == hashlib.sha256(over_brief.encode("utf-8")).hexdigest()

    exact_brief = "b" * 8000
    before = len(_read_audit(home))
    status, ok_resp = _rpc_post(port, token, "SendMessage", _send_message_params(exact_brief, cwd=cwd))
    assert status == 200
    assert ok_resp["result"]["task"]["status"]["state"] == "TASK_STATE_COMPLETED"
    existing_task_id = ok_resp["result"]["task"]["id"]
    audits = _read_audit(home)
    assert len(audits) == before + 1
    assert audits[-1]["final_state"] == "completed"
    assert audits[-1]["refusal_reason"] is None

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
    assert audits[-1]["final_state"] == "refused"
    assert "push notification" in audits[-1]["refusal_reason"].lower()

    # Push notification config RPCs refused + audited with task_id
    for rpc_method, rpc_params in (
        ("CreateTaskPushNotificationConfig", {"taskId": existing_task_id, "url": "http://127.0.0.1:9999/hook"}),
        ("GetTaskPushNotificationConfig", {"taskId": existing_task_id, "id": "cfg_1"}),
        ("ListTaskPushNotificationConfigs", {"taskId": existing_task_id}),
        ("DeleteTaskPushNotificationConfig", {"taskId": existing_task_id, "id": "cfg_1"}),
    ):
        before = len(_read_audit(home))
        status, push_rpc_resp = _rpc_post(port, token, rpc_method, rpc_params)
        assert status == 200
        assert "error" in push_rpc_resp
        audits = _read_audit(home)
        assert len(audits) == before + 1
        assert audits[-1]["final_state"] == "refused"
        assert audits[-1]["task_id"] == existing_task_id
        assert "push notification" in audits[-1]["refusal_reason"].lower()

    # Follow-up message on an existing task id refused + audited with task_id, task unchanged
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
    assert audits[-1]["final_state"] == "refused"
    assert audits[-1]["task_id"] == existing_task_id
    assert "follow-up" in audits[-1]["refusal_reason"].lower()
    _, stored_after = _rpc_post(port, token, "GetTask", {"id": existing_task_id})
    assert stored_after["result"]["status"]["state"] == "TASK_STATE_COMPLETED"

    # ANTHROPIC_API_KEY in daemon env refuses claude but allows agy
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-dummy")
    _expect_failed_task(_send_message_params("Review this", cwd=cwd, backend="claude"), "anthropic_api_key")
    before = len(_read_audit(home))
    status, agy_resp = _rpc_post(port, token, "SendMessage", _send_message_params("hello", cwd=cwd, backend="agy"))
    assert status == 200
    assert agy_resp["result"]["task"]["status"]["state"] == "TASK_STATE_COMPLETED"
    audits = _read_audit(home)
    assert len(audits) == before + 1
    assert audits[-1]["final_state"] == "completed"
    assert audits[-1]["refusal_reason"] is None
    monkeypatch.delenv("ANTHROPIC_API_KEY")

    # caller_has_api_key=True refuses claude
    _expect_failed_task(
        _send_message_params("Review this", cwd=cwd, backend="claude", caller_has_api_key=True),
        "caller has api key",
    )

    # Opus and fable rules (case-insensitive) + model allowlist for claude
    for bad_model in ("opus", "OPUS", "Claude-Opus-4", "fable", "FABLE", "claude-fable-5-2"):
        _expect_failed_task(
            _send_message_params("Implement feature", cwd=cwd, backend="claude", model=bad_model),
            "requires brief first line",
        )

    for disallowed_model in ("default", "opusplan", "best", "unknown-alias"):
        _expect_failed_task(
            _send_message_params("Review the module", cwd=cwd, backend="claude", model=disallowed_model),
            "unsupported claude model",
        )

    for prefix in ("Review", "Verify", "Design", "Diagnose"):
        for allowed_review_model in ("Claude-Opus-4", "claude-fable-5-2"):
            before = len(_read_audit(home))
            status, opus_ok = _rpc_post(
                port,
                token,
                "SendMessage",
                _send_message_params(f"{prefix} the module", cwd=cwd, backend="claude", model=allowed_review_model),
            )
            assert status == 200
            assert opus_ok["result"]["task"]["status"]["state"] == "TASK_STATE_COMPLETED"
            audits = _read_audit(home)
            assert len(audits) == before + 1
            assert audits[-1]["final_state"] == "completed"
            assert audits[-1]["refusal_reason"] is None


def test_rpc_errors_audited_and_parse_errors_sanitized(
    daemon_env: dict[str, Any],
    caplog: pytest.LogCaptureFixture,
) -> None:
    port = daemon_env["port"]
    token = daemon_env["token"]
    home = daemon_env["home"]
    cwd = daemon_env["cwd"]

    # Every JSON-RPC refusal / protocol error emits an audit line and passes task_id when present
    rpc_error_cases: list[tuple[str, dict[str, Any], str, str | None]] = [
        ("SendStreamingMessage", _send_message_params("hello", cwd=cwd), "1.0", None),
        ("SubscribeToTask", {"id": "task_sub_check"}, "1.0", "task_sub_check"),
        ("GetExtendedAgentCard", {}, "1.0", None),
        ("NoSuchMethod", {}, "1.0", None),
        ("GetTask", {"id": "missing"}, "0.3", None),
        ("GetTask", {}, "1.0", None),
    ]
    for method, params, version, expected_task_id in rpc_error_cases:
        before = len(_read_audit(home))
        status, resp = _rpc_post(port, token, method, params, a2a_version=version)
        assert status == 200
        assert "error" in resp, f"{method} expected JSON-RPC error, got {resp}"
        audits = _read_audit(home)
        assert len(audits) == before + 1, f"{method} did not write audit line"
        assert audits[-1]["final_state"] == "refused"
        assert audits[-1]["refusal_reason"]
        if expected_task_id is not None:
            assert audits[-1]["task_id"] == expected_task_id

    # Malformed payloads must not echo raw parseError or payload secrets in response, logs, or audit
    caplog.set_level(logging.DEBUG)
    formatter = logging.Formatter()

    # Non-parseError -32602 and all other SDK error messages are replaced by fixed messages,
    # and a2a.utils.version_validator never logs raw A2A-Version header.
    sdk_fixed_cases: list[tuple[str, dict[str, Any], str, int, str, str | None]] = [
        (
            "ListTasks",
            {"pageToken": "secret_page_token_canary"},
            "1.0",
            -32602,
            "Invalid request parameters",
            "secret_page_token_canary",
        ),
        (
            "ListTasks",
            {"pageSize": -5},
            "1.0",
            -32602,
            "Invalid request parameters",
            None,
        ),
        (
            "GetTask",
            {"id": "missing_task_canary"},
            "1.0",
            -32001,
            "Task not found",
            "missing_task_canary",
        ),
        (
            "SendStreamingMessage",
            _send_message_params("hello", cwd=cwd),
            "1.0",
            -32004,
            "Operation is not supported",
            None,
        ),
        (
            "GetTask",
            {"id": "missing"},
            "9.9-secret-version-canary",
            -32009,
            "Unsupported A2A protocol version",
            "secret-version-canary",
        ),
    ]
    for method, params, version, exp_code, exp_msg, canary in sdk_fixed_cases:
        caplog.clear()
        before = len(_read_audit(home))
        status, resp = _rpc_post(port, token, method, params, a2a_version=version)
        assert status == 200
        assert resp["error"] == {"code": exp_code, "message": exp_msg}
        audits = _read_audit(home)
        assert len(audits) == before + 1
        assert audits[-1]["final_state"] == "refused"
        assert audits[-1]["refusal_reason"] == exp_msg
        if canary is not None:
            assert canary not in json.dumps(resp)
            assert canary not in audits[-1]["refusal_reason"]
            if method != "GetTask" or params.get("id") != canary:
                assert canary not in (home / "audit.jsonl").read_text(encoding="utf-8")
            for rec in caplog.records:
                assert canary not in formatter.format(rec)

    # snake_case task_id is extracted for audit
    before = len(_read_audit(home))
    status, _ = _rpc_post(
        port,
        token,
        "DeleteTaskPushNotificationConfig",
        {"task_id": "task_snake_1", "id": "cfg_1"},
    )
    assert status == 200
    assert _read_audit(home)[-1]["task_id"] == "task_snake_1"

    bad_payloads = [
        (
            "secret_parse_canary_parts",
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 7,
                    "method": "SendMessage",
                    "params": {"message": {"parts": "secret_parse_canary_parts"}},
                }
            ).encode("utf-8"),
        ),
        (
            "secret_parse_canary_meta",
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 8,
                    "method": "SendMessage",
                    "params": {"metadata": "secret_parse_canary_meta"},
                }
            ).encode("utf-8"),
        ),
        (
            "secret_json_canary",
            b'{"jsonrpc":"2.0","bad": secret_json_canary',
        ),
        (
            "secret_base_canary",
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 9,
                    "method": 123,
                    "params": "secret_base_canary",
                }
            ).encode("utf-8"),
        ),
        (
            "recursion_canary",
            (b"[" * 10000) + (b"]" * 10000),
        ),
        (
            "utf8_canary",
            b"\xff\xfe\xfd",
        ),
    ]
    for canary, raw_body in bad_payloads:
        caplog.clear()
        before = len(_read_audit(home))
        status, _, resp_bytes = _raw_http(
            port,
            "POST",
            "/",
            [
                ("Host", f"127.0.0.1:{port}"),
                ("Authorization", f"Bearer {token}"),
                ("Content-Type", "application/json"),
                ("A2A-Version", "1.0"),
            ],
            raw_body,
        )
        assert status == 200
        resp_text = resp_bytes.decode("utf-8")
        resp_obj = json.loads(resp_text)
        assert "error" in resp_obj
        assert "parseError" not in resp_text
        assert canary not in resp_text
        audits = _read_audit(home)
        assert len(audits) == before + 1
        assert audits[-1]["final_state"] == "refused"
        assert audits[-1]["refusal_reason"]
        assert canary not in (home / "audit.jsonl").read_text(encoding="utf-8")
        for rec in caplog.records:
            assert canary not in formatter.format(rec)


def test_cwd_allowlist_home_overlap_and_env_scanning(
    daemon_env: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    port = daemon_env["port"]
    token = daemon_env["token"]
    home = daemon_env["home"]
    allowed_root = daemon_env["allowed_root"]
    cwd = daemon_env["cwd"]
    tmp_path = daemon_env["tmp_path"]

    def _expect_failed(target_cwd: str | Path, expected_reason: str) -> None:
        before = len(_read_audit(home))
        status, resp = _rpc_post(port, token, "SendMessage", _send_message_params("hello", cwd=target_cwd))
        assert status == 200
        assert resp["result"]["task"]["status"]["state"] == "TASK_STATE_FAILED"
        audits = _read_audit(home)
        assert len(audits) == before + 1
        assert audits[-1]["final_state"] == "refused"
        assert expected_reason in audits[-1]["refusal_reason"].lower()

    # Outside allowed root
    outside = tmp_path / "outside"
    outside.mkdir()
    _expect_failed(outside, "outside allowed roots")

    # Symlink inside allowed root pointing outside
    sym_out = allowed_root / "escape_link"
    sym_out.symlink_to(outside)
    _expect_failed(sym_out, "outside allowed roots")

    # Non-existent and file cwd
    _expect_failed(allowed_root / "missing_dir", "existing directory")
    reg_file = allowed_root / "plain_file.txt"
    reg_file.write_text("hi", encoding="utf-8")
    _expect_failed(reg_file, "existing directory")

    # Overlapping <home>: home itself, child of home, parent of home, and case-variant on case-insensitive FS
    (home / "sub").mkdir()
    (home / "allow.txt").write_text(f"{allowed_root}\n{home}\n{home.parent}\n", encoding="utf-8")
    _expect_failed(home, "overlap")
    _expect_failed(home / "sub", "overlap")
    _expect_failed(home.parent, "overlap")

    upper_home = home.parent / home.name.upper()
    if upper_home.exists():
        _expect_failed(upper_home, "overlap")

    # OS-independent inode-overlap test (e.g. Linux ext4 CI)
    real_realpath = os.path.realpath
    real_stat = os.stat
    real_home = Path(real_realpath(home))
    fake_alias = str(real_home.parent / f"{real_home.name.upper()}_ALIAS")
    assert fake_alias != str(real_home)

    def _fake_realpath(p: Any) -> str:
        if os.fspath(p) == fake_alias:
            return fake_alias
        return real_realpath(p)

    def _fake_stat(p: Any, *args: Any, **kwargs: Any) -> os.stat_result:
        if isinstance(p, (str, bytes, os.PathLike)) and os.fspath(p) == fake_alias:
            return real_stat(real_home, *args, **kwargs)
        return real_stat(p, *args, **kwargs)

    with monkeypatch.context() as mp:
        mp.setattr(os.path, "realpath", _fake_realpath)
        mp.setattr(os, "stat", _fake_stat)
        resolved_bad, err_bad = a2a_server.check_cwd_and_env(fake_alias, home)
    assert resolved_bad is None
    assert err_bad is not None and "overlap" in err_bad.lower()

    # Restore allow.txt
    (home / "allow.txt").write_text(f"{allowed_root}\n", encoding="utf-8")

    # Allowed exceptions + skipped dirs + clean in-root symlink + symlink cycle (must not loop)
    (cwd / ".env.example").touch()
    (cwd / ".env.sample").touch()
    for skipped in (".git", "node_modules", ".venv"):
        d = cwd / skipped
        d.mkdir()
        (d / ".env").touch()
    clean_in_root = allowed_root / "clean_sibling"
    clean_in_root.mkdir()
    (clean_in_root / "readme.txt").write_text("ok", encoding="utf-8")
    (cwd / "linked_clean").symlink_to(clean_in_root)
    cycle_a = cwd / "cycle_a"
    cycle_a.mkdir()
    (cycle_a / "back").symlink_to(cycle_a)

    before = len(_read_audit(home))
    status, ok = _rpc_post(port, token, "SendMessage", _send_message_params("hello", cwd=cwd))
    assert status == 200
    assert ok["result"]["task"]["status"]["state"] == "TASK_STATE_COMPLETED"
    audits = _read_audit(home)
    assert len(audits) == before + 1
    assert audits[-1]["final_state"] == "completed"
    assert audits[-1]["refusal_reason"] is None

    # Symlink to in-root dir containing .env MUST be refused
    secret_in_root = allowed_root / "secret_sibling"
    secret_in_root.mkdir()
    (secret_in_root / ".env").touch()
    linked_secret_sib = cwd / "linked_secret_sib"
    linked_secret_sib.symlink_to(secret_in_root)
    _expect_failed(cwd, ".env")
    linked_secret_sib.unlink()

    # Directory symlinks outside allowed root (clean external dir, home, /) MUST be refused without scanning
    clean_ext = tmp_path / "clean_ext_dir"
    clean_ext.mkdir()
    (clean_ext / "readme.txt").write_text("ok", encoding="utf-8")
    linked_ext_clean = cwd / "linked_ext_clean"
    linked_ext_clean.symlink_to(clean_ext)
    _expect_failed(cwd, "outside allowed root")
    linked_ext_clean.unlink()

    linked_home = cwd / "linked_home"
    linked_home.symlink_to(home)
    _expect_failed(cwd, "overlap")
    linked_home.unlink()

    # Even if allow.txt allows tmp_path, a symlink to daemon home is refused for overlapping home
    (home / "allow.txt").write_text(f"{tmp_path}\n", encoding="utf-8")
    linked_home.symlink_to(home)
    _expect_failed(cwd, "overlap")
    linked_home.unlink()
    (home / "allow.txt").write_text(f"{allowed_root}\n", encoding="utf-8")

    linked_root = cwd / "linked_root"
    linked_root.symlink_to(Path("/"))
    real_scandir = os.scandir
    scanned_paths: list[str] = []

    def _spy_scandir(p: Any = ".") -> Any:
        scanned_paths.append(os.fspath(p))
        return real_scandir(p)

    with monkeypatch.context() as mp:
        mp.setattr(os, "scandir", _spy_scandir)
        _expect_failed(cwd, "overlap")
    assert "/" not in scanned_paths
    linked_root.unlink()

    # Bounded walk: depth limit and dir/entry count limits
    deep_root = cwd / "deep_tree"
    deep_cur = deep_root
    depth_limit = getattr(a2a_server, "MAX_ENV_SCAN_DEPTH", 32)
    for idx in range(depth_limit + 1):
        deep_cur = deep_cur / f"d{idx}"
    deep_cur.mkdir(parents=True)
    _expect_failed(cwd, "scan limit")
    shutil.rmtree(deep_root)

    wide_root = cwd / "wide_tree"
    wide_root.mkdir()
    for idx in range(8):
        (wide_root / f"sub_{idx}").mkdir()
        (wide_root / f"file_{idx}.txt").write_text("x", encoding="utf-8")
    with monkeypatch.context() as mp:
        assert hasattr(a2a_server, "MAX_ENV_SCAN_DIRS")
        mp.setattr(a2a_server, "MAX_ENV_SCAN_DIRS", 5)
        res_dirs, err_dirs = a2a_server.check_cwd_and_env(str(cwd), home)
    assert res_dirs is None and err_dirs is not None and "scan limit" in err_dirs.lower()
    with monkeypatch.context() as mp:
        assert hasattr(a2a_server, "MAX_ENV_SCAN_ENTRIES")
        mp.setattr(a2a_server, "MAX_ENV_SCAN_ENTRIES", 5)
        res_ent, err_ent = a2a_server.check_cwd_and_env(str(cwd), home)
    assert res_ent is None and err_ent is not None and "scan limit" in err_ent.lower()
    shutil.rmtree(wide_root)

    # Forbidden env files anywhere below cwd
    for rel in (".env", ".env.local", "prod.env", "nested/sub/.env", "nested/sub/app.env"):
        p = cwd / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.touch()
        _expect_failed(cwd, ".env")
        p.unlink()

    # Forbidden .env in ancestor directory between cwd and allowed root
    src_sub = cwd / "src"
    src_sub.mkdir()
    anc_env = cwd / ".env"
    anc_env.touch()
    _expect_failed(src_sub, ".env")
    anc_env.unlink()

    # Forbidden .env directory and .env directory symlink
    env_dir = cwd / ".env"
    env_dir.mkdir()
    _expect_failed(cwd, ".env")
    env_dir.rmdir()
    env_link = cwd / ".env.local"
    env_link.symlink_to(clean_ext)
    _expect_failed(cwd, ".env")
    env_link.unlink()

    # Unreadable subdirectory fails closed (skip if running as root)
    if os.geteuid() != 0:
        locked_sub = cwd / "locked_sub"
        locked_sub.mkdir()
        os.chmod(locked_sub, 0o000)
        try:
            _expect_failed(cwd, "unreadable")
        finally:
            os.chmod(locked_sub, 0o700)
            locked_sub.rmdir()

    # allow.txt hardening: symlink, group/world-writable, invalid UTF-8, NUL byte, empty, missing
    real_allow = tmp_path / "real_allow.txt"
    real_allow.write_text(f"{allowed_root}\n", encoding="utf-8")
    (home / "allow.txt").unlink()
    (home / "allow.txt").symlink_to(real_allow)
    _expect_failed(cwd, "no allowed roots")
    (home / "allow.txt").unlink()

    for bad_mode in (0o666, 0o620):
        (home / "allow.txt").write_text(f"{allowed_root}\n", encoding="utf-8")
        os.chmod(home / "allow.txt", bad_mode)
        _expect_failed(cwd, "no allowed roots")

    os.chmod(home / "allow.txt", 0o600)
    (home / "allow.txt").write_bytes(b"\xff\xfe\n")
    _expect_failed(cwd, "no allowed roots")

    (home / "allow.txt").write_bytes(f"{allowed_root}\x00bad\n".encode("utf-8"))
    _expect_failed(cwd, "no allowed roots")

    # ~name with NUL byte in allow.txt returns no roots
    (home / "allow.txt").write_bytes(f"{allowed_root}\n~foo\x00bar\n".encode("utf-8"))
    assert a2a_server.load_allowed_roots(home) == []
    _expect_failed(cwd, "no allowed roots")

    # Empty / blank allow.txt and missing allow.txt
    (home / "allow.txt").write_text("\n   \n# comment\n", encoding="utf-8")
    _expect_failed(cwd, "no allowed roots")
    (home / "allow.txt").unlink()
    _expect_failed(cwd, "no allowed roots")


def test_queues_concurrency_caps_timeout_and_post_queue_rechecks(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clear_claude_env(monkeypatch)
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
        before = len(_read_audit(home))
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
        assert len(_read_audit(home)) == before + 3

        # 2. Agy concurrency cap == 4
        before = len(_read_audit(home))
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
        assert len(_read_audit(home)) == before + 5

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
        assert waiter_audits[0]["final_state"] == "failed"
        assert "queue" in waiter_audits[0]["refusal_reason"].lower()

        # 4. Post-queue re-checks: .env, allow.txt, ANTHROPIC_API_KEY (deterministic sync, no fixed sleep)
        runtime.executor._queue_timeout = 5.0

        def _test_post_queue_mutation(backend: str, mutate_fn: Any, canary: str, expected_reason: str) -> None:
            started_events[backend].clear()
            release_events[backend].clear()
            cap = a2a_server.CONCURRENCY_CAPS[backend]
            other_cwd = allowed_root / f"other_{canary}"
            other_cwd.mkdir(exist_ok=True)
            queued_event = threading.Event()
            sem = runtime.executor._semaphores[backend]
            orig_acquire = sem.acquire

            async def _hooked_acquire() -> bool:
                if sem.locked():
                    queued_event.set()
                return await orig_acquire()

            monkeypatch.setattr(sem, "acquire", _hooked_acquire)
            try:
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
                    assert queued_event.wait(timeout=5.0)
                    mutate_fn(other_cwd)
                    release_events[backend].set()
                    _, q_resp = queued.result(timeout=5.0)
                    assert q_resp["result"]["task"]["status"]["state"] == "TASK_STATE_FAILED"
                    queued_id = q_resp["result"]["task"]["id"]
                    for h in holders:
                        h.result(timeout=5.0)
            finally:
                monkeypatch.setattr(sem, "acquire", orig_acquire)

            assert f"{backend}:q_{canary}" not in calls
            q_audits = [a for a in _read_audit(home) if a["task_id"] == queued_id]
            assert len(q_audits) == 1
            assert q_audits[0]["final_state"] == "refused"
            assert expected_reason in q_audits[0]["refusal_reason"].lower()

        _test_post_queue_mutation("claude", lambda d: (d / ".env").touch(), "env_post", ".env")
        _test_post_queue_mutation(
            "agy",
            lambda _d: (home / "allow.txt").write_text("", encoding="utf-8"),
            "allow_post",
            "no allowed roots",
        )
        (home / "allow.txt").write_text(f"{allowed_root}\n", encoding="utf-8")
        _test_post_queue_mutation(
            "claude",
            lambda _d: monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-late"),
            "apikey_post",
            "anthropic_api_key",
        )
    finally:
        release_events["claude"].set()
        release_events["agy"].set()
        uv_server.should_exit = True
        thread.join(timeout=5.0)
        runtime.close()
        sock.close()


def test_executor_audit_ordering_short_circuit_cancel_exceptions_and_lifespan(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    clear_claude_env(monkeypatch)
    home = tmp_path / "exec_home"
    home.mkdir(mode=0o700)
    allowed_root = tmp_path / "repos"
    allowed_root.mkdir()
    cwd = allowed_root / "proj"
    cwd.mkdir()
    (home / "allow.txt").write_text(f"{allowed_root}\n", encoding="utf-8")

    # 1. Audit record exists BEFORE updater.complete(), and survives updater.failed() raising
    check_home = tmp_path / "order_home"
    check_home.mkdir(mode=0o700)
    (check_home / "allow.txt").write_text(f"{allowed_root}\n", encoding="utf-8")
    rt_order, port_order, uv_order, th_order, sock_order = _start_live_daemon(check_home)
    try:
        orig_complete = a2a_server.TaskUpdater.complete
        seen_before_complete: list[list[dict[str, Any]]] = []

        async def _spy_complete(self_updater: Any, *args: Any, **kwargs: Any) -> None:
            seen_before_complete.append([a for a in _read_audit(check_home) if a["task_id"] == self_updater.task_id])
            await orig_complete(self_updater, *args, **kwargs)

        with monkeypatch.context() as mp:
            mp.setattr(a2a_server.TaskUpdater, "complete", _spy_complete)
            status, resp = _rpc_post(
                port_order,
                rt_order.token,
                "SendMessage",
                _send_message_params("Verify ordering", cwd=cwd),
            )
        assert status == 200
        assert resp["result"]["task"]["status"]["state"] == "TASK_STATE_COMPLETED"
        assert len(seen_before_complete) == 1
        assert len(seen_before_complete[0]) == 1
        assert seen_before_complete[0][0]["final_state"] == "completed"
        assert "ANTHROPIC_API_KEY" not in os.environ

        # If updater.failed() raises on a refusal, audit record is STILL written
        orig_failed = a2a_server.TaskUpdater.failed

        async def _boom_failed(self_updater: Any, *args: Any, **kwargs: Any) -> None:
            raise RuntimeError("simulated queue failure")

        monkeypatch.setattr(a2a_server.TaskUpdater, "failed", _boom_failed)
        before_fail = len(_read_audit(check_home))
        status_f, _ = _rpc_post(
            port_order,
            rt_order.token,
            "SendMessage",
            _send_message_params("Implement thing", cwd=cwd, backend="claude", model="Claude-Opus-4"),
        )
        assert status_f == 200
        audits_f = _read_audit(check_home)
        assert len(audits_f) == before_fail + 1
        assert audits_f[-1]["final_state"] == "refused"
        monkeypatch.setattr(a2a_server.TaskUpdater, "failed", orig_failed)
    finally:
        uv_order.should_exit = True
        th_order.join(timeout=5.0)
        rt_order.close()
        sock_order.close()

    # 2. Short-circuit & uncontended single cwd walk + pre-queue unexpected exception audit
    sc_home = tmp_path / "sc_home"
    sc_home.mkdir(mode=0o700)
    (sc_home / "allow.txt").write_text(f"{allowed_root}\n", encoding="utf-8")
    rt_sc, port_sc, uv_sc, th_sc, sock_sc = _start_live_daemon(sc_home)
    try:
        walk_calls = 0
        real_check = a2a_server.check_cwd_and_env

        def _counting_check(c: str, h: Path) -> tuple[str | None, str | None]:
            nonlocal walk_calls
            walk_calls += 1
            return real_check(c, h)

        monkeypatch.setattr(a2a_server, "check_cwd_and_env", _counting_check)

        _rpc_post(
            port_sc,
            rt_sc.token,
            "SendMessage",
            _send_message_params("Implementopus", cwd=cwd, backend="claude", model="Claude-Opus-4"),
        )
        assert walk_calls == 0

        _rpc_post(
            port_sc,
            rt_sc.token,
            "SendMessage",
            _send_message_params("Review", cwd=cwd, backend="claude", caller_has_api_key=True),
        )
        assert walk_calls == 0

        status_ok, resp_ok = _rpc_post(
            port_sc,
            rt_sc.token,
            "SendMessage",
            _send_message_params("hello", cwd=cwd, backend="agy"),
        )
        assert status_ok == 200
        assert resp_ok["result"]["task"]["status"]["state"] == "TASK_STATE_COMPLETED"
        assert walk_calls == 1

        # Pre-queue unexpected exception still emits failed audit without leaking exception text
        def _exploding_check(_c: str, _h: Path) -> tuple[str | None, str | None]:
            raise RuntimeError("prequeue_secret_canary_boom")

        monkeypatch.setattr(a2a_server, "check_cwd_and_env", _exploding_check)
        before_pq = len(_read_audit(sc_home))
        status_pq, resp_pq = _rpc_post(
            port_sc,
            rt_sc.token,
            "SendMessage",
            _send_message_params("hello", cwd=cwd, backend="agy"),
        )
        assert status_pq == 200
        assert resp_pq["result"]["task"]["status"]["state"] == "TASK_STATE_FAILED"
        assert "prequeue_secret_canary_boom" not in json.dumps(resp_pq)
        audits_pq = _read_audit(sc_home)
        assert len(audits_pq) == before_pq + 1
        assert audits_pq[-1]["final_state"] == "failed"
        assert "prequeue_secret_canary_boom" not in (sc_home / "audit.jsonl").read_text(encoding="utf-8")
        monkeypatch.setattr(a2a_server, "check_cwd_and_env", real_check)
    finally:
        uv_sc.should_exit = True
        th_sc.join(timeout=5.0)
        rt_sc.close()
        sock_sc.close()

    # 3. Backend exception does not leak str(e) or traceback; transitions task to FAILED
    err_home = tmp_path / "err_home"
    err_home.mkdir(mode=0o700)
    (err_home / "allow.txt").write_text(f"{allowed_root}\n", encoding="utf-8")

    async def _failing_backend(*, backend: str, cwd: str, model: str | None, brief: str) -> a2a_server.BackendResult:
        raise RuntimeError("secret_backend_boom_canary /private/secret/path")

    rt_err, port_err, uv_err, th_err, sock_err = _start_live_daemon(
        err_home,
        backends={"agy": _failing_backend},
    )
    try:
        caplog.clear()
        caplog.set_level(logging.DEBUG)
        formatter = logging.Formatter()
        before_err = len(_read_audit(err_home))
        status_be, resp_be = _rpc_post(
            port_err,
            rt_err.token,
            "SendMessage",
            _send_message_params("hello", cwd=cwd, backend="agy"),
        )
        assert status_be == 200
        task_be = resp_be["result"]["task"]
        assert task_be["status"]["state"] == "TASK_STATE_FAILED"
        assert task_be["status"]["message"]["parts"][0]["text"] == "backend execution failed"
        resp_dump = json.dumps(resp_be)
        assert "secret_backend_boom_canary" not in resp_dump
        assert "/private/secret/path" not in resp_dump
        audits_be = _read_audit(err_home)
        assert len(audits_be) == before_err + 1
        assert audits_be[-1]["final_state"] == "failed"
        assert audits_be[-1]["refusal_reason"] == "backend execution failed"
        audit_text = (err_home / "audit.jsonl").read_text(encoding="utf-8")
        assert "secret_backend_boom_canary" not in audit_text
        assert "/private/secret/path" not in audit_text
        for rec in caplog.records:
            formatted = formatter.format(rec)
            assert "secret_backend_boom_canary" not in formatted
            assert "/private/secret/path" not in formatted
    finally:
        uv_err.should_exit = True
        th_err.join(timeout=5.0)
        rt_err.close()
        sock_err.close()

    # 4. CancelTask on queued task & running task & completed task, plus return_immediately + lifespan drain
    c_home = tmp_path / "cancel_home"
    c_home.mkdir(mode=0o700)
    (c_home / "allow.txt").write_text(f"{allowed_root}\n", encoding="utf-8")
    started_two = threading.Event()
    release_block = threading.Event()
    active_count = 0
    count_lock = threading.Lock()

    async def _slow_backend(*, backend: str, cwd: str, model: str | None, brief: str) -> a2a_server.BackendResult:
        nonlocal active_count
        with count_lock:
            active_count += 1
            if active_count == 2:
                started_two.set()
        try:
            if brief == "slow_drain":
                await asyncio.sleep(0.15)
            else:
                await asyncio.to_thread(release_block.wait, 5.0)
            return a2a_server.BackendResult(output="ok")
        finally:
            with count_lock:
                active_count -= 1

    rt_c, port_c, uv_c, th_c, sock_c = _start_live_daemon(
        c_home,
        backends={"claude": _slow_backend, "agy": _slow_backend},
    )
    try:
        # Fill claude cap (2 holders) using returnImmediately=True
        _, h0 = _rpc_post(
            port_c,
            rt_c.token,
            "SendMessage",
            _send_message_params("hold0", cwd=cwd, backend="claude", return_immediately=True),
        )
        h0_id = h0["result"]["task"]["id"]
        _rpc_post(
            port_c,
            rt_c.token,
            "SendMessage",
            _send_message_params("hold1", cwd=cwd, backend="claude", return_immediately=True),
        )
        assert started_two.wait(timeout=5.0)

        # Submit a 3rd claude task that blocks in sem.acquire()
        queued_event = threading.Event()
        sem = rt_c.executor._semaphores["claude"]
        orig_acq = sem.acquire

        async def _hook_acq() -> bool:
            if sem.locked():
                queued_event.set()
            return await orig_acq()

        monkeypatch.setattr(sem, "acquire", _hook_acq)
        _, q_submit = _rpc_post(
            port_c,
            rt_c.token,
            "SendMessage",
            _send_message_params("queued_cancel", cwd=cwd, backend="claude", return_immediately=True),
        )
        q_task_id = q_submit["result"]["task"]["id"]
        assert queued_event.wait(timeout=5.0)
        monkeypatch.setattr(sem, "acquire", orig_acq)

        # Cancel the queued task -> emits canceled audit record
        st_cq, resp_cq = _rpc_post(port_c, rt_c.token, "CancelTask", {"id": q_task_id})
        assert st_cq == 200
        assert resp_cq["result"]["status"]["state"] == "TASK_STATE_CANCELED"
        q_audits = _wait_for_audit(c_home, q_task_id)
        assert len(q_audits) == 1
        assert q_audits[0]["final_state"] == "canceled"

        # Cancel a running task (h0) -> emits canceled audit record
        st_cr, resp_cr = _rpc_post(port_c, rt_c.token, "CancelTask", {"id": h0_id})
        assert st_cr == 200
        assert resp_cr["result"]["status"]["state"] == "TASK_STATE_CANCELED"
        h0_audits = _wait_for_audit(c_home, h0_id)
        assert len(h0_audits) == 1
        assert h0_audits[0]["final_state"] == "canceled"

        # Release remaining holder & complete a task, then CancelTask on completed -> audited refusal with task_id
        release_block.set()
        _, comp_resp = _rpc_post(
            port_c,
            rt_c.token,
            "SendMessage",
            _send_message_params("done_task", cwd=cwd, backend="agy"),
        )
        comp_id = comp_resp["result"]["task"]["id"]
        before_cc = len(_read_audit(c_home))
        _, cc_resp = _rpc_post(port_c, rt_c.token, "CancelTask", {"id": comp_id})
        assert "error" in cc_resp
        audits_cc = _read_audit(c_home)
        assert len(audits_cc) == before_cc + 1
        assert audits_cc[-1]["final_state"] == "refused"
        assert audits_cc[-1]["task_id"] == comp_id

        # Submit non-blocking task via returnImmediately=True, then immediately shut down server
        st_ri, resp_ri = _rpc_post(
            port_c,
            rt_c.token,
            "SendMessage",
            _send_message_params("slow_drain", cwd=cwd, backend="agy", return_immediately=True),
        )
        assert st_ri == 200
        ri_task = resp_ri["result"]["task"]
        ri_id = ri_task["id"]
        assert ri_task["status"]["state"] in ("TASK_STATE_SUBMITTED", "TASK_STATE_WORKING")
    finally:
        release_block.set()
        uv_c.should_exit = True
        th_c.join(timeout=5.0)
        rt_c.close()
        sock_c.close()

    # Lifespan drained background task before rt_c.close() closed audit, so audit line exists
    ri_audits = [a for a in _read_audit(c_home) if a["task_id"] == ri_id]
    assert len(ri_audits) == 1
    assert ri_audits[0]["final_state"] in ("completed", "canceled")


def test_happy_path_output_file_summary_cap_and_audit_fields(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    clear_claude_env(monkeypatch)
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


def test_explicit_backends_dict_does_not_keep_default_claude(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    home = tmp_path / "backends_home"
    home.mkdir(mode=0o700)
    allowed_root = tmp_path / "repos"
    allowed_root.mkdir()
    cwd = allowed_root / "proj"
    cwd.mkdir()
    (home / "allow.txt").write_text(f"{allowed_root}\n", encoding="utf-8")

    called_real_claude = False

    async def _fail_if_called(**_kwargs: Any) -> Any:
        nonlocal called_real_claude
        called_real_claude = True
        raise AssertionError("real claude backend must not be registered")

    monkeypatch.setitem(a2a_server.DEFAULT_BACKENDS, "claude", _fail_if_called)

    async def _only_agy(*, backend: str, cwd: str, model: str | None, brief: str) -> a2a_server.BackendResult:
        del backend, cwd, model, brief
        return a2a_server.BackendResult(output="agy only")

    rt_empty = a2a_server.create_daemon(home=home, port=7401, backends={})
    try:
        assert "claude" not in rt_empty.executor._backends
    finally:
        rt_empty.close()

    runtime, port, uv_server, thread, sock = _start_live_daemon(home, backends={"agy": _only_agy})
    try:
        assert "claude" not in runtime.executor._backends
        status, resp = _rpc_post(
            port,
            runtime.token,
            "SendMessage",
            _send_message_params("Review this", cwd=cwd, backend="claude"),
        )
        assert status == 200
        assert resp["result"]["task"]["status"]["state"] == "TASK_STATE_COMPLETED"
        assert "stub ok" in resp["result"]["task"]["artifacts"][0]["parts"][0]["text"]
        assert not called_real_claude
    finally:
        uv_server.should_exit = True
        thread.join(timeout=5.0)
        runtime.close()
        sock.close()


def test_serve_scrubs_os_environ_and_retains_startup_claude_refusal(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    home = tmp_path / "serve_home"
    allowed_root = tmp_path / "repos"
    allowed_root.mkdir()
    cwd = allowed_root / "proj"
    cwd.mkdir()

    monkeypatch.setenv("LOOPKIT_A2A_HOME", str(home))
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    monkeypatch.setenv("HOME", str(tmp_path / "owner_home"))
    monkeypatch.setenv("LANG", "C.UTF-8")
    monkeypatch.delenv("TMPDIR", raising=False)
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    monkeypatch.setenv("SECRET_DAEMON_VAR", "must_be_scrubbed")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-startup")

    captured: dict[str, Any] = {}

    class _FakeServer:
        def __init__(self, config: Any) -> None:
            self.config = config

        def run(self, *, sockets: list[socket.socket]) -> None:
            del sockets
            captured["env_during_serve"] = dict(os.environ)
            app = self.config.app
            (home / "allow.txt").write_text(f"{allowed_root}\n", encoding="utf-8")
            token = (home / "token").read_text(encoding="utf-8").strip()

            async def _send_via_asgi(backend: str) -> dict[str, Any]:
                payload = json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": 1,
                        "method": "SendMessage",
                        "params": _send_message_params("Review this", cwd=cwd, backend=backend),
                    }
                ).encode("utf-8")
                sent = False
                chunks: list[bytes] = []

                async def _recv() -> dict[str, Any]:
                    nonlocal sent
                    if not sent:
                        sent = True
                        return {"type": "http.request", "body": payload, "more_body": False}
                    return {"type": "http.disconnect"}

                async def _send(msg: dict[str, Any]) -> None:
                    if msg["type"] == "http.response.body":
                        chunks.append(msg.get("body", b""))

                host = next(h for h in app._allowed_hosts if h.startswith("127.0.0.1:"))
                scope = {
                    "type": "http",
                    "asgi": {"version": "3.0"},
                    "http_version": "1.1",
                    "method": "POST",
                    "path": "/",
                    "raw_path": b"/",
                    "query_string": b"",
                    "headers": [
                        (b"host", host.encode("ascii")),
                        (b"authorization", f"Bearer {token}".encode("ascii")),
                        (b"content-type", b"application/json"),
                        (b"a2a-version", b"1.0"),
                        (b"content-length", str(len(payload)).encode("ascii")),
                    ],
                }
                await app(scope, _recv, _send)
                return json.loads(b"".join(chunks).decode("utf-8"))

            captured["claude_resp"] = asyncio.run(_send_via_asgi("claude"))
            captured["agy_resp"] = asyncio.run(_send_via_asgi("agy"))

    monkeypatch.setattr(a2a_server.uvicorn, "Server", _FakeServer)
    # Keep the real agy backend out of this test; only the Claude startup refusal is under test.
    monkeypatch.setattr(
        a2a_server,
        "_default_backends",
        lambda _home, _audit: {**a2a_server.DEFAULT_BACKENDS, "agy": a2a_server.stub_backend},
    )
    a2a_server.serve(port=0)

    assert home.is_dir()
    assert set(captured["env_during_serve"].keys()) == {"PATH", "HOME", "LANG"}
    assert "SECRET_DAEMON_VAR" not in captured["env_during_serve"]
    assert "ANTHROPIC_API_KEY" not in captured["env_during_serve"]

    claude_resp = captured["claude_resp"]
    assert claude_resp["result"]["task"]["status"]["state"] == "TASK_STATE_FAILED"
    assert "anthropic_api_key" in claude_resp["result"]["task"]["status"]["message"]["parts"][0]["text"].lower()

    agy_resp = captured["agy_resp"]
    assert agy_resp["result"]["task"]["status"]["state"] == "TASK_STATE_COMPLETED"


def test_daemon_refuses_unsafe_user_settings_for_claude_only(
    daemon_env: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    port = daemon_env["port"]
    token = daemon_env["token"]
    home = daemon_env["home"]
    cwd = daemon_env["cwd"]
    tmp_path = daemon_env["tmp_path"]

    bad_cfg = tmp_path / "bad_user_cfg"
    bad_cfg.mkdir()
    (bad_cfg / "settings.json").write_text(
        json.dumps({"env": {"ANTHROPIC_AUTH_TOKEN": "tok-in-settings"}}),
        encoding="utf-8",
    )
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(bad_cfg))

    before = len(_read_audit(home))
    status, resp = _rpc_post(
        port,
        token,
        "SendMessage",
        _send_message_params("Review this", cwd=cwd, backend="claude"),
    )
    assert status == 200
    assert resp["result"]["task"]["status"]["state"] == "TASK_STATE_FAILED"
    audits = _read_audit(home)
    assert len(audits) == before + 1
    assert audits[-1]["final_state"] == "refused"

    status_agy, resp_agy = _rpc_post(
        port,
        token,
        "SendMessage",
        _send_message_params("hello", cwd=cwd, backend="agy"),
    )
    assert status_agy == 200
    assert resp_agy["result"]["task"]["status"]["state"] == "TASK_STATE_COMPLETED"
