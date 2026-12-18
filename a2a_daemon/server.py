"""Localhost A2A subagent daemon with caller checks, per-backend queues, and audit logging."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import inspect
import json
import logging
import os
import re
import secrets
import stat
import threading
import time
from collections.abc import AsyncGenerator, Awaitable, Callable
from dataclasses import dataclass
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
from a2a.server.routes.common import DefaultServerCallContextBuilder  # noqa: E402
from a2a.server.routes.jsonrpc_routes import create_jsonrpc_routes  # noqa: E402
from a2a.server.tasks import InMemoryTaskStore, TaskUpdater  # noqa: E402
from a2a.types import (  # noqa: E402
    AgentCapabilities,
    AgentCard,
    AgentInterface,
    AgentSkill,
    DeleteTaskPushNotificationConfigRequest,
    GetTaskPushNotificationConfigRequest,
    GetTaskRequest,
    ListTaskPushNotificationConfigsRequest,
    ListTaskPushNotificationConfigsResponse,
    ListTasksRequest,
    ListTasksResponse,
    Message,
    Part,
    SendMessageRequest,
    Task,
    TaskPushNotificationConfig,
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

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 7401
MAX_BODY_BYTES = 65536
MAX_BRIEF_CHARS = 8000
MAX_SUMMARY_CHARS = 1600
DEFAULT_QUEUE_TIMEOUT = 600.0

CONCURRENCY_CAPS: dict[str, int] = {
    "claude": 2,
    "agy": 4,
}
ALLOWED_BACKENDS = frozenset(CONCURRENCY_CAPS.keys())
ALLOWED_METADATA_KEYS = frozenset({"backend", "model", "cwd", "caller_has_api_key"})
ENV_ALLOWED_NAMES = frozenset({".env.example", ".env.sample"})
ENV_SKIP_DIRS = frozenset({".git", "node_modules", ".venv"})
STRIPPED_CONTEXT_HEADERS = frozenset({"authorization", "proxy-authorization", "cookie"})

OPUS_TITLE_RE = re.compile(r"^(?:Review|Verify|Design|Diagnose)(?:\b|$)")
MODEL_RE = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")
SAFE_TASK_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,128}$")

logger = logging.getLogger("a2a_daemon")


class _DropBelowInfoFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        return record.levelno >= logging.INFO


def configure_logging() -> None:
    """Keep a2a SDK loggers at INFO or above so secrets and briefs are never debug-logged."""
    sdk_logger = logging.getLogger("a2a")
    if sdk_logger.level == logging.NOTSET or sdk_logger.level < logging.INFO:
        sdk_logger.setLevel(logging.INFO)
    if not any(isinstance(f, _DropBelowInfoFilter) for f in sdk_logger.filters):
        sdk_logger.addFilter(_DropBelowInfoFilter())


@dataclass(frozen=True)
class BackendResult:
    """Result returned by a backend execution."""

    output: str
    input_tokens: int = 0
    output_tokens: int = 0


BackendFn = Callable[..., Awaitable[BackendResult] | BackendResult]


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


def get_backend(
    name: str,
    overrides: dict[str, BackendFn] | None = None,
) -> BackendFn:
    """Resolve the execution callable for a validated backend name."""
    if overrides and name in overrides:
        return overrides[name]
    if name in ALLOWED_BACKENDS:
        return stub_backend
    raise ValueError(f"unsupported backend: {name}")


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


def _verify_dir_owner_and_mode(path: Path) -> None:
    st = os.lstat(path)
    if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode):
        raise RuntimeError(f"secure directory check failed for {path}: not a real directory")
    if st.st_uid != os.getuid():
        raise RuntimeError(f"secure directory check failed for {path}: unexpected owner")
    if stat.S_IMODE(st.st_mode) != 0o700:
        raise RuntimeError(f"secure directory check failed for {path}: mode must be 0700")


def ensure_secure_dir(path: Path) -> Path:
    """Create path with mode 0700 if missing, and verify it is an unlinked 0700 dir owned by current user."""
    if not os.path.lexists(path):
        path.parent.mkdir(parents=True, exist_ok=True)
        os.mkdir(path, 0o700)
        os.chmod(path, 0o700)
    _verify_dir_owner_and_mode(path)
    return Path(os.path.realpath(path))


def write_token_file(home: Path) -> str:
    """Generate a 32-byte bearer token and atomically place it at <home>/token mode 0600."""
    token = secrets.token_hex(32)
    tmp_path = home / f".token.{os.getpid()}.{secrets.token_hex(6)}"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(tmp_path, flags, 0o600)
    try:
        os.fchmod(fd, 0o600)
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or stat.S_IMODE(st.st_mode) != 0o600:
            raise RuntimeError("token temp file permissions or ownership invalid")
        os.write(fd, (token + "\n").encode("ascii"))
        os.fsync(fd)
    except BaseException:
        os.close(fd)
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise
    os.close(fd)

    target = home / "token"
    try:
        os.replace(tmp_path, target)
    except BaseException:
        try:
            os.unlink(tmp_path)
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
    return token


class AuditLog:
    """Append-only 0600 JSONL audit writer using O_APPEND|O_NOFOLLOW."""

    def __init__(self, path: Path) -> None:
        self.path = path
        flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND | getattr(os, "O_NOFOLLOW", 0)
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
    ) -> None:
        record = {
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
        line = (json.dumps(record, separators=(",", ":")) + "\n").encode("utf-8")
        with self._lock:
            os.write(self._fd, line)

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
    try:
        raw = allow_file.read_text(encoding="utf-8")
    except OSError:
        return []
    roots: list[Path] = []
    for line in raw.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        expanded = os.path.expanduser(stripped)
        if not os.path.isabs(expanded):
            continue
        roots.append(Path(os.path.realpath(expanded)))
    return roots


def check_cwd_and_env(cwd: str, home: Path) -> tuple[str | None, str | None]:
    """Validate task cwd against allow.txt, <home> overlap, and forbidden .env files."""
    if not cwd or not os.path.isabs(cwd):
        return None, "cwd must be an existing directory under an allowed root"
    roots = load_allowed_roots(home)
    if not roots:
        return None, "no allowed roots configured"
    if not os.path.exists(cwd) or not os.path.isdir(cwd):
        return None, "cwd must be an existing directory"

    resolved_cwd = Path(os.path.realpath(cwd))
    if not resolved_cwd.is_dir():
        return None, "cwd must be an existing directory"

    resolved_home = Path(os.path.realpath(home))
    if (
        resolved_cwd == resolved_home
        or resolved_cwd.is_relative_to(resolved_home)
        or resolved_home.is_relative_to(resolved_cwd)
    ):
        return None, "cwd cannot overlap daemon home directory"

    if not any(resolved_cwd.is_relative_to(root) for root in roots):
        return None, "cwd is outside allowed roots"

    for dirpath, dirnames, filenames in os.walk(resolved_cwd, topdown=True, followlinks=False):
        dirnames[:] = [
            d
            for d in dirnames
            if d not in ENV_SKIP_DIRS and not os.path.islink(os.path.join(dirpath, d))
        ]
        for fname in filenames:
            if is_forbidden_env_name(fname):
                return None, "cwd contains a forbidden .env file"

    return str(resolved_cwd), None


def check_api_key(backend: str, caller_has_api_key: bool) -> str | None:
    """Refuse claude tasks when ANTHROPIC_API_KEY is present in daemon or caller env."""
    if backend != "claude":
        return None
    if os.environ.get("ANTHROPIC_API_KEY"):
        return "claude backend refused while ANTHROPIC_API_KEY is set"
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
        if not isinstance(model_val, str) or not MODEL_RE.match(model_val):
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
    """Require opus tasks to begin with Review, Verify, Design, or Diagnose."""
    if model and "opus" in model.lower():
        first_line = brief.split("\n", 1)[0]
        if not OPUS_TITLE_RE.match(first_line):
            return "opus model requires brief first line starting with Review, Verify, Design or Diagnose"
    return None


def _write_output_file(out_dir: Path, task_id: str, content: str) -> Path:
    if not SAFE_TASK_ID_RE.match(task_id) or task_id in {".", ".."}:
        raise ValueError("invalid task id for output file")
    out_path = out_dir / f"{task_id}.md"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(out_path, flags, 0o600)
    try:
        os.fchmod(fd, 0o600)
        os.write(fd, content.encode("utf-8"))
        os.fsync(fd)
    finally:
        os.close(fd)
    return out_path


def _extract_caller(headers: dict[str, Any] | None) -> str | None:
    if not isinstance(headers, dict):
        return None
    for key, val in headers.items():
        if key.lower() == "x-loopkit-session":
            text = str(val).strip()
            return text[:128] if text else None
    return None


def _clear_task_history(task: Task | None) -> Task | None:
    if task is not None and len(task.history) > 0:
        task.ClearField("history")
    return task


class SanitizingServerCallContextBuilder(DefaultServerCallContextBuilder):
    """ServerCallContextBuilder that strips Authorization and Cookie headers."""

    def build(self, request: Request) -> ServerCallContext:
        context = super().build(request)
        headers = context.state.get("headers")
        if isinstance(headers, dict):
            context.state["headers"] = {
                k: v for k, v in headers.items() if k.lower() not in STRIPPED_CONTEXT_HEADERS
            }
        return context


class NoHistoryTaskStore(InMemoryTaskStore):
    """InMemoryTaskStore that never persists or returns task.history."""

    async def save(self, task: Task, context: ServerCallContext) -> None:
        _clear_task_history(task)
        await super().save(task, context)

    async def get(self, task_id: str, context: ServerCallContext) -> Task | None:
        return _clear_task_history(await super().get(task_id, context))

    async def list(self, params: ListTasksRequest, context: ServerCallContext) -> ListTasksResponse:
        page = await super().list(params, context)
        for task in page.tasks:
            _clear_task_history(task)
        return page


class GuardedRequestHandler(DefaultRequestHandler):
    """RequestHandler that blocks push configs and follow-ups, audits refusals, and strips history."""

    def __init__(self, *args: Any, audit: AuditLog, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._audit = audit

    def _audit_rpc_refusal(
        self,
        context: ServerCallContext,
        reason: str,
        *,
        task_id: str | None = None,
    ) -> None:
        caller = _extract_caller(context.state.get("headers"))
        self._audit.write(
            caller=caller,
            task_id=task_id,
            final_state="refused",
            refusal_reason=reason,
        )

    def _check_send_request(self, params: SendMessageRequest, context: ServerCallContext) -> None:
        if params.HasField("configuration") and params.configuration.HasField("task_push_notification_config"):
            reason = "push notifications are not supported"
            self._audit_rpc_refusal(context, reason)
            raise PushNotificationNotSupportedError(message=reason)
        if params.message.task_id:
            reason = "follow-up messages on an existing task are not supported"
            self._audit_rpc_refusal(context, reason)
            raise UnsupportedOperationError(message=reason)
        if len(params.message.parts) == 0:
            reason = "message must contain at least one text part"
            self._audit_rpc_refusal(context, reason)
            raise InvalidParamsError(message=reason)

    async def on_message_send(self, params: SendMessageRequest, context: ServerCallContext) -> Message | Task:
        self._check_send_request(params, context)
        result = await super().on_message_send(params, context)
        if isinstance(result, Task):
            _clear_task_history(result)
        return result

    async def on_message_send_stream(
        self, params: SendMessageRequest, context: ServerCallContext
    ) -> AsyncGenerator[Any, None]:
        self._check_send_request(params, context)
        async for event in super().on_message_send_stream(params, context):
            if isinstance(event, Task):
                _clear_task_history(event)
            yield event

    async def on_get_task(self, params: GetTaskRequest, context: ServerCallContext) -> Task | None:
        return _clear_task_history(await super().on_get_task(params, context))

    async def on_list_tasks(self, params: ListTasksRequest, context: ServerCallContext) -> ListTasksResponse:
        page = await super().on_list_tasks(params, context)
        for task in page.tasks:
            _clear_task_history(task)
        return page

    async def on_cancel_task(self, params: Any, context: ServerCallContext) -> Task | None:
        return _clear_task_history(await super().on_cancel_task(params, context))

    async def on_create_task_push_notification_config(
        self, params: TaskPushNotificationConfig, context: ServerCallContext
    ) -> TaskPushNotificationConfig:
        reason = "push notifications are not supported"
        self._audit_rpc_refusal(context, reason)
        raise PushNotificationNotSupportedError(message=reason)

    async def on_get_task_push_notification_config(
        self, params: GetTaskPushNotificationConfigRequest, context: ServerCallContext
    ) -> TaskPushNotificationConfig:
        reason = "push notifications are not supported"
        self._audit_rpc_refusal(context, reason)
        raise PushNotificationNotSupportedError(message=reason)

    async def on_list_task_push_notification_configs(
        self, params: ListTaskPushNotificationConfigsRequest, context: ServerCallContext
    ) -> ListTaskPushNotificationConfigsResponse:
        reason = "push notifications are not supported"
        self._audit_rpc_refusal(context, reason)
        raise PushNotificationNotSupportedError(message=reason)

    async def on_delete_task_push_notification_config(
        self, params: DeleteTaskPushNotificationConfigRequest, context: ServerCallContext
    ) -> None:
        reason = "push notifications are not supported"
        self._audit_rpc_refusal(context, reason)
        raise PushNotificationNotSupportedError(message=reason)


class DaemonAgentExecutor(AgentExecutor):
    """Single AgentExecutor dispatching validated tasks through per-backend queues."""

    def __init__(
        self,
        *,
        home: Path,
        audit: AuditLog,
        backends: dict[str, BackendFn] | None = None,
        queue_timeout: float = DEFAULT_QUEUE_TIMEOUT,
    ) -> None:
        self._home = home
        self._out_dir = home / "out"
        self._audit = audit
        self._backends = backends
        self._queue_timeout = queue_timeout
        self._semaphores: dict[str, asyncio.Semaphore] = {
            name: asyncio.Semaphore(cap) for name, cap in CONCURRENCY_CAPS.items()
        }

    async def _fail_with_audit(
        self,
        updater: TaskUpdater,
        reason: str,
        *,
        caller: str | None,
        task_id: str,
        backend: str | None,
        model: str | None,
        cwd: str | None,
        brief_sha256: str | None,
        brief_length: int | None,
        started_at: float,
        final_state: str = "refused",
    ) -> None:
        await updater.failed(updater.new_agent_message([Part(text=reason)]))
        self._audit.write(
            caller=caller,
            task_id=task_id,
            backend=backend,
            model=model,
            cwd=cwd,
            brief_sha256=brief_sha256,
            brief_length=brief_length,
            final_state=final_state,
            duration=round(time.monotonic() - started_at, 6),
            refusal_reason=reason,
        )
        logger.info("task=%s state=%s reason=%s", task_id, final_state, reason)

    async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
        started_at = time.monotonic()
        task_id = context.task_id
        context_id = context.context_id
        if not task_id or not context_id:
            raise RuntimeError("RequestContext missing task_id or context_id")

        await event_queue.enqueue_event(
            Task(
                id=task_id,
                context_id=context_id,
                status=TaskStatus(state=TaskState.TASK_STATE_SUBMITTED),
            )
        )
        updater = TaskUpdater(event_queue, task_id, context_id)

        caller = _extract_caller(context.call_context.state.get("headers"))
        brief, brief_sha256, brief_length, brief_err = extract_brief(context.message)
        spec, meta_err = parse_metadata(context.metadata)

        backend = spec.backend if spec else None
        model = spec.model if spec else None
        cwd = spec.cwd if spec else None

        if meta_err is not None:
            await self._fail_with_audit(
                updater,
                meta_err,
                caller=caller,
                task_id=task_id,
                backend=backend,
                model=model,
                cwd=cwd,
                brief_sha256=brief_sha256,
                brief_length=brief_length,
                started_at=started_at,
            )
            return

        assert spec is not None

        if brief_err is not None:
            await self._fail_with_audit(
                updater,
                brief_err,
                caller=caller,
                task_id=task_id,
                backend=spec.backend,
                model=spec.model,
                cwd=spec.cwd,
                brief_sha256=brief_sha256,
                brief_length=brief_length,
                started_at=started_at,
            )
            return

        assert brief is not None

        for reason in (
            check_opus_rule(spec.model, brief),
            check_api_key(spec.backend, spec.caller_has_api_key),
            (await asyncio.to_thread(check_cwd_and_env, spec.cwd, self._home))[1],
        ):
            if reason is not None:
                await self._fail_with_audit(
                    updater,
                    reason,
                    caller=caller,
                    task_id=task_id,
                    backend=spec.backend,
                    model=spec.model,
                    cwd=spec.cwd,
                    brief_sha256=brief_sha256,
                    brief_length=brief_length,
                    started_at=started_at,
                )
                return

        sem = self._semaphores[spec.backend]
        try:
            await asyncio.wait_for(sem.acquire(), timeout=self._queue_timeout)
        except TimeoutError:
            await self._fail_with_audit(
                updater,
                "task timed out waiting in queue",
                caller=caller,
                task_id=task_id,
                backend=spec.backend,
                model=spec.model,
                cwd=spec.cwd,
                brief_sha256=brief_sha256,
                brief_length=brief_length,
                started_at=started_at,
                final_state="failed",
            )
            return

        audited = False
        try:
            # Re-run cwd, .env, and API key checks after acquiring the queue slot.
            api_err = check_api_key(spec.backend, spec.caller_has_api_key)
            if api_err is not None:
                audited = True
                await self._fail_with_audit(
                    updater,
                    api_err,
                    caller=caller,
                    task_id=task_id,
                    backend=spec.backend,
                    model=spec.model,
                    cwd=spec.cwd,
                    brief_sha256=brief_sha256,
                    brief_length=brief_length,
                    started_at=started_at,
                )
                return

            resolved_cwd, cwd_err = await asyncio.to_thread(check_cwd_and_env, spec.cwd, self._home)
            if cwd_err is not None or resolved_cwd is None:
                audited = True
                await self._fail_with_audit(
                    updater,
                    cwd_err or "cwd validation failed",
                    caller=caller,
                    task_id=task_id,
                    backend=spec.backend,
                    model=spec.model,
                    cwd=spec.cwd,
                    brief_sha256=brief_sha256,
                    brief_length=brief_length,
                    started_at=started_at,
                )
                return

            await updater.start_work()
            logger.info("task=%s state=working backend=%s", task_id, spec.backend)

            backend_fn = get_backend(spec.backend, self._backends)
            maybe = backend_fn(
                backend=spec.backend,
                cwd=resolved_cwd,
                model=spec.model,
                brief=brief,
            )
            result = await maybe if inspect.isawaitable(maybe) else maybe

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
            await updater.complete()

            self._audit.write(
                caller=caller,
                task_id=task_id,
                backend=spec.backend,
                model=spec.model,
                cwd=resolved_cwd,
                brief_sha256=brief_sha256,
                brief_length=brief_length,
                final_state="completed",
                duration=round(time.monotonic() - started_at, 6),
                tokens=tokens,
                output_path=str(out_path),
            )
            audited = True
            logger.info("task=%s state=completed backend=%s", task_id, spec.backend)
        except asyncio.CancelledError:
            if not audited:
                self._audit.write(
                    caller=caller,
                    task_id=task_id,
                    backend=spec.backend,
                    model=spec.model,
                    cwd=spec.cwd,
                    brief_sha256=brief_sha256,
                    brief_length=brief_length,
                    final_state="canceled",
                    duration=round(time.monotonic() - started_at, 6),
                )
            raise
        except Exception:
            if not audited:
                self._audit.write(
                    caller=caller,
                    task_id=task_id,
                    backend=spec.backend,
                    model=spec.model,
                    cwd=spec.cwd,
                    brief_sha256=brief_sha256,
                    brief_length=brief_length,
                    final_state="failed",
                    duration=round(time.monotonic() - started_at, 6),
                    refusal_reason="backend execution failed",
                )
            raise
        finally:
            sem.release()

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        task_id = context.task_id
        context_id = context.context_id
        if task_id and context_id:
            updater = TaskUpdater(event_queue, task_id, context_id)
            await updater.cancel()


class GuardMiddleware:
    """Outermost ASGI middleware enforcing Origin, Host, Bearer token, and 64 KiB body cap."""

    def __init__(self, app: Any, *, port: int, token: str, audit: AuditLog) -> None:
        self._app = app
        self._allowed_hosts = frozenset({f"127.0.0.1:{port}", f"localhost:{port}"})
        self._expected_auth = ("Bearer " + token).encode("ascii")
        self._audit = audit

    async def _send_error(
        self,
        send: Callable[[dict[str, Any]], Awaitable[None]],
        status: int,
        reason: str,
        *,
        extra_headers: list[tuple[bytes, bytes]] | None = None,
    ) -> None:
        body = json.dumps({"error": reason}).encode("utf-8")
        headers: list[tuple[bytes, bytes]] = [
            (b"content-type", b"application/json"),
            (b"content-length", str(len(body)).encode("ascii")),
        ]
        if extra_headers:
            headers.extend(extra_headers)
        await send({"type": "http.response.start", "status": status, "headers": headers})
        await send({"type": "http.response.body", "body": body, "more_body": False})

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
        await self._send_error(send, status, reason, extra_headers=extra_headers)

    async def __call__(
        self,
        scope: dict[str, Any],
        receive: Callable[[], Awaitable[dict[str, Any]]],
        send: Callable[[dict[str, Any]], Awaitable[None]],
    ) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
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
                text = val.decode("latin-1").strip()
                caller = text[:128] if text else None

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

        await self._app(scope, _replay_receive, send)


@dataclass
class DaemonRuntime:
    """Running daemon configuration and resources."""

    app: GuardMiddleware
    home: Path
    port: int
    token: str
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


def create_daemon(
    *,
    home: str | Path | None = None,
    port: int = DEFAULT_PORT,
    backends: dict[str, BackendFn] | None = None,
    queue_timeout: float = DEFAULT_QUEUE_TIMEOUT,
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
        executor = DaemonAgentExecutor(
            home=resolved_home,
            audit=audit,
            backends=backends,
            queue_timeout=queue_timeout,
        )
        handler = GuardedRequestHandler(
            agent_executor=executor,
            task_store=task_store,
            agent_card=card,
            audit=audit,
        )
        routes = [
            *create_agent_card_routes(agent_card=card),
            *create_jsonrpc_routes(
                request_handler=handler,
                rpc_url="/",
                context_builder=SanitizingServerCallContextBuilder(),
            ),
        ]
        starlette_app = Starlette(routes=routes)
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
    """Build a loopback-only uvicorn Config with proxy_headers disabled."""
    if host != DEFAULT_HOST:
        raise ValueError("daemon must bind strictly to 127.0.0.1")
    return uvicorn.Config(
        app,
        host=host,
        port=port,
        proxy_headers=False,
        server_header=False,
        log_level="info",
        access_log=False,
    )


def serve(*, home: str | Path | None = None, port: int = DEFAULT_PORT) -> None:
    """Run the localhost A2A daemon on 127.0.0.1:<port>."""
    runtime = create_daemon(home=home, port=port)
    try:
        server = uvicorn.Server(build_uvicorn_config(runtime.app, host=DEFAULT_HOST, port=port))
        server.run()
    finally:
        runtime.close()


if __name__ == "__main__":
    serve()
