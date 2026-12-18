"""Claude Agent SDK backend for the localhost A2A daemon (login-only)."""

from __future__ import annotations

import inspect
import json
import os
import re
import stat
from collections.abc import AsyncIterator, Mapping, MutableMapping
from pathlib import Path
from subprocess import PIPE
from typing import Any, cast

import anyio
import claude_agent_sdk
from anyio.streams.text import TextReceiveStream, TextSendStream
from claude_agent_sdk import CLIConnectionError, CLINotFoundError, ResultError
from claude_agent_sdk._internal.permissions import configure_can_use_tool
from claude_agent_sdk._internal.transport import subprocess_cli as _subprocess_cli
from claude_agent_sdk._internal.transport.subprocess_cli import SubprocessCLITransport
from claude_agent_sdk.types import (
    AssistantMessage,
    ClaudeAgentOptions,
    PermissionMode,
    ResultMessage,
    SandboxSettings,
    SettingSource,
    SystemMessage,
    TextBlock,
)

from a2a_daemon.types import BackendResult

DEFAULT_MODEL = "sonnet"
# Diverges intentionally from the spec's ["user", "project", "local"]:
# project and local settings in untrusted repos can run hooks, apiKeyHelper, or MCP servers.
SETTING_SOURCES: tuple[SettingSource, ...] = ("user",)
DEFAULT_PLUGIN_DIR = Path(__file__).resolve().parent.parent
REQUIRED_PERMISSION_MODE: PermissionMode = "dontAsk"
DEFAULT_MAX_TURNS = 25
ALLOWED_BUILTIN_TOOLS: tuple[str, ...] = ("Bash", "Read", "Edit", "Write", "Glob", "Grep")
DISALLOWED_TOOLS: tuple[str, ...] = ("Agent",)

ENV_ALLOWLIST: tuple[str, ...] = (
    "PATH",
    "HOME",
    "LANG",
    "TMPDIR",
    "CLAUDE_CONFIG_DIR",
)
_ENV_ALLOWLIST_SET = frozenset(ENV_ALLOWLIST)

FORBIDDEN_ENV_VARS: tuple[str, ...] = (
    "ANTHROPIC_API_KEY",
    "ANTHROPIC_AUTH_TOKEN",
    "ANTHROPIC_BASE_URL",
    "ANTHROPIC_CUSTOM_HEADERS",
    "ANTHROPIC_FOUNDRY_API_KEY",
    "ANTHROPIC_AWS_API_KEY",
    "AWS_BEARER_TOKEN_BEDROCK",
    "CLAUDE_CODE_USE_BEDROCK",
    "CLAUDE_CODE_USE_VERTEX",
    "CLAUDE_CODE_USE_FOUNDRY",
    "CLAUDE_CODE_USE_MANTLE",
    "CLAUDE_CODE_USE_ANTHROPIC_AWS",
    "CLAUDE_CODE_USE_ANTHROPIC_GOOGLE_CLOUD",
    "CLAUDE_CODE_USE_GATEWAY",
    "CLAUDE_CODE_API_KEY_FILE_DESCRIPTOR",
    "CLAUDE_CODE_OAUTH_TOKEN",
    "CLAUDE_CODE_OAUTH_TOKEN_FILE_DESCRIPTOR",
    "CLAUDE_CODE_SAFE_MODE",
)
_FORBIDDEN_ENV_SET = frozenset(FORBIDDEN_ENV_VARS)
FORBIDDEN_ENV_PREFIXES: tuple[str, ...] = ("ANTHROPIC_", "CLAUDE_CODE_")

FORBIDDEN_SETTINGS_AUTH_KEYS: tuple[str, ...] = (
    "apiKeyHelper",
    "awsAuthRefresh",
    "awsCredentialExport",
)
FORBIDDEN_SETTINGS_HOOK_KEYS: tuple[str, ...] = (
    "disableAllHooks",
    "allowManagedHooksOnly",
)
ALLOWED_LOGIN_TOKEN_SOURCES: frozenset[str] = frozenset({"none", "claude.ai", "oauth"})

OPUS_TITLE_RE = re.compile(r"^(?:Review|Verify|Design|Diagnose)(?:\b|$)")
CLAUDE_DIRECT_MODEL_RE = re.compile(
    r"^(?:sonnet|haiku|claude-(?:(?:sonnet|haiku)-[0-9][0-9a-z.-]*|[0-9][0-9.-]*-(?:sonnet|haiku)(?:-[0-9a-z.-]*)?))$"
)
CLAUDE_REVIEW_MODEL_RE = re.compile(
    r"^(?:opus|fable|claude-(?:(?:opus|fable)-[0-9][0-9a-z.-]*|[0-9][0-9.-]*-(?:opus|fable)(?:-[0-9a-z.-]*)?))$"
)


class ClaudeBackendRefusedError(RuntimeError):
    """Raised when the Claude backend refuses to run due to auth, settings, model, or safety checks."""


def check_claude_env(env: Mapping[str, str] | None = None) -> str | None:
    """Return a refusal reason if any forbidden or non-allowlisted provider/Claude env var is set."""
    source = os.environ if env is None else env
    for name in FORBIDDEN_ENV_VARS:
        if name in source:
            return f"claude backend refused while {name} is set"
    for name in source:
        upper = name.upper()
        if upper in _FORBIDDEN_ENV_SET or (
            upper.startswith(FORBIDDEN_ENV_PREFIXES) and name not in _ENV_ALLOWLIST_SET
        ):
            return f"claude backend refused while {name} is set"
    return None


def check_claude_model(model: str | None, brief: str | None = None) -> str | None:
    """Allowlist Claude models and enforce review titles on opus/fable models."""
    effective = DEFAULT_MODEL if model is None else model
    lower = effective.lower()
    if CLAUDE_DIRECT_MODEL_RE.fullmatch(lower):
        return None
    if CLAUDE_REVIEW_MODEL_RE.fullmatch(lower):
        if brief is not None:
            first_line = brief.split("\n", 1)[0]
            if not OPUS_TITLE_RE.match(first_line):
                tier = "fable" if "fable" in lower else "opus"
                return (
                    f"{tier} model requires brief first line starting with "
                    "Review, Verify, Design or Diagnose"
                )
        return None
    return "unsupported claude model"


def _resolve_user_settings_path(env: Mapping[str, str]) -> tuple[Path | None, str | None]:
    cfg_dir = env.get("CLAUDE_CONFIG_DIR")
    if cfg_dir:
        return Path(cfg_dir) / "settings.json", None
    home_dir = env.get("HOME")
    if home_dir:
        return Path(home_dir) / ".claude" / "settings.json", None
    return None, "claude backend refused: HOME and CLAUDE_CONFIG_DIR are unset"


def check_claude_settings(env: Mapping[str, str] | None = None) -> str | None:
    """Strictly parse user settings.json and refuse auth/hook/bypass/env overrides."""
    source = os.environ if env is None else env
    settings_path, path_err = _resolve_user_settings_path(source)
    if path_err is not None or settings_path is None:
        return path_err
    try:
        st = os.lstat(settings_path)
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        return "claude user settings unreadable"
    if not stat.S_ISREG(st.st_mode):
        return "claude user settings must be a regular file"
    try:
        raw = settings_path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError, ValueError):
        return "claude user settings unreadable"
    try:
        data = json.loads(raw)
    except ValueError:
        return "claude user settings malformed JSON"
    if not isinstance(data, dict):
        return "claude user settings must be a JSON object"

    for key in FORBIDDEN_SETTINGS_AUTH_KEYS:
        if data.get(key) not in (None, False):
            return f"claude user settings refused while {key} is set"
    for key in FORBIDDEN_SETTINGS_HOOK_KEYS:
        if data.get(key) not in (None, False):
            return f"claude user settings refused while {key} is set"

    permissions = data.get("permissions")
    if permissions is not None:
        if not isinstance(permissions, dict):
            return "claude user settings permissions must be an object"
        if permissions.get("defaultMode") == "bypassPermissions":
            return "claude user settings refused while permissions.defaultMode is bypassPermissions"

    settings_env = data.get("env")
    if settings_env is not None:
        if not isinstance(settings_env, dict):
            return "claude user settings env must be an object"
        for k, v in settings_env.items():
            if not isinstance(k, str):
                return "claude user settings env keys must be strings"
            if check_claude_env({k: "" if v is None else str(v)}) is not None:
                return f"claude user settings refused while env.{k} is set"
    return None


def check_plugin_dir(plugin_dir: Path | None = None) -> str | None:
    """Verify the loopkit plugin manifest exists and identifies loopkit."""
    resolved = DEFAULT_PLUGIN_DIR if plugin_dir is None else plugin_dir
    manifest = resolved / ".claude-plugin" / "plugin.json"
    if not manifest.is_file():
        return "claude backend refused: loopkit plugin manifest missing"
    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        return "claude backend refused: loopkit plugin manifest invalid"
    if not isinstance(data, dict) or data.get("name") != "loopkit":
        return "claude backend refused: invalid loopkit plugin manifest"
    return None


def check_claude_preflight(env: Mapping[str, str] | None = None) -> str | None:
    """Run pre-spawn checks for env, user settings, and loopkit plugin manifest."""
    for check in (check_claude_env(env), check_claude_settings(env), check_plugin_dir()):
        if check is not None:
            return check
    return None


def build_claude_env(env: Mapping[str, str] | None = None) -> dict[str, str]:
    """Build the strict allowlisted child environment."""
    source = os.environ if env is None else env
    return {name: value for name in ENV_ALLOWLIST if (value := source.get(name))}


def scrub_process_env(env: MutableMapping[str, str] | None = None) -> None:
    """Remove every environment variable outside ENV_ALLOWLIST from the process env."""
    target = os.environ if env is None else env
    for name in list(target.keys()):
        if name not in _ENV_ALLOWLIST_SET:
            del target[name]


def _build_settings_and_sandbox(
    *,
    resolved_cwd: str,
    env: Mapping[str, str] | None = None,
) -> tuple[str, SandboxSettings]:
    source = os.environ if env is None else env
    daemon_homes: list[str] = ["~/.loopkit/a2a"]
    home_val = source.get("HOME")
    if home_val:
        resolved_daemon_home = str(Path(home_val) / ".loopkit" / "a2a")
        if resolved_daemon_home not in daemon_homes:
            daemon_homes.append(resolved_daemon_home)
    a2a_home = source.get("LOOPKIT_A2A_HOME")
    if a2a_home and a2a_home not in daemon_homes:
        daemon_homes.append(a2a_home)

    deny_read_paths = list(
        dict.fromkeys([*daemon_homes, "~/.ssh", "~/.aws", "~/.gnupg", "**/.env", "**/.env.*", "**/*.env"])
    )
    deny_write_paths = list(dict.fromkeys([*daemon_homes, "~/.claude", "~/.ssh"]))

    deny_rules: list[str] = ["Agent"]
    for dhome in daemon_homes:
        deny_rules.extend([f"Read({dhome}/**)", f"Edit({dhome}/**)", f"Write({dhome}/**)"])
    deny_rules.extend(
        [
            "Read(**/.env)",
            "Read(**/.env.*)",
            "Read(**/*.env)",
            "Read(~/.ssh/**)",
            "Read(~/.aws/**)",
            "Read(~/.gnupg/**)",
        ]
    )

    settings_payload = {
        "permissions": {
            "disableBypassPermissionsMode": "disable",
            "deny": deny_rules,
        }
    }
    sandbox: SandboxSettings = {
        "enabled": True,
        "failIfUnavailable": True,
        "allowUnsandboxedCommands": False,
        "excludedCommands": [],
        "filesystem": {
            "disabled": False,
            "allowWrite": [resolved_cwd],
            "denyWrite": deny_write_paths,
            "denyRead": deny_read_paths,
        },
    }
    return json.dumps(settings_payload), sandbox


def build_claude_options(
    *,
    cwd: str,
    model: str | None = None,
    env: Mapping[str, str] | None = None,
) -> ClaudeAgentOptions:
    """Construct locked-down ClaudeAgentOptions for a login-only Claude subagent run."""
    model_err = check_claude_model(model)
    if model_err is not None:
        raise ClaudeBackendRefusedError(model_err)
    plugin_err = check_plugin_dir()
    if plugin_err is not None:
        raise ClaudeBackendRefusedError(plugin_err)

    resolved_cwd = os.path.realpath(cwd)
    settings_json, sandbox = _build_settings_and_sandbox(resolved_cwd=resolved_cwd, env=env)
    return ClaudeAgentOptions(
        cwd=cwd,
        model=model or DEFAULT_MODEL,
        system_prompt={"type": "preset", "preset": "claude_code"},
        tools=list(ALLOWED_BUILTIN_TOOLS),
        disallowed_tools=list(DISALLOWED_TOOLS),
        strict_mcp_config=True,
        mcp_servers={},
        permission_mode=REQUIRED_PERMISSION_MODE,
        extra_args={"permission-prompts": "none"},
        settings=settings_json,
        sandbox=sandbox,
        max_turns=DEFAULT_MAX_TURNS,
        verbatim_prompts=True,
        setting_sources=list(SETTING_SOURCES),
        plugins=[{"type": "local", "path": str(DEFAULT_PLUGIN_DIR)}],
        env=build_claude_env(env),
    )


class AllowlistedSubprocessCLITransport(SubprocessCLITransport):
    """Subprocess transport that spawns Claude CLI with ONLY the allowlisted env."""

    async def connect(self) -> None:
        if self._process:
            return

        env_keys = set(self._options.env.keys())
        disallowed_keys = env_keys - _ENV_ALLOWLIST_SET
        if disallowed_keys or any(
            not isinstance(v, str) or not v for v in self._options.env.values()
        ):
            raise ClaudeBackendRefusedError("claude child env contains disallowed keys or values")

        if self._cli_path is None:
            self._cli_path = await anyio.to_thread.run_sync(self._find_cli)

        self._reject_windows_batch_cli(self._cli_path)
        cmd = self._build_command()
        process_env = dict(self._options.env)
        stderr_dest = PIPE if self._options.stderr is not None else None

        try:
            self._process = await anyio.open_process(
                cmd,
                stdin=PIPE,
                stdout=PIPE,
                stderr=stderr_dest,
                cwd=self._cwd,
                env=process_env,
                user=self._options.user,
            )
            _subprocess_cli._ACTIVE_CHILDREN.add(self._process)

            if self._process.stdout:
                self._stdout_stream = TextReceiveStream(self._process.stdout)
            if stderr_dest is PIPE and self._process.stderr:
                self._stderr_stream = TextReceiveStream(self._process.stderr)
                self._stderr_task = _subprocess_cli.spawn_detached(self._handle_stderr())
            if self._process.stdin:
                self._stdin_stream = TextSendStream(self._process.stdin)
            self._ready = True
        except FileNotFoundError as e:
            if self._cwd and not Path(self._cwd).exists():
                error = CLIConnectionError(f"Working directory does not exist: {self._cwd}")
                self._exit_error = error
                raise error from e
            error = CLINotFoundError(f"Claude Code not found at: {self._cli_path}")
            self._exit_error = error
            raise error from e
        except Exception as e:
            error = CLIConnectionError(f"Failed to start Claude Code: {e}")
            self._exit_error = error
            raise error from e


async def _empty_prompt_stream() -> AsyncIterator[dict[str, Any]]:
    return
    yield {}


def _verify_server_info(server_info: Any) -> None:
    if not isinstance(server_info, Mapping):
        raise ClaudeBackendRefusedError("claude handshake missing server info")
    account = server_info.get("account")
    if not isinstance(account, Mapping):
        raise ClaudeBackendRefusedError("claude handshake missing account info")
    if account.get("apiProvider") != "firstParty":
        raise ClaudeBackendRefusedError("claude handshake refused non-firstParty provider")

    api_key_source = account.get("apiKeySource")
    if api_key_source is not None and api_key_source != "none":
        raise ClaudeBackendRefusedError("claude handshake refused non-login apiKeySource")

    token_source = account.get("tokenSource")
    if token_source is not None and token_source not in ALLOWED_LOGIN_TOKEN_SOURCES:
        raise ClaudeBackendRefusedError("claude handshake refused non-login tokenSource")
    if api_key_source != "none" and token_source not in ALLOWED_LOGIN_TOKEN_SOURCES:
        raise ClaudeBackendRefusedError("claude handshake missing login token source")

    if server_info.get("current_permission_mode") != REQUIRED_PERMISSION_MODE:
        raise ClaudeBackendRefusedError("claude handshake refused unexpected permission mode")


def _verify_init_data(data: Any, *, expected_plugin_path: Path) -> None:
    if not isinstance(data, Mapping):
        raise ClaudeBackendRefusedError("claude init message malformed")
    if data.get("apiKeySource") != "none":
        raise ClaudeBackendRefusedError("claude init refused non-login apiKeySource")
    if data.get("permissionMode") != REQUIRED_PERMISSION_MODE:
        raise ClaudeBackendRefusedError("claude init refused unexpected permissionMode")
    if data.get("plugin_errors"):
        raise ClaudeBackendRefusedError("claude init reported plugin errors")

    expected_real = os.path.realpath(str(expected_plugin_path))
    plugins = data.get("plugins")
    if not isinstance(plugins, list) or not any(
        isinstance(p, Mapping)
        and p.get("name") == "loopkit"
        and isinstance(p.get("path"), str)
        and os.path.realpath(p["path"]) == expected_real
        for p in plugins
    ):
        raise ClaudeBackendRefusedError("claude init refused: loopkit plugin not loaded")

    tools = data.get("tools")
    if not isinstance(tools, list) or "Agent" in tools:
        raise ClaudeBackendRefusedError("claude init refused: Agent tool enabled")
    if data.get("mcp_servers"):
        raise ClaudeBackendRefusedError("claude init refused: MCP servers configured")


def _nonneg_int(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 0
    return max(0, int(value))


def _extract_usage_tokens(usage: Mapping[str, Any] | None) -> tuple[int, int]:
    if not isinstance(usage, Mapping):
        return 0, 0
    input_tokens = (
        _nonneg_int(usage.get("input_tokens"))
        + _nonneg_int(usage.get("cache_creation_input_tokens"))
        + _nonneg_int(usage.get("cache_read_input_tokens"))
    )
    output_tokens = _nonneg_int(usage.get("output_tokens"))
    return input_tokens, output_tokens


def _extract_model_usage_tokens(model_usage: Mapping[str, Any] | None) -> tuple[int, int]:
    if not isinstance(model_usage, Mapping):
        return 0, 0
    total_in = 0
    total_out = 0
    for entry in model_usage.values():
        if not isinstance(entry, Mapping):
            continue
        total_in += (
            _nonneg_int(entry.get("inputTokens"))
            + _nonneg_int(entry.get("cacheCreationInputTokens"))
            + _nonneg_int(entry.get("cacheReadInputTokens"))
        )
        total_out += _nonneg_int(entry.get("outputTokens"))
    return total_in, total_out


async def run_claude_backend(
    *,
    backend: str = "claude",
    cwd: str,
    model: str | None = None,
    brief: str,
) -> BackendResult:
    """Run a brief through ClaudeSDKClient after verifying login, mode, settings, and plugin."""
    del backend
    refusal = check_claude_preflight()
    if refusal is not None:
        raise ClaudeBackendRefusedError(refusal)
    model_err = check_claude_model(model, brief)
    if model_err is not None:
        raise ClaudeBackendRefusedError(model_err)

    options = build_claude_options(cwd=cwd, model=model)
    configured_options = configure_can_use_tool(options)
    transport = AllowlistedSubprocessCLITransport(
        prompt=_empty_prompt_stream(),
        options=configured_options,
    )
    client = claude_agent_sdk.ClaudeSDKClient(options=configured_options, transport=transport)

    text_parts: list[str] = []
    usage_by_id: dict[str, tuple[int, int]] = {}
    anon_usages: list[tuple[int, int]] = []
    saw_error = False
    saw_deferred = False
    init_verified = False
    result_msg: ResultMessage | None = None

    await client.connect()
    try:
        server_info = await client.get_server_info()
        _verify_server_info(server_info)
        await client.query(brief)

        stream = client.receive_response()
        try:
            async for message in stream:
                if isinstance(message, SystemMessage) and message.subtype == "init":
                    _verify_init_data(message.data, expected_plugin_path=DEFAULT_PLUGIN_DIR)
                    init_verified = True
                elif isinstance(message, AssistantMessage):
                    if message.parent_tool_use_id is None:
                        for block in message.content:
                            if isinstance(block, TextBlock) and block.text:
                                text_parts.append(block.text)
                        if message.usage is not None:
                            counts = _extract_usage_tokens(message.usage)
                            if message.message_id is not None:
                                usage_by_id[message.message_id] = counts
                            else:
                                anon_usages.append(counts)
                    if message.error is not None:
                        saw_error = True
                elif isinstance(message, ResultMessage):
                    if message.is_error:
                        saw_error = True
                        break
                    if message.deferred_tool_use is not None:
                        saw_deferred = True
                        break
                    result_msg = message
        except ResultError:
            raise RuntimeError("claude query returned an error result") from None
        finally:
            aclose = getattr(stream, "aclose", None)
            if callable(aclose):
                maybe_close = aclose()
                if inspect.isawaitable(maybe_close):
                    await maybe_close
    finally:
        await client.disconnect()

    if saw_error:
        raise RuntimeError("claude query returned an error result")
    if saw_deferred:
        raise RuntimeError("claude query returned a deferred tool use")
    if not init_verified:
        raise ClaudeBackendRefusedError("claude stream ended without verified init")
    if result_msg is None:
        raise RuntimeError("claude query ended without a result message")

    output = result_msg.result if result_msg.result is not None else "\n".join(text_parts)

    input_tokens = 0
    output_tokens = 0
    if result_msg.usage:
        input_tokens, output_tokens = _extract_usage_tokens(result_msg.usage)
    elif result_msg.model_usage:
        input_tokens, output_tokens = _extract_model_usage_tokens(
            cast(Mapping[str, Any], result_msg.model_usage)
        )
    else:
        for inp, out in (*usage_by_id.values(), *anon_usages):
            input_tokens += inp
            output_tokens += out

    return BackendResult(
        output=output,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
    )
