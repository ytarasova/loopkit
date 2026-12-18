"""Localhost A2A subagent daemon with caller checks, per-backend queues, and audit logging."""

from __future__ import annotations

import asyncio
import contextvars
import hashlib
import hmac
import inspect
import json
import logging
import os
import re
import secrets
import socket
import stat
import threading
import time
from collections.abc import Awaitable, Callable, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Suppress a2a-sdk legacy OTEL DeprecationWarning before importing any a2a modules.
os.environ.setdefault("OTEL_INSTRUMENTATION_A2A_SDK_ENABLED", "false")

import uvicorn  # noqa: E402
from a2a.server.agent_execution import AgentExecutor, RequestContext  # noqa: E402
from a2a.server.context import ServerCallContext  # noqa: E402
from a2a.server.events.event_queue_v2 import EventQueue  # noqa: E402
from a2a.server.request_handlers import DefaultRequestHandler  # noqa: E402
from a2a.server.routes.agent_card_routes import create_agent_card_routes  # noqa: E402
from a2a.server.routes.jsonrpc_routes import create_jsonrpc_routes  # noqa: E402
from a2a.server.tasks import InMemoryTaskStore, TaskUpdater  # noqa: E402
from a2a.types import (  # noqa: E402
    AgentCapabilities,
    AgentCard,
    AgentInterface,
    AgentSkill,
    Message,
    Part,
    SendMessageRequest,
    Task,
    TaskState,
    TaskStatus,
)
from a2a.utils.errors import (  # noqa: E402
    InvalidParamsError,
    PushNotificationNotSupportedError,
    UnsupportedOperationError,
)
from starlette.applications import Starlette  # noqa: E402
from starlette.requests import Request  # noqa: E402
from starlette.responses import JSONResponse, Response  # noqa: E402
from starlette.routing import Route  # noqa: E402

from a2a_daemon.claude_backend import (  # noqa: E402
    check_claude_env,
    check_claude_model,
    check_claude_preflight,
    run_claude_backend,
    scrub_process_env,
)
from a2a_daemon.types import BackendResult  # noqa: E402

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 7401
MAX_BODY_BYTES = 65536
MAX_BRIEF_CHARS = 8000
MAX_SUMMARY_CHARS = 1600
MAX_ENV_SCAN_DEPTH = 32
MAX_ENV_SCAN_DIRS = 4096
MAX_ENV_SCAN_ENTRIES = 50000
DEFAULT_QUEUE_TIMEOUT = 600.0

CONCURRENCY_CAPS: dict[str, int] = {
    "claude": 2,
    "agy": 4,
}
ALLOWED_BACKENDS = frozenset(CONCURRENCY_CAPS.keys())
ALLOWED_METADATA_KEYS = frozenset({"backend", "model", "cwd", "caller_has_api_key"})
ENV_ALLOWED_NAMES = frozenset({".env.example", ".env.sample"})
ENV_SKIP_DIRS = frozenset({".git", "node_modules", ".venv"})
STRIPPED_HEADER_BYTES = frozenset({b"authorization", b"proxy-authorization", b"cookie"})
RPC_FIXED_ERRORS: dict[int, str] = {
    -32700: "Invalid JSON payload",
    -32600: "Invalid JSON-RPC request",
    -32601: "Method not found",
    -32602: "Invalid request parameters",
    -32603: "Internal server error",
    -32001: "Task not found",
    -32002: "Task cannot be canceled",
    -32003: "Push notifications are not supported",
    -32004: "Operation is not supported",
    -32005: "Incompatible content types",
    -32006: "Invalid agent response",
    -32007: "Extended agent card is not configured",
    -32008: "Extension support required",
    -32009: "Unsupported A2A protocol version",
}
GUARD_FIXED_ERRORS = frozenset({
    "push notifications are not supported",
    "follow-up messages on an existing task are not supported",
    "message must contain at least one text part",
    "task is no longer accepting steering",
    "context does not match task context",
    "only text parts are allowed",
    "brief must not be empty",
    "brief exceeds 8000 character limit",
    "invalid brief",
    "unknown metadata key",
    "steer backend does not match running task",
    "steer cwd does not match running task",
    "invalid model",
    "steer model does not match running task",
    "caller_has_api_key must be a boolean",
    "opus model requires brief first line starting with Review, Verify, Design or Diagnose",
    "claude backend refused while ANTHROPIC_API_KEY is set",
    "claude backend refused when caller has API key",
    "cwd must be an existing directory",
    "no allowed roots configured",
    "cwd cannot overlap daemon home directory",
    "cwd is outside allowed roots",
    "cwd contains an unreadable directory",
    "cwd exceeds scan limit",
    "cwd contains a forbidden .env file",
    "cwd contains a directory symlink overlapping daemon home",
    "cwd contains a directory symlink outside allowed root",
})
_MUTED_SDK_LOGGERS = frozenset({
    "a2a.server.routes.jsonrpc_dispatcher",
    "a2a.utils.version_validator",
})

OPUS_TITLE_RE = re.compile(r"^(?:Review|Verify|Design|Diagnose)(?:\b|$)")
MODEL_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}")
SAFE_TASK_ID_RE = re.compile(r"[A-Za-z0-9._-]{1,128}")

logger = logging.getLogger("a2a_daemon")
_rpc_already_audited: contextvars.ContextVar[bool] = contextvars.ContextVar("_rpc_already_audited", default=False)


class _SdkLogFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if record.name in _MUTED_SDK_LOGGERS:
            return False
        if record.name == "a2a" or record.name.startswith("a2a."):
            return record.levelno >= logging.INFO
        return True


def configure_logging() -> None:
    """Keep a2a SDK loggers at INFO+ and block dispatcher/version loggers that echo raw inputs."""
    sdk_filter = _SdkLogFilter()
    for muted_name in _MUTED_SDK_LOGGERS:
        logging.getLogger(muted_name)
    for name, obj in [("a2a", logging.getLogger("a2a")), *list(logging.Logger.manager.loggerDict.items())]:
        if isinstance(obj, logging.Logger) and (name == "a2a" or name.startswith("a2a.")):
            if (name == "a2a" and obj.level == logging.NOTSET) or (
                obj.level != logging.NOTSET and obj.level < logging.INFO
            ):
                obj.setLevel(logging.INFO)
            if not any(isinstance(f, _SdkLogFilter) for f in obj.filters):
                obj.addFilter(sdk_filter)
    for target_logger in (logging.getLogger(), logging.getLogger("a2a")):
        for handler in target_logger.handlers:
            if not any(isinstance(f, _SdkLogFilter) for f in handler.filters):
                handler.addFilter(sdk_filter)


BackendFn = Callable[..., Awaitable[BackendResult] | BackendResult]


DEFAULT_BACKENDS: dict[str, BackendFn] = {
    "claude": run_claude_backend,
}


async def stub_backend(
    *,
    backend: str,
    cwd: str,
    model: str | None,
    brief: str,
) -> BackendResult:
    """Stub backend used until steps 3 and 4 wire real agy and claude runners."""
    del cwd, brief
    return BackendResult(
        output=f"stub ok (backend={backend}, model={model or 'default'})",
        input_tokens=0,
        output_tokens=0,
    )


@dataclass(frozen=True)
class TaskSpec:
    """Validated metadata fields for a task."""

    backend: str
    model: str | None
    cwd: str
    caller_has_api_key: bool


def resolve_home(home: str | Path | None = None) -> Path:
    """Resolve the daemon state directory from argument, LOOPKIT_A2A_HOME, or ~/.loopkit/a2a."""
    if home is not None:
        raw = str(home)
    else:
        env_home = os.environ.get("LOOPKIT_A2A_HOME")
        raw = env_home if env_home else os.path.join("~", ".loopkit", "a2a")
    expanded = os.path.expanduser(raw)
    abs_path = os.path.abspath(expanded)
    parent = os.path.realpath(os.path.dirname(abs_path))
    return Path(parent) / os.path.basename(abs_path)


def _write_all(fd: int, data: bytes) -> None:
    view = memoryview(data)
    while view:
        written = os.write(fd, view)
        if written <= 0:
            raise OSError("short write returned 0 bytes")
        view = view[written:]


def ensure_secure_dir(path: Path) -> Path:
    """Create path with mode 0700 if missing, and verify via pinned fd it is an unlinked 0700 dir."""
    path.parent.mkdir(parents=True, exist_ok=True)
    created = False
    try:
        os.mkdir(path, 0o700)
        created = True
    except FileExistsError:
        pass
    flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(path, flags)
    except OSError as exc:
        raise RuntimeError(f"secure directory check failed for {path}: {exc}") from exc
    try:
        if created:
            os.fchmod(fd, 0o700)
        st = os.fstat(fd)
        if not stat.S_ISDIR(st.st_mode):
            raise RuntimeError(f"secure directory check failed for {path}: not a real directory")
        if st.st_uid != os.getuid():
            raise RuntimeError(f"secure directory check failed for {path}: unexpected owner")
        if stat.S_IMODE(st.st_mode) != 0o700:
            raise RuntimeError(f"secure directory check failed for {path}: mode must be 0700")
    finally:
        os.close(fd)
    return Path(os.path.realpath(path))


def _write_private_file(target: Path, data: bytes, *, atomic: bool = False) -> Path:
    write_path = (
        target.parent / f".{target.name}.{os.getpid()}.{secrets.token_hex(6)}"
        if atomic
        else target
    )
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(write_path, flags, 0o600)
    try:
        os.fchmod(fd, 0o600)
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or stat.S_IMODE(st.st_mode) != 0o600:
            raise RuntimeError("private file permissions or ownership invalid")
        _write_all(fd, data)
        os.fsync(fd)
    except BaseException:
        os.close(fd)
        try:
            os.unlink(write_path)
        except OSError:
            pass
        raise
    os.close(fd)
    if atomic:
        try:
            os.replace(write_path, target)
        except BaseException:
            try:
                os.unlink(write_path)
            except OSError:
                pass
            raise
        final_st = os.lstat(target)
        if (
            stat.S_ISLNK(final_st.st_mode)
            or not stat.S_ISREG(final_st.st_mode)
            or final_st.st_uid != os.getuid()
            or stat.S_IMODE(final_st.st_mode) != 0o600
        ):
            raise RuntimeError("token file permissions or ownership invalid after replace")
    return target


def write_token_file(home: Path) -> str:
    """Generate a 32-byte bearer token and atomically place it at <home>/token mode 0600."""
    token = secrets.token_hex(32)
    _write_private_file(home / "token", (token + "\n").encode("ascii"), atomic=True)
    return token


class AuditLog:
    """Append-only 0600 JSONL audit writer using O_APPEND|O_NOFOLLOW|O_NONBLOCK."""

    def __init__(self, path: Path) -> None:
        self.path = path
        flags = (
            os.O_WRONLY
            | os.O_CREAT
            | os.O_APPEND
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_NONBLOCK", 0)
        )
        fd = os.open(path, flags, 0o600)
        try:
            st = os.fstat(fd)
            if not stat.S_ISREG(st.st_mode):
                raise RuntimeError("audit.jsonl must be a regular file")
            if st.st_uid != os.getuid():
                raise RuntimeError("audit.jsonl owner mismatch")
            if stat.S_IMODE(st.st_mode) != 0o600:
                raise RuntimeError("audit.jsonl mode must be 0600")
        except BaseException:
            os.close(fd)
            raise
        self._fd = fd
        self._lock = threading.Lock()

    def write(
        self,
        *,
        caller: str | None = None,
        task_id: str | None = None,
        backend: str | None = None,
        model: str | None = None,
        cwd: str | None = None,
        brief_sha256: str | None = None,
        brief_length: int | None = None,
        final_state: str,
        duration: float | None = None,
        tokens: dict[str, int] | None = None,
        output_path: str | None = None,
        refusal_reason: str | None = None,
        permission: dict[str, Any] | None = None,
    ) -> None:
        record: dict[str, Any] = {
            "time": datetime.now(timezone.utc).isoformat(),
            "caller": caller,
            "task_id": task_id,
            "backend": backend,
            "model": model,
            "cwd": cwd,
            "brief_sha256": brief_sha256,
            "brief_length": brief_length,
            "final_state": final_state,
            "duration": duration,
            "tokens": tokens,
            "output_path": output_path,
            "refusal_reason": refusal_reason,
        }
        if permission is not None:
            record["permission"] = permission
        line = (json.dumps(record, separators=(",", ":")) + "\n").encode("utf-8")
        with self._lock:
            _write_all(self._fd, line)

    def close(self) -> None:
        with self._lock:
            if self._fd >= 0:
                os.close(self._fd)
                self._fd = -1


def is_forbidden_env_name(name: str) -> bool:
    """Return True if filename is .env, .env.*, or *.env (except .env.example / .env.sample)."""
    lowered = name.lower()
    if lowered in ENV_ALLOWED_NAMES:
        return False
    return lowered == ".env" or lowered.startswith(".env.") or lowered.endswith(".env")


def load_allowed_roots(home: Path) -> list[Path]:
    """Read realpath-resolved allowed workspace roots from <home>/allow.txt."""
    allow_file = home / "allow.txt"
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        fd = os.open(allow_file, flags)
    except OSError:
        return []
    try:
        st = os.fstat(fd)
        if (
            not stat.S_ISREG(st.st_mode)
            or st.st_uid != os.getuid()
            or (stat.S_IMODE(st.st_mode) & 0o022) != 0
        ):
            os.close(fd)
            return []
    except OSError:
        os.close(fd)
        return []
    try:
        with os.fdopen(fd, "r", encoding="utf-8") as fh:
            raw = fh.read()
    except (OSError, UnicodeDecodeError, ValueError):
        return []

    roots: list[Path] = []
    for line in raw.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        try:
            expanded = os.path.expanduser(stripped)
            if not os.path.isabs(expanded):
                continue
            roots.append(Path(os.path.realpath(expanded)))
        except ValueError:
            return []
    return roots


def _ancestor_ids(path: Path) -> list[tuple[Path, tuple[int, int]]]:
    chain: list[tuple[Path, tuple[int, int]]] = []
    for cur in (path, *path.parents):
        st = os.stat(cur)
        chain.append((cur, (st.st_dev, st.st_ino)))
    return chain


def check_cwd_and_env(cwd: str, home: Path) -> tuple[str | None, str | None]:
    """Validate task cwd against allow.txt, <home> overlap, and forbidden .env files."""
    if not cwd or not os.path.isabs(cwd):
        return None, "cwd must be an existing directory under an allowed root"
    roots = load_allowed_roots(home)
    if not roots:
        return None, "no allowed roots configured"
    try:
        resolved_cwd = Path(os.path.realpath(cwd))
        cwd_st = os.stat(resolved_cwd)
    except (OSError, ValueError):
        return None, "cwd must be an existing directory"
    if not stat.S_ISDIR(cwd_st.st_mode):
        return None, "cwd must be an existing directory"

    cwd_chain = _ancestor_ids(resolved_cwd)
    home_chain = _ancestor_ids(Path(os.path.realpath(home)))
    cwd_ids = {ident for _, ident in cwd_chain}
    home_ids = {ident for _, ident in home_chain}
    home_id = home_chain[0][1]
    if home_id in cwd_ids or cwd_chain[0][1] in home_ids:
        return None, "cwd cannot overlap daemon home directory"

    root_ids: set[tuple[int, int]] = set()
    for root in roots:
        try:
            rst = os.stat(root)
        except OSError:
            continue
        root_ids.add((rst.st_dev, rst.st_ino))

    matched_idx = next((i for i, (_, ident) in enumerate(cwd_chain) if ident in root_ids), None)
    if matched_idx is None:
        return None, "cwd is outside allowed roots"
    matched_root_id = cwd_chain[matched_idx][1]

    for anc, _ in cwd_chain[1 : matched_idx + 1]:
        try:
            with os.scandir(anc) as it:
                if any(is_forbidden_env_name(entry.name) for entry in it):
                    return None, "cwd contains a forbidden .env file"
        except OSError:
            return None, "cwd contains an unreadable directory"

    visited: set[tuple[int, int]] = set()
    stack: list[tuple[Path, int]] = [(resolved_cwd, 0)]
    entries_seen = 0
    while stack:
        cur, depth = stack.pop()
        if depth > MAX_ENV_SCAN_DEPTH:
            return None, "cwd exceeds scan limit"
        try:
            st = os.stat(cur)
        except FileNotFoundError:
            continue
        except OSError:
            return None, "cwd contains an unreadable directory"
        if not stat.S_ISDIR(st.st_mode):
            continue
        ident = (st.st_dev, st.st_ino)
        if ident in visited:
            continue
        if len(visited) >= MAX_ENV_SCAN_DIRS:
            return None, "cwd exceeds scan limit"
        visited.add(ident)
        try:
            with os.scandir(cur) as it:
                for entry in it:
                    entries_seen += 1
                    if entries_seen > MAX_ENV_SCAN_ENTRIES:
                        return None, "cwd exceeds scan limit"
                    if is_forbidden_env_name(entry.name):
                        return None, "cwd contains a forbidden .env file"
                    if entry.name in ENV_SKIP_DIRS:
                        continue
                    try:
                        is_link = entry.is_symlink()
                        is_sub_dir = entry.is_dir(follow_symlinks=True)
                    except OSError:
                        return None, "cwd contains an unreadable directory"
                    if not is_sub_dir:
                        continue
                    if is_link:
                        try:
                            target = Path(os.path.realpath(entry.path))
                            target_chain = _ancestor_ids(target)
                        except (OSError, ValueError):
                            return None, "cwd contains an unreadable directory"
                        target_ids = {tid for _, tid in target_chain}
                        if home_id in target_ids or target_chain[0][1] in home_ids:
                            return None, "cwd contains a directory symlink overlapping daemon home"
                        if matched_root_id not in target_ids:
                            return None, "cwd contains a directory symlink outside allowed root"
                        stack.append((target, depth + 1))
                    else:
                        stack.append((Path(entry.path), depth + 1))
        except OSError:
            return None, "cwd contains an unreadable directory"

    return str(resolved_cwd), None


def check_api_key(backend: str, caller_has_api_key: bool) -> str | None:
    """Refuse claude tasks when billing/provider env vars, unsafe settings, or caller API key are present."""
    if backend != "claude":
        return None
    env_err = check_claude_preflight()
    if env_err is not None:
        return env_err
    if caller_has_api_key:
        return "claude backend refused when caller has API key"
    return None


def parse_metadata(raw: dict[str, Any]) -> tuple[TaskSpec | None, str | None]:
    """Validate strict metadata schema: backend, model, cwd, caller_has_api_key."""
    if not isinstance(raw, dict):
        return None, "metadata must be an object"
    unknown = set(raw.keys()) - ALLOWED_METADATA_KEYS
    if unknown:
        return None, "unknown metadata key"

    backend_val = raw.get("backend", "agy")
    if not isinstance(backend_val, str) or backend_val not in ALLOWED_BACKENDS:
        return None, "invalid backend"

    cwd_val = raw.get("cwd")
    if not isinstance(cwd_val, str) or not cwd_val:
        return None, "cwd is required"

    if "model" in raw and raw["model"] is not None:
        model_val = raw["model"]
        if not isinstance(model_val, str) or not MODEL_RE.fullmatch(model_val):
            return None, "invalid model"
    else:
        model_val = "sonnet" if backend_val == "claude" else None

    caller_key = raw.get("caller_has_api_key", False)
    if type(caller_key) is not bool:
        return None, "caller_has_api_key must be a boolean"

    return (
        TaskSpec(
            backend=backend_val,
            model=model_val,
            cwd=cwd_val,
            caller_has_api_key=caller_key,
        ),
        None,
    )


def extract_brief(message: Message | None) -> tuple[str | None, str | None, int | None, str | None]:
    """Extract text-only brief, computing sha256 and length without returning brief on error."""
    if message is None or len(message.parts) == 0:
        return None, None, None, "message must contain at least one text part"

    chunks: list[str] = []
    for part in message.parts:
        if part.WhichOneof("content") != "text":
            return None, None, None, "only text parts are allowed"
        chunks.append(part.text)

    brief = "\n".join(chunks)
    if not brief:
        return None, None, 0, "brief must not be empty"

    brief_sha256 = hashlib.sha256(brief.encode("utf-8")).hexdigest()
    brief_length = len(brief)
    if brief_length > MAX_BRIEF_CHARS:
        return None, brief_sha256, brief_length, "brief exceeds 8000 character limit"
    return brief, brief_sha256, brief_length, None


def check_opus_rule(model: str | None, brief: str) -> str | None:
    """Require opus and fable tasks to begin with Review, Verify, Design, or Diagnose."""
    if model and ("opus" in model.lower() or "fable" in model.lower()):
        first_line = brief.split("\n", 1)[0]
        if not OPUS_TITLE_RE.match(first_line):
            tier = "fable" if "fable" in model.lower() else "opus"
            return (
                f"{tier} model requires brief first line starting with "
                "Review, Verify, Design or Diagnose"
            )
    return None


def _write_output_file(out_dir: Path, task_id: str, content: str) -> Path:
    if not SAFE_TASK_ID_RE.fullmatch(task_id) or task_id in {".", ".."}:
        raise ValueError("invalid task id for output file")
    return _write_private_file(out_dir / f"{task_id}.md", content.encode("utf-8"), atomic=False)


def _clean_caller(value: Any) -> str | None:
    text = (value.decode("latin-1") if isinstance(value, bytes) else str(value)).strip()
    return text[:128] if text else None


def _extract_caller(headers: Mapping[str, Any] | None) -> str | None:
    if not isinstance(headers, Mapping):
        return None
    for key, val in headers.items():
        if key.lower() == "x-loopkit-session":
            return _clean_caller(val)
    return None


class NoHistoryTaskStore(InMemoryTaskStore):
    """InMemoryTaskStore that never persists task.history."""

    async def save(self, task: Task, context: ServerCallContext) -> None:
        if len(task.history) > 0:
            task.ClearField("history")
        await super().save(task, context)


class GuardedRequestHandler(DefaultRequestHandler):
    """RequestHandler that blocks push configs, empty parts, and non-steerable follow-ups."""

    async def on_message_send(self, params: SendMessageRequest, context: ServerCallContext) -> Message | Task:
        if params.HasField("configuration") and params.configuration.HasField("task_push_notification_config"):
            raise PushNotificationNotSupportedError(message="push notifications are not supported")
        if params.message.task_id:
            if (
                isinstance(self.agent_executor, DaemonAgentExecutor)
                and self.agent_executor.can_steer(params.message.task_id)
            ):
                if len(params.message.parts) == 0:
                    raise InvalidParamsError(message="message must contain at least one text part")
                return await self.agent_executor.steer(params, context, self.task_store)
            raise UnsupportedOperationError(message="follow-up messages on an existing task are not supported")
        if len(params.message.parts) == 0:
            raise InvalidParamsError(message="message must contain at least one text part")
        return await super().on_message_send(params, context)


class DaemonAgentExecutor(AgentExecutor):
    """Single AgentExecutor dispatching validated tasks through per-backend queues."""

    def __init__(
        self,
        *,
        home: Path,
        audit: AuditLog,
        backends: dict[str, BackendFn] | None = None,
        queue_timeout: float = DEFAULT_QUEUE_TIMEOUT,
        claude_startup_refusal: str | None = None,
        claude_disable_hooks: bool = False,
    ) -> None:
        self._claude_disable_hooks = claude_disable_hooks
        self._home = home
        self._out_dir = home / "out"
        self._audit = audit
        self._backends: dict[str, BackendFn] = (
            dict(DEFAULT_BACKENDS) if backends is None else dict(backends)
        )
        self._queue_timeout = queue_timeout
        self._claude_startup_refusal = claude_startup_refusal
        self._semaphores: dict[str, asyncio.Semaphore] = {
            name: asyncio.Semaphore(cap) for name, cap in CONCURRENCY_CAPS.items()
        }
        self._active_backends: dict[str, Any] = {}
        self._task_specs: dict[str, TaskSpec] = {}
        self._task_cwds: dict[str, str] = {}
        self._canceled_tasks: set[str] = set()
        self._task_done: dict[str, asyncio.Event] = {}

    async def _check_runtime(self, spec: TaskSpec) -> tuple[str | None, str | None]:
        if spec.backend == "claude" and self._claude_startup_refusal is not None:
            return None, self._claude_startup_refusal
        api_err = check_api_key(spec.backend, spec.caller_has_api_key)
        if api_err is not None:
            return None, api_err
        return await asyncio.to_thread(check_cwd_and_env, spec.cwd, self._home)

    async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
        started_at = time.monotonic()
        task_id = context.task_id
        context_id = context.context_id
        if not task_id or not context_id:
            raise RuntimeError("RequestContext missing task_id or context_id")

        audit_ctx: dict[str, Any] = {
            "caller": _extract_caller(context.call_context.state.get("headers")),
            "task_id": task_id,
            "backend": None,
            "model": None,
            "cwd": None,
            "brief_sha256": None,
            "brief_length": None,
        }
        audited = False
        sem: asyncio.Semaphore | None = None
        acquired = False
        updater: TaskUpdater | None = None
        done_evt = asyncio.Event()
        self._task_done[task_id] = done_evt

        def _write_audit(final_state: str, **extra: Any) -> None:
            nonlocal audited
            self._audit.write(
                **{**audit_ctx, **extra},
                final_state=final_state,
                duration=round(time.monotonic() - started_at, 6),
            )
            audited = True

        async def _fail(reason: str, *, final_state: str = "refused") -> None:
            _write_audit(final_state, refusal_reason=reason)
            logger.info("task=%s state=%s reason=%s", task_id, final_state, reason)
            if updater is not None:
                await updater.failed(updater.new_agent_message([Part(text=reason)]))

        try:
            await event_queue.enqueue_event(
                Task(
                    id=task_id,
                    context_id=context_id,
                    status=TaskStatus(state=TaskState.TASK_STATE_SUBMITTED),
                )
            )
            updater = TaskUpdater(event_queue, task_id, context_id)

            brief, brief_sha256, brief_length, brief_err = extract_brief(context.message)
            spec, meta_err = parse_metadata(context.metadata)
            audit_ctx.update(
                backend=spec.backend if spec else None,
                model=spec.model if spec else None,
                cwd=spec.cwd if spec else None,
                brief_sha256=brief_sha256,
                brief_length=brief_length,
            )

            if meta_err is not None:
                await _fail(meta_err)
                return
            assert spec is not None
            if brief_err is not None:
                await _fail(brief_err)
                return
            assert brief is not None

            opus_err = (
                check_claude_model(spec.model, brief)
                if spec.backend == "claude"
                else check_opus_rule(spec.model, brief)
            )
            if opus_err is not None:
                await _fail(opus_err)
                return

            resolved_cwd, runtime_err = await self._check_runtime(spec)
            if runtime_err is not None or resolved_cwd is None:
                await _fail(runtime_err or "cwd validation failed")
                return

            sem = self._semaphores[spec.backend]
            waited = sem.locked()
            try:
                if waited:
                    await asyncio.wait_for(sem.acquire(), timeout=self._queue_timeout)
                else:
                    await sem.acquire()
                acquired = True
            except TimeoutError:
                await _fail("task timed out waiting in queue", final_state="failed")
                return

            if waited:
                # Re-run cwd, .env, and API key checks after waiting in the queue.
                resolved_cwd, runtime_err = await self._check_runtime(spec)
                if runtime_err is not None or resolved_cwd is None:
                    await _fail(runtime_err or "cwd validation failed")
                    return

            if task_id in self._canceled_tasks:
                _write_audit("canceled")
                return

            await updater.start_work()
            logger.info("task=%s state=working backend=%s", task_id, spec.backend)

            backend_fn = self._backends.get(spec.backend, stub_backend)
            self._task_specs[task_id] = spec
            self._task_cwds[task_id] = resolved_cwd
            if hasattr(backend_fn, "run_task"):
                self._active_backends[task_id] = backend_fn
                if task_id in self._canceled_tasks:
                    _write_audit("canceled")
                    return
                maybe = backend_fn.run_task(
                    task_id=task_id,
                    backend=spec.backend,
                    cwd=resolved_cwd,
                    model=spec.model,
                    brief=brief,
                    caller=audit_ctx["caller"],
                    brief_sha256=brief_sha256,
                    brief_length=brief_length,
                )
            else:
                backend_kwargs: dict[str, Any] = {
                    "backend": spec.backend,
                    "cwd": resolved_cwd,
                    "model": spec.model,
                    "brief": brief,
                }
                try:
                    sig = inspect.signature(backend_fn)
                    if "daemon_home" in sig.parameters or any(
                        p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
                    ):
                        backend_kwargs["daemon_home"] = self._home
                    # Daemon-side switch only; never read from task metadata.
                    if spec.backend == "claude" and "disable_hooks" in sig.parameters:
                        backend_kwargs["disable_hooks"] = self._claude_disable_hooks
                except (TypeError, ValueError):
                    pass
                maybe = backend_fn(**backend_kwargs)
            result = await maybe if inspect.isawaitable(maybe) else maybe
            if task_id in self._canceled_tasks:
                if not audited:
                    _write_audit("canceled")
                return

            out_path = await asyncio.to_thread(_write_output_file, self._out_dir, task_id, result.output)
            tokens = {
                "input": result.input_tokens,
                "output": result.output_tokens,
                "total": result.input_tokens + result.output_tokens,
            }
            summary = result.output[:MAX_SUMMARY_CHARS]
            await updater.add_artifact(
                [Part(text=summary)],
                name="summary",
                metadata={"output_path": str(out_path), "tokens": tokens},
            )
            _write_audit("completed", cwd=resolved_cwd, tokens=tokens, output_path=str(out_path))
            await updater.complete()
            logger.info("task=%s state=completed backend=%s", task_id, spec.backend)
        except asyncio.CancelledError:
            if not audited:
                _write_audit("canceled")
            if task_id in self._canceled_tasks:
                return
            raise
        except Exception:
            if task_id in self._canceled_tasks:
                if not audited:
                    _write_audit("canceled")
                return
            if not audited:
                _write_audit("failed", refusal_reason="backend execution failed")
            if updater is not None:
                try:
                    await updater.failed(updater.new_agent_message([Part(text="backend execution failed")]))
                except Exception:
                    pass
            logger.info("task=%s state=failed reason=backend execution failed", task_id)
            return
        finally:
            self._active_backends.pop(task_id, None)
            self._task_specs.pop(task_id, None)
            self._task_cwds.pop(task_id, None)
            self._canceled_tasks.discard(task_id)
            if acquired and sem is not None:
                sem.release()
            done_evt_to_set = self._task_done.pop(task_id, None)
            if done_evt_to_set is not None:
                done_evt_to_set.set()

    def can_steer(self, task_id: str) -> bool:
        backend = self._active_backends.get(task_id)
        return backend is not None and hasattr(backend, "can_steer") and bool(backend.can_steer(task_id))

    async def steer(self, params: SendMessageRequest, context: ServerCallContext, task_store: Any) -> Task:
        task_id = params.message.task_id
        caller = _extract_caller(context.state.get("headers"))
        active = self._active_backends.get(task_id)
        running_spec = self._task_specs.get(task_id)
        running_cwd = self._task_cwds.get(task_id)

        def _refuse_steer(
            reason: str,
            *,
            brief_sha256: str | None = None,
            brief_length: int | None = None,
        ) -> None:
            self._audit.write(
                caller=caller,
                task_id=task_id,
                backend=running_spec.backend if running_spec else None,
                model=running_spec.model if running_spec else None,
                cwd=running_cwd,
                brief_sha256=brief_sha256,
                brief_length=brief_length,
                final_state="refused",
                refusal_reason=reason,
            )
            _rpc_already_audited.set(True)
            raise InvalidParamsError(message=reason)

        if active is None or running_spec is None or running_cwd is None or not self.can_steer(task_id):
            raise UnsupportedOperationError(message="follow-up messages on an existing task are not supported")

        task = await task_store.get(task_id, context)
        if task is None:
            raise UnsupportedOperationError(message="follow-up messages on an existing task are not supported")
        if params.message.context_id and task.context_id != params.message.context_id:
            _refuse_steer("context does not match task context")

        brief, brief_sha256, brief_length, brief_err = extract_brief(params.message)
        if brief_err is not None or brief is None:
            _refuse_steer(brief_err or "invalid brief", brief_sha256=brief_sha256, brief_length=brief_length)
        assert brief is not None

        raw_meta = RequestContext(call_context=context, request=params, task_id=task_id).metadata
        steer_caller_key = running_spec.caller_has_api_key
        if raw_meta:
            unknown = set(raw_meta.keys()) - ALLOWED_METADATA_KEYS
            if unknown:
                _refuse_steer("unknown metadata key", brief_sha256=brief_sha256, brief_length=brief_length)
            if "backend" in raw_meta and raw_meta["backend"] != running_spec.backend:
                _refuse_steer("steer backend does not match running task", brief_sha256=brief_sha256, brief_length=brief_length)
            if "cwd" in raw_meta and raw_meta["cwd"] is not None:
                raw_cwd = raw_meta["cwd"]
                if not isinstance(raw_cwd, str):
                    _refuse_steer("steer cwd does not match running task", brief_sha256=brief_sha256, brief_length=brief_length)
                try:
                    resolved_steer_cwd = os.path.realpath(raw_cwd)
                except (OSError, ValueError):
                    _refuse_steer("steer cwd does not match running task", brief_sha256=brief_sha256, brief_length=brief_length)
                if resolved_steer_cwd != running_cwd:
                    _refuse_steer("steer cwd does not match running task", brief_sha256=brief_sha256, brief_length=brief_length)
            if "model" in raw_meta and raw_meta["model"] is not None:
                mval = raw_meta["model"]
                if not isinstance(mval, str) or not MODEL_RE.fullmatch(mval):
                    _refuse_steer("invalid model", brief_sha256=brief_sha256, brief_length=brief_length)
                if mval != running_spec.model:
                    _refuse_steer("steer model does not match running task", brief_sha256=brief_sha256, brief_length=brief_length)
            if "caller_has_api_key" in raw_meta:
                ck_val = raw_meta["caller_has_api_key"]
                if type(ck_val) is not bool:
                    _refuse_steer("caller_has_api_key must be a boolean", brief_sha256=brief_sha256, brief_length=brief_length)
                steer_caller_key = steer_caller_key or ck_val
        if opus_err := check_opus_rule(running_spec.model, brief):
            _refuse_steer(opus_err, brief_sha256=brief_sha256, brief_length=brief_length)

        _, runtime_err = await self._check_runtime(
            TaskSpec(
                backend=running_spec.backend,
                model=running_spec.model,
                cwd=running_cwd,
                caller_has_api_key=steer_caller_key,
            )
        )
        if runtime_err is not None:
            _refuse_steer(runtime_err, brief_sha256=brief_sha256, brief_length=brief_length)

        wait = not (params.HasField("configuration") and params.configuration.return_immediately)
        done_evt = self._task_done.get(task_id)
        try:
            await active.steer(
                task_id,
                brief=brief,
                caller=caller,
                brief_sha256=brief_sha256,
                brief_length=brief_length,
                wait=wait,
            )
        except (RuntimeError, asyncio.CancelledError):
            self._audit.write(
                caller=caller,
                task_id=task_id,
                backend=running_spec.backend,
                model=running_spec.model,
                cwd=running_cwd,
                brief_sha256=brief_sha256,
                brief_length=brief_length,
                final_state="refused",
                refusal_reason="task is no longer accepting steering",
            )
            _rpc_already_audited.set(True)
            raise UnsupportedOperationError(message="task is no longer accepting steering") from None
        self._audit.write(
            caller=caller,
            task_id=task_id,
            backend=running_spec.backend,
            model=running_spec.model,
            cwd=running_cwd,
            brief_sha256=brief_sha256,
            brief_length=brief_length,
            final_state="steered",
        )
        if wait:
            if done_evt is not None:
                await done_evt.wait()
            deadline = time.monotonic() + 2.0
            terminal_states = {
                TaskState.TASK_STATE_COMPLETED,
                TaskState.TASK_STATE_FAILED,
                TaskState.TASK_STATE_CANCELED,
            }
            while True:
                refreshed = await task_store.get(task_id, context)
                if refreshed is not None and refreshed.status.state in terminal_states:
                    if refreshed.status.state != TaskState.TASK_STATE_COMPLETED or len(refreshed.artifacts) > 0:
                        return refreshed
                if time.monotonic() >= deadline:
                    return refreshed if refreshed is not None else task
                await asyncio.sleep(0.01)
        refreshed = await task_store.get(task_id, context)
        return refreshed if refreshed is not None else task

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        task_id = context.task_id
        context_id = context.context_id
        if task_id:
            self._canceled_tasks.add(task_id)
        if task_id and context_id:
            updater = TaskUpdater(event_queue, task_id, context_id)
            await updater.cancel()
        if task_id:
            active = self._active_backends.get(task_id)
            if active is not None and hasattr(active, "cancel_task"):
                await active.cancel_task(task_id)


class GuardMiddleware:
    """Outermost ASGI middleware enforcing Origin, Host, Bearer token, and 64 KiB body cap."""

    def __init__(self, app: Any, *, port: int, token: str, audit: AuditLog) -> None:
        self._app = app
        self._allowed_hosts = frozenset({f"127.0.0.1:{port}", f"localhost:{port}"})
        self._expected_auth = ("Bearer " + token).encode("ascii")
        self._audit = audit

    async def _refuse(
        self,
        send: Callable[[dict[str, Any]], Awaitable[None]],
        status: int,
        reason: str,
        caller: str | None,
        *,
        extra_headers: list[tuple[bytes, bytes]] | None = None,
    ) -> None:
        self._audit.write(caller=caller, final_state="refused", refusal_reason=reason)
        logger.info("http_refused status=%d reason=%s", status, reason)
        body = json.dumps({"error": reason}).encode("utf-8")
        headers: list[tuple[bytes, bytes]] = [
            (b"content-type", b"application/json"),
            (b"content-length", str(len(body)).encode("ascii")),
        ]
        if extra_headers:
            headers.extend(extra_headers)
        await send({"type": "http.response.start", "status": status, "headers": headers})
        await send({"type": "http.response.body", "body": body, "more_body": False})

    async def __call__(
        self,
        scope: dict[str, Any],
        receive: Callable[[], Awaitable[dict[str, Any]]],
        send: Callable[[dict[str, Any]], Awaitable[None]],
    ) -> None:
        scope_type = scope["type"]
        if scope_type == "lifespan":
            await self._app(scope, receive, send)
            return
        if scope_type != "http":
            self._audit.write(final_state="refused", refusal_reason="unsupported protocol")
            if scope_type == "websocket":
                await send({"type": "websocket.close", "code": 1008})
            return

        raw_headers: list[tuple[bytes, bytes]] = scope.get("headers", [])
        hosts: list[bytes] = []
        auths: list[bytes] = []
        content_lengths: list[bytes] = []
        has_origin = False
        caller: str | None = None

        for name, val in raw_headers:
            lname = name.lower()
            if lname == b"origin":
                has_origin = True
            elif lname == b"host":
                hosts.append(val)
            elif lname == b"authorization":
                auths.append(val)
            elif lname == b"content-length":
                content_lengths.append(val)
            elif lname == b"x-loopkit-session" and caller is None:
                caller = _clean_caller(val)

        if has_origin:
            await self._refuse(send, 403, "origin header is not allowed", caller)
            return

        if len(hosts) != 1:
            await self._refuse(send, 403, "invalid or missing host header", caller)
            return
        host_str = hosts[0].decode("latin-1").lower()
        if host_str not in self._allowed_hosts:
            await self._refuse(send, 403, "invalid or missing host header", caller)
            return

        if len(auths) != 1 or not hmac.compare_digest(auths[0], self._expected_auth):
            await self._refuse(
                send,
                401,
                "missing or invalid bearer token",
                caller,
                extra_headers=[(b"www-authenticate", b"Bearer")],
            )
            return

        if len(content_lengths) > 1:
            await self._refuse(send, 400, "duplicate content-length header", caller)
            return
        if len(content_lengths) == 1:
            try:
                declared_len = int(content_lengths[0].decode("ascii"))
            except (UnicodeDecodeError, ValueError):
                await self._refuse(send, 400, "invalid content-length header", caller)
                return
            if declared_len < 0:
                await self._refuse(send, 400, "invalid content-length header", caller)
                return
            if declared_len > MAX_BODY_BYTES:
                await self._refuse(send, 413, "request body exceeds 64 KiB limit", caller)
                return

        chunks: list[bytes] = []
        total = 0
        while True:
            message = await receive()
            msg_type = message.get("type")
            if msg_type == "http.disconnect":
                return
            if msg_type == "http.request":
                chunk = message.get("body", b"")
                total += len(chunk)
                if total > MAX_BODY_BYTES:
                    await self._refuse(send, 413, "request body exceeds 64 KiB limit", caller)
                    return
                chunks.append(chunk)
                if not message.get("more_body", False):
                    break

        full_body = b"".join(chunks)
        sent = False

        async def _replay_receive() -> dict[str, Any]:
            nonlocal sent
            if not sent:
                sent = True
                return {"type": "http.request", "body": full_body, "more_body": False}
            return await receive()

        clean_scope = {
            **scope,
            "headers": [(n, v) for n, v in raw_headers if n.lower() not in STRIPPED_HEADER_BYTES],
        }
        await self._app(clean_scope, _replay_receive, send)


@dataclass
class DaemonRuntime:
    """Running daemon configuration and resources."""

    app: GuardMiddleware
    home: Path
    port: int
    token: str = field(repr=False)
    audit: AuditLog
    task_store: NoHistoryTaskStore
    executor: DaemonAgentExecutor

    def close(self) -> None:
        self.audit.close()


def _build_agent_card(port: int) -> AgentCard:
    return AgentCard(
        name="loopkit-a2a",
        description="Localhost A2A subagent daemon",
        version="0.1.0",
        supported_interfaces=[
            AgentInterface(
                url=f"http://{DEFAULT_HOST}:{port}/",
                protocol_binding="JSONRPC",
                protocol_version="1.0",
            )
        ],
        capabilities=AgentCapabilities(streaming=False, push_notifications=False),
        default_input_modes=["text/plain"],
        default_output_modes=["text/plain"],
        skills=[
            AgentSkill(
                id="subagent",
                name="subagent",
                description="Run a bounded subagent task",
                tags=["subagent"],
            )
        ],
    )


def _default_backends(home: Path, audit: AuditLog) -> dict[str, Any]:
    from a2a_daemon.agy_backend import AgyBackend

    return {**DEFAULT_BACKENDS, "agy": AgyBackend(home=home, audit=audit)}


def create_daemon(
    *,
    home: str | Path | None = None,
    port: int = DEFAULT_PORT,
    backends: dict[str, BackendFn] | None = None,
    queue_timeout: float = DEFAULT_QUEUE_TIMEOUT,
    claude_startup_refusal: str | None = None,
    claude_disable_hooks: bool = False,
) -> DaemonRuntime:
    """Initialize secure home state, token, audit log, and guarded ASGI app."""
    configure_logging()
    resolved_home = ensure_secure_dir(resolve_home(home))
    ensure_secure_dir(resolved_home / "out")
    token = write_token_file(resolved_home)
    audit = AuditLog(resolved_home / "audit.jsonl")

    try:
        card = _build_agent_card(port)
        task_store = NoHistoryTaskStore()
        resolved_backends = backends if backends is not None else _default_backends(resolved_home, audit)
        executor = DaemonAgentExecutor(
            home=resolved_home,
            audit=audit,
            backends=resolved_backends,
            queue_timeout=queue_timeout,
            claude_startup_refusal=claude_startup_refusal,
            claude_disable_hooks=claude_disable_hooks,
        )
        handler =GuardedRequestHandler(
            agent_executor=executor,
            task_store=task_store,
            agent_card=card,
        )
        raw_rpc = create_jsonrpc_routes(request_handler=handler, rpc_url="/")[0].endpoint

        async def _rpc_endpoint(request: Request) -> Response:
            task_id: str | None = None

            def _refuse_rpc(
                code: Any,
                reason: str,
                *,
                req_id: Any = None,
                status_code: int = 200,
                write_audit: bool = True,
            ) -> JSONResponse:
                if write_audit:
                    audit.write(
                        caller=_extract_caller(request.headers),
                        task_id=task_id,
                        final_state="refused",
                        refusal_reason=reason,
                    )
                logger.info("rpc_refused code=%s reason=%s", code, reason)
                return JSONResponse(
                    {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": reason}},
                    status_code=status_code,
                )

            raw_req_body = await request.body()
            try:
                req_json = json.loads(raw_req_body)
            except Exception:
                return _refuse_rpc(-32700, RPC_FIXED_ERRORS[-32700])

            if isinstance(req_json, dict) and isinstance(req_json.get("params"), dict):
                p = req_json["params"]
                msg = p.get("message")
                raw_tid = (
                    p.get("taskId")
                    or p.get("task_id")
                    or p.get("id")
                    or ((msg.get("taskId") or msg.get("task_id")) if isinstance(msg, dict) else None)
                )
                if isinstance(raw_tid, str) and SAFE_TASK_ID_RE.fullmatch(raw_tid) and raw_tid not in {".", ".."}:
                    task_id = raw_tid

            token_reset = _rpc_already_audited.set(False)
            already_audited = False
            try:
                response = await raw_rpc(request)
            except Exception:
                already_audited = _rpc_already_audited.get()
                return _refuse_rpc(
                    -32603,
                    RPC_FIXED_ERRORS[-32603],
                    write_audit=not already_audited,
                )
            finally:
                already_audited = _rpc_already_audited.get()
                _rpc_already_audited.reset(token_reset)

            raw_resp_body = getattr(response, "body", None)
            if isinstance(raw_resp_body, (bytes, bytearray)):
                try:
                    payload = json.loads(raw_resp_body)
                except Exception:
                    payload = None
                if isinstance(payload, dict) and isinstance(payload.get("error"), dict):
                    err = payload["error"]
                    code = err.get("code")
                    raw_msg = err.get("message")
                    reason = (
                        raw_msg
                        if isinstance(raw_msg, str) and raw_msg in GUARD_FIXED_ERRORS
                        else (RPC_FIXED_ERRORS.get(code, "Invalid request") if isinstance(code, int) else "Invalid request")
                    )
                    return _refuse_rpc(
                        code,
                        reason,
                        req_id=payload.get("id"),
                        status_code=response.status_code,
                        write_audit=not already_audited,
                    )
            return response

        @asynccontextmanager
        async def _lifespan(_app: Starlette) -> Any:
            try:
                yield
            finally:
                await handler.aclose()

        routes = [
            *create_agent_card_routes(agent_card=card),
            Route(path="/", endpoint=_rpc_endpoint, methods=["POST"]),
        ]
        starlette_app = Starlette(routes=routes, lifespan=_lifespan)
        guarded_app = GuardMiddleware(starlette_app, port=port, token=token, audit=audit)
    except BaseException:
        audit.close()
        raise

    return DaemonRuntime(
        app=guarded_app,
        home=resolved_home,
        port=port,
        token=token,
        audit=audit,
        task_store=task_store,
        executor=executor,
    )


def build_uvicorn_config(
    app: Any,
    *,
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
) -> uvicorn.Config:
    """Build a loopback-only uvicorn Config with proxy_headers and websockets disabled."""
    if host != DEFAULT_HOST:
        raise ValueError("daemon must bind strictly to 127.0.0.1")
    return uvicorn.Config(
        app,
        host=host,
        port=port,
        proxy_headers=False,
        server_header=False,
        ws="none",
        log_level="info",
        access_log=False,
    )


def serve(*, home: str | Path | None = None, port: int = DEFAULT_PORT) -> None:
    """Run the localhost A2A daemon on 127.0.0.1:<port>."""
    resolved_home = resolve_home(home)
    claude_startup_refusal = check_claude_env()
    claude_disable_hooks = os.environ.get("LOOPKIT_A2A_CLAUDE_DISABLE_HOOKS") == "1"  # read before the scrub
    scrub_process_env()
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        sock.bind((DEFAULT_HOST, port))
        sock.listen(64)
        actual_port = sock.getsockname()[1]
        runtime = create_daemon(
            home=resolved_home,
            port=actual_port,
            claude_startup_refusal=claude_startup_refusal,
            claude_disable_hooks=claude_disable_hooks,
        )
    except BaseException:
        sock.close()
        raise
    try:
        server = uvicorn.Server(build_uvicorn_config(runtime.app, host=DEFAULT_HOST, port=actual_port))
        server.run(sockets=[sock])
    finally:
        runtime.close()
        sock.close()


if __name__ == "__main__":
    serve()
