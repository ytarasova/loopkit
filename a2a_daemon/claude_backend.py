"""Claude Agent SDK backend for the localhost A2A daemon (login-only)."""

from __future__ import annotations

import inspect
import os
from collections.abc import AsyncIterator, Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import claude_agent_sdk
from claude_agent_sdk.types import (
    AssistantMessage,
    ClaudeAgentOptions,
    ResultMessage,
    SettingSource,
    TextBlock,
)

DEFAULT_MODEL = "sonnet"
SETTING_SOURCES: tuple[SettingSource, ...] = ("user", "project", "local")
DEFAULT_PLUGIN_DIR = Path(__file__).resolve().parent.parent
ENV_ALLOWLIST: tuple[str, ...] = (
    "PATH",
    "HOME",
    "LANG",
    "TMPDIR",
    "CLAUDE_CONFIG_DIR",
)
FORBIDDEN_ENV_VARS: tuple[str, ...] = (
    "ANTHROPIC_API_KEY",
    "ANTHROPIC_AUTH_TOKEN",
    "CLAUDE_CODE_USE_BEDROCK",
    "CLAUDE_CODE_USE_VERTEX",
)


@dataclass(frozen=True)
class ClaudeResult:
    """Result returned by a Claude Agent SDK query."""

    output: str
    input_tokens: int = 0
    output_tokens: int = 0


class ClaudeBackendRefusedError(RuntimeError):
    """Raised when a forbidden billing or provider environment variable is set."""


def check_claude_env(env: Mapping[str, str] | None = None) -> str | None:
    """Return a refusal reason if any forbidden billing/provider env var is set."""
    source = os.environ if env is None else env
    for name in FORBIDDEN_ENV_VARS:
        if source.get(name):
            return f"claude backend refused while {name} is set"
    return None


def build_claude_env(env: Mapping[str, str] | None = None) -> dict[str, str]:
    """Build a short allowlisted environment and explicitly clear forbidden vars.

    In claude-agent-sdk==0.2.199, SubprocessCLITransport.connect() merges
    options.env on top of os.environ rather than replacing it, so forbidden
    variable names are explicitly set to empty strings here.
    """
    source = os.environ if env is None else env
    child_env = {name: value for name in ENV_ALLOWLIST if (value := source.get(name))}
    for name in FORBIDDEN_ENV_VARS:
        child_env[name] = ""
    return child_env


def build_claude_options(
    *,
    cwd: str,
    model: str | None = None,
    plugin_dir: str | Path | None = None,
    env: Mapping[str, str] | None = None,
) -> ClaudeAgentOptions:
    """Construct ClaudeAgentOptions for a login-only Claude subagent run."""
    resolved_plugin = (
        Path(plugin_dir).resolve() if plugin_dir is not None else DEFAULT_PLUGIN_DIR
    )
    return ClaudeAgentOptions(
        cwd=cwd,
        model=model or DEFAULT_MODEL,
        setting_sources=list(SETTING_SOURCES),
        plugins=[{"type": "local", "path": str(resolved_plugin)}],
        env=build_claude_env(env),
    )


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
    plugin_dir: str | Path | None = None,
    query_fn: Callable[..., AsyncIterator[Any]] | None = None,
) -> ClaudeResult:
    """Run a brief through claude_agent_sdk.query() and return output and token counts."""
    del backend
    refusal = check_claude_env()
    if refusal is not None:
        raise ClaudeBackendRefusedError(refusal)

    options = build_claude_options(cwd=cwd, model=model, plugin_dir=plugin_dir)
    active_query = query_fn if query_fn is not None else claude_agent_sdk.query
    stream = active_query(prompt=brief, options=options)

    text_parts: list[str] = []
    usage_by_id: dict[str, tuple[int, int]] = {}
    anon_usages: list[tuple[int, int]] = []
    assistant_error: str | None = None
    result_msg: ResultMessage | None = None

    try:
        async for message in stream:
            if isinstance(message, AssistantMessage):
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
                    assistant_error = str(message.error)
            elif isinstance(message, ResultMessage):
                result_msg = message
    finally:
        aclose = getattr(stream, "aclose", None)
        if callable(aclose):
            maybe_close = aclose()
            if inspect.isawaitable(maybe_close):
                await maybe_close

    if result_msg is not None and result_msg.is_error:
        raise RuntimeError("claude query returned an error result")
    if result_msg is None and assistant_error is not None:
        raise RuntimeError("claude query failed")

    output = (
        result_msg.result
        if result_msg is not None and result_msg.result
        else "\n".join(text_parts)
    )

    input_tokens = 0
    output_tokens = 0
    if result_msg is not None and result_msg.usage is not None:
        input_tokens, output_tokens = _extract_usage_tokens(result_msg.usage)
    elif result_msg is not None and result_msg.model_usage is not None:
        input_tokens, output_tokens = _extract_model_usage_tokens(result_msg.model_usage)
    else:
        for inp, out in (*usage_by_id.values(), *anon_usages):
            input_tokens += inp
            output_tokens += out

    return ClaudeResult(
        output=output,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
    )
