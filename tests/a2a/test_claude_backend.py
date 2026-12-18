from __future__ import annotations

import asyncio
import importlib.util
import json
import os
import socket
import stat
import threading
import time
from collections.abc import AsyncIterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest  # pyright: ignore[reportMissingImports]  # dev-only test runner; pyright runs without it installed

if (
    importlib.util.find_spec("a2a") is None
    or importlib.util.find_spec("uvicorn") is None
    or importlib.util.find_spec("claude_agent_sdk") is None
):
    pytest.skip("a2a-sdk, uvicorn, and claude-agent-sdk not installed", allow_module_level=True)

os.environ.setdefault("OTEL_INSTRUMENTATION_A2A_SDK_ENABLED", "false")

import anyio  # pyright: ignore[reportMissingImports]
import claude_agent_sdk  # pyright: ignore[reportMissingImports]
import uvicorn  # pyright: ignore[reportMissingImports]
from claude_agent_sdk._internal.transport.subprocess_cli import (  # pyright: ignore[reportMissingImports]
    SubprocessCLITransport,
)
from claude_agent_sdk.types import (  # pyright: ignore[reportMissingImports]
    AssistantMessage,
    ResultMessage,
    SystemMessage,
    TextBlock,
)

from a2a_daemon import claude_backend  # noqa: E402
from a2a_daemon import server as a2a_server  # noqa: E402

FORBIDDEN_ENV_CASES = (
    ("ANTHROPIC_API_KEY", "sk-ant-dummy"),
    ("ANTHROPIC_AUTH_TOKEN", "tok-dummy"),
    ("CLAUDE_CODE_USE_BEDROCK", "1"),
    ("CLAUDE_CODE_USE_VERTEX", "1"),
)


@pytest.fixture(autouse=True)
def _clean_claude_forbidden_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for var_name, _ in FORBIDDEN_ENV_CASES:
        monkeypatch.delenv(var_name, raising=False)


def _read_http_response(sock: socket.socket) -> tuple[int, bytes]:
    chunks: list[bytes] = []
    while b"\r\n\r\n" not in b"".join(chunks):
        part = sock.recv(65536)
        if not part:
            break
        chunks.append(part)
    raw = b"".join(chunks)
    head, rest = raw.split(b"\r\n\r\n", 1)
    lines = head.decode("latin-1").split("\r\n")
    status = int(lines[0].split(" ", 2)[1])
    headers: dict[str, str] = {}
    for line in lines[1:]:
        name, value = line.split(":", 1)
        headers[name.strip().lower()] = value.strip()
    if "content-length" in headers:
        length = int(headers["content-length"])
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
    return status, body


def _rpc_post(
    port: int,
    token: str,
    method: str,
    params: dict[str, Any],
    *,
    rpc_id: int = 1,
    session: str = "sess_claude_test",
) -> tuple[int, dict[str, Any]]:
    body = json.dumps({"jsonrpc": "2.0", "id": rpc_id, "method": method, "params": params}).encode("utf-8")
    req = (
        "\r\n".join(
            [
                "POST / HTTP/1.1",
                f"Host: 127.0.0.1:{port}",
                f"Authorization: Bearer {token}",
                "Content-Type: application/json",
                "A2A-Version: 1.0",
                f"X-Loopkit-Session: {session}",
                f"Content-Length: {len(body)}",
                "Connection: close",
            ]
        )
        + "\r\n\r\n"
    ).encode("latin-1")
    with socket.create_connection(("127.0.0.1", port), timeout=10.0) as sock:
        sock.settimeout(10.0)
        sock.sendall(req)
        sock.sendall(body)
        status, raw_resp = _read_http_response(sock)
    return status, json.loads(raw_resp.decode("utf-8"))


def _send_message_params(
    brief: str,
    *,
    cwd: str | Path,
    backend: str = "claude",
    model: str | None = None,
    return_immediately: bool | None = None,
) -> dict[str, Any]:
    metadata: dict[str, Any] = {"backend": backend, "cwd": str(cwd)}
    if model is not None:
        metadata["model"] = model
    params: dict[str, Any] = {
        "message": {
            "messageId": f"msg_{int(time.time() * 1000000)}",
            "role": "ROLE_USER",
            "parts": [{"text": brief}],
        },
        "metadata": metadata,
    }
    if return_immediately is not None:
        params["configuration"] = {"returnImmediately": return_immediately}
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
) -> tuple[Any, int, Any, threading.Thread, socket.socket]:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    sock.listen(64)
    port = sock.getsockname()[1]

    runtime = a2a_server.create_daemon(home=home, port=port, backends=backends)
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


def _make_daemon_dirs(tmp_path: Path) -> tuple[Path, Path, Path]:
    home = tmp_path / "loopkit_home"
    home.mkdir(mode=0o700)
    allowed_root = tmp_path / "repos"
    allowed_root.mkdir()
    cwd = allowed_root / "proj"
    cwd.mkdir()
    (home / "allow.txt").write_text(f"{allowed_root}\n", encoding="utf-8")
    return home, allowed_root, cwd


def _result_msg(
    *,
    result: str | None = "done",
    is_error: bool = False,
    usage: dict[str, Any] | None = None,
    model_usage: dict[str, Any] | None = None,
) -> ResultMessage:
    return ResultMessage(
        subtype="error" if is_error else "success",
        duration_ms=10,
        duration_api_ms=5,
        is_error=is_error,
        num_turns=1,
        session_id="sess_1",
        usage=usage,
        result=result,
        model_usage=model_usage,
    )


def test_options_defaults_and_plugin_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    captured: list[tuple[str, Any]] = []
    cwd = tmp_path / "repo_cwd"
    cwd.mkdir()
    repo_root = Path(__file__).resolve().parents[2]
    assert (repo_root / ".claude-plugin" / "plugin.json").is_file()

    async def _fake_query(*, prompt: str, options: Any) -> AsyncIterator[Any]:
        captured.append((prompt, options))
        yield _result_msg(result="ok", usage={"input_tokens": 3, "output_tokens": 4})

    monkeypatch.setattr(claude_agent_sdk, "query", _fake_query)

    res_default = asyncio.run(
        claude_backend.run_claude_backend(
            backend="claude",
            cwd=str(cwd),
            model=None,
            brief="Verify defaults",
        )
    )
    assert res_default.output == "ok"
    assert res_default.input_tokens == 3
    assert res_default.output_tokens == 4

    prompt1, opt1 = captured[0]
    assert prompt1 == "Verify defaults"
    assert opt1.cwd == str(cwd)
    assert opt1.model == "sonnet"
    assert opt1.setting_sources == ["user", "project", "local"]
    assert opt1.plugins == [{"type": "local", "path": str(repo_root)}]

    asyncio.run(
        claude_backend.run_claude_backend(
            backend="claude",
            cwd=str(cwd),
            model="haiku",
            brief="Verify explicit model",
        )
    )
    prompt2, opt2 = captured[1]
    assert prompt2 == "Verify explicit model"
    assert opt2.model == "haiku"
    assert opt2.cwd == str(cwd)
    assert opt2.setting_sources == ["user", "project", "local"]
    assert opt2.plugins == [{"type": "local", "path": str(repo_root)}]


def test_env_allowlist_and_sdk_merged_child_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cwd = tmp_path / "repo_cwd"
    cwd.mkdir()
    cfg_dir = tmp_path / "claude_cfg"
    cfg_dir.mkdir()
    tmp_dir = tmp_path / "tmp_dir"
    tmp_dir.mkdir()

    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    monkeypatch.setenv("HOME", str(tmp_path / "home_dir"))
    monkeypatch.setenv("LANG", "C.UTF-8")
    monkeypatch.setenv("TMPDIR", str(tmp_dir))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(cfg_dir))
    monkeypatch.setenv("UNRELATED_TEST_VAR", "should_not_be_in_allowlist")

    captured_options: list[Any] = []

    async def _fake_query(*, prompt: str, options: Any) -> AsyncIterator[Any]:
        del prompt
        captured_options.append(options)
        yield _result_msg(result="env ok")

    monkeypatch.setattr(claude_agent_sdk, "query", _fake_query)

    asyncio.run(
        claude_backend.run_claude_backend(
            backend="claude",
            cwd=str(cwd),
            model=None,
            brief="Check env",
        )
    )

    options = captured_options[0]
    assert options.env["PATH"] == "/usr/bin:/bin"
    assert options.env["HOME"] == str(tmp_path / "home_dir")
    assert options.env["LANG"] == "C.UTF-8"
    assert options.env["TMPDIR"] == str(tmp_dir)
    assert options.env["CLAUDE_CONFIG_DIR"] == str(cfg_dir)
    assert "UNRELATED_TEST_VAR" not in options.env
    for var_name, _ in FORBIDDEN_ENV_CASES:
        assert options.env[var_name] == ""

    # Unset optional allowlist entries are omitted from options.env
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    monkeypatch.delenv("TMPDIR", raising=False)
    minimal_env = claude_backend.build_claude_env()
    assert "CLAUDE_CONFIG_DIR" not in minimal_env
    assert "TMPDIR" not in minimal_env
    assert set(minimal_env.keys()) == {
        "PATH",
        "HOME",
        "LANG",
        "ANTHROPIC_API_KEY",
        "ANTHROPIC_AUTH_TOKEN",
        "CLAUDE_CODE_USE_BEDROCK",
        "CLAUDE_CODE_USE_VERTEX",
    }

    # Verify what the child process actually gets through SubprocessCLITransport.connect()
    # when the SDK merges options.env over os.environ containing forbidden vars.
    for var_name, var_val in FORBIDDEN_ENV_CASES:
        monkeypatch.setenv(var_name, var_val)

    captured_child_env: dict[str, str] = {}

    class _SentinelStop(RuntimeError):
        pass

    async def _fake_open_process(*_args: Any, **kwargs: Any) -> Any:
        captured_child_env.update(kwargs["env"])
        raise _SentinelStop("captured child env")

    monkeypatch.setattr(anyio, "open_process", _fake_open_process)

    transport = SubprocessCLITransport(
        prompt="hi",
        options=replace(options, cli_path=str(tmp_path / "fake-claude")),
    )
    with pytest.raises(Exception) as exc_info:
        asyncio.run(transport.connect())
    assert isinstance(exc_info.value.__cause__, _SentinelStop)

    assert captured_child_env["PATH"] == "/usr/bin:/bin"
    assert captured_child_env["HOME"] == str(tmp_path / "home_dir")
    assert captured_child_env["LANG"] == "C.UTF-8"
    assert captured_child_env["TMPDIR"] == str(tmp_dir)
    assert captured_child_env["CLAUDE_CONFIG_DIR"] == str(cfg_dir)
    for var_name, _ in FORBIDDEN_ENV_CASES:
        assert captured_child_env[var_name] == ""


@pytest.mark.parametrize(("env_name", "env_value"), FORBIDDEN_ENV_CASES)
def test_refuses_forbidden_env_var_unit(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    env_name: str,
    env_value: str,
) -> None:
    called = False

    async def _never_query(*, prompt: str, options: Any) -> AsyncIterator[Any]:
        nonlocal called
        del prompt, options
        called = True
        yield _result_msg()

    monkeypatch.setattr(claude_agent_sdk, "query", _never_query)
    monkeypatch.setenv(env_name, env_value)

    with pytest.raises(claude_backend.ClaudeBackendRefusedError) as exc_info:
        asyncio.run(
            claude_backend.run_claude_backend(
                backend="claude",
                cwd=str(tmp_path),
                model=None,
                brief="Review this",
            )
        )
    assert env_name in str(exc_info.value)
    assert not called


@pytest.mark.parametrize(("env_name", "env_value"), FORBIDDEN_ENV_CASES)
def test_refuses_forbidden_env_var_daemon(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    env_name: str,
    env_value: str,
) -> None:
    home, _, cwd = _make_daemon_dirs(tmp_path)
    called = False

    async def _never_query(*, prompt: str, options: Any) -> AsyncIterator[Any]:
        nonlocal called
        del prompt, options
        called = True
        yield _result_msg()

    monkeypatch.setattr(claude_agent_sdk, "query", _never_query)

    runtime, port, uv_server, thread, sock = _start_live_daemon(home)
    try:
        monkeypatch.setenv(env_name, env_value)
        before = len(_read_audit(home))
        status, resp = _rpc_post(
            port,
            runtime.token,
            "SendMessage",
            _send_message_params("Review this", cwd=cwd, backend="claude"),
        )
        assert status == 200
        task = resp["result"]["task"]
        assert task["status"]["state"] == "TASK_STATE_FAILED"
        msg_text = task["status"]["message"]["parts"][0]["text"]
        assert env_name.lower() in msg_text.lower()
        assert not called

        audits = _read_audit(home)
        assert len(audits) == before + 1
        assert audits[-1]["final_state"] == "refused"
        assert env_name.lower() in audits[-1]["refusal_reason"].lower()

        # agy backend remains allowed while the forbidden Claude env var is set
        status_agy, resp_agy = _rpc_post(
            port,
            runtime.token,
            "SendMessage",
            _send_message_params("hello", cwd=cwd, backend="agy"),
        )
        assert status_agy == 200
        assert resp_agy["result"]["task"]["status"]["state"] == "TASK_STATE_COMPLETED"
    finally:
        uv_server.should_exit = True
        thread.join(timeout=5.0)
        runtime.close()
        sock.close()


def test_output_and_token_extraction_variants(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cwd = tmp_path / "repo_cwd"
    cwd.mkdir()

    # 1. ResultMessage usage (including cache creation and cache read tokens)
    async def _query_usage(*, prompt: str, options: Any) -> AsyncIterator[Any]:
        del prompt, options
        yield _result_msg(
            result="primary answer",
            usage={
                "input_tokens": 120,
                "cache_creation_input_tokens": 30,
                "cache_read_input_tokens": 50,
                "output_tokens": 45,
            },
        )

    monkeypatch.setattr(claude_agent_sdk, "query", _query_usage)
    res1 = asyncio.run(claude_backend.run_claude_backend(cwd=str(cwd), brief="test 1"))
    assert res1 == claude_backend.ClaudeResult(output="primary answer", input_tokens=200, output_tokens=45)

    # 2. Fallback to ResultMessage.model_usage when usage is None
    async def _query_model_usage(*, prompt: str, options: Any) -> AsyncIterator[Any]:
        del prompt, options
        yield _result_msg(
            result="model usage answer",
            usage=None,
            model_usage={
                "claude-sonnet": {
                    "inputTokens": 40,
                    "cacheCreationInputTokens": 10,
                    "cacheReadInputTokens": 5,
                    "outputTokens": 12,
                },
                "claude-haiku": {
                    "inputTokens": 5,
                    "cacheCreationInputTokens": 0,
                    "cacheReadInputTokens": 0,
                    "outputTokens": 3,
                },
            },
        )

    monkeypatch.setattr(claude_agent_sdk, "query", _query_model_usage)
    res2 = asyncio.run(claude_backend.run_claude_backend(cwd=str(cwd), brief="test 2"))
    assert res2 == claude_backend.ClaudeResult(output="model usage answer", input_tokens=60, output_tokens=15)

    # 3. Fallback to AssistantMessage TextBlocks & deduplicated usage (skipping subagent parent_tool_use_id)
    async def _query_assistant_fallback(*, prompt: str, options: Any) -> AsyncIterator[Any]:
        del prompt, options
        yield AssistantMessage(
            content=[TextBlock(text="subagent ignored")],
            model="sonnet",
            parent_tool_use_id="tool_1",
            usage={"input_tokens": 999, "output_tokens": 999},
            message_id="m_sub",
        )
        yield AssistantMessage(
            content=[TextBlock(text="part one")],
            model="sonnet",
            usage={"input_tokens": 10, "cache_read_input_tokens": 2, "output_tokens": 4},
            message_id="m_1",
        )
        # Duplicate message_id updates or repeats usage without double counting
        yield AssistantMessage(
            content=[TextBlock(text="part two")],
            model="sonnet",
            usage={"input_tokens": 10, "cache_read_input_tokens": 2, "output_tokens": 7},
            message_id="m_1",
        )
        yield AssistantMessage(
            content=[TextBlock(text="part three")],
            model="sonnet",
            usage={"input_tokens": 5, "output_tokens": 3},
            message_id="m_2",
        )
        yield _result_msg(result=None, usage=None, model_usage=None)

    monkeypatch.setattr(claude_agent_sdk, "query", _query_assistant_fallback)
    res3 = asyncio.run(claude_backend.run_claude_backend(cwd=str(cwd), brief="test 3"))
    assert res3 == claude_backend.ClaudeResult(
        output="part one\npart two\npart three",
        input_tokens=17,
        output_tokens=10,
    )

    # 4. ResultMessage(is_error=True) raises RuntimeError
    async def _query_error(*, prompt: str, options: Any) -> AsyncIterator[Any]:
        del prompt, options
        yield _result_msg(result="secret detail that must not leak", is_error=True)

    monkeypatch.setattr(claude_agent_sdk, "query", _query_error)
    with pytest.raises(RuntimeError, match="error"):
        asyncio.run(claude_backend.run_claude_backend(cwd=str(cwd), brief="test 4"))


def test_daemon_output_file_artifact_cap_and_error_sanitization(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    home, _, cwd = _make_daemon_dirs(tmp_path)
    long_text = "R" * 2400
    seen_options: list[Any] = []
    mode_flag = {"fail": False}

    async def _fake_query(*, prompt: str, options: Any) -> AsyncIterator[Any]:
        del prompt
        seen_options.append(options)
        if mode_flag["fail"]:
            yield _result_msg(result="canary_internal_failure_secret", is_error=True)
            return
        yield _result_msg(
            result=long_text,
            usage={"input_tokens": 100, "cache_read_input_tokens": 50, "output_tokens": 25},
        )

    monkeypatch.setattr(claude_agent_sdk, "query", _fake_query)

    runtime, port, uv_server, thread, sock = _start_live_daemon(home)
    try:
        status, resp = _rpc_post(
            port,
            runtime.token,
            "SendMessage",
            _send_message_params("Verify Claude artifact", cwd=cwd, backend="claude"),
            session="sess_e2e",
        )
        assert status == 200
        task = resp["result"]["task"]
        task_id = task["id"]
        assert task["status"]["state"] == "TASK_STATE_COMPLETED"

        artifact = task["artifacts"][0]
        assert artifact["parts"][0]["text"] == "R" * 1600
        assert len(artifact["parts"][0]["text"]) == 1600

        out_path = Path(artifact["metadata"]["output_path"])
        assert out_path == Path(os.path.realpath(home)) / "out" / f"{task_id}.md"
        assert stat.S_IMODE(os.lstat(out_path).st_mode) == 0o600
        assert out_path.read_text(encoding="utf-8") == long_text
        assert artifact["metadata"]["tokens"] == {"input": 150, "output": 25, "total": 175}

        repo_root = Path(__file__).resolve().parents[2]
        assert len(seen_options) == 1
        opt = seen_options[0]
        assert opt.cwd == str(Path(os.path.realpath(cwd)))
        assert opt.model == "sonnet"
        assert opt.setting_sources == ["user", "project", "local"]
        assert opt.plugins == [{"type": "local", "path": str(repo_root)}]
        for var_name, _ in FORBIDDEN_ENV_CASES:
            assert opt.env[var_name] == ""

        audits = _read_audit(home)
        assert len(audits) == 1
        assert audits[0]["final_state"] == "completed"
        assert audits[0]["backend"] == "claude"
        assert audits[0]["model"] == "sonnet"
        assert audits[0]["tokens"] == {"input": 150, "output": 25, "total": 175}
        assert audits[0]["output_path"] == str(out_path)

        # Error result produces sanitized FAILED task and audit entry
        mode_flag["fail"] = True
        status_err, resp_err = _rpc_post(
            port,
            runtime.token,
            "SendMessage",
            _send_message_params("Verify error handling", cwd=cwd, backend="claude"),
        )
        assert status_err == 200
        err_task = resp_err["result"]["task"]
        assert err_task["status"]["state"] == "TASK_STATE_FAILED"
        assert err_task["status"]["message"]["parts"][0]["text"] == "backend execution failed"
        assert "canary_internal_failure_secret" not in json.dumps(resp_err)
    finally:
        uv_server.should_exit = True
        thread.join(timeout=5.0)
        runtime.close()
        sock.close()


def test_cancel_stops_query_unit_and_daemon(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # 1. Unit cancellation test
    cwd = tmp_path / "unit_cwd"
    cwd.mkdir()

    async def _run_unit_cancel() -> None:
        started = asyncio.Event()
        stopped = asyncio.Event()
        release = asyncio.Event()

        async def _blocking_query(*, prompt: str, options: Any) -> AsyncIterator[Any]:
            del prompt, options
            try:
                yield SystemMessage(subtype="init", data={})
                started.set()
                await release.wait()
                yield _result_msg(result="unreachable")
            finally:
                stopped.set()

        monkeypatch.setattr(claude_agent_sdk, "query", _blocking_query)
        task = asyncio.create_task(
            claude_backend.run_claude_backend(cwd=str(cwd), brief="Cancel me")
        )
        await asyncio.wait_for(started.wait(), timeout=5.0)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        await asyncio.wait_for(stopped.wait(), timeout=5.0)

    asyncio.run(_run_unit_cancel())

    # 2. End-to-end daemon CancelTask stops the Claude query
    home, _, daemon_cwd = _make_daemon_dirs(tmp_path)
    started_ev = threading.Event()
    stopped_ev = threading.Event()

    async def _daemon_blocking_query(*, prompt: str, options: Any) -> AsyncIterator[Any]:
        del prompt, options
        try:
            yield SystemMessage(subtype="init", data={})
            started_ev.set()
            await asyncio.get_running_loop().create_future()
            yield _result_msg(result="unreachable")
        finally:
            stopped_ev.set()

    monkeypatch.setattr(claude_agent_sdk, "query", _daemon_blocking_query)
    runtime, port, uv_server, thread, sock = _start_live_daemon(home)
    try:
        status, submit_resp = _rpc_post(
            port,
            runtime.token,
            "SendMessage",
            _send_message_params(
                "Long running Claude task",
                cwd=daemon_cwd,
                backend="claude",
                return_immediately=True,
            ),
        )
        assert status == 200
        task_id = submit_resp["result"]["task"]["id"]
        assert started_ev.wait(timeout=5.0)

        st_cancel, cancel_resp = _rpc_post(port, runtime.token, "CancelTask", {"id": task_id})
        assert st_cancel == 200
        assert cancel_resp["result"]["status"]["state"] == "TASK_STATE_CANCELED"
        assert stopped_ev.wait(timeout=5.0)
        assert not (Path(os.path.realpath(home)) / "out" / f"{task_id}.md").exists()

        audits = [a for a in _read_audit(home) if a["task_id"] == task_id]
        assert len(audits) == 1
        assert audits[0]["final_state"] == "canceled"
    finally:
        uv_server.should_exit = True
        thread.join(timeout=5.0)
        runtime.close()
        sock.close()
