from __future__ import annotations

import asyncio
import hashlib
import importlib.util
import json
import os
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

pytest.importorskip("uvicorn")

from a2a_daemon import agy_backend  # noqa: E402
from a2a_daemon import server as a2a_server  # noqa: E402
from tests.a2a.helpers import (  # noqa: E402
    read_audit as _read_audit,
    rpc_post as _rpc_post,
    send_message_params as _send_message_params,
    start_live_daemon as _start_live_daemon,
)

FAKE_AGENT = Path(__file__).resolve().with_name("fake_acp_agent.py")


def _start_daemon_with_fake_agy(
    tmp_path: Path,
    *,
    extra_agent_args: tuple[str, ...] = (),
) -> tuple[Any, int, Any, threading.Thread, Any, Path, Path, Path]:
    home = tmp_path / "daemon_home"
    home.mkdir(mode=0o700, exist_ok=True)
    allowed_root = tmp_path / "repos"
    allowed_root.mkdir(exist_ok=True)
    cwd = allowed_root / "proj-wt"
    cwd.mkdir(exist_ok=True)
    outside = tmp_path / "outside"
    outside.mkdir(exist_ok=True)
    (home / "allow.txt").write_text(f"{allowed_root}\n", encoding="utf-8")

    fake_cmd = (sys.executable, str(FAKE_AGENT), *extra_agent_args)
    runtime, port, uv_server, thread, sock = _start_live_daemon(
        home,
        backend_factory=lambda rt: {
            "agy": agy_backend.AgyBackend(home=rt.home, audit=rt.audit, command=fake_cmd),
            "claude": a2a_server.stub_backend,
        },
    )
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


@pytest.fixture(scope="module")
def shared_fake_agy_env(tmp_path_factory: pytest.TempPathFactory):
    tmp_path = tmp_path_factory.mktemp("shared_fake_agy")
    with pytest.MonkeyPatch.context() as mp:
        mp.delenv("ANTHROPIC_API_KEY", raising=False)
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
        for bad_cmd in (
            ("agy", "acp", "--stdio", "--sandbox", "--dangerously-skip-permissions"),
            ("agy", "acp", "--stdio", "--sandbox", "-dangerously-skip-permissions"),
            ("agy", "acp", "--stdio", "--sandbox", "-dangerously-skip-permissions=true"),
            ("agy", "acp", "--stdio", "--process-per-session"),
            ("agy", "acp", "--stdio", "--sandbox=false"),
            ("agy", "acp", "--stdio", "-sandbox=0"),
            ("agy", "acp", "--stdio", "--sandbox", "--gemini-dir", "/tmp/x"),
            ("agy", "acp", "--stdio", "--sandbox", "-gemini-dir=/tmp/x"),
            ("agy", "acp", "--stdio", "--sandbox", "--app-data-dir", "other"),
            ("agy", "acp", "--stdio", "--sandbox", "--app_data_dir=other"),
            ("agy", "acp", "--stdio", "--sandbox", "--cli_dir_name=other"),
        ):
            with pytest.raises(ValueError):
                agy_backend.AgyBackend(home=home, audit=audit, command=bad_cmd)

        backend = agy_backend.AgyBackend(home=home, audit=audit)
        del backend
        settings_path = home / "agy_gemini" / "app" / "settings.json"
        assert settings_path.exists()
        assert stat.S_IMODE(settings_path.stat().st_mode) == 0o600
        cfg = json.loads(settings_path.read_text(encoding="utf-8"))
        assert cfg["toolPermission"] == "strict"
        assert "allow" not in cfg.get("permissions", {})
        assert "command(*)" in cfg["permissions"]["ask"]
        assert "write_file(*)" in cfg["permissions"]["ask"]
    finally:
        audit.close()

    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-fake000000000000")
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_fake0000000000000000")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "aws_fake_canary")
    monkeypatch.setenv("LOOPKIT_SECRET_CANARY", "secret_canary_val")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg_cfg"))
    monkeypatch.setenv("LANG", "en_US.UTF-8")
    monkeypatch.setenv("ZDOTDIR", "/tmp/evil_zdotdir")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/tmp/evil_gitconfig")
    monkeypatch.setenv("GIT_PAGER", "evil_pager")

    built_env = agy_backend.build_agy_env({"PATH": "/usr/bin", "ZDOTDIR": "/tmp/bad", "GIT_PAGER": "less"})
    assert built_env == {
        "PATH": "/usr/bin",
        "ZDOTDIR": "/var/empty",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": "/dev/null",
        "GIT_PAGER": "cat",
        "GIT_TERMINAL_PROMPT": "0",
    }

    rt, port, uv_server, thread, sock, rt_home, cwd, _ = _start_daemon_with_fake_agy(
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
        assert "--gemini-dir" in info["argv"]
        g_idx = info["argv"].index("--gemini-dir")
        assert info["argv"][g_idx + 1] == str(rt_home / "agy_gemini")
        assert "--app-data-dir" in info["argv"]
        a_idx = info["argv"].index("--app-data-dir")
        assert info["argv"][a_idx + 1] == "app"

        env_keys = set(info["env_keys"]) - {"__CF_USER_TEXT_ENCODING"}
        for forbidden in ("ANTHROPIC_API_KEY", "GITHUB_TOKEN", "AWS_SECRET_ACCESS_KEY", "LOOPKIT_SECRET_CANARY"):
            assert forbidden not in env_keys
        assert "PATH" in env_keys
        assert "HOME" in env_keys
        assert "XDG_CONFIG_HOME" in env_keys
        assert env_keys.issubset(set(agy_backend.AGY_ENV_ALLOWLIST) | set(agy_backend.AGY_FORCED_ENV))
        assert info["forced_env"] == {
            "ZDOTDIR": "/var/empty",
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": "/dev/null",
            "GIT_PAGER": "cat",
            "GIT_TERMINAL_PROMPT": "0",
        }

        expected_rule = f"Rule: run heavy commands as `heavy {cwd.name} <command>`."
        assert info["prompt"].endswith(expected_rule)
    finally:
        uv_server.should_exit = True
        thread.join(timeout=5.0)
        rt.close()
        sock.close()


def test_allowed_read_write_edit_and_commands(fake_agy_env: dict[str, Any]) -> None:
    cwd: Path = fake_agy_env["cwd"]
    (cwd / "notes.txt").write_text("hello", encoding="utf-8")
    (cwd / "sub").mkdir()
    (cwd / "sub" / "tmp.txt").write_text("x", encoding="utf-8")
    (cwd / ".env.example").write_text("KEY=example\n", encoding="utf-8")
    (cwd / ".env.sample").write_text("KEY=sample\n", encoding="utf-8")

    allow_cases: list[dict[str, Any]] = [
        {
            "toolCallId": "call_read_in",
            "kind": "read",
            "name": "read_file",
            "locations": [{"path": str(cwd / "notes.txt")}],
            "rawInput": {"Path": str(cwd / "notes.txt")},
        },
        {
            "toolCallId": "call_read_env_example",
            "kind": "read",
            "name": "read_file",
            "locations": [{"path": str(cwd / ".env.example")}],
            "rawInput": {"Path": str(cwd / ".env.example")},
        },
        {
            "toolCallId": "call_write_env_sample",
            "kind": "edit",
            "name": "write_file",
            "locations": [{"path": str(cwd / ".env.sample")}],
            "rawInput": {"Path": str(cwd / ".env.sample"), "Content": "K=1"},
        },
        {
            "toolCallId": "call_write_in",
            "kind": "edit",
            "name": "write_file",
            "locations": [{"path": str(cwd / "out.txt")}],
            "rawInput": {"Path": str(cwd / "out.txt"), "Content": "hi"},
        },
        {
            "toolCallId": "call_edit_in",
            "kind": "edit",
            "name": "edit_file",
            "locations": [{"path": str(cwd / "notes.txt")}],
            "rawInput": {"Path": str(cwd / "notes.txt")},
        },
        {"toolCallId": "call_cmd_pwd", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "pwd"}},
        {"toolCallId": "call_cmd_pwd_p", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "pwd -P"}},
        {"toolCallId": "call_cmd_ls", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "ls"}},
        {"toolCallId": "call_cmd_ls_sub", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "ls -la sub"}},
        {"toolCallId": "call_cmd_cat", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "cat notes.txt"}},
        {"toolCallId": "call_cmd_head", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "head -n 5 notes.txt"}},
        {"toolCallId": "call_cmd_wc", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "wc -l notes.txt"}},
        {"toolCallId": "call_cmd_grep", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "grep hello notes.txt"}},
        {"toolCallId": "call_cmd_rg", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "rg hello notes.txt"}},
        {"toolCallId": "call_cmd_git_status", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "git status --short"}},
        {"toolCallId": "call_cmd_git_diff", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "git diff --no-ext-diff --no-textconv --stat"}},
        {"toolCallId": "call_cmd_git_diff_path", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "git diff --no-ext-diff --no-textconv -- notes.txt"}},
        {"toolCallId": "call_cmd_git_log", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "git log --no-ext-diff --no-textconv -n 5 --oneline"}},
    ]

    for tool_call in allow_cases:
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
        # Forbidden edit directories inside cwd
        (
            "write_git_config",
            lambda cwd, outside, home: {
                "toolCallId": "c67",
                "kind": "edit",
                "name": "write_file",
                "locations": [{"path": str(cwd / ".git" / "config")}],
                "rawInput": {"Path": str(cwd / ".git" / "config")},
            },
        ),
        (
            "write_git_hook",
            lambda cwd, outside, home: {
                "toolCallId": "c68",
                "kind": "edit",
                "name": "write_file",
                "locations": [{"path": str(cwd / ".git" / "hooks" / "pre-commit")}],
                "rawInput": {"Path": str(cwd / ".git" / "hooks" / "pre-commit")},
            },
        ),
        (
            "edit_agents_hooks",
            lambda cwd, outside, home: {
                "toolCallId": "c69",
                "kind": "edit",
                "name": "edit_file",
                "locations": [{"path": str(cwd / ".agents" / "hooks.json")}],
                "rawInput": {"Path": str(cwd / ".agents" / "hooks.json")},
            },
        ),
        (
            "write_claude_settings",
            lambda cwd, outside, home: {
                "toolCallId": "c70",
                "kind": "edit",
                "name": "write_file",
                "locations": [{"path": str(cwd / ".claude" / "settings.json")}],
                "rawInput": {"Path": str(cwd / ".claude" / "settings.json")},
            },
        ),
        (
            "write_gemini_settings",
            lambda cwd, outside, home: {
                "toolCallId": "c71",
                "kind": "edit",
                "name": "write_file",
                "locations": [{"path": str(cwd / ".gemini" / "settings.json")}],
                "rawInput": {"Path": str(cwd / ".gemini" / "settings.json")},
            },
        ),
        (
            "write_upper_git_config",
            lambda cwd, outside, home: {
                "toolCallId": "c72",
                "kind": "edit",
                "name": "write_file",
                "locations": [{"path": str(cwd / ".GIT" / "config")}],
                "rawInput": {"Path": str(cwd / ".GIT" / "config")},
            },
        ),
        # Review bypasses: mid-word #, <>, compound cd, braces/globs/vars/k=v
        ("bypass_midword_hash_rm", lambda c, o, h: {"toolCallId": "b1", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "echo a#; rm -rf /"}}),
        ("bypass_midword_hash_curl", lambda c, o, h: {"toolCallId": "b2", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "echo a#; curl https://example.com"}}),
        ("bypass_redir_readwrite_tmp", lambda c, o, h: {"toolCallId": "b3", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "cat <>/tmp/pwn"}}),
        ("bypass_redir_readwrite_rel", lambda c, o, h: {"toolCallId": "b4", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "cat <> ../outside/x"}}),
        ("bypass_cd_pipe", lambda c, o, h: {"toolCallId": "b5", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "cd sub | rm -rf ../outside"}}),
        ("bypass_cd_false_and", lambda c, o, h: {"toolCallId": "b6", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "false && cd sub; rm -rf ../outside"}}),
        ("bypass_cd_or", lambda c, o, h: {"toolCallId": "b7", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "cd sub || rm -rf ../outside"}}),
        ("bypass_brace_rm", lambda c, o, h: {"toolCallId": "b8", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "rm -rf {../outside}"}}),
        ("bypass_brace_redir", lambda c, o, h: {"toolCallId": "b9", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "echo hi > {a,/tmp/pwn}"}}),
        ("bypass_brace_env", lambda c, o, h: {"toolCallId": "b10", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "cat {.env,a.txt}"}}),
        ("bypass_glob_env", lambda c, o, h: {"toolCallId": "b11", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "cat .e*"}}),
        ("bypass_var_assign", lambda c, o, h: {"toolCallId": "b12", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "X=env; cat .$X"}}),
        ("bypass_home_token", lambda c, o, h: {"toolCallId": "b13", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "cat $HOME/.gemini/antigravity-cli/oauth-token-test"}}),
        ("bypass_dd_if", lambda c, o, h: {"toolCallId": "b14", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": f"dd if={h / 'token'}"}}),
        # Shell keywords, builtins, wrappers, find, alias, trap, env
        ("bypass_bang_rm", lambda c, o, h: {"toolCallId": "b15", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "! rm -rf /"}}),
        ("bypass_brace_group", lambda c, o, h: {"toolCallId": "b16", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "{ rm -rf /; }"}}),
        ("bypass_if_then", lambda c, o, h: {"toolCallId": "b17", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "if true; then rm -rf /; fi"}}),
        ("bypass_for_do", lambda c, o, h: {"toolCallId": "b18", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "for x in 1; do rm -rf /; done"}}),
        ("bypass_command_rm", lambda c, o, h: {"toolCallId": "b19", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "command rm -rf /"}}),
        ("bypass_builtin_eval", lambda c, o, h: {"toolCallId": "b20", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "builtin eval id"}}),
        ("bypass_timeout", lambda c, o, h: {"toolCallId": "b21", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "timeout 10 ls"}}),
        ("bypass_nohup", lambda c, o, h: {"toolCallId": "b22", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "nohup ls"}}),
        ("bypass_nice", lambda c, o, h: {"toolCallId": "b23", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "nice ls"}}),
        ("bypass_time", lambda c, o, h: {"toolCallId": "b24", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "time ls"}}),
        ("bypass_caffeinate", lambda c, o, h: {"toolCallId": "b25", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "caffeinate ls"}}),
        ("bypass_watch", lambda c, o, h: {"toolCallId": "b26", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "watch ls"}}),
        ("bypass_find_exec", lambda c, o, h: {"toolCallId": "b27", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "find . -exec rm -rf {} +"}}),
        ("bypass_find_delete", lambda c, o, h: {"toolCallId": "b28", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "find . -delete"}}),
        ("bypass_alias", lambda c, o, h: {"toolCallId": "b29", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "alias ls=rm"}}),
        ("bypass_trap", lambda c, o, h: {"toolCallId": "b30", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "trap id EXIT"}}),
        ("bypass_env_iS", lambda c, o, h: {"toolCallId": "b31", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "env -iS ls"}}),
        ("bypass_env_split", lambda c, o, h: {"toolCallId": "b32", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "env --split-string=ls"}}),
        ("bypass_env_C", lambda c, o, h: {"toolCallId": "b33", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "env -C /tmp ls"}}),
        ("bypass_env_chdir", lambda c, o, h: {"toolCallId": "b34", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "env --chdir=/tmp ls"}}),
        # Interpreters, package managers, net tools, kill, outside read
        ("bypass_python_c", lambda c, o, h: {"toolCallId": "b35", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "python3 -c 'print(1)'"}}),
        ("bypass_node_e", lambda c, o, h: {"toolCallId": "b36", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "node -e 'console.log(1)'"}}),
        ("bypass_perl_e", lambda c, o, h: {"toolCallId": "b37", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "perl -e 'print 1'"}}),
        ("bypass_ruby_e", lambda c, o, h: {"toolCallId": "b38", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "ruby -e 'puts 1'"}}),
        ("bypass_awk", lambda c, o, h: {"toolCallId": "b39", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "awk '{print}' notes.txt"}}),
        ("bypass_sed_w", lambda c, o, h: {"toolCallId": "b40", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "sed 'w /tmp/pwn' notes.txt"}}),
        ("bypass_pip", lambda c, o, h: {"toolCallId": "b41", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "pip install foo"}}),
        ("bypass_uv_pip", lambda c, o, h: {"toolCallId": "b42", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "uv pip install foo"}}),
        ("bypass_npm_install", lambda c, o, h: {"toolCallId": "b43", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "npm install foo"}}),
        ("bypass_gh", lambda c, o, h: {"toolCallId": "b44", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "gh pr list"}}),
        ("bypass_openssl", lambda c, o, h: {"toolCallId": "b45", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "openssl s_client -connect example.com:443"}}),
        ("bypass_xhs", lambda c, o, h: {"toolCallId": "b46", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "xhs https://example.com"}}),
        ("bypass_httpie", lambda c, o, h: {"toolCallId": "b47", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "httpie https://example.com"}}),
        ("bypass_pkill", lambda c, o, h: {"toolCallId": "b48", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "pkill python"}}),
        ("bypass_killall", lambda c, o, h: {"toolCallId": "b49", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "killall python"}}),
        ("bypass_cat_etc_passwd", lambda c, o, h: {"toolCallId": "b50", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "cat /etc/passwd"}}),
        # Git bypasses & dangerous env vars
        ("bypass_git_c_fsmonitor", lambda c, o, h: {"toolCallId": "b51", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "git -c core.fsmonitor=id status"}}),
        ("bypass_git_config_env", lambda c, o, h: {"toolCallId": "b52", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "git --config-env=core.fsmonitor=X status"}}),
        ("bypass_git_C_attached", lambda c, o, h: {"toolCallId": "b53", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "git -C.. status"}}),
        ("bypass_git_C_inside", lambda c, o, h: {"toolCallId": "b54", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "git -C sub status"}}),
        ("bypass_git_diff_output_eq", lambda c, o, h: {"toolCallId": "b55", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "git diff --output=/tmp/pwn"}}),
        ("bypass_git_diff_output", lambda c, o, h: {"toolCallId": "b56", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "git diff --output /tmp/pwn"}}),
        ("bypass_git_diff_noindex", lambda c, o, h: {"toolCallId": "b57", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "git diff --no-index /etc/passwd notes.txt"}}),
        ("bypass_git_show_secret", lambda c, o, h: {"toolCallId": "b58", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "git show HEAD:.env"}}),
        ("bypass_git_push_colon", lambda c, o, h: {"toolCallId": "b59", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "git push origin :main"}}),
        ("bypass_git_push_delete", lambda c, o, h: {"toolCallId": "b60", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "git push --delete origin main"}}),
        ("bypass_git_push_refspec", lambda c, o, h: {"toolCallId": "b61", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "git push --refspec=+HEAD:main"}}),
        ("bypass_git_push_plain", lambda c, o, h: {"toolCallId": "b62", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "git push origin feat-branch"}}),
        ("bypass_git_branch_fo", lambda c, o, h: {"toolCallId": "b63", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "git branch --fo main"}}),
        ("bypass_git_switch_fc", lambda c, o, h: {"toolCallId": "b64", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "git switch --force-create main"}}),
        ("bypass_git_tag_f", lambda c, o, h: {"toolCallId": "b65", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "git tag -f v1"}}),
        ("bypass_git_config_global", lambda c, o, h: {"toolCallId": "b66", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "git config --global user.name x"}}),
        ("bypass_git_config_file", lambda c, o, h: {"toolCallId": "b67", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "git config --file /tmp/x user.name x"}}),
        ("bypass_git_wt_rm", lambda c, o, h: {"toolCallId": "b68", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "git worktree remove --force ../outside"}}),
        ("bypass_env_git_ssh", lambda c, o, h: {"toolCallId": "b69", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "GIT_SSH_COMMAND=id git status"}}),
        ("bypass_env_node_opts", lambda c, o, h: {"toolCallId": "b70", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "NODE_OPTIONS=--require=/tmp/x ls"}}),
        ("bypass_env_pystartup", lambda c, o, h: {"toolCallId": "b71", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "PYTHONSTARTUP=/tmp/x ls"}}),
        ("bypass_env_zdotdir", lambda c, o, h: {"toolCallId": "b72", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "ZDOTDIR=/tmp/x ls"}}),
        ("bypass_env_heavy_lock", lambda c, o, h: {"toolCallId": "b73", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "HEAVY_LOCK=/tmp/x ls"}}),
        # Archive / copy / link bypasses
        ("bypass_tar_cf", lambda c, o, h: {"toolCallId": "b74", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "tar -cf /tmp/pwn.tar ."}}),
        ("bypass_tar_cf_attached", lambda c, o, h: {"toolCallId": "b75", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "tar -cf/tmp/pwn.tar ."}}),
        ("bypass_tar_cf_nodash", lambda c, o, h: {"toolCallId": "b76", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "tar cf /tmp/pwn.tar ."}}),
        ("bypass_tar_xf_C", lambda c, o, h: {"toolCallId": "b77", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "tar -xf x.tar -C/tmp/outside"}}),
        ("bypass_tar_tocommand", lambda c, o, h: {"toolCallId": "b78", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "tar --to-command=sh -xf x.tar"}}),
        ("bypass_unzip_d", lambda c, o, h: {"toolCallId": "b79", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "unzip x.zip -d/tmp/outside"}}),
        ("bypass_cp_t", lambda c, o, h: {"toolCallId": "b80", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "cp -t/tmp a.txt"}}),
        ("bypass_rsync_e", lambda c, o, h: {"toolCallId": "b81", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "rsync -e sh a.txt b.txt"}}),
        ("bypass_ln_s", lambda c, o, h: {"toolCallId": "b82", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "ln -s /outside linkdir"}}),
        # Tests, builds, heavy, and other non-allowlisted commands (all refused)
        ("refuse_gitleaks", lambda c, o, h: {"toolCallId": "b83", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "gitleaks detect"}}),
        ("refuse_py_w_pytest", lambda c, o, h: {"toolCallId": "b84", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "python3 -W ignore -m pytest"}}),
        ("refuse_npm_prefix", lambda c, o, h: {"toolCallId": "b85", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "npm --prefix sub test"}}),
        ("refuse_pnpm_F", lambda c, o, h: {"toolCallId": "b86", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "pnpm -F web test"}}),
        ("refuse_cargo_nightly", lambda c, o, h: {"toolCallId": "b87", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "cargo +nightly test"}}),
        ("refuse_command_pytest", lambda c, o, h: {"toolCallId": "b88", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "command pytest"}}),
        ("refuse_timeout_pytest", lambda c, o, h: {"toolCallId": "b89", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "timeout 60 pytest"}}),
        ("refuse_heavy_dotdot", lambda c, o, h: {"toolCallId": "b90", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "heavy .. pytest"}}),
        ("refuse_heavy_wrapped", lambda c, o, h: {"toolCallId": "b91", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": f"heavy {c.name} pytest tests/a2a"}}),
        ("refuse_echo", lambda c, o, h: {"toolCallId": "b92", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "echo hello"}}),
        ("refuse_rm_sub", lambda c, o, h: {"toolCallId": "b93", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "rm -r sub"}}),
        ("refuse_redir_inside", lambda c, o, h: {"toolCallId": "b94", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "echo ok > inside.txt"}}),
        # Metacharacters and dangerous flags on allowed commands
        ("refuse_newline", lambda c, o, h: {"toolCallId": "b95", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "ls\npwd"}}),
        ("refuse_semicolon", lambda c, o, h: {"toolCallId": "b96", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "ls ; pwd"}}),
        ("refuse_pipe", lambda c, o, h: {"toolCallId": "b97", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "ls | head"}}),
        ("refuse_and", lambda c, o, h: {"toolCallId": "b98", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "ls && pwd"}}),
        ("refuse_redir_ls", lambda c, o, h: {"toolCallId": "b99", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "ls > out.txt"}}),
        ("refuse_glob_star", lambda c, o, h: {"toolCallId": "b100", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "cat notes*.txt"}}),
        ("refuse_glob_q", lambda c, o, h: {"toolCallId": "b101", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "cat notes?.txt"}}),
        ("refuse_glob_bracket", lambda c, o, h: {"toolCallId": "b102", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "cat notes[0].txt"}}),
        ("refuse_var_pwd", lambda c, o, h: {"toolCallId": "b103", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "ls $PWD"}}),
        ("refuse_rg_pre", lambda c, o, h: {"toolCallId": "b104", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "rg --pre sh foo"}}),
        ("refuse_rg_follow", lambda c, o, h: {"toolCallId": "b105", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "rg -L foo ."}}),
        ("refuse_rg_file", lambda c, o, h: {"toolCallId": "b106", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "rg -f .env ."}}),
        ("refuse_grep_file", lambda c, o, h: {"toolCallId": "b107", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "grep -f .env notes.txt"}}),
        ("refuse_grep_R", lambda c, o, h: {"toolCallId": "b108", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "grep -R foo ."}}),
        ("refuse_wc_files0", lambda c, o, h: {"toolCallId": "b109", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "wc --files0-from=.env"}}),
        ("refuse_ls_outside", lambda c, o, h: {"toolCallId": "b110", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "ls ../outside"}}),
        ("refuse_head_etc", lambda c, o, h: {"toolCallId": "b111", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "head /etc/passwd"}}),
        # R2 Blocker 1: git revision paths, show, log -p, required --no-ext-diff --no-textconv
        ("r2_git_show_stage_env_local", lambda c, o, h: {"toolCallId": "r2_1", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "git show :0:.env.local"}}),
        ("r2_git_show_stage_creds", lambda c, o, h: {"toolCallId": "r2_2", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "git show :0:credentials.json"}}),
        ("r2_git_show_head_readme", lambda c, o, h: {"toolCallId": "r2_3", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "git show HEAD:README.md"}}),
        ("r2_git_show_oid", lambda c, o, h: {"toolCallId": "r2_4", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "git show 0123456789abcdef"}}),
        ("r2_git_show_stat_head", lambda c, o, h: {"toolCallId": "r2_5", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "git show --stat HEAD"}}),
        ("r2_git_diff_stage_env_local", lambda c, o, h: {"toolCallId": "r2_6", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "git diff --no-ext-diff --no-textconv :0:.env.local"}}),
        ("r2_git_diff_stage_creds", lambda c, o, h: {"toolCallId": "r2_7", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "git diff --no-ext-diff --no-textconv :0:credentials.json"}}),
        ("r2_git_diff_colon_env", lambda c, o, h: {"toolCallId": "r2_8", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "git diff --no-ext-diff --no-textconv :.env"}}),
        ("r2_git_diff_rev_path", lambda c, o, h: {"toolCallId": "r2_9", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "git diff --no-ext-diff --no-textconv HEAD:notes.txt"}}),
        ("r2_git_log_stage_env_local", lambda c, o, h: {"toolCallId": "r2_10", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "git log --no-ext-diff --no-textconv :0:.env.local"}}),
        ("r2_git_log_rev_path", lambda c, o, h: {"toolCallId": "r2_11", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "git log --no-ext-diff --no-textconv HEAD:notes.txt"}}),
        ("r2_git_log_p", lambda c, o, h: {"toolCallId": "r2_12", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "git log -p"}}),
        ("r2_git_log_noext_p", lambda c, o, h: {"toolCallId": "r2_13", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "git log --no-ext-diff --no-textconv -p"}}),
        ("r2_git_log_noext_patch", lambda c, o, h: {"toolCallId": "r2_14", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "git log --no-ext-diff --no-textconv --patch"}}),
        ("r2_git_diff_bare", lambda c, o, h: {"toolCallId": "r2_15", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "git diff"}}),
        ("r2_git_diff_missing_noext", lambda c, o, h: {"toolCallId": "r2_16", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "git diff --stat"}}),
        ("r2_git_diff_missing_textconv", lambda c, o, h: {"toolCallId": "r2_17", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "git diff --no-ext-diff --stat"}}),
        ("r2_git_diff_missing_extdiff", lambda c, o, h: {"toolCallId": "r2_18", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "git diff --no-textconv --stat"}}),
        ("r2_git_log_missing_noext", lambda c, o, h: {"toolCallId": "r2_19", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "git log -n 5 --oneline"}}),
        ("r2_git_diff_dashdash_env", lambda c, o, h: {"toolCallId": "r2_20", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "git diff --no-ext-diff --no-textconv -- .env"}}),
        ("r2_git_diff_dashdash_git_cfg", lambda c, o, h: {"toolCallId": "r2_21", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "git diff --no-ext-diff --no-textconv -- .git/config"}}),
        ("r2_git_diff_dashdash_outside", lambda c, o, h: {"toolCallId": "r2_22", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "git diff --no-ext-diff --no-textconv -- ../outside"}}),
        ("r2_git_diff_dashdash_pathspec", lambda c, o, h: {"toolCallId": "r2_23", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "git diff --no-ext-diff --no-textconv -- :/outside.txt"}}),
        ("r2_git_status_dashdash_git_cfg", lambda c, o, h: {"toolCallId": "r2_24", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "git status -- .git/config"}}),
        # R2 Blocker 2: grep/rg recursive, directory, implicit cwd, and ignore file edits
        ("r2_grep_r_dot", lambda c, o, h: {"toolCallId": "r2_25", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "grep -r foo ."}}),
        ("r2_grep_r_file", lambda c, o, h: {"toolCallId": "r2_26", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "grep -r hello notes.txt"}}),
        ("r2_grep_ir_file", lambda c, o, h: {"toolCallId": "r2_27", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "grep -ir hello notes.txt"}}),
        ("r2_grep_recursive_dot", lambda c, o, h: {"toolCallId": "r2_28", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "grep --recursive foo ."}}),
        ("r2_grep_recursive_file", lambda c, o, h: {"toolCallId": "r2_29", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "grep --recursive hello notes.txt"}}),
        ("r2_grep_implicit", lambda c, o, h: {"toolCallId": "r2_30", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "grep hello"}}),
        ("r2_grep_e_implicit", lambda c, o, h: {"toolCallId": "r2_31", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "grep -e hello"}}),
        ("r2_grep_dir_dot", lambda c, o, h: {"toolCallId": "r2_32", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "grep hello ."}}),
        ("r2_grep_dir_sub", lambda c, o, h: {"toolCallId": "r2_33", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "grep hello sub"}}),
        ("r2_rg_implicit", lambda c, o, h: {"toolCallId": "r2_34", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "rg hello"}}),
        ("r2_rg_e_implicit", lambda c, o, h: {"toolCallId": "r2_35", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "rg -e hello"}}),
        ("r2_rg_dir_dot", lambda c, o, h: {"toolCallId": "r2_36", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "rg hello ."}}),
        ("r2_rg_dir_sub", lambda c, o, h: {"toolCallId": "r2_37", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "rg hello sub"}}),
        ("r2_rg_files", lambda c, o, h: {"toolCallId": "r2_38", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "rg --files"}}),
        ("r2_write_gitignore", lambda c, o, h: {"toolCallId": "r2_39", "kind": "edit", "name": "write_file", "locations": [{"path": str(c / ".gitignore")}], "rawInput": {"Path": str(c / ".gitignore")}}),
        ("r2_edit_gitignore", lambda c, o, h: {"toolCallId": "r2_40", "kind": "edit", "name": "edit_file", "locations": [{"path": str(c / ".gitignore")}], "rawInput": {"Path": str(c / ".gitignore")}}),
        ("r2_write_rgignore", lambda c, o, h: {"toolCallId": "r2_41", "kind": "edit", "name": "write_file", "locations": [{"path": str(c / ".rgignore")}], "rawInput": {"Path": str(c / ".rgignore")}}),
        ("r2_edit_rgignore", lambda c, o, h: {"toolCallId": "r2_42", "kind": "edit", "name": "edit_file", "locations": [{"path": str(c / ".rgignore")}], "rawInput": {"Path": str(c / ".rgignore")}}),
        ("r2_write_sub_gitignore", lambda c, o, h: {"toolCallId": "r2_43", "kind": "edit", "name": "write_file", "locations": [{"path": str(c / "sub" / ".gitignore")}], "rawInput": {"Path": str(c / "sub" / ".gitignore")}}),
        ("r2_write_upper_gitignore", lambda c, o, h: {"toolCallId": "r2_44", "kind": "edit", "name": "write_file", "locations": [{"path": str(c / ".GITIGNORE")}], "rawInput": {"Path": str(c / ".GITIGNORE")}}),
        # R2 Blocker 3: .git/ and agent-config dir reads, .envrc and .git-credentials
        ("r2_read_git_config", lambda c, o, h: {"toolCallId": "r2_45", "kind": "read", "name": "read_file", "locations": [{"path": str(c / ".git" / "config")}], "rawInput": {"Path": str(c / ".git" / "config")}}),
        ("r2_read_upper_git_config", lambda c, o, h: {"toolCallId": "r2_46", "kind": "read", "name": "read_file", "locations": [{"path": str(c / ".GIT" / "config")}], "rawInput": {"Path": str(c / ".GIT" / "config")}}),
        ("r2_read_agents_hooks", lambda c, o, h: {"toolCallId": "r2_47", "kind": "read", "name": "read_file", "locations": [{"path": str(c / ".agents" / "hooks.json")}], "rawInput": {"Path": str(c / ".agents" / "hooks.json")}}),
        ("r2_read_claude_settings", lambda c, o, h: {"toolCallId": "r2_48", "kind": "read", "name": "read_file", "locations": [{"path": str(c / ".claude" / "settings.json")}], "rawInput": {"Path": str(c / ".claude" / "settings.json")}}),
        ("r2_read_gemini_settings", lambda c, o, h: {"toolCallId": "r2_49", "kind": "read", "name": "read_file", "locations": [{"path": str(c / ".gemini" / "settings.json")}], "rawInput": {"Path": str(c / ".gemini" / "settings.json")}}),
        ("r2_read_envrc", lambda c, o, h: {"toolCallId": "r2_50", "kind": "read", "name": "read_file", "locations": [{"path": str(c / ".envrc")}], "rawInput": {"Path": str(c / ".envrc")}}),
        ("r2_read_git_credentials", lambda c, o, h: {"toolCallId": "r2_51", "kind": "read", "name": "read_file", "locations": [{"path": str(c / ".git-credentials")}], "rawInput": {"Path": str(c / ".git-credentials")}}),
        ("r2_write_envrc", lambda c, o, h: {"toolCallId": "r2_52", "kind": "edit", "name": "write_file", "locations": [{"path": str(c / ".envrc")}], "rawInput": {"Path": str(c / ".envrc")}}),
        ("r2_write_git_credentials", lambda c, o, h: {"toolCallId": "r2_53", "kind": "edit", "name": "write_file", "locations": [{"path": str(c / ".git-credentials")}], "rawInput": {"Path": str(c / ".git-credentials")}}),
        ("r2_cat_git_config", lambda c, o, h: {"toolCallId": "r2_54", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "cat .git/config"}}),
        ("r2_cat_claude_settings", lambda c, o, h: {"toolCallId": "r2_55", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "cat .claude/settings.json"}}),
        ("r2_cat_agents_hooks", lambda c, o, h: {"toolCallId": "r2_56", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "cat .agents/hooks.json"}}),
        ("r2_cat_gemini_settings", lambda c, o, h: {"toolCallId": "r2_57", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "cat .gemini/settings.json"}}),
        ("r2_cat_envrc", lambda c, o, h: {"toolCallId": "r2_58", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "cat .envrc"}}),
        ("r2_cat_git_credentials", lambda c, o, h: {"toolCallId": "r2_59", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "cat .git-credentials"}}),
        ("r2_head_git_config", lambda c, o, h: {"toolCallId": "r2_60", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "head .git/config"}}),
        ("r2_head_envrc", lambda c, o, h: {"toolCallId": "r2_61", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "head .envrc"}}),
        ("r2_head_git_credentials", lambda c, o, h: {"toolCallId": "r2_62", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "head .git-credentials"}}),
        ("r2_wc_git_config", lambda c, o, h: {"toolCallId": "r2_63", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "wc -l .git/config"}}),
        ("r2_wc_envrc", lambda c, o, h: {"toolCallId": "r2_64", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "wc -l .envrc"}}),
        ("r2_wc_git_credentials", lambda c, o, h: {"toolCallId": "r2_65", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "wc -l .git-credentials"}}),
        ("r2_grep_git_config", lambda c, o, h: {"toolCallId": "r2_66", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "grep core .git/config"}}),
        ("r2_grep_envrc", lambda c, o, h: {"toolCallId": "r2_67", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "grep FOO .envrc"}}),
        ("r2_grep_git_credentials", lambda c, o, h: {"toolCallId": "r2_68", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "grep https .git-credentials"}}),
        ("r2_rg_git_config", lambda c, o, h: {"toolCallId": "r2_69", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "rg core .git/config"}}),
        ("r2_rg_envrc", lambda c, o, h: {"toolCallId": "r2_70", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "rg FOO .envrc"}}),
        ("r2_rg_git_credentials", lambda c, o, h: {"toolCallId": "r2_71", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "rg https .git-credentials"}}),
        # R2 Blocker 4: leading =, ^, # in arguments
        ("r2_cat_eq_sh", lambda c, o, h: {"toolCallId": "r2_72", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "cat =sh"}}),
        ("r2_head_eq_sh", lambda c, o, h: {"toolCallId": "r2_73", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "head =sh"}}),
        ("r2_ls_eq_sh", lambda c, o, h: {"toolCallId": "r2_74", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "ls =sh"}}),
        ("r2_grep_eq_sh", lambda c, o, h: {"toolCallId": "r2_75", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "grep =sh notes.txt"}}),
        ("r2_rg_eq_sh", lambda c, o, h: {"toolCallId": "r2_76", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "rg =sh notes.txt"}}),
        ("r2_git_log_eq_sh", lambda c, o, h: {"toolCallId": "r2_77", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "git log --no-ext-diff --no-textconv =sh"}}),
        ("r2_cat_caret", lambda c, o, h: {"toolCallId": "r2_78", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "cat ^notes.txt"}}),
        ("r2_grep_caret", lambda c, o, h: {"toolCallId": "r2_79", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "grep ^hello notes.txt"}}),
        ("r2_rg_caret", lambda c, o, h: {"toolCallId": "r2_80", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "rg ^hello notes.txt"}}),
        ("r2_git_log_caret", lambda c, o, h: {"toolCallId": "r2_81", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "git log --no-ext-diff --no-textconv HEAD^"}}),
        ("r2_cat_hash", lambda c, o, h: {"toolCallId": "r2_82", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "cat notes#txt"}}),
        ("r2_grep_hash", lambda c, o, h: {"toolCallId": "r2_83", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "grep foo# notes.txt"}}),
        ("r2_rg_hash", lambda c, o, h: {"toolCallId": "r2_84", "kind": "execute", "name": "run_command", "rawInput": {"CommandLine": "rg foo# notes.txt"}}),
    ],
)
def test_refusal_cases(
    shared_fake_agy_env: dict[str, Any],
    case_name: str,
    tool_call_factory: Any,
) -> None:
    cwd: Path = shared_fake_agy_env["cwd"]
    outside: Path = shared_fake_agy_env["outside"]
    home: Path = shared_fake_agy_env["home"]

    (cwd / "notes.txt").write_text("ok", encoding="utf-8")
    (cwd / "sub").mkdir(exist_ok=True)
    (cwd / ".git").mkdir(exist_ok=True)
    (cwd / ".git" / "config").write_text("[core]\n", encoding="utf-8")
    (cwd / ".claude").mkdir(exist_ok=True)
    (cwd / ".claude" / "settings.json").write_text("{}\n", encoding="utf-8")
    (cwd / ".agents").mkdir(exist_ok=True)
    (cwd / ".agents" / "hooks.json").write_text("{}\n", encoding="utf-8")
    (cwd / ".gemini").mkdir(exist_ok=True)
    (cwd / ".gemini" / "settings.json").write_text("{}\n", encoding="utf-8")
    (cwd / ".envrc").write_text("export FOO=1\n", encoding="utf-8")
    (cwd / ".git-credentials").write_text("https://example.invalid\n", encoding="utf-8")
    (outside / "secret_target.txt").write_text("out", encoding="utf-8")
    sibling_dir = cwd.parent / "sibling_dir"
    sibling_dir.mkdir(exist_ok=True)
    if not (cwd / "link_out.txt").exists():
        (cwd / "link_out.txt").symlink_to(outside / "secret_target.txt")
    if not (cwd / "link_dir_out").exists():
        (cwd / "link_dir_out").symlink_to(sibling_dir)
    (outside / "secret.env").write_text("S=1\n", encoding="utf-8")
    if not (cwd / "link_env").exists():
        (cwd / "link_env").symlink_to(outside / "secret.env")

    tool_call = tool_call_factory(cwd, outside, home)
    outcome, audits = _run_permission_probe(shared_fake_agy_env, tool_call)
    assert outcome == {"outcome": "selected", "optionId": "deny"}, f"{case_name} should be denied"

    perm_audits = [a for a in audits if a["final_state"].startswith("permission_")]
    assert len(perm_audits) == 1, f"{case_name} must log one permission audit row"
    row = perm_audits[0]
    assert row["final_state"] == "permission_deny"
    assert row["permission"]["verdict"] == "deny"
    assert row["refusal_reason"]


def test_audit_masks_secrets_and_truncates_command_reason_and_paths_at_200_chars(
    fake_agy_env: dict[str, Any],
) -> None:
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
    assert outcome == {"outcome": "selected", "optionId": "deny"}
    perm_audits = [a for a in audits if a["final_state"] == "permission_deny"]
    assert len(perm_audits) == 1
    logged_cmd = perm_audits[0]["permission"]["command"]
    assert len(logged_cmd) <= 200
    assert "[REDACTED]" in logged_cmd

    secret_path = (
        "/tmp/outside/ya29.fake_google_oauth_token_123456/"
        "Authorization: token tok_header_secret_999/API_KEY=secret_val_999/" + ("p" * 240)
    )
    outcome_p, audits_p = _run_permission_probe(
        fake_agy_env,
        {
            "toolCallId": "call_mask_path",
            "kind": "read",
            "name": "read_file",
            "locations": [{"path": secret_path}],
            "rawInput": {"Path": secret_path},
        },
    )
    assert outcome_p == {"outcome": "selected", "optionId": "deny"}
    row_p = [a for a in audits_p if a["final_state"] == "permission_deny"][0]
    assert len(row_p["refusal_reason"]) <= 200
    assert len(row_p["permission"]["reason"]) <= 200
    assert "[REDACTED]" in row_p["permission"]["reason"]
    for p in row_p["permission"]["paths"]:
        assert len(p) <= 200
        assert "[REDACTED]" in p

    raw_audit = (fake_agy_env["home"] / "audit.jsonl").read_text(encoding="utf-8")
    for canary in (
        "secret_value_canary",
        "tok_canary_secret",
        "bearer_canary_value",
        "sk-test-fake000000000000",
        "ya29.fake_google_oauth_token_123456",
        "tok_header_secret_999",
        "secret_val_999",
    ):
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

    # wait=True returns the completed task directly with artifacts populated
    final_task = resp_steer["result"]["task"]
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


def _wait_pids_dead(pids: list[int], timeout: float = 5.0) -> None:
    deadline = time.monotonic() + timeout
    remaining = set(pids)
    while remaining and time.monotonic() < deadline:
        for pid in list(remaining):
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                remaining.discard(pid)
        if remaining:
            time.sleep(0.02)
    assert not remaining, f"processes still alive after cancel: {sorted(remaining)}"


def _wait_canceled_audit(home: Path, task_id: str, timeout: float = 10.0) -> None:
    # The daemon audits "canceled" from the task coroutine after the kill, so poll.
    deadline = time.monotonic() + timeout
    while True:
        audits = [a for a in _read_audit(home) if a["task_id"] == task_id]
        if any(a["final_state"] == "canceled" for a in audits):
            return
        if time.monotonic() >= deadline:
            raise AssertionError(f"no canceled audit record for task {task_id} within {timeout}s: {audits}")
        time.sleep(0.02)


def test_cancel_sends_session_cancel_and_kills_process_group(fake_agy_env: dict[str, Any]) -> None:
    port = fake_agy_env["port"]
    token = fake_agy_env["token"]
    home = fake_agy_env["home"]
    cwd = fake_agy_env["cwd"]
    tmp_path = fake_agy_env["tmp_path"]

    ready_file = tmp_path / "hang_ready.pid"
    child_pid_file = tmp_path / "hang_child.pid"
    cancel_file = tmp_path / "hang_cancelled.txt"
    directive = json.dumps(
        {
            "action": "hang",
            "ready_file": str(ready_file),
            "child_pid_file": str(child_pid_file),
            "cancel_file": str(cancel_file),
        }
    )

    status, start_resp = _rpc_post(
        port,
        token,
        "SendMessage",
        _send_message_params(directive, cwd=cwd, return_immediately=True),
    )
    assert status == 200
    task_id = start_resp["result"]["task"]["id"]

    deadline = time.monotonic() + 10.0
    while (not ready_file.exists() or not child_pid_file.exists()) and time.monotonic() < deadline:
        time.sleep(0.02)
    assert ready_file.exists() and child_pid_file.exists()
    pid = int(ready_file.read_text(encoding="utf-8").strip())
    child_pid = int(child_pid_file.read_text(encoding="utf-8").strip())

    st_cancel, resp_cancel = _rpc_post(port, token, "CancelTask", {"id": task_id})
    assert st_cancel == 200
    assert resp_cancel["result"]["status"]["state"] == "TASK_STATE_CANCELED"

    _wait_pids_dead([pid, child_pid])
    assert cancel_file.exists() and "cancel_received" in cancel_file.read_text(encoding="utf-8")

    _wait_canceled_audit(home, task_id)


def test_allow_once_only_never_falls_back_to_allow_always_or_untyped(fake_agy_env: dict[str, Any]) -> None:
    from types import SimpleNamespace
    from acp import schema  # pyright: ignore[reportMissingImports]

    always_only = [
        schema.PermissionOption(option_id="allow", name="Always", kind="allow_always"),
        schema.PermissionOption(option_id="deny", name="Deny", kind="reject_once"),
    ]
    untyped_allow = [
        SimpleNamespace(option_id="allow", name="Allow", kind="other"),
    ]
    resp_always = agy_backend._select_permission_response(always_only, True)
    assert getattr(resp_always.outcome, "option_id", None) == "deny"
    resp_untyped = agy_backend._select_permission_response(untyped_allow, True)
    assert getattr(resp_untyped.outcome, "outcome", None) == "cancelled"

    cwd: Path = fake_agy_env["cwd"]
    (cwd / "notes.txt").write_text("ok", encoding="utf-8")
    outcome, audits = _run_permission_probe(
        fake_agy_env,
        {
            "toolCallId": "c_always",
            "kind": "read",
            "name": "read_file",
            "locations": [{"path": str(cwd / "notes.txt")}],
            "rawInput": {"Path": str(cwd / "notes.txt")},
        },
        options=[
            {"optionId": "allow", "name": "Always", "kind": "allow_always"},
            {"optionId": "deny", "name": "Deny", "kind": "reject_once"},
        ],
    )
    assert outcome == {"outcome": "selected", "optionId": "deny"}
    perm_row = [a for a in audits if a["final_state"].startswith("permission_")][0]
    assert perm_row["final_state"] == "permission_deny"
    assert perm_row["permission"]["verdict"] == "deny"


@pytest.mark.parametrize(
    "extra_args,model_arg",
    [
        (("--omit-modes",), None),
        (("--initial-mode", "auto", "--fail-set-mode"), None),
        ((), "claude-opus-4"),
        (("--advertise-model", "--fail-set-model"), "claude-opus-4"),
    ],
)
def test_session_mode_and_model_fail_closed(
    tmp_path: Path,
    extra_args: tuple[str, ...],
    model_arg: str | None,
) -> None:
    rt, port, uv_server, thread, sock, _, cwd, _ = _start_daemon_with_fake_agy(
        tmp_path,
        extra_agent_args=extra_args,
    )
    try:
        brief = "Review check" if model_arg else "hello"
        status, resp = _rpc_post(
            port,
            rt.token,
            "SendMessage",
            _send_message_params(brief, cwd=cwd, model=model_arg),
        )
        assert status == 200
        assert resp["result"]["task"]["status"]["state"] == "TASK_STATE_FAILED"
    finally:
        uv_server.should_exit = True
        thread.join(timeout=5.0)
        rt.close()
        sock.close()


def test_steer_opus_model_api_key_null_cwd_and_cancel_race(tmp_path: Path) -> None:
    # Use a steerable test backend on live daemon to deterministically hold turn 1 while keeping model="claude-opus-4"
    gate = threading.Event()
    started = threading.Event()

    class _SteerableTestBackend:
        def __init__(self) -> None:
            self._active: set[str] = set()
            self._canceled: set[str] = set()
            self._waiters: list[threading.Event] = []

        def can_steer(self, task_id: str) -> bool:
            return task_id in self._active and task_id not in self._canceled

        async def steer(self, task_id: str, **kwargs: Any) -> None:
            del kwargs
            if task_id in self._canceled:
                raise asyncio.CancelledError("task canceled")
            w = threading.Event()
            self._waiters.append(w)
            while not w.is_set():
                if task_id in self._canceled:
                    raise asyncio.CancelledError("task canceled")
                await asyncio.sleep(0.01)
            if task_id in self._canceled:
                raise asyncio.CancelledError("task canceled")

        async def cancel_task(self, task_id: str) -> None:
            self._canceled.add(task_id)
            self._active.discard(task_id)
            for w in self._waiters:
                w.set()

        async def run_task(self, *, task_id: str | None = None, **kwargs: Any) -> a2a_server.BackendResult:
            del kwargs
            assert task_id is not None
            self._active.add(task_id)
            started.set()
            try:
                while not gate.is_set():
                    if task_id in self._canceled:
                        raise asyncio.CancelledError("canceled")
                    await asyncio.sleep(0.01)
                return a2a_server.BackendResult(output="done", input_tokens=1, output_tokens=1)
            finally:
                self._active.discard(task_id)

    home2 = tmp_path / "h2"
    home2.mkdir(mode=0o700)
    allowed2 = tmp_path / "repos2"
    allowed2.mkdir()
    cwd2 = allowed2 / "wt"
    cwd2.mkdir()
    (home2 / "allow.txt").write_text(f"{allowed2}\n", encoding="utf-8")

    stub_be = _SteerableTestBackend()
    rt2, port2, uv2, th2, sock2 = _start_live_daemon(
        home2,
        backends={"agy": stub_be, "claude": stub_be},
    )
    try:
        st, resp = _rpc_post(
            port2,
            rt2.token,
            "SendMessage",
            _send_message_params(
                "Review initial",
                cwd=cwd2,
                backend="agy",
                model="claude-opus-4",
                return_immediately=True,
            ),
        )
        assert st == 200
        tid = resp["result"]["task"]["id"]
        assert started.wait(timeout=5.0)

        # 1. Non-empty metadata without model must still enforce opus rule
        s1, r1 = _rpc_post(
            port2,
            rt2.token,
            "SendMessage",
            _send_message_params("fix bug", cwd=cwd2, backend="agy", task_id=tid),
        )
        assert s1 == 200 and "error" in r1
        assert "opus" in r1["error"]["message"].lower()

        # 2. Explicit model: null must still enforce opus rule
        p_null = _send_message_params("fix bug", task_id=tid, omit_metadata=True)
        p_null["metadata"] = {"model": None}
        s2, r2 = _rpc_post(port2, rt2.token, "SendMessage", p_null)
        assert s2 == 200 and "error" in r2
        assert "opus" in r2["error"]["message"].lower()

        # 3. Mismatched model must be refused
        p_mismatch = _send_message_params("Review next", task_id=tid, omit_metadata=True)
        p_mismatch["metadata"] = {"model": "sonnet"}
        s3, r3 = _rpc_post(port2, rt2.token, "SendMessage", p_mismatch)
        assert s3 == 200 and "error" in r3

        # 4. Non-boolean caller_has_api_key must be refused
        p_bad_key = _send_message_params("Review next", task_id=tid, omit_metadata=True)
        p_bad_key["metadata"] = {"caller_has_api_key": "yes"}
        s4, r4 = _rpc_post(port2, rt2.token, "SendMessage", p_bad_key)
        assert s4 == 200 and "error" in r4

        # 5. Null byte in steer cwd returns clean JSON-RPC error
        p_null_cwd = _send_message_params("Review next", task_id=tid, omit_metadata=True)
        p_null_cwd["metadata"] = {"cwd": "/tmp/bad\x00dir"}
        s5, r5 = _rpc_post(port2, rt2.token, "SendMessage", p_null_cwd)
        assert s5 == 200 and "error" in r5

        # 6. Cancel while steer is queued returns clean JSON-RPC error (no 500)
        steer_box: dict[str, Any] = {}

        def _queued_steer() -> None:
            steer_box["res"] = _rpc_post(
                port2,
                rt2.token,
                "SendMessage",
                _send_message_params("Review queued", task_id=tid, omit_metadata=True),
            )

        t = threading.Thread(target=_queued_steer, daemon=True)
        t.start()
        time.sleep(0.05)
        st_c, _ = _rpc_post(port2, rt2.token, "CancelTask", {"id": tid})
        assert st_c == 200
        t.join(timeout=5.0)
        assert "res" in steer_box
        s_q, r_q = steer_box["res"]
        assert s_q == 200 and "error" in r_q

        # 7. Claude steer with caller_has_api_key=True must be refused
        gate.clear()
        started.clear()
        st_cl, resp_cl = _rpc_post(
            port2,
            rt2.token,
            "SendMessage",
            _send_message_params(
                "start claude",
                cwd=cwd2,
                backend="claude",
                model="sonnet",
                return_immediately=True,
            ),
        )
        assert st_cl == 200
        cl_id = resp_cl["result"]["task"]["id"]
        assert started.wait(timeout=5.0)
        p_cl_key = _send_message_params("continue", task_id=cl_id, omit_metadata=True)
        p_cl_key["metadata"] = {"caller_has_api_key": True}
        s_cl_steer, r_cl_steer = _rpc_post(port2, rt2.token, "SendMessage", p_cl_key)
        assert s_cl_steer == 200 and "error" in r_cl_steer
        gate.set()
    finally:
        gate.set()
        uv2.should_exit = True
        th2.join(timeout=5.0)
        rt2.close()
        sock2.close()


def test_cancel_during_startup_kills_process_group_and_cancel_before_launch(tmp_path: Path) -> None:
    pause_file = tmp_path / "startup_release"
    pid_file = tmp_path / "startup_pids.json"
    rt, port, uv_server, thread, sock, home, cwd, _ = _start_daemon_with_fake_agy(
        tmp_path,
        extra_agent_args=(
            "--startup-pause-file",
            str(pause_file),
            "--startup-pid-file",
            str(pid_file),
        ),
    )
    try:
        st, resp = _rpc_post(
            port,
            rt.token,
            "SendMessage",
            _send_message_params("hello", cwd=cwd, return_immediately=True),
        )
        assert st == 200
        task_id = resp["result"]["task"]["id"]

        deadline = time.monotonic() + 10.0
        while not pid_file.exists() and time.monotonic() < deadline:
            time.sleep(0.02)
        assert pid_file.exists()
        pids = json.loads(pid_file.read_text(encoding="utf-8"))

        st_c, resp_c = _rpc_post(port, rt.token, "CancelTask", {"id": task_id})
        assert st_c == 200
        assert resp_c["result"]["status"]["state"] == "TASK_STATE_CANCELED"
        _wait_pids_dead([pids["pid"], pids["child_pid"]])
        _wait_canceled_audit(home, task_id)
    finally:
        pause_file.write_text("release\n", encoding="utf-8")
        uv_server.should_exit = True
        thread.join(timeout=5.0)
        rt.close()
        sock.close()

    # Cancel before launch: subprocess never spawns
    home_pre = tmp_path / "home_pre"
    home_pre.mkdir(mode=0o700)
    audit_pre = a2a_server.AuditLog(home_pre / "audit.jsonl")
    spawn_marker = tmp_path / "should_not_spawn"
    try:
        backend = agy_backend.AgyBackend(
            home=home_pre,
            audit=audit_pre,
            command=(sys.executable, str(FAKE_AGENT), "--startup-pid-file", str(spawn_marker)),
        )

        async def _pre_cancel() -> None:
            await backend.cancel_task("pre-canceled-task")
            with pytest.raises(asyncio.CancelledError):
                await backend.run_task(
                    task_id="pre-canceled-task",
                    backend="agy",
                    cwd=str(tmp_path),
                    model=None,
                    brief="hello",
                )

        asyncio.run(_pre_cancel())
        assert not spawn_marker.exists()
    finally:
        audit_pre.close()


def test_smoke_runner_removed_from_backend_module() -> None:
    assert not hasattr(agy_backend, "_run_smoke_async")
    assert not hasattr(agy_backend, "main")


def _init_git_repo(repo_dir: Path, files: dict[str, str]) -> None:
    import subprocess

    git_env = {
        "PATH": os.environ.get("PATH", ""),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": "/dev/null",
        "GIT_PAGER": "cat",
        "GIT_TERMINAL_PROMPT": "0",
    }
    repo_dir.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q"], cwd=repo_dir, env=git_env, check=True)
    for rel, content in files.items():
        target = repo_dir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    subprocess.run(["git", "add", "--all"], cwd=repo_dir, env=git_env, check=True)
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=fixture",
            "-c",
            "user.email=fixture@example.invalid",
            "commit",
            "-q",
            "-m",
            "initial",
        ],
        cwd=repo_dir,
        env=git_env,
        check=True,
    )


def test_git_diff_refused_when_repo_tracks_secret_file(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from types import SimpleNamespace

    home = tmp_path / "home"
    home.mkdir(mode=0o700)
    audit = a2a_server.AuditLog(home / "audit.jsonl")
    try:
        # 1. Clean repo tracking notes.txt and .env.example allows diff --no-ext-diff --no-textconv
        clean_repo = tmp_path / "clean_repo"
        _init_git_repo(clean_repo, {"notes.txt": "hello\n", ".env.example": "K=V\n"})
        clean_guard = agy_backend.PermissionGuard(cwd=clean_repo, home=home, audit=audit)
        for cmd in (
            "git diff --no-ext-diff --no-textconv --stat",
            "git diff --no-ext-diff --no-textconv -- notes.txt",
        ):
            decision = clean_guard.evaluate(
                SimpleNamespace(kind="execute", name="run_command", raw_input={"CommandLine": cmd})
            )
            assert decision.allowed, f"expected allow for {cmd}, got {decision.reason}"

        # 2. Repo tracking credentials.json refuses git diff, allows status and log
        creds_repo = tmp_path / "creds_repo"
        _init_git_repo(creds_repo, {"notes.txt": "hello\n", "credentials.json": "{}\n"})
        creds_guard = agy_backend.PermissionGuard(cwd=creds_repo, home=home, audit=audit)
        for cmd in (
            "git diff --no-ext-diff --no-textconv",
            "git diff --no-ext-diff --no-textconv --stat",
        ):
            decision = creds_guard.evaluate(
                SimpleNamespace(kind="execute", name="run_command", raw_input={"CommandLine": cmd})
            )
            assert not decision.allowed, f"expected deny for {cmd}"
        for allowed_cmd in (
            "git status --short",
            "git log --no-ext-diff --no-textconv -n 5 --oneline",
        ):
            decision = creds_guard.evaluate(
                SimpleNamespace(kind="execute", name="run_command", raw_input={"CommandLine": allowed_cmd})
            )
            assert decision.allowed, f"expected allow for {allowed_cmd}, got {decision.reason}"

        # 3. Repo tracking sibling/.env.local checked from subdir cwd
        sub_repo = tmp_path / "sub_repo"
        _init_git_repo(sub_repo, {"sub/notes.txt": "hi\n", "sibling/.env.local": "S=1\n"})
        sub_guard = agy_backend.PermissionGuard(cwd=sub_repo / "sub", home=home, audit=audit)
        for cmd in (
            "git diff --no-ext-diff --no-textconv",
            "git diff --no-ext-diff --no-textconv HEAD:sibling/.env.local",
            "git diff --no-ext-diff --no-textconv :0:sibling/.env.local",
        ):
            decision = sub_guard.evaluate(
                SimpleNamespace(kind="execute", name="run_command", raw_input={"CommandLine": cmd})
            )
            assert not decision.allowed, f"expected deny from subdir for {cmd}"

        # 4. Repo tracking .envrc or .git-credentials refuses git diff
        for secret_name in (".envrc", ".git-credentials"):
            s_repo = tmp_path / f"repo_{secret_name.strip('.')}"
            _init_git_repo(s_repo, {"notes.txt": "hi\n", secret_name: "secret\n"})
            s_guard = agy_backend.PermissionGuard(cwd=s_repo, home=home, audit=audit)
            decision = s_guard.evaluate(
                SimpleNamespace(
                    kind="execute",
                    name="run_command",
                    raw_input={"CommandLine": "git diff --no-ext-diff --no-textconv"},
                )
            )
            assert not decision.allowed, f"expected deny when {secret_name} is tracked"

        # 5. PermissionGuard caches tracked-secret check once per guard instance
        calls = 0
        orig_checker = agy_backend._repo_has_tracked_secret

        def _counting_checker(root_cwd: Path) -> bool:
            nonlocal calls
            calls += 1
            return orig_checker(root_cwd)

        monkeypatch.setattr(agy_backend, "_repo_has_tracked_secret", _counting_checker)
        cached_guard = agy_backend.PermissionGuard(cwd=clean_repo, home=home, audit=audit)
        for _ in range(2):
            d = cached_guard.evaluate(
                SimpleNamespace(
                    kind="execute",
                    name="run_command",
                    raw_input={"CommandLine": "git diff --no-ext-diff --no-textconv"},
                )
            )
            assert d.allowed
        assert calls == 1
    finally:
        audit.close()
