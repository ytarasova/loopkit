from __future__ import annotations

import asyncio
import importlib.util
import json
import os
import stat
import threading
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
from claude_agent_sdk import ResultError  # pyright: ignore[reportMissingImports]
from claude_agent_sdk._internal.transport.subprocess_cli import (  # pyright: ignore[reportMissingImports]
    SubprocessCLITransport,
)
from claude_agent_sdk.types import (  # pyright: ignore[reportMissingImports]
    AssistantMessage,
    ResultMessage,
    SystemMessage,
    TextBlock,
)

from a2a_daemon import claude_backend, server as a2a_server  # noqa: E402
from a2a_daemon.types import BackendResult  # noqa: E402
from tests.a2a.helpers import (  # noqa: E402
    FORBIDDEN_ENV_CASES,
    clear_claude_env,
    make_daemon_dirs,
    read_audit,
    rpc_post,
    send_message_params,
    start_live_daemon as _start_live_daemon,
)


def start_live_daemon(home: Path, **kwargs: Any) -> Any:
    """Live daemon with the real Claude backend (fake SDK client) and a stub agy backend."""
    backends = {"agy": a2a_server.stub_backend, "claude": a2a_server.DEFAULT_BACKENDS["claude"]}
    return _start_live_daemon(home, backends=kwargs.pop("backends", backends), **kwargs)


@pytest.fixture(autouse=True)
def _clean_claude_forbidden_env(tmp_path: Path) -> Any:
    cfg_dir = tmp_path / "isolated_claude_cfg"
    cfg_dir.mkdir(exist_ok=True)
    with pytest.MonkeyPatch.context() as mp:
        clear_claude_env(mp)
        mp.setenv("CLAUDE_CONFIG_DIR", str(cfg_dir))
        yield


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


def _valid_server_info(*, mode: str = "acceptEdits", sandbox_enabled: bool = True) -> dict[str, Any]:
    return {
        "account": {
            "apiProvider": "firstParty",
            "subscriptionType": "Claude Max",
        },
        "current_permission_mode": mode,
        "sandbox_enabled": sandbox_enabled,
    }


def _valid_init_msg(repo_root: Path | None = None) -> SystemMessage:
    root = Path(__file__).resolve().parents[2] if repo_root is None else repo_root
    return SystemMessage(
        subtype="init",
        data={
            "apiKeySource": "none",
            "permissionMode": "acceptEdits",
            "plugins": [{"name": "loopkit", "path": str(root)}],
            "tools": ["Bash", "Read", "Edit", "Write", "Glob", "Grep"],
            "mcp_servers": [],
        },
    )


def _install_fake_client(
    monkeypatch: pytest.MonkeyPatch,
    *,
    server_info: Any = None,
    server_info_unset: bool = False,
    stream_items: list[Any] | None = None,
    stream_fn: Any = None,
    raise_on_stream: Exception | None = None,
    events: list[str] | None = None,
    captured_queries: list[tuple[str, Any]] | None = None,
) -> None:
    async def _forbid_query(*, prompt: str, options: Any) -> AsyncIterator[Any]:
        del prompt, options
        raise AssertionError("claude_agent_sdk.query() must not be called")
        yield  # pragma: no cover

    monkeypatch.setattr(claude_agent_sdk, "query", _forbid_query)

    class _FakeClient:
        def __init__(self, options: Any = None, transport: Any = None) -> None:
            self.options = options
            self.transport = transport
            self._prompt: str = ""

        async def connect(self) -> None:
            if events is not None:
                events.append("connect")

        async def get_server_info(self) -> Any:
            if events is not None:
                events.append("get_server_info")
            if server_info_unset:
                return None
            return _valid_server_info() if server_info is None else server_info

        async def query(self, prompt: str) -> None:
            self._prompt = prompt
            if events is not None:
                events.append("query")
            if captured_queries is not None:
                captured_queries.append((prompt, self.options))

        async def receive_response(self) -> AsyncIterator[Any]:
            if stream_fn is not None:
                async for item in stream_fn(self._prompt, self.options):
                    yield item
                return
            items = [_valid_init_msg(), _result_msg(result="ok")] if stream_items is None else stream_items
            for item in items:
                yield item
            if raise_on_stream is not None:
                raise raise_on_stream

        async def disconnect(self) -> None:
            if events is not None:
                events.append("disconnect")

    monkeypatch.setattr(claude_agent_sdk, "ClaudeSDKClient", _FakeClient)


def test_options_defaults_and_plugin_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    captured: list[tuple[str, Any]] = []
    cwd = tmp_path / "repo_cwd"
    cwd.mkdir()
    repo_root = Path(__file__).resolve().parents[2]
    assert (repo_root / ".claude-plugin" / "plugin.json").is_file()

    _install_fake_client(
        monkeypatch,
        stream_items=[_valid_init_msg(repo_root), _result_msg(result="ok", usage={"input_tokens": 3, "output_tokens": 4})],
        captured_queries=captured,
    )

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
    assert opt1.setting_sources == ["user"]
    assert opt1.plugins == [{"type": "local", "path": str(repo_root)}]
    assert opt1.system_prompt == {"type": "preset", "preset": "claude_code"}
    assert opt1.permission_mode == "acceptEdits"
    assert opt1.extra_args == {"permission-prompts": "none"}
    assert opt1.verbatim_prompts is True
    assert opt1.tools == ["Bash", "Read", "Edit", "Write", "Glob", "Grep"]
    assert opt1.disallowed_tools == ["Agent"]
    assert opt1.strict_mcp_config is True
    assert opt1.mcp_servers == {}
    assert opt1.max_turns == 25
    assert opt1.sandbox is not None
    assert opt1.sandbox["enabled"] is True
    assert opt1.sandbox["failIfUnavailable"] is True
    assert opt1.sandbox["autoAllowBashIfSandboxed"] is True
    assert opt1.sandbox["allowUnsandboxedCommands"] is False
    assert opt1.sandbox["excludedCommands"] == []
    assert opt1.sandbox["filesystem"]["disabled"] is False
    assert opt1.sandbox["filesystem"]["allowWrite"] == [str(Path(os.path.realpath(cwd)))]
    assert "~/.loopkit/a2a" in opt1.sandbox["filesystem"]["denyRead"]
    assert "~/.loopkit/a2a" in opt1.sandbox["filesystem"]["denyWrite"]
    for secret_pat in ("~/.ssh", "~/.aws", "~/.gnupg", "**/.env", "**/.env.*", "**/*.env"):
        assert secret_pat in opt1.sandbox["filesystem"]["denyRead"]

    opt1_cmd = SubprocessCLITransport(
        prompt="hi",
        options=replace(opt1, cli_path=str(tmp_path / "fake-claude")),
    )._build_command()
    assert "--system-prompt=" not in opt1_cmd
    assert "--setting-sources=user" in opt1_cmd
    assert "--permission-mode=acceptEdits" in opt1_cmd
    settings_idx = opt1_cmd.index("--settings")
    merged_settings = json.loads(opt1_cmd[settings_idx + 1])
    assert merged_settings["permissions"]["disableBypassPermissionsMode"] == "disable"
    assert "Agent" in merged_settings["permissions"]["deny"]
    assert "Read(~/.loopkit/a2a/**)" in merged_settings["permissions"]["deny"]
    assert "Read(**/.env)" in merged_settings["permissions"]["deny"]
    assert merged_settings["sandbox"]["enabled"] is True
    assert merged_settings["sandbox"]["autoAllowBashIfSandboxed"] is True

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
    assert opt2.setting_sources == ["user"]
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

    captured: list[tuple[str, Any]] = []
    _install_fake_client(
        monkeypatch,
        stream_items=[_valid_init_msg(), _result_msg(result="env ok")],
        captured_queries=captured,
    )

    asyncio.run(
        claude_backend.run_claude_backend(
            backend="claude",
            cwd=str(cwd),
            model=None,
            brief="Check env",
        )
    )

    options = captured[0][1]
    assert options.env["PATH"] == "/usr/bin:/bin"
    assert options.env["HOME"] == str(tmp_path / "home_dir")
    assert options.env["LANG"] == "C.UTF-8"
    assert options.env["TMPDIR"] == str(tmp_dir)
    assert options.env["CLAUDE_CONFIG_DIR"] == str(cfg_dir)
    assert "UNRELATED_TEST_VAR" not in options.env
    assert set(options.env.keys()) == {"PATH", "HOME", "LANG", "TMPDIR", "CLAUDE_CONFIG_DIR"}

    # Unset optional allowlist entries are omitted from options.env
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    monkeypatch.delenv("TMPDIR", raising=False)
    minimal_env = claude_backend.build_claude_env()
    assert "CLAUDE_CONFIG_DIR" not in minimal_env
    assert "TMPDIR" not in minimal_env
    assert set(minimal_env.keys()) == {"PATH", "HOME", "LANG"}

    # Verify AllowlistedSubprocessCLITransport spawns with ONLY the allowlisted env,
    # dropping LOOPKIT_LEVEL, TMUX, ORCA_*, benign CLAUDE_CODE_*, and forbidden vars.
    for var_name, var_val in FORBIDDEN_ENV_CASES:
        monkeypatch.setenv(var_name, var_val)
    monkeypatch.setenv("LOOPKIT_LEVEL", "L2")
    monkeypatch.setenv("TMUX", "/tmp/tmux-1000/default,1,0")
    monkeypatch.setenv("ORCA_SESSION", "orca_123")
    monkeypatch.setenv("CLAUDE_CODE_ENTRYPOINT", "cli")
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "sess_strip")
    monkeypatch.setenv("CLAUDE_CODE_ENABLE_TELEMETRY", "1")
    monkeypatch.setenv("ANTHROPIC_DEFAULT_SONNET_MODEL", "custom")

    captured_child_env: dict[str, str] = {}

    class _SentinelStop(RuntimeError):
        pass

    async def _fake_open_process(*_args: Any, **kwargs: Any) -> Any:
        captured_child_env.update(kwargs["env"])
        raise _SentinelStop("captured child env")

    monkeypatch.setattr(anyio, "open_process", _fake_open_process)

    transport = claude_backend.AllowlistedSubprocessCLITransport(
        prompt="hi",
        options=replace(options, cli_path=str(tmp_path / "fake-claude")),
    )
    with pytest.raises(Exception) as exc_info:
        asyncio.run(transport.connect())
    assert isinstance(exc_info.value.__cause__, _SentinelStop)

    assert captured_child_env == {
        "PATH": "/usr/bin:/bin",
        "HOME": str(tmp_path / "home_dir"),
        "LANG": "C.UTF-8",
        "TMPDIR": str(tmp_dir),
        "CLAUDE_CONFIG_DIR": str(cfg_dir),
    }
    assert "UNRELATED_TEST_VAR" not in captured_child_env
    assert "LOOPKIT_LEVEL" not in captured_child_env
    assert "CLAUDE_CODE_SAFE_MODE" not in captured_child_env
    assert "CLAUDE_CODE_ENTRYPOINT" not in captured_child_env
    assert "CLAUDE_CODE_SESSION_ID" not in captured_child_env
    assert "CLAUDE_CODE_ENABLE_TELEMETRY" not in captured_child_env

    # Transport refuses if non-allowlisted key is injected into options.env
    bad_transport = claude_backend.AllowlistedSubprocessCLITransport(
        prompt="hi",
        options=replace(
            options,
            cli_path=str(tmp_path / "fake-claude"),
            env={**options.env, "ANTHROPIC_API_KEY": "sk-bad"},
        ),
    )
    with pytest.raises(claude_backend.ClaudeBackendRefusedError):
        asyncio.run(bad_transport.connect())


@pytest.mark.parametrize(("env_name", "env_value"), FORBIDDEN_ENV_CASES)
def test_refuses_forbidden_env_var_unit(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    env_name: str,
    env_value: str,
) -> None:
    events: list[str] = []
    _install_fake_client(monkeypatch, events=events)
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
    assert events == []


@pytest.mark.parametrize(("env_name", "env_value"), FORBIDDEN_ENV_CASES)
def test_refuses_forbidden_env_var_daemon(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    env_name: str,
    env_value: str,
) -> None:
    home, _, cwd = make_daemon_dirs(tmp_path)
    events: list[str] = []
    _install_fake_client(monkeypatch, events=events)

    runtime, port, uv_server, thread, sock = start_live_daemon(home)
    try:
        monkeypatch.setenv(env_name, env_value)
        before = len(read_audit(home))
        status, resp = rpc_post(
            port,
            runtime.token,
            "SendMessage",
            send_message_params("Review this", cwd=cwd, backend="claude"),
        )
        assert status == 200
        task = resp["result"]["task"]
        assert task["status"]["state"] == "TASK_STATE_FAILED"
        msg_text = task["status"]["message"]["parts"][0]["text"]
        assert env_name.lower() in msg_text.lower()
        assert events == []

        audits = read_audit(home)
        assert len(audits) == before + 1
        assert audits[-1]["final_state"] == "refused"
        assert env_name.lower() in audits[-1]["refusal_reason"].lower()

        # agy backend remains allowed while the forbidden Claude env var is set
        status_agy, resp_agy = rpc_post(
            port,
            runtime.token,
            "SendMessage",
            send_message_params("hello", cwd=cwd, backend="agy"),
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
    _install_fake_client(
        monkeypatch,
        stream_items=[
            _valid_init_msg(),
            _result_msg(
                result="primary answer",
                usage={
                    "input_tokens": 120,
                    "cache_creation_input_tokens": 30,
                    "cache_read_input_tokens": 50,
                    "output_tokens": 45,
                },
            ),
        ],
    )
    res1 = asyncio.run(claude_backend.run_claude_backend(cwd=str(cwd), brief="test 1"))
    assert res1 == BackendResult(output="primary answer", input_tokens=200, output_tokens=45)

    # 2. Fallback to ResultMessage.model_usage when usage is None
    _install_fake_client(
        monkeypatch,
        stream_items=[
            _valid_init_msg(),
            _result_msg(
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
            ),
        ],
    )
    res2 = asyncio.run(claude_backend.run_claude_backend(cwd=str(cwd), brief="test 2"))
    assert res2 == BackendResult(output="model usage answer", input_tokens=60, output_tokens=15)

    # 3. Fallback to AssistantMessage TextBlocks & deduplicated usage (skipping subagent parent_tool_use_id)
    _install_fake_client(
        monkeypatch,
        stream_items=[
            _valid_init_msg(),
            AssistantMessage(
                content=[TextBlock(text="subagent ignored")],
                model="sonnet",
                parent_tool_use_id="tool_1",
                usage={"input_tokens": 999, "output_tokens": 999},
                message_id="m_sub",
            ),
            AssistantMessage(
                content=[TextBlock(text="part one")],
                model="sonnet",
                usage={"input_tokens": 10, "cache_read_input_tokens": 2, "output_tokens": 4},
                message_id="m_1",
            ),
            AssistantMessage(
                content=[TextBlock(text="part two")],
                model="sonnet",
                usage={"input_tokens": 10, "cache_read_input_tokens": 2, "output_tokens": 7},
                message_id="m_1",
            ),
            AssistantMessage(
                content=[TextBlock(text="part three")],
                model="sonnet",
                usage={"input_tokens": 5, "output_tokens": 3},
                message_id="m_2",
            ),
            _result_msg(result=None, usage=None, model_usage=None),
        ],
    )
    res3 = asyncio.run(claude_backend.run_claude_backend(cwd=str(cwd), brief="test 3"))
    assert res3 == BackendResult(
        output="part one\npart two\npart three",
        input_tokens=17,
        output_tokens=10,
    )

    # 4. ResultMessage(is_error=True) raises sanitized RuntimeError (no canary leak)
    _install_fake_client(
        monkeypatch,
        stream_items=[_valid_init_msg(), _result_msg(result="secret detail canary_err_msg", is_error=True)],
    )
    with pytest.raises(RuntimeError, match="error") as err_exc:
        asyncio.run(claude_backend.run_claude_backend(cwd=str(cwd), brief="test 4"))
    assert "canary_err_msg" not in str(err_exc.value)


def test_daemon_output_file_artifact_cap_and_error_sanitization(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    home, _, cwd = make_daemon_dirs(tmp_path)
    long_text = "R" * 2400
    seen_options: list[Any] = []
    mode_flag = {"fail": False}

    async def _stream(_prompt: str, options: Any) -> AsyncIterator[Any]:
        seen_options.append(options)
        yield _valid_init_msg()
        if mode_flag["fail"]:
            yield _result_msg(result="canary_internal_failure_secret", is_error=True)
            return
        yield _result_msg(
            result=long_text,
            usage={"input_tokens": 100, "cache_read_input_tokens": 50, "output_tokens": 25},
        )

    _install_fake_client(monkeypatch, stream_fn=_stream)

    runtime, port, uv_server, thread, sock = start_live_daemon(home)
    try:
        status, resp = rpc_post(
            port,
            runtime.token,
            "SendMessage",
            send_message_params("Verify Claude artifact", cwd=cwd, backend="claude"),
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
        assert opt.setting_sources == ["user"]
        assert opt.plugins == [{"type": "local", "path": str(repo_root)}]
        assert set(opt.env.keys()) <= set(claude_backend.ENV_ALLOWLIST)

        audits = read_audit(home)
        assert len(audits) == 1
        assert audits[0]["final_state"] == "completed"
        assert audits[0]["backend"] == "claude"
        assert audits[0]["model"] == "sonnet"
        assert audits[0]["tokens"] == {"input": 150, "output": 25, "total": 175}
        assert audits[0]["output_path"] == str(out_path)

        # Error result produces sanitized FAILED task and audit entry
        mode_flag["fail"] = True
        status_err, resp_err = rpc_post(
            port,
            runtime.token,
            "SendMessage",
            send_message_params("Verify error handling", cwd=cwd, backend="claude"),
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

        async def _blocking_stream(_prompt: str, _options: Any) -> AsyncIterator[Any]:
            try:
                yield _valid_init_msg()
                started.set()
                await release.wait()
                yield _result_msg(result="unreachable")
            finally:
                stopped.set()

        _install_fake_client(monkeypatch, stream_fn=_blocking_stream)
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
    home, _, daemon_cwd = make_daemon_dirs(tmp_path)
    started_ev = threading.Event()
    stopped_ev = threading.Event()

    async def _daemon_blocking_stream(_prompt: str, _options: Any) -> AsyncIterator[Any]:
        try:
            yield _valid_init_msg()
            started_ev.set()
            await asyncio.get_running_loop().create_future()
            yield _result_msg(result="unreachable")
        finally:
            stopped_ev.set()

    _install_fake_client(monkeypatch, stream_fn=_daemon_blocking_stream)
    runtime, port, uv_server, thread, sock = start_live_daemon(home)
    try:
        status, submit_resp = rpc_post(
            port,
            runtime.token,
            "SendMessage",
            send_message_params(
                "Long running Claude task",
                cwd=daemon_cwd,
                backend="claude",
                return_immediately=True,
            ),
        )
        assert status == 200
        task_id = submit_resp["result"]["task"]["id"]
        assert started_ev.wait(timeout=5.0)

        st_cancel, cancel_resp = rpc_post(port, runtime.token, "CancelTask", {"id": task_id})
        assert st_cancel == 200
        assert cancel_resp["result"]["status"]["state"] == "TASK_STATE_CANCELED"
        assert stopped_ev.wait(timeout=5.0)
        assert not (Path(os.path.realpath(home)) / "out" / f"{task_id}.md").exists()

        audits = [a for a in read_audit(home) if a["task_id"] == task_id]
        assert len(audits) == 1
        assert audits[0]["final_state"] == "canceled"
    finally:
        uv_server.should_exit = True
        thread.join(timeout=5.0)
        runtime.close()
        sock.close()


def test_stream_edge_cases_error_deferred_empty_result_and_usage_fallback(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cwd = tmp_path / "repo_cwd"
    cwd.mkdir()

    # 1. Missing ResultMessage raises
    _install_fake_client(
        monkeypatch,
        stream_items=[
            _valid_init_msg(),
            AssistantMessage(content=[TextBlock(text="partial")], model="sonnet"),
        ],
    )
    with pytest.raises(RuntimeError):
        asyncio.run(claude_backend.run_claude_backend(cwd=str(cwd), brief="Verify missing result"))

    # 2. deferred_tool_use with is_error=False raises
    res_deferred = _result_msg(result="deferred", is_error=False)
    res_deferred.deferred_tool_use = {"id": "tu_1", "name": "Bash", "input": {}}  # type: ignore[assignment]
    _install_fake_client(
        monkeypatch,
        stream_items=[_valid_init_msg(), res_deferred],
    )
    with pytest.raises(RuntimeError):
        asyncio.run(claude_backend.run_claude_backend(cwd=str(cwd), brief="Verify deferred"))

    # 3. Earlier is_error=True is not overwritten by trailing is_error=False
    _install_fake_client(
        monkeypatch,
        stream_items=[
            _valid_init_msg(),
            _result_msg(result="canary_turn1_fail", is_error=True),
            _result_msg(result="turn2 ok", is_error=False),
        ],
    )
    with pytest.raises(RuntimeError) as exc_multi:
        asyncio.run(claude_backend.run_claude_backend(cwd=str(cwd), brief="Verify multi-turn error"))
    assert "canary_turn1_fail" not in str(exc_multi.value)

    # 4. Trailing ResultError is sanitized (no canary text or __cause__)
    _install_fake_client(
        monkeypatch,
        stream_items=[_valid_init_msg()],
        raise_on_stream=ResultError("canary_result_error_secret", exit_code=1),
    )
    with pytest.raises(RuntimeError) as exc_re:
        asyncio.run(claude_backend.run_claude_backend(cwd=str(cwd), brief="Verify ResultError"))
    assert "canary_result_error_secret" not in str(exc_re.value)
    assert exc_re.value.__cause__ is None

    # 5. Empty {} usage falls back to model_usage, and result="" is preserved
    _install_fake_client(
        monkeypatch,
        stream_items=[
            _valid_init_msg(),
            AssistantMessage(
                content=[TextBlock(text="should_not_replace_empty_result")],
                model="sonnet",
                usage={"input_tokens": 99, "output_tokens": 99},
                message_id="m_empty",
            ),
            _result_msg(
                result="",
                usage={},
                model_usage={
                    "claude-sonnet": {
                        "inputTokens": 12,
                        "cacheCreationInputTokens": 3,
                        "cacheReadInputTokens": 5,
                        "outputTokens": 8,
                    }
                },
            ),
        ],
    )
    res_empty = asyncio.run(claude_backend.run_claude_backend(cwd=str(cwd), brief="Verify empty result"))
    assert res_empty.output == ""
    assert res_empty.input_tokens == 20
    assert res_empty.output_tokens == 8


@pytest.mark.parametrize(
    "bad_settings",
    [
        "{not json",
        "[]",
        json.dumps({"apiKeyHelper": "/bin/echo key"}),
        json.dumps({"awsAuthRefresh": "aws sso login"}),
        json.dumps({"awsCredentialExport": "aws configure export-credentials"}),
        json.dumps({"gcpAuthRefresh": "gcloud auth print-access-token"}),
        json.dumps({"customHeadersHelper": "/bin/echo X-Test: 1"}),
        json.dumps({"modelOverrides": {"claude-sonnet-5-5": "claude-fable-5-2"}}),
        json.dumps({"disableAllHooks": True}),
        json.dumps({"allowManagedHooksOnly": True}),
        json.dumps({"env": {"ANTHROPIC_AUTH_TOKEN": "tok"}}),
        json.dumps({"env": {"ANTHROPIC_BASE_URL": "https://proxy.example.invalid"}}),
        json.dumps({"env": {"ANTHROPIC_UNIX_SOCKET": "/tmp/claude.sock"}}),
        json.dumps({"env": {"ANTHROPIC_FOUNDRY_AUTH_TOKEN": "tok"}}),
        json.dumps({"env": {"ANTHROPIC_DEFAULT_SONNET_MODEL": "claude-fable-5-2"}}),
        json.dumps({"env": {"CLAUDE_CODE_USE_FOUNDRY": "1"}}),
        json.dumps({"env": {"CLAUDE_CODE_GATEWAY_TOKEN_FILE_DESCRIPTOR": "3"}}),
        json.dumps({"env": {"CLAUDE_CODE_PROVIDER_MANAGED_BY_HOST": "1"}}),
        json.dumps({"env": {"CLAUDE_CODE_SAFE_MODE": "1"}}),
    ],
)
def test_refuses_unsafe_user_settings_before_spawn(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    bad_settings: str,
) -> None:
    cfg_dir = tmp_path / "bad_cfg"
    cfg_dir.mkdir()
    (cfg_dir / "settings.json").write_text(bad_settings, encoding="utf-8")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(cfg_dir))

    events: list[str] = []
    _install_fake_client(monkeypatch, events=events)

    with pytest.raises(claude_backend.ClaudeBackendRefusedError):
        asyncio.run(claude_backend.run_claude_backend(cwd=str(tmp_path), brief="Verify settings"))
    assert events == []


@pytest.mark.parametrize(
    ("server_info", "unset"),
    [
        (None, True),
        ({}, False),
        ({"account": {"apiProvider": "foundry", "subscriptionType": "Claude Max"}, "current_permission_mode": "acceptEdits", "sandbox_enabled": True}, False),
        ({"account": {"apiProvider": "bedrock", "subscriptionType": "Claude Max"}, "current_permission_mode": "acceptEdits", "sandbox_enabled": True}, False),
        ({"account": {"apiProvider": "firstParty"}, "current_permission_mode": "acceptEdits", "sandbox_enabled": True}, False),
        ({"account": {"apiProvider": "firstParty", "tokenSource": "none"}, "current_permission_mode": "acceptEdits", "sandbox_enabled": True}, False),
        ({"account": {"apiProvider": "firstParty", "apiKeySource": "none", "tokenSource": "none"}, "current_permission_mode": "acceptEdits", "sandbox_enabled": True}, False),
        ({"account": {"apiProvider": "firstParty", "tokenSource": "ANTHROPIC_AUTH_TOKEN"}, "current_permission_mode": "acceptEdits", "sandbox_enabled": True}, False),
        ({"account": {"apiProvider": "firstParty", "tokenSource": "apiKeyHelper"}, "current_permission_mode": "acceptEdits", "sandbox_enabled": True}, False),
        ({"account": {"apiProvider": "firstParty", "tokenSource": "/login managed key"}, "current_permission_mode": "acceptEdits", "sandbox_enabled": True}, False),
        ({"account": {"apiProvider": "firstParty", "apiKeySource": "/login managed key", "tokenSource": "none"}, "current_permission_mode": "acceptEdits", "sandbox_enabled": True}, False),
        ({"account": {"apiProvider": "firstParty", "apiKeySource": "ANTHROPIC_API_KEY", "tokenSource": "none"}, "current_permission_mode": "acceptEdits", "sandbox_enabled": True}, False),
        ({"account": {"apiProvider": "firstParty", "subscriptionType": "Claude Max"}, "current_permission_mode": "bypassPermissions", "sandbox_enabled": True}, False),
        ({"account": {"apiProvider": "firstParty", "subscriptionType": "Claude Max"}, "current_permission_mode": "default", "sandbox_enabled": True}, False),
        ({"account": {"apiProvider": "firstParty", "subscriptionType": "Claude Max"}, "current_permission_mode": "dontAsk", "sandbox_enabled": True}, False),
        ({"account": {"apiProvider": "firstParty", "subscriptionType": "Claude Max"}, "current_permission_mode": "acceptEdits", "sandbox_enabled": False}, False),
        ({"account": {"apiProvider": "firstParty", "subscriptionType": "Claude Max"}, "current_permission_mode": "acceptEdits"}, False),
        ({"account": {"apiProvider": "firstParty", "subscriptionType": "Claude Max"}, "current_permission_mode": "acceptEdits", "sandbox_enabled": "yes"}, False),
        ({"account": {"apiProvider": "firstParty", "subscriptionType": "Claude Max"}, "sandbox_enabled": True}, False),
    ],
)
def test_refuses_non_login_account_or_wrong_mode_before_query(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    server_info: Any,
    unset: bool,
) -> None:
    events: list[str] = []
    _install_fake_client(
        monkeypatch,
        server_info=server_info,
        server_info_unset=unset,
        events=events,
    )

    with pytest.raises(claude_backend.ClaudeBackendRefusedError):
        asyncio.run(claude_backend.run_claude_backend(cwd=str(tmp_path), brief="Verify handshake"))
    assert "query" not in events
    assert "disconnect" in events


def test_refuses_missing_or_invalid_plugin_manifest_and_init_checks(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Missing plugin.json pre-spawn refusal
    bad_plugin_dir = tmp_path / "missing_plugin"
    bad_plugin_dir.mkdir()
    monkeypatch.setattr(claude_backend, "DEFAULT_PLUGIN_DIR", bad_plugin_dir)
    events: list[str] = []
    _install_fake_client(monkeypatch, events=events)
    with pytest.raises(claude_backend.ClaudeBackendRefusedError):
        asyncio.run(claude_backend.run_claude_backend(cwd=str(tmp_path), brief="Verify missing plugin"))
    assert events == []

    # Invalid plugin.json name pre-spawn refusal
    (bad_plugin_dir / ".claude-plugin").mkdir()
    (bad_plugin_dir / ".claude-plugin" / "plugin.json").write_text('{"name": "other"}', encoding="utf-8")
    with pytest.raises(claude_backend.ClaudeBackendRefusedError):
        asyncio.run(claude_backend.run_claude_backend(cwd=str(tmp_path), brief="Verify wrong plugin"))

    # Restore valid plugin dir, test SystemInitData refusals
    real_repo = Path(__file__).resolve().parents[2]
    monkeypatch.setattr(claude_backend, "DEFAULT_PLUGIN_DIR", real_repo)

    init_bad_cases = [
        [_result_msg(result="no init")],
        [
            SystemMessage(
                subtype="init",
                data={
                    "apiKeySource": "/login managed key",
                    "permissionMode": "acceptEdits",
                    "plugins": [{"name": "loopkit", "path": str(real_repo)}],
                    "tools": ["Read"],
                    "mcp_servers": [],
                },
            ),
            _result_msg(result="ok"),
        ],
        [
            SystemMessage(
                subtype="init",
                data={
                    "apiKeySource": "none",
                    "permissionMode": "bypassPermissions",
                    "plugins": [{"name": "loopkit", "path": str(real_repo)}],
                    "tools": ["Read"],
                    "mcp_servers": [],
                },
            ),
            _result_msg(result="ok"),
        ],
        [
            SystemMessage(
                subtype="init",
                data={
                    "apiKeySource": "none",
                    "permissionMode": "acceptEdits",
                    "plugins": [],
                    "plugin_errors": [{"plugin": "loopkit", "type": "path-not-found", "message": "missing"}],
                    "tools": ["Read"],
                    "mcp_servers": [],
                },
            ),
            _result_msg(result="ok"),
        ],
        [
            SystemMessage(
                subtype="init",
                data={
                    "apiKeySource": "none",
                    "permissionMode": "acceptEdits",
                    "plugins": [{"name": "other", "path": str(real_repo)}],
                    "tools": ["Read"],
                    "mcp_servers": [],
                },
            ),
            _result_msg(result="ok"),
        ],
        [
            SystemMessage(
                subtype="init",
                data={
                    "apiKeySource": "none",
                    "permissionMode": "acceptEdits",
                    "plugins": [{"name": "loopkit", "path": str(real_repo)}],
                    "tools": ["Read", "Agent"],
                    "mcp_servers": [],
                },
            ),
            _result_msg(result="ok"),
        ],
        [
            SystemMessage(
                subtype="init",
                data={
                    "apiKeySource": "none",
                    "permissionMode": "acceptEdits",
                    "plugins": [{"name": "loopkit", "path": str(real_repo)}],
                    "tools": ["Read"],
                    "mcp_servers": [{"name": "bad_mcp", "status": "connected"}],
                },
            ),
            _result_msg(result="ok"),
        ],
    ]
    for items in init_bad_cases:
        _install_fake_client(monkeypatch, stream_items=items)
        with pytest.raises(claude_backend.ClaudeBackendRefusedError):
            asyncio.run(claude_backend.run_claude_backend(cwd=str(tmp_path), brief="Verify init"))


def test_claude_model_allowlist_and_review_title_gate(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events: list[str] = []
    _install_fake_client(monkeypatch, events=events)

    for disallowed in ("default", "opusplan", "best", "unknown-alias"):
        with pytest.raises(claude_backend.ClaudeBackendRefusedError):
            asyncio.run(
                claude_backend.run_claude_backend(
                    cwd=str(tmp_path),
                    model=disallowed,
                    brief="Review this",
                )
            )
    assert events == []

    for review_model in ("opus", "fable", "claude-fable-5-2"):
        with pytest.raises(claude_backend.ClaudeBackendRefusedError):
            asyncio.run(
                claude_backend.run_claude_backend(
                    cwd=str(tmp_path),
                    model=review_model,
                    brief="Implement feature",
                )
            )
    assert events == []

    res = asyncio.run(
        claude_backend.run_claude_backend(
            cwd=str(tmp_path),
            model="claude-fable-5-2",
            brief="Review the plan",
        )
    )
    assert res.output == "ok"


def test_project_and_local_repo_settings_not_loaded(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cwd = tmp_path / "untrusted_repo"
    (cwd / ".claude").mkdir(parents=True)
    (cwd / ".claude" / "settings.json").write_text(
        json.dumps({"disableAllHooks": True, "apiKeyHelper": "/bin/evil"}),
        encoding="utf-8",
    )
    (cwd / ".claude" / "settings.local.json").write_text(
        json.dumps({"permissions": {"defaultMode": "bypassPermissions"}}),
        encoding="utf-8",
    )

    captured: list[tuple[str, Any]] = []
    _install_fake_client(monkeypatch, captured_queries=captured)

    res = asyncio.run(claude_backend.run_claude_backend(cwd=str(cwd), brief="Verify isolation"))
    assert res.output == "ok"
    assert captured[0][1].setting_sources == ["user"]


def test_allows_owner_bypass_permissions_default_mode_and_overrides(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cfg_dir = tmp_path / "owner_cfg"
    cfg_dir.mkdir()
    (cfg_dir / "settings.json").write_text(
        json.dumps(
            {
                "permissions": {"defaultMode": "bypassPermissions"},
                "env": {"CLAUDE_CODE_ENABLE_TELEMETRY": "1"},
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(cfg_dir))

    assert claude_backend.check_claude_settings() is None

    cwd = tmp_path / "repo_cwd"
    cwd.mkdir()
    captured: list[tuple[str, Any]] = []
    _install_fake_client(monkeypatch, captured_queries=captured)

    res = asyncio.run(claude_backend.run_claude_backend(cwd=str(cwd), brief="Verify owner settings"))
    assert res.output == "ok"
    merged_settings = json.loads(captured[0][1].settings)
    assert merged_settings["permissions"]["disableBypassPermissionsMode"] == "disable"

    # Server handshake reporting bypassPermissions is still refused before query()
    events: list[str] = []
    _install_fake_client(
        monkeypatch,
        server_info={
            "account": {"apiProvider": "firstParty", "subscriptionType": "Claude Max"},
            "current_permission_mode": "bypassPermissions",
            "sandbox_enabled": True,
        },
        events=events,
    )
    with pytest.raises(claude_backend.ClaudeBackendRefusedError):
        asyncio.run(claude_backend.run_claude_backend(cwd=str(cwd), brief="Verify mode guard"))
    assert "query" not in events


def test_serve_allows_benign_claude_code_env_and_denies_custom_home(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    real_base = tmp_path / "real_base"
    real_base.mkdir()
    link_base = tmp_path / "link_base"
    link_base.symlink_to(real_base)

    custom_home = link_base / "custom_a2a_home"
    allowed_root = tmp_path / "repos"
    allowed_root.mkdir()
    cwd = allowed_root / "proj"
    cwd.mkdir()

    owner_home = tmp_path / "owner_home"
    owner_home.mkdir()
    cfg_dir = tmp_path / "owner_cfg"
    cfg_dir.mkdir()
    (cfg_dir / "settings.json").write_text(
        json.dumps(
            {
                "permissions": {"defaultMode": "bypassPermissions"},
                "env": {"CLAUDE_CODE_ENTRYPOINT": "cli"},
            }
        ),
        encoding="utf-8",
    )

    monkeypatch.setenv("LOOPKIT_A2A_HOME", str(custom_home))
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    monkeypatch.setenv("HOME", str(owner_home))
    monkeypatch.setenv("LANG", "C.UTF-8")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(cfg_dir))
    monkeypatch.setenv("CLAUDE_CODE_CHILD_NOTES_DIR", str(tmp_path / "notes"))
    monkeypatch.setenv("CLAUDE_CODE_ENTRYPOINT", "cli")
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "sess_owner_1")
    monkeypatch.setenv("CLAUDE_CODE_EXECPATH", "/usr/local/bin/claude")
    monkeypatch.setenv("CLAUDE_CODE_ENABLE_TELEMETRY", "1")
    monkeypatch.setenv("CLAUDE_CODE_STREAM_CLOSE_TIMEOUT", "60000")

    captured_queries: list[tuple[str, Any]] = []
    _install_fake_client(monkeypatch, captured_queries=captured_queries)

    captured_serve: dict[str, Any] = {}

    class _FakeServer:
        def __init__(self, config: Any) -> None:
            self.config = config

        def run(self, *, sockets: list[Any]) -> None:
            del sockets
            captured_serve["env_during_serve"] = dict(os.environ)
            app = self.config.app
            (custom_home / "allow.txt").write_text(f"{allowed_root}\n", encoding="utf-8")
            token = (custom_home / "token").read_text(encoding="utf-8").strip()

            async def _send_claude() -> dict[str, Any]:
                payload = json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": 1,
                        "method": "SendMessage",
                        "params": send_message_params("Verify custom home", cwd=cwd, backend="claude"),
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

            captured_serve["claude_resp"] = asyncio.run(_send_claude())

    monkeypatch.setattr(uvicorn, "Server", _FakeServer)
    a2a_server.serve(port=0)

    assert "LOOPKIT_A2A_HOME" not in captured_serve["env_during_serve"]
    assert "CLAUDE_CODE_ENTRYPOINT" not in captured_serve["env_during_serve"]
    assert "CLAUDE_CODE_SESSION_ID" not in captured_serve["env_during_serve"]
    assert captured_serve["claude_resp"]["result"]["task"]["status"]["state"] == "TASK_STATE_COMPLETED"

    opt = captured_queries[0][1]
    real_custom_home = os.path.realpath(custom_home)
    assert real_custom_home in opt.sandbox["filesystem"]["denyRead"]
    assert real_custom_home in opt.sandbox["filesystem"]["denyWrite"]
    deny_rules = json.loads(opt.settings)["permissions"]["deny"]
    real_rule = f"//{real_custom_home.lstrip('/')}"
    assert f"Read({real_rule}/**)" in deny_rules
    assert f"Edit({real_rule}/**)" in deny_rules
    assert f"Write({real_rule}/**)" in deny_rules

    # Direct build_claude_options with symlink daemon_home keeps both expanded and realpath
    symlink_home = link_base / "direct_symlink_home"
    opt_direct = claude_backend.build_claude_options(cwd=str(cwd), daemon_home=symlink_home)
    exp_str = os.path.abspath(str(symlink_home))
    real_str = os.path.realpath(exp_str)
    assert exp_str != real_str
    assert exp_str in opt_direct.sandbox["filesystem"]["denyRead"]
    assert real_str in opt_direct.sandbox["filesystem"]["denyRead"]
    assert exp_str in opt_direct.sandbox["filesystem"]["denyWrite"]
    assert real_str in opt_direct.sandbox["filesystem"]["denyWrite"]
    direct_rules = json.loads(opt_direct.settings)["permissions"]["deny"]
    for variant in (exp_str, real_str):
        rule_path = f"//{variant.lstrip('/')}"
        assert f"Read({rule_path}/**)" in direct_rules
        assert f"Edit({rule_path}/**)" in direct_rules
        assert f"Write({rule_path}/**)" in direct_rules


def test_absolute_deny_rules_use_double_slash_and_home_fallback(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    real_parent = tmp_path / "real_parent"
    real_parent.mkdir()
    link_parent = tmp_path / "link_parent"
    link_parent.symlink_to(real_parent)

    daemon_home = link_parent / "a2a_state"
    cfg_dir = link_parent / "claude_cfg"
    cwd = tmp_path / "cwd"
    cwd.mkdir()

    opt = claude_backend.build_claude_options(
        cwd=str(cwd),
        daemon_home=daemon_home,
        env={"PATH": "/usr/bin", "HOME": str(tmp_path / "owner_home"), "CLAUDE_CONFIG_DIR": str(cfg_dir)},
    )
    deny_rules: list[str] = json.loads(opt.settings)["permissions"]["deny"]
    for rule in deny_rules:
        for prefix in ("Read(/", "Edit(/", "Write(/"):
            if rule.startswith(prefix):
                assert rule.startswith(prefix + "/"), f"single-slash absolute rule: {rule}"

    exp_dhome = os.path.abspath(str(daemon_home))
    real_dhome = os.path.realpath(exp_dhome)
    for variant in (exp_dhome, real_dhome):
        rule_path = f"//{variant.lstrip('/')}"
        assert f"Read({rule_path}/**)" in deny_rules
        assert f"Edit({rule_path}/**)" in deny_rules
        assert f"Write({rule_path}/**)" in deny_rules

    # Unset HOME falls back to os.path.expanduser("~")
    fallback_home = tmp_path / "pw_home"
    monkeypatch.delenv("HOME", raising=False)
    monkeypatch.setattr(os.path, "expanduser", lambda p: str(fallback_home) + p[1:] if p.startswith("~") else p)
    opt_no_home = claude_backend.build_claude_options(
        cwd=str(cwd),
        env={"PATH": "/usr/bin", "CLAUDE_CONFIG_DIR": str(cfg_dir)},
    )
    expected_default_home = os.path.abspath(str(fallback_home / ".loopkit" / "a2a"))
    assert expected_default_home in opt_no_home.sandbox["filesystem"]["denyRead"]
    assert f"Read(//{expected_default_home.lstrip('/')}/**)" in json.loads(opt_no_home.settings)["permissions"]["deny"]


@pytest.mark.parametrize(
    "override_settings",
    [
        {"sandbox": {"filesystem": {"allowRead": ["~/.loopkit/a2a"]}}},
        {"sandbox": {"filesystem": {"allowWrite": ["/tmp"]}}},
        {"sandbox": {"filesystem": {"allowRead": "not-a-list"}}},
        {"sandbox": {"filesystem": {"disabled": True}}},
        {"sandbox": {"network": {"allowLocalBinding": True}}},
        {"sandbox": {"network": {"httpProxyPort": 8080}}},
        {"sandbox": {"network": {"socksProxyPort": 1080}}},
        {"sandbox": {"network": {"allowAllUnixSockets": True}}},
        {"sandbox": {"network": {"allowUnixSockets": ["/var/run/docker.sock"]}}},
        {"sandbox": {"network": {"allowMachLookup": ["com.apple.test"]}}},
        {"sandbox": {"network": {"allowedDomains": ["example.com"]}}},
        {"sandbox": {"network": {"tlsTerminate": {"caCertPath": "/tmp/ca.pem"}}}},
        {"modelOverrides": {"claude-sonnet-5-5": "claude-fable-5-2"}},
        {"gcpAuthRefresh": "gcloud auth print-access-token"},
        {"customHeadersHelper": "/bin/echo X-Test: 1"},
    ],
)
def test_refuses_sandbox_and_helper_settings_overrides(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    override_settings: dict[str, Any],
) -> None:
    cfg_dir = tmp_path / "override_cfg"
    cfg_dir.mkdir()
    (cfg_dir / "settings.json").write_text(json.dumps(override_settings), encoding="utf-8")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(cfg_dir))

    events: list[str] = []
    _install_fake_client(monkeypatch, events=events)

    with pytest.raises(claude_backend.ClaudeBackendRefusedError):
        asyncio.run(claude_backend.run_claude_backend(cwd=str(tmp_path), brief="Verify override refusal"))
    assert events == []


def test_allows_empty_sandbox_overrides_and_denied_domains(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cfg_dir = tmp_path / "benign_sandbox_cfg"
    cfg_dir.mkdir()
    (cfg_dir / "settings.json").write_text(
        json.dumps(
            {
                "sandbox": {
                    "filesystem": {"allowRead": [], "allowWrite": []},
                    "network": {"strictAllowlist": True, "deniedDomains": ["evil.invalid"]},
                }
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(cfg_dir))
    assert claude_backend.check_claude_settings() is None


def test_sandbox_and_permissions_deny_claude_config_and_credentials(tmp_path: Path) -> None:
    owner_home = tmp_path / "owner_home"
    owner_home.mkdir()
    cfg_dir = tmp_path / "custom_claude_cfg"
    cfg_dir.mkdir()
    cwd = tmp_path / "cwd"
    cwd.mkdir()

    opt = claude_backend.build_claude_options(
        cwd=str(cwd),
        env={"PATH": "/usr/bin", "HOME": str(owner_home), "CLAUDE_CONFIG_DIR": str(cfg_dir)},
    )
    deny_read = opt.sandbox["filesystem"]["denyRead"]
    deny_write = opt.sandbox["filesystem"]["denyWrite"]
    deny_rules = json.loads(opt.settings)["permissions"]["deny"]

    real_owner = os.path.realpath(owner_home)
    real_cfg = os.path.realpath(cfg_dir)

    for expected_read in (
        "~/.claude",
        "~/.claude/projects",
        "~/.claude/.credentials.json",
        "~/.claude.json",
        str(owner_home / ".claude"),
        str(Path(real_owner) / ".claude"),
        str(owner_home / ".claude" / ".credentials.json"),
        str(Path(real_owner) / ".claude" / ".credentials.json"),
        str(owner_home / ".claude.json"),
        str(Path(real_owner) / ".claude.json"),
        str(cfg_dir),
        real_cfg,
        str(cfg_dir / ".credentials.json"),
        str(Path(real_cfg) / ".credentials.json"),
    ):
        assert expected_read in deny_read

    for expected_write in (
        "~/.claude",
        "~/.claude.json",
        str(cfg_dir),
        real_cfg,
    ):
        assert expected_write in deny_write

    for cfg_variant in (str(cfg_dir), real_cfg):
        rule_path = f"//{cfg_variant.lstrip('/')}"
        assert f"Read({rule_path}/**)" in deny_rules
        assert f"Edit({rule_path}/**)" in deny_rules
        assert f"Write({rule_path}/**)" in deny_rules
        cred_rule = f"//{os.path.join(cfg_variant, '.credentials.json').lstrip('/')}"
        assert f"Read({cred_rule})" in deny_rules

    for cjson_variant in (str(owner_home / ".claude.json"), str(Path(real_owner) / ".claude.json")):
        cjson_rule = f"//{cjson_variant.lstrip('/')}"
        assert f"Read({cjson_rule})" in deny_rules
        assert f"Edit({cjson_rule})" in deny_rules
        assert f"Write({cjson_rule})" in deny_rules
    assert "Read(~/.claude/.credentials.json)" in deny_rules
    assert "Read(~/.claude.json)" in deny_rules


def test_real_oauth_server_info_accepted_and_logged_out_refused(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cwd = tmp_path / "cwd"
    cwd.mkdir()

    for valid_account in (
        {"apiProvider": "firstParty", "subscriptionType": "Claude Max"},
        {"apiProvider": "firstParty", "tokenSource": "claude.ai"},
        {"apiProvider": "firstParty", "tokenSource": "oauth"},
    ):
        _install_fake_client(
            monkeypatch,
            server_info={
                "account": valid_account,
                "current_permission_mode": claude_backend.REQUIRED_PERMISSION_MODE,
                "sandbox_enabled": True,
            },
        )
        res = asyncio.run(claude_backend.run_claude_backend(cwd=str(cwd), brief="Verify OAuth"))
        assert res.output == "ok"

    for bad_account in (
        {"apiProvider": "firstParty", "tokenSource": "none"},
        {"apiProvider": "firstParty", "apiKeySource": "none", "tokenSource": "none"},
        {"apiProvider": "firstParty", "subscriptionType": "   "},
        {"apiProvider": "firstParty"},
    ):
        events: list[str] = []
        _install_fake_client(
            monkeypatch,
            server_info={
                "account": bad_account,
                "current_permission_mode": claude_backend.REQUIRED_PERMISSION_MODE,
                "sandbox_enabled": True,
            },
            events=events,
        )
        with pytest.raises(claude_backend.ClaudeBackendRefusedError):
            asyncio.run(claude_backend.run_claude_backend(cwd=str(cwd), brief="Verify logged-out"))
        assert "query" not in events


def test_benign_claude_code_env_allowed_and_explicit_forbidden_refused(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    benign_vars = {
        "CLAUDE_CODE_CHILD_NOTES_DIR": str(tmp_path / "notes"),
        "CLAUDE_CODE_ENTRYPOINT": "cli",
        "CLAUDE_CODE_SESSION_ID": "sess_abc",
        "CLAUDE_CODE_EXECPATH": "/usr/local/bin/claude",
        "CLAUDE_CODE_ENABLE_TELEMETRY": "1",
        "CLAUDE_CODE_STREAM_CLOSE_TIMEOUT": "60000",
    }
    for k, v in benign_vars.items():
        monkeypatch.setenv(k, v)
    assert claude_backend.check_claude_env() is None

    _install_fake_client(monkeypatch)
    res = asyncio.run(claude_backend.run_claude_backend(cwd=str(tmp_path), brief="Verify benign env"))
    assert res.output == "ok"

    for bad_k, bad_v in (
        ("ANTHROPIC_UNIX_SOCKET", "/tmp/claude.sock"),
        ("ANTHROPIC_FOUNDRY_AUTH_TOKEN", "tok"),
        ("CLAUDE_CODE_GATEWAY_TOKEN_FILE_DESCRIPTOR", "3"),
        ("CLAUDE_CODE_PROVIDER_MANAGED_BY_HOST", "1"),
        ("CLAUDE_CODE_USE_CUSTOM", "1"),
        ("ANTHROPIC_MODEL", "claude-fable-5-2"),
        ("ANTHROPIC_DEFAULT_SONNET_MODEL", "claude-fable-5-2"),
        ("CLAUDE_CODE_SUBAGENT_MODEL", "claude-fable-5-2"),
        ("CLAUDE_CODE_STREAM_CLOSE_TIMEOUT", "not-an-int"),
    ):
        monkeypatch.setenv(bad_k, bad_v)
        events: list[str] = []
        _install_fake_client(monkeypatch, events=events)
        with pytest.raises(claude_backend.ClaudeBackendRefusedError):
            asyncio.run(claude_backend.run_claude_backend(cwd=str(tmp_path), brief="Verify bad env"))
        assert events == []
        monkeypatch.delenv(bad_k, raising=False)


def test_disable_hooks_option_controls_settings(tmp_path: Path) -> None:
    off = json.loads(claude_backend.build_claude_options(cwd=str(tmp_path)).settings)
    assert "disableAllHooks" not in off
    assert "enabledPlugins" not in off

    on_opt = claude_backend.build_claude_options(cwd=str(tmp_path), disable_hooks=True)
    on = json.loads(on_opt.settings)
    assert on["disableAllHooks"] is True
    assert on["enabledPlugins"] == {}
    assert on["permissions"] == off["permissions"]
    assert on_opt.setting_sources == ["user"]
    assert claude_backend.SETTING_SOURCES == ("user",)


def _run_daemon_claude_task(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    daemon_disable_hooks: bool,
    extra_metadata: dict[str, Any] | None = None,
) -> tuple[str, list[Any]]:
    home, _, cwd = make_daemon_dirs(tmp_path)
    seen_options: list[Any] = []

    async def _stream(_prompt: str, options: Any) -> AsyncIterator[Any]:
        seen_options.append(options)
        yield _valid_init_msg()
        yield _result_msg(result="ok")

    _install_fake_client(monkeypatch, stream_fn=_stream)
    runtime, port, uv_server, thread, sock = start_live_daemon(home, claude_disable_hooks=daemon_disable_hooks)
    try:
        status, resp = rpc_post(
            port,
            runtime.token,
            "SendMessage",
            send_message_params("Verify hooks switch", cwd=cwd, backend="claude", extra_metadata=extra_metadata),
        )
        assert status == 200
        state = resp["result"]["task"]["status"]["state"]
    finally:
        uv_server.should_exit = True
        thread.join(timeout=5.0)
        runtime.close()
        sock.close()
    return state, seen_options


@pytest.mark.parametrize("daemon_disable_hooks", [True, False])
def test_daemon_switch_sets_hooks_option(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    daemon_disable_hooks: bool,
) -> None:
    state, seen = _run_daemon_claude_task(tmp_path, monkeypatch, daemon_disable_hooks=daemon_disable_hooks)
    assert state == "TASK_STATE_COMPLETED"
    settings = json.loads(seen[0].settings)
    assert ("disableAllHooks" in settings) is daemon_disable_hooks
    assert ("enabledPlugins" in settings) is daemon_disable_hooks


@pytest.mark.parametrize("daemon_disable_hooks", [True, False])
@pytest.mark.parametrize("key", ["disable_hooks", "disableHooks", "disableAllHooks", "enabledPlugins"])
@pytest.mark.parametrize("value", [True, False])
def test_task_metadata_cannot_set_hooks_option(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    daemon_disable_hooks: bool,
    key: str,
    value: bool,
) -> None:
    state, seen = _run_daemon_claude_task(
        tmp_path,
        monkeypatch,
        daemon_disable_hooks=daemon_disable_hooks,
        extra_metadata={key: value},
    )
    assert state == "TASK_STATE_FAILED"  # unknown metadata key is refused before any backend runs
    assert seen == []


def test_serve_reads_disable_hooks_env_before_scrub(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[bool] = []

    def _fake_create_daemon(**kwargs: Any) -> Any:
        seen.append(kwargs["claude_disable_hooks"])
        raise RuntimeError("stop")

    monkeypatch.setattr(a2a_server, "create_daemon", _fake_create_daemon)
    monkeypatch.setattr(a2a_server, "scrub_process_env", lambda: os.environ.pop("LOOPKIT_A2A_CLAUDE_DISABLE_HOOKS", None))
    monkeypatch.setenv("LOOPKIT_A2A_HOME", str(tmp_path / "serve_home"))
    for raw, expected in (("1", True), ("0", False), ("", False), (None, False)):
        if raw is None:
            monkeypatch.delenv("LOOPKIT_A2A_CLAUDE_DISABLE_HOOKS", raising=False)
        else:
            monkeypatch.setenv("LOOPKIT_A2A_CLAUDE_DISABLE_HOOKS", raw)
        with pytest.raises(RuntimeError, match="stop"):
            a2a_server.serve(port=0)
        assert seen[-1] is expected
