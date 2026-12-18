#!/usr/bin/env python3
"""Stdlib CLI client for the localhost A2A subagent daemon."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import http.client
import json
import math
import os
from pathlib import Path
import re
import shutil
import signal
import socket
import stat
import struct
import subprocess
import sys
import threading
import time
from typing import Any
import uuid

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 7401
MAX_BRIEF_CHARS = 8000
MAX_BODY_BYTES = 65536
DEFAULT_TIMEOUT = 600.0
DEFAULT_POLL_INTERVAL = 0.5
TERMINAL_STATES = frozenset(
    {
        "TASK_STATE_COMPLETED",
        "TASK_STATE_FAILED",
        "TASK_STATE_CANCELED",
        "TASK_STATE_REJECTED",
    }
)
REPO_ROOT = Path(__file__).resolve().parent.parent


class ClientError(Exception):
    """Base error raised by the A2A client."""


class HttpError(ClientError):
    """HTTP-level error returned by the daemon."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(f"HTTP {status}: {message}")
        self.status = status
        self.message = message


class RpcError(ClientError):
    """JSON-RPC error object returned by the daemon."""

    def __init__(self, code: Any, message: str) -> None:
        super().__init__(f"RPC error ({code}): {message}")
        self.message = message


def resolve_home(home: str | None = None) -> Path:
    """Resolve the A2A state directory from flag, LOOPKIT_A2A_HOME, or ~/.loopkit/a2a."""
    if home is not None:
        raw = home
    else:
        env_home = os.environ.get("LOOPKIT_A2A_HOME")
        raw = env_home if env_home else os.path.join("~", ".loopkit", "a2a")
    expanded = os.path.expanduser(raw)
    abs_path = os.path.abspath(expanded)
    parent = os.path.realpath(os.path.dirname(abs_path))
    return Path(parent) / os.path.basename(abs_path)


def read_token(home: Path) -> str:
    """Read bearer token from <home>/token after verifying home and token file security."""
    try:
        home_st = os.lstat(home)
    except OSError as exc:
        raise ClientError(f"cannot stat daemon home {home}: {exc.strerror or exc}") from exc
    if stat.S_ISLNK(home_st.st_mode) or not stat.S_ISDIR(home_st.st_mode):
        raise ClientError(f"daemon home must be a real directory: {home}")
    if home_st.st_uid != os.getuid():
        raise ClientError(f"daemon home has unexpected owner: {home}")
    if stat.S_IMODE(home_st.st_mode) != 0o700:
        raise ClientError(f"daemon home must have mode 0700: {home}")

    token_path = home / "token"
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        fd = os.open(token_path, flags)
    except OSError as exc:
        raise ClientError(f"cannot read daemon token at {token_path}: {exc.strerror or exc}") from exc

    handle = None
    try:
        try:
            st = os.fstat(fd)
        except OSError as exc:
            raise ClientError(f"cannot stat daemon token at {token_path}: {exc.strerror or exc}") from exc
        if not stat.S_ISREG(st.st_mode):
            raise ClientError(f"daemon token must be a regular file: {token_path}")
        if st.st_uid != os.getuid():
            raise ClientError(f"daemon token has unexpected owner: {token_path}")
        if stat.S_IMODE(st.st_mode) != 0o600:
            raise ClientError(f"daemon token must have mode 0600: {token_path}")
        try:
            handle = os.fdopen(fd, "r", encoding="utf-8", newline="")
        except OSError as exc:
            raise ClientError(f"failed opening daemon token at {token_path}: {exc}") from exc
        with handle:
            try:
                raw = handle.read()
            except (OSError, UnicodeDecodeError) as exc:
                raise ClientError(f"failed reading daemon token at {token_path}: {exc}") from exc
    except BaseException:
        if handle is None:
            try:
                os.close(fd)
            except OSError:
                pass
        raise

    token = raw.removesuffix("\n")
    if not token:
        raise ClientError(f"daemon token file is empty: {token_path}")
    if any(not (0x21 <= ord(ch) <= 0x7E) for ch in token):
        raise ClientError(f"daemon token contains invalid characters: {token_path}")
    return token


def resolve_session(session: str | None = None) -> str:
    """Resolve caller session identifier for X-Loopkit-Session."""
    for candidate in (session, os.environ.get("LOOPKIT_SESSION"), os.environ.get("CLAUDE_SESSION_ID")):
        if candidate and candidate.strip():
            return candidate.strip()[:128]
    return f"cli-{os.getpid()}"


def _scrub_token(text: str, token: str | None) -> str:
    if not token:
        return text
    candidates = [
        token,
        repr(token)[1:-1],
        repr(token.encode("utf-8", errors="replace"))[2:-1],
        repr(f"Bearer {token}".encode("utf-8", errors="replace"))[2:-1],
    ]
    for item in sorted({c for c in candidates if c}, key=len, reverse=True):
        text = text.replace(item, "[REDACTED]")
    return text


def validate_brief(text: str) -> str:
    """Validate non-empty brief within the 8000-character limit without echoing its content."""
    if not text or not text.strip():
        raise ClientError("brief must not be empty")
    if len(text) > MAX_BRIEF_CHARS:
        raise ClientError(f"brief length {len(text)} exceeds {MAX_BRIEF_CHARS} character limit")
    return text


def _read_text_arg(brief_file: str | None, parts: list[str], *, label: str) -> str:
    if brief_file is not None:
        if parts:
            raise ClientError(f"cannot pass both positional {label} and --brief-file")
        if brief_file == "-":
            return sys.stdin.read()
        try:
            return Path(brief_file).read_text(encoding="utf-8")
        except OSError as exc:
            raise ClientError(f"cannot read --brief-file {brief_file}: {exc}") from exc
    if not parts:
        raise ClientError(f"{label} is required")
    return " ".join(parts)


class A2AClient:
    """Minimal stdlib JSON-RPC 2.0 client over HTTP/1.1 strictly on loopback without redirects."""

    def __init__(self, *, port: int = DEFAULT_PORT, token: str, session: str) -> None:
        self.port = port
        self._token = token
        self.session = session

    def rpc(
        self,
        method: str,
        params: dict[str, Any],
        *,
        timeout: float = DEFAULT_TIMEOUT,
        send_auth: bool = True,
    ) -> Any:
        payload = {
            "jsonrpc": "2.0",
            "id": uuid.uuid4().hex,
            "method": method,
            "params": params,
        }
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        if len(body) > MAX_BODY_BYTES:
            raise ClientError(f"encoded request body ({len(body)} bytes) exceeds {MAX_BODY_BYTES} byte limit")

        headers = {
            "Content-Type": "application/json",
            "A2A-Version": "1.0",
            "X-Loopkit-Session": self.session,
        }
        if send_auth:
            headers["Authorization"] = f"Bearer {self._token}"

        conn = http.client.HTTPConnection(DEFAULT_HOST, self.port, timeout=timeout)
        try:
            try:
                conn.request("POST", "/", body=body, headers=headers)
                resp = conn.getresponse()
                status = resp.status
                reason_phrase = resp.reason
                raw_bytes = resp.read()
            except (http.client.HTTPException, TimeoutError, OSError, ValueError, UnicodeEncodeError) as exc:
                raise ClientError(_scrub_token(f"request failed: {exc}", self._token)) from None
        finally:
            conn.close()

        raw = raw_bytes.decode("utf-8", errors="replace")
        if status < 200 or status >= 300:
            msg = raw
            try:
                parsed = json.loads(raw)
                if isinstance(parsed, dict) and "error" in parsed:
                    err_val = parsed["error"]
                    msg = err_val.get("message", str(err_val)) if isinstance(err_val, dict) else str(err_val)
            except ValueError:
                pass
            msg = _scrub_token(msg or str(reason_phrase or status), self._token)
            raise HttpError(status, msg)

        try:
            decoded = json.loads(raw)
        except ValueError as exc:
            raise ClientError(_scrub_token(f"invalid JSON response from daemon: {exc}", self._token)) from None

        if not isinstance(decoded, dict):
            raise ClientError("unexpected non-object JSON response from daemon")
        if "error" in decoded and decoded["error"] is not None:
            err_obj = decoded["error"]
            if isinstance(err_obj, dict):
                code = err_obj.get("code")
                msg = _scrub_token(str(err_obj.get("message", "RPC error")), self._token)
            else:
                code = None
                msg = _scrub_token(str(err_obj), self._token)
            raise RpcError(code, msg)
        return decoded.get("result")


def _unwrap_task(result: Any) -> dict[str, Any]:
    if isinstance(result, dict):
        if isinstance(result.get("task"), dict):
            return result["task"]
        if "id" in result and "status" in result:
            return result
    raise ClientError("daemon response did not contain a task object")


def _extract_summary_artifact(task: dict[str, Any]) -> tuple[str, str | None, dict[str, Any] | None]:
    artifacts = task.get("artifacts")
    if not isinstance(artifacts, list) or not artifacts:
        return "", None, None
    chosen = next(
        (art for art in artifacts if isinstance(art, dict) and art.get("name") == "summary"),
        None,
    )
    if chosen is None:
        chosen = next((art for art in artifacts if isinstance(art, dict)), None)
    if chosen is None:
        return "", None, None

    texts: list[str] = []
    for part in chosen.get("parts") or []:
        if isinstance(part, dict) and isinstance(part.get("text"), str):
            texts.append(part["text"])
    raw_meta = chosen.get("metadata")
    meta = raw_meta if isinstance(raw_meta, dict) else {}
    output_path = meta.get("output_path")
    raw_tokens = meta.get("tokens")
    tokens = raw_tokens if isinstance(raw_tokens, dict) else None
    return "\n".join(texts), (str(output_path) if output_path is not None else None), tokens


def _extract_status_message(task: dict[str, Any]) -> str:
    status = task.get("status")
    if not isinstance(status, dict):
        return ""
    message = status.get("message")
    if not isinstance(message, dict):
        return ""
    texts: list[str] = []
    for part in message.get("parts") or []:
        if isinstance(part, dict) and isinstance(part.get("text"), str):
            texts.append(part["text"])
    return "\n".join(texts)


def _format_state(state: str | None) -> str:
    if not state:
        return "-"
    prefix = "TASK_STATE_"
    if state.startswith(prefix):
        return state[len(prefix) :].lower()
    return state.lower()


def _format_age(timestamp: str | None) -> str:
    if not timestamp:
        return "-"
    normalized = timestamp[:-1] + "+00:00" if timestamp.endswith("Z") else timestamp
    try:
        dt = datetime.fromisoformat(normalized)
    except ValueError:
        return "-"
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    seconds = max(0, int((datetime.now(timezone.utc) - dt).total_seconds()))
    if seconds < 60:
        return f"{seconds}s"
    if seconds < 3600:
        return f"{seconds // 60}m"
    if seconds < 86400:
        return f"{seconds // 3600}h"
    return f"{seconds // 86400}d"


def _load_audit_backends(home: Path) -> dict[str, str]:
    audit_path = home / "audit.jsonl"
    mapping: dict[str, str] = {}
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        fd = os.open(audit_path, flags)
    except OSError:
        return mapping
    handle = None
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or stat.S_IMODE(st.st_mode) != 0o600:
            return mapping
        handle = os.fdopen(fd, "r", encoding="utf-8")
        with handle:
            raw = handle.read()
    except (OSError, UnicodeDecodeError):
        return mapping
    finally:
        if handle is None:
            try:
                os.close(fd)
            except OSError:
                pass
    for line in raw.splitlines():
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        if isinstance(rec, dict):
            tid = rec.get("task_id")
            backend = rec.get("backend")
            if isinstance(tid, str) and isinstance(backend, str) and tid and backend:
                mapping[tid] = backend
    return mapping


def _poll_until_done(
    client: A2AClient,
    task_ids: list[str],
    *,
    timeout: float,
    poll_interval: float,
    deadline: float | None = None,
) -> dict[str, dict[str, Any]]:
    if deadline is None:
        deadline = time.monotonic() + timeout
    done: dict[str, dict[str, Any]] = {}
    pending = list(dict.fromkeys(task_ids))

    while pending:
        remaining: list[str] = []
        for idx, tid in enumerate(pending):
            left = deadline - time.monotonic()
            if left <= 0:
                unfinished = pending[idx:] + remaining
                raise ClientError(f"wait timed out for task(s): {', '.join(unfinished)}")
            result = client.rpc("GetTask", {"id": tid}, timeout=min(30.0, left))
            task = _unwrap_task(result)
            state = (task.get("status") or {}).get("state")
            if state in TERMINAL_STATES:
                done[tid] = task
            else:
                remaining.append(tid)
        pending = remaining
        if not pending:
            break
        left = deadline - time.monotonic()
        if left <= 0:
            raise ClientError(f"wait timed out for task(s): {', '.join(pending)}")
        time.sleep(min(poll_interval, left))
    return done


def _coerce_token_count(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value) if math.isfinite(value) and value.is_integer() else None
    return None


def _token_total(tokens: dict[str, Any] | None) -> int | None:
    if not tokens:
        return None
    tot = _coerce_token_count(tokens.get("total"))
    if tot is not None:
        return tot
    inp = _coerce_token_count(tokens.get("input"))
    out = _coerce_token_count(tokens.get("output"))
    if inp is not None and out is not None:
        return inp + out
    return None


def _format_tokens(tokens: dict[str, Any] | None) -> str:
    if not tokens:
        return "input=0 output=0 total=0"
    inp = _coerce_token_count(tokens.get("input"))
    out = _coerce_token_count(tokens.get("output"))
    tot = _token_total(tokens)
    return (
        f"input={inp if inp is not None else 0} "
        f"output={out if out is not None else 0} "
        f"total={tot if tot is not None else 0}"
    )


def _emit_task_result(task: dict[str, Any], *, token: str | None, as_json: bool = False) -> int:
    if as_json:
        print(_scrub_token(json.dumps(task, indent=2), token))
        state = (task.get("status") or {}).get("state")
        return 0 if state == "TASK_STATE_COMPLETED" else 1

    task_id = str(task.get("id", ""))
    state = (task.get("status") or {}).get("state")
    if state != "TASK_STATE_COMPLETED":
        reason = _extract_status_message(task) or _format_state(state)
        print(_scrub_token(f"task {task_id} {_format_state(state)}: {reason}", token), file=sys.stderr)
        return 1

    summary, output_path, tokens = _extract_summary_artifact(task)
    lines = []
    if summary:
        lines.append(summary)
    lines.append(f"task_id: {task_id}")
    lines.append(f"output_path: {output_path or '-'}")
    lines.append(f"tokens: {_format_tokens(tokens)}")
    print(_scrub_token("\n".join(lines), token))
    return 0


def _make_client(args: argparse.Namespace) -> tuple[A2AClient, Path, str]:
    home = resolve_home(getattr(args, "home", None))
    token = read_token(home)
    session = resolve_session(getattr(args, "session", None))
    client = A2AClient(port=args.port, token=token, session=session)
    return client, home, token


def _build_send_params(
    text: str,
    *,
    metadata: dict[str, Any],
    task_id: str | None = None,
    return_immediately: bool = False,
) -> dict[str, Any]:
    message: dict[str, Any] = {
        "messageId": uuid.uuid4().hex,
        "role": "ROLE_USER",
        "parts": [{"text": text}],
    }
    if task_id is not None:
        message["taskId"] = task_id
    params: dict[str, Any] = {
        "message": message,
        "metadata": metadata,
    }
    if return_immediately:
        params["configuration"] = {"returnImmediately": True}
    return params


def _cmd_serve(args: argparse.Namespace) -> int:
    uv_bin = shutil.which("uv")
    if not uv_bin:
        raise ClientError("uv executable not found on PATH")
    env = dict(os.environ)
    for var in ("VIRTUAL_ENV", "PYTHONSTARTUP", "PYTHONHOME", "UV_PROJECT_ENVIRONMENT"):
        env.pop(var, None)
    env["PYTHONPATH"] = str(REPO_ROOT)

    home_arg = getattr(args, "home", None)
    if home_arg is not None or os.environ.get("LOOPKIT_A2A_HOME"):
        env["LOOPKIT_A2A_HOME"] = str(resolve_home(home_arg))

    cmd = [uv_bin, "run", "--no-project", "--with-requirements", "a2a_daemon/requirements.txt", "python"]
    if args.port == DEFAULT_PORT:
        cmd.extend(["-m", "a2a_daemon.server"])
    else:
        cmd.extend(["-c", f"from a2a_daemon.server import serve; serve(port={int(args.port)})"])

    proc: subprocess.Popen[bytes] | None = None
    pending_signals: list[int] = []
    prev_handlers: dict[int, Any] = {}
    is_main_thread = threading.current_thread() is threading.main_thread()

    def _forward_signal(signum: int, _frame: Any) -> None:
        if proc is None:
            pending_signals.append(signum)
            return
        try:
            os.killpg(proc.pid, signum)
        except ProcessLookupError:
            pass

    if is_main_thread:
        for sig in (signal.SIGTERM, signal.SIGINT):
            prev_handlers[sig] = signal.getsignal(sig)
            signal.signal(sig, _forward_signal)

    try:
        proc = subprocess.Popen(cmd, cwd=str(REPO_ROOT), env=env, start_new_session=True)
        for sig in pending_signals:
            try:
                os.killpg(proc.pid, sig)
            except ProcessLookupError:
                pass
        rc = proc.wait()
        return 128 + (-rc) if rc < 0 else rc
    finally:
        if is_main_thread:
            for sig, handler in prev_handlers.items():
                signal.signal(sig, handler)


def _cmd_send(args: argparse.Namespace) -> int:
    brief = validate_brief(_read_text_arg(args.brief_file, args.brief, label="brief"))
    client, _, token = _make_client(args)
    cwd = os.path.abspath(args.cwd or os.getcwd())
    caller_has_api_key = bool(os.environ.get("ANTHROPIC_API_KEY"))

    metadata: dict[str, Any] = {
        "backend": args.backend,
        "cwd": cwd,
        "caller_has_api_key": caller_has_api_key,
    }
    if args.model is not None:
        metadata["model"] = args.model

    params = _build_send_params(brief, metadata=metadata, return_immediately=args.is_async)
    deadline = time.monotonic() + args.timeout
    result = client.rpc("SendMessage", params, timeout=args.timeout)
    task = _unwrap_task(result)

    if args.is_async:
        if args.json:
            print(_scrub_token(json.dumps(task, indent=2), token))
        else:
            print(_scrub_token(str(task.get("id", "")), token))
        return 0

    state = (task.get("status") or {}).get("state")
    if state not in TERMINAL_STATES:
        task_id = str(task.get("id", ""))
        done = _poll_until_done(
            client,
            [task_id],
            timeout=args.timeout,
            poll_interval=args.poll_interval,
            deadline=deadline,
        )
        task = done[task_id]

    return _emit_task_result(task, token=token, as_json=args.json)


def _cmd_wait(args: argparse.Namespace) -> int:
    client, _, token = _make_client(args)
    done = _poll_until_done(client, args.task_ids, timeout=args.timeout, poll_interval=args.poll_interval)
    if args.json:
        ordered = [done[tid] for tid in args.task_ids]
        print(_scrub_token(json.dumps(ordered, indent=2), token))
        return 0 if all((t.get("status") or {}).get("state") == "TASK_STATE_COMPLETED" for t in ordered) else 1

    rc = 0
    for idx, tid in enumerate(args.task_ids):
        if idx > 0:
            print()
        if _emit_task_result(done[tid], token=token, as_json=False) != 0:
            rc = 1
    return rc


def _cmd_steer(args: argparse.Namespace) -> int:
    text = validate_brief(_read_text_arg(args.brief_file, args.text, label="text"))
    client, _, token = _make_client(args)
    params = _build_send_params(
        text,
        task_id=args.task_id,
        metadata={"caller_has_api_key": bool(os.environ.get("ANTHROPIC_API_KEY"))},
    )
    deadline = time.monotonic() + args.timeout
    try:
        result = client.rpc("SendMessage", params, timeout=args.timeout)
    except (RpcError, HttpError) as exc:
        reason = _scrub_token(exc.message, token)
        print(f"steer refused for task {args.task_id}: {reason}", file=sys.stderr)
        return 1

    task = _unwrap_task(result)
    state = (task.get("status") or {}).get("state")
    if state not in TERMINAL_STATES:
        task = _poll_until_done(
            client,
            [args.task_id],
            timeout=args.timeout,
            poll_interval=DEFAULT_POLL_INTERVAL,
            deadline=deadline,
        )[args.task_id]
    return _emit_task_result(task, token=token, as_json=args.json)


def _cmd_cancel(args: argparse.Namespace) -> int:
    client, _, token = _make_client(args)
    result = client.rpc("CancelTask", {"id": args.task_id}, timeout=args.timeout)
    task = _unwrap_task(result)
    if args.json:
        print(_scrub_token(json.dumps(task, indent=2), token))
        return 0
    state = _format_state((task.get("status") or {}).get("state"))
    print(_scrub_token(f"{task.get('id', args.task_id)} {state}", token))
    return 0


def _cmd_status(args: argparse.Namespace) -> int:
    client, home, token = _make_client(args)
    tasks: list[dict[str, Any]] = []
    page_token = ""
    seen_page_tokens: set[str] = set()
    deadline = time.monotonic() + args.timeout
    while True:
        left = deadline - time.monotonic()
        if left <= 0:
            raise ClientError("status request timed out")
        params: dict[str, Any] = {"includeArtifacts": True, "pageSize": 100}
        if page_token:
            params["pageToken"] = page_token
        result = client.rpc("ListTasks", params, timeout=min(30.0, left))
        if not isinstance(result, dict):
            raise ClientError("unexpected ListTasks response")
        batch = result.get("tasks") or []
        if isinstance(batch, list):
            tasks.extend(item for item in batch if isinstance(item, dict))
        next_tok = result.get("nextPageToken")
        if not isinstance(next_tok, str) or not next_tok or next_tok in seen_page_tokens:
            break
        seen_page_tokens.add(next_tok)
        page_token = next_tok

    if args.json:
        print(_scrub_token(json.dumps(tasks, indent=2), token))
        return 0
    if not tasks:
        print("No tasks.")
        return 0

    audit_backends = _load_audit_backends(home)
    rows: list[tuple[str, str, str, str, str]] = [("TASK_ID", "STATE", "BACKEND", "AGE", "TOKENS")]
    for task in tasks:
        tid = str(task.get("id", "-"))
        raw_status = task.get("status")
        status = raw_status if isinstance(raw_status, dict) else {}
        raw_state = status.get("state")
        state = _format_state(raw_state if isinstance(raw_state, str) else None)
        raw_meta = task.get("metadata")
        meta = raw_meta if isinstance(raw_meta, dict) else {}
        backend = str(meta.get("backend") or audit_backends.get(tid) or "-")
        raw_ts = status.get("timestamp")
        age = _format_age(raw_ts if isinstance(raw_ts, str) else None)
        _, _, tok_dict = _extract_summary_artifact(task)
        tok_tot = _token_total(tok_dict)
        tok_total = str(tok_tot) if tok_tot is not None else "-"
        rows.append(
            (
                _scrub_token(tid, token),
                _scrub_token(state, token),
                _scrub_token(backend, token),
                _scrub_token(age, token),
                _scrub_token(tok_total, token),
            )
        )

    widths = [max(len(r[idx]) for r in rows) for idx in range(5)]
    for r in rows:
        line = "  ".join(r[idx].ljust(widths[idx]) for idx in range(5)).rstrip()
        print(_scrub_token(line, token))
    return 0


def _cmd_smoke(args: argparse.Namespace) -> int:
    client, _, token = _make_client(args)
    cwd = os.path.abspath(args.cwd or os.getcwd())
    caller_has_api_key = bool(os.environ.get("ANTHROPIC_API_KEY"))
    all_ok = True

    for backend in ("agy", "claude"):
        params = _build_send_params(
            f"Verify smoke task for {backend}",
            metadata={
                "backend": backend,
                "cwd": cwd,
                "caller_has_api_key": caller_has_api_key,
            },
        )
        deadline = time.monotonic() + args.timeout
        try:
            result = client.rpc("SendMessage", params, timeout=args.timeout)
            task = _unwrap_task(result)
            tid = str(task.get("id", ""))
            if (task.get("status") or {}).get("state") not in TERMINAL_STATES:
                task = _poll_until_done(
                    client,
                    [tid],
                    timeout=args.timeout,
                    poll_interval=args.poll_interval,
                    deadline=deadline,
                )[tid]
            state = (task.get("status") or {}).get("state")
            summary, out_path, tokens = _extract_summary_artifact(task)
            if state == "TASK_STATE_COMPLETED" and out_path and tokens is not None:
                print(
                    _scrub_token(
                        f"smoke {backend}: ok task_id={tid} output_path={out_path} "
                        f"tokens={_format_tokens(tokens)} summary_chars={len(summary)}",
                        token,
                    )
                )
            else:
                reason = _extract_status_message(task) or _format_state(state)
                print(_scrub_token(f"smoke {backend}: fail ({reason})", token), file=sys.stderr)
                all_ok = False
        except ClientError as exc:
            print(_scrub_token(f"smoke {backend}: fail ({exc})", token), file=sys.stderr)
            all_ok = False

    # Refused call: omit Authorization header and expect HTTP 401/403
    try:
        client.rpc("ListTasks", {"pageSize": 1}, timeout=args.timeout, send_auth=False)
        print("smoke refused: fail (unauthenticated request unexpectedly succeeded)", file=sys.stderr)
        all_ok = False
    except HttpError as exc:
        if exc.status in (401, 403):
            print(_scrub_token(f"smoke refused: ok (HTTP {exc.status})", token))
        else:
            print(_scrub_token(f"smoke refused: fail (unexpected HTTP {exc.status})", token), file=sys.stderr)
            all_ok = False
    except ClientError as exc:
        print(_scrub_token(f"smoke refused: fail ({exc})", token), file=sys.stderr)
        all_ok = False

    return 0 if all_ok else 1


PEER_SOCKET_NAME = "peer.sock"
PEER_TIMEOUT = 5.0
MAX_PEER_REPLY = 65536
MARK_EXIT = {"above": 0, "not_above": 3, "unknown": 4}


MAX_TEXT_BYTES = 1 << 20
_CHDIR_LOCK = threading.Lock()  # fchdir is process-wide: one connect at a time


def _cell(value: Any) -> str:
    """One printable table cell from a daemon field.

    Only str/int scalars print (anything else, None and '' -> '-'); non-printable characters are dropped,
    80 chars max, and a value holding a space or quote is JSON-quoted so it cannot fake extra key=value fields.
    """
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        return "-"
    text = "".join(ch for ch in str(value) if ch.isprintable())[:80]
    if not text:
        return "-"
    return json.dumps(text, ensure_ascii=False) if " " in text or '"' in text else text


def _peer_uid(sock: socket.socket) -> int:
    """UID of the process on the other end of a connected unix socket; ClientError where it cannot be read."""
    try:
        if sys.platform == "darwin":
            raw = sock.getsockopt(0, 1, 76)  # SOL_LOCAL, LOCAL_PEERCRED, sizeof(struct xucred)
            ver, uid = struct.unpack_from("=II", raw)  # cr_version, cr_uid
            if len(raw) != 76 or ver != 0:
                raise ClientError("unexpected peer credential layout")
            return int(uid)
        if sys.platform.startswith("linux"):
            raw = sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("=iII"))
            return int(struct.unpack("=iII", raw)[1])  # pid, uid, gid
        raise ClientError(f"unsupported platform: {sys.platform}")
    except (OSError, AttributeError, struct.error) as exc:
        raise ClientError("cannot read the peer socket's credentials") from exc


def _no_json_constant(name: str) -> Any:
    raise ValueError(f"bad JSON constant {name}")


def _peer_raw(home: Path, request: dict[str, Any]) -> Any:
    """Send one JSON-line request to the daemon on <home>/peer.sock; return the parsed reply of any shape.

    The home directory is pinned by fd (no symlink, ours, mode 0700), the socket checked relative to it
    (ours, mode 0600), and the connected peer must run as us. Any failure is a ClientError.
    """
    not_running = f"daemon not running: start it with {REPO_ROOT / 'scripts' / 'a2a.py'} serve"
    deadline = time.monotonic() + PEER_TIMEOUT

    def remaining() -> float:
        left = deadline - time.monotonic()
        if left <= 0:
            raise TimeoutError("timed out")
        return left

    buf = b""
    try:
        try:
            dir_fd = os.open(home, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        except FileNotFoundError as exc:
            raise ClientError(not_running) from exc
        try:
            hst = os.fstat(dir_fd)
            if not stat.S_ISDIR(hst.st_mode) or hst.st_uid != os.geteuid() or stat.S_IMODE(hst.st_mode) != 0o700:
                raise ClientError("home is not a private directory (owner only, mode 0700)")
            try:
                st = os.lstat(PEER_SOCKET_NAME, dir_fd=dir_fd)
            except FileNotFoundError as exc:
                raise ClientError(not_running) from exc
            if not stat.S_ISSOCK(st.st_mode):
                raise ClientError("peer socket path is not a socket")
            if st.st_uid != os.geteuid():
                raise ClientError("peer socket has unexpected owner")
            if stat.S_IMODE(st.st_mode) != 0o600:
                raise ClientError("peer socket is not mode 0600 (owner only)")
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
                with _CHDIR_LOCK:  # connect to the bare name inside the pinned dir: no path swap, no length limit
                    sock.settimeout(remaining())
                    old_cwd = os.open(".", os.O_RDONLY | os.O_DIRECTORY)
                    try:
                        os.fchdir(dir_fd)
                        sock.connect(PEER_SOCKET_NAME)
                    finally:
                        try:
                            os.fchdir(old_cwd)
                        finally:
                            os.close(old_cwd)
                if _peer_uid(sock) != os.geteuid():
                    raise ClientError("peer socket is served by a process that is not ours")
                sock.settimeout(remaining())
                sock.sendall(json.dumps(request, separators=(",", ":")).encode("utf-8") + b"\n")
                while b"\n" not in buf and len(buf) <= MAX_PEER_REPLY:
                    sock.settimeout(remaining())
                    chunk = sock.recv(4096)
                    if not chunk:
                        break
                    buf += chunk
        finally:
            os.close(dir_fd)
    except (OSError, ValueError) as exc:  # OSError includes timeouts; ValueError is a NUL byte in the path
        raise ClientError(f"peer socket error: {getattr(exc, 'strerror', None) or exc}") from exc
    line = buf.split(b"\n", 1)[0]
    if len(line) > MAX_PEER_REPLY:
        raise ClientError(f"peer reply exceeds {MAX_PEER_REPLY} bytes")
    if b"\n" not in buf:
        raise ClientError("peer reply is incomplete")
    try:
        return json.loads(line.decode("utf-8"), parse_constant=_no_json_constant)
    except (UnicodeDecodeError, ValueError, RecursionError) as exc:
        raise ClientError("peer reply is not valid JSON") from exc


def _refusal(reply: Any) -> ClientError | None:
    """ClientError for a well-formed {"ok": false} reply, else None."""
    if isinstance(reply, dict) and reply.get("ok") is False:
        return ClientError(f"daemon refused: {_cell(reply.get('reason'))}")
    return None


def _peer_call(home: Path, request: dict[str, Any]) -> dict[str, Any]:
    """Like _peer_raw, but the reply must be a dict with ok exactly true."""
    reply = _peer_raw(home, request)
    refusal = _refusal(reply)
    if refusal is not None:
        raise refusal
    if not isinstance(reply, dict) or reply.get("ok") is not True:
        raise ClientError("peer reply has an unexpected shape")
    return reply


def _card_line(card: Any) -> str:
    if not isinstance(card, dict):
        raise ClientError("peer reply has an unexpected shape")
    return f"name={_cell(card.get('name'))} level={_cell(card.get('level'))} parent={_cell(card.get('parent'))} pid={_cell(card.get('pid'))} pane={_cell(card.get('pane_id'))}"


def _text_digest(args: argparse.Namespace) -> str:
    """SHA-256 hex of the exact bytes of --text-file, or the validated --sha256 value."""
    if args.sha256 is not None:
        if not re.fullmatch(r"[0-9a-fA-F]{64}", args.sha256):
            raise ClientError("--sha256 must be 64 hex characters")
        return args.sha256.lower()
    try:
        # O_NONBLOCK: opening a FIFO must not wait for a writer; O_NOFOLLOW: no symlinks.
        fd = os.open(args.text_file, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except (OSError, ValueError) as exc:
        raise ClientError(f"cannot read text file: {getattr(exc, 'strerror', None) or exc}") from exc
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise ClientError("text file is not a regular file")
        if st.st_size > MAX_TEXT_BYTES:
            raise ClientError(f"text file exceeds {MAX_TEXT_BYTES} bytes")
        digest = hashlib.sha256()
        total = 0
        while chunk := os.read(fd, 65536):
            total += len(chunk)
            if total > MAX_TEXT_BYTES:
                raise ClientError(f"text file exceeds {MAX_TEXT_BYTES} bytes")
            digest.update(chunk)
        return digest.hexdigest()
    except OSError as exc:
        raise ClientError(f"cannot read text file: {exc.strerror or exc}") from exc
    finally:
        os.close(fd)


def _cmd_sessions(args: argparse.Namespace) -> int:
    reply = _peer_call(resolve_home(args.home), {"action": "list"})
    cards = reply.get("sessions")
    if not isinstance(cards, list) or not all(isinstance(c, dict) for c in cards):
        raise ClientError("peer reply has an unexpected shape")
    rows = [("NAME", "LEVEL", "PARENT", "PID", "PANE")]
    rows += [tuple(_cell(c.get(k)) for k in ("name", "level", "parent", "pid", "pane_id")) for c in cards]
    widths = [max(len(r[i]) for r in rows) for i in range(5)]
    for r in rows:
        print("  ".join(v.ljust(w) for v, w in zip(r, widths)).rstrip())
    return 0


def _cmd_register(args: argparse.Namespace) -> int:
    reply = _peer_call(resolve_home(args.home), {"action": "register"})
    print(f"registered {_card_line(reply.get('card'))}")
    return 0


def _cmd_stamp(args: argparse.Namespace) -> int:
    digest = _text_digest(args)
    reply = _peer_call(resolve_home(args.home), {"action": "stamp", "to": args.to, "sha256": digest})
    if reply.get("to") != args.to:
        raise ClientError("peer reply does not match the stamp request")
    print(f"stamped to={_cell(reply.get('to'))} sha256={digest}")
    return 0


def _sender_ok(sender: Any, pid: int) -> bool:
    """True only for a sender card with a real name, an L0..L3 level and exactly the pid we asked about."""
    if not isinstance(sender, dict):
        return False
    name, level, spid = sender.get("name"), sender.get("level"), sender.get("pid")
    return (
        isinstance(name, str)
        and re.fullmatch(r"[A-Za-z0-9 '._-]{1,64}", name) is not None  # the daemon's SESSION_NAME_RE
        and name.strip() != ""
        and name not in (".", "..")
        and isinstance(level, str)
        and re.fullmatch(r"L[0-3]", level) is not None
        and type(spid) is int
        and spid == pid
    )


def _cmd_verify(args: argparse.Namespace) -> int:
    if args.hive_sender is not None and args.hive_mark is None:
        print("error: --hive-sender needs --hive-mark", file=sys.stderr)
        return 2  # a usage error, like a bad flag, found before any file is read
    digest = _text_digest(args)
    request: dict[str, Any] = {"action": "verify", "sha256": digest, "sender_pid": args.sender_pid}
    if args.hive_mark is not None:  # audit-only claim from the old hive hook; it changes neither the mark nor the exit code
        request["hive"] = {"mark": args.hive_mark, "sender": args.hive_sender}
    reply = _peer_raw(resolve_home(args.home), request)
    refusal = _refusal(reply)
    if refusal is not None:
        raise refusal
    mark, sender = "unknown", None  # fail closed: any odd answer is never trusted
    if isinstance(reply, dict) and reply.get("ok") is True:
        got = reply.get("mark")
        if isinstance(got, str) and got in MARK_EXIT:
            if got == "unknown":
                mark = got  # a supplied sender is never printed for unknown
            elif _sender_ok(reply.get("sender"), args.sender_pid):
                mark, sender = got, reply["sender"]
    if sender is not None:
        print(f"mark {mark} sender={_cell(sender['name'])} level={_cell(sender['level'])}")
    else:
        print(f"mark {mark}")
    return MARK_EXIT[mark]


SHADOW_TAIL_BYTES = 4 << 20


def _cmd_shadow_report(args: argparse.Namespace) -> int:
    """Summarise the hive-vs-daemon agreement lines in the last 4 MiB of <home>/audit.jsonl."""
    home = resolve_home(args.home)
    try:
        dir_fd = os.open(home, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except (OSError, ValueError) as exc:
        raise ClientError(f"cannot read audit log: {getattr(exc, 'strerror', None) or exc}") from exc
    try:
        hst = os.fstat(dir_fd)
        if not stat.S_ISDIR(hst.st_mode) or hst.st_uid != os.geteuid() or stat.S_IMODE(hst.st_mode) != 0o700:
            raise ClientError("home is not a private directory (owner only, mode 0700)")
        fd = os.open("audit.jsonl", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dir_fd)
        try:
            st = os.fstat(fd)
            if not stat.S_ISREG(st.st_mode) or st.st_uid != os.geteuid() or stat.S_IMODE(st.st_mode) != 0o600:
                raise ClientError("audit log is not a regular file of ours with mode 0600")
            size = st.st_size  # read at most this much: lines appended meanwhile are not part of this report
            start = max(0, size - SHADOW_TAIL_BYTES)
            begin = max(0, start - 1)  # one byte early, so a line that starts exactly at `start` is seen whole
            os.lseek(fd, begin, os.SEEK_SET)
            data = b""
            while len(data) < size - begin and (chunk := os.read(fd, min(1 << 20, size - begin - len(data)))):
                data += chunk
            if len(data) != size - begin:  # early EOF or a seek past the end: the log shrank (the daemon only appends)
                raise ClientError("audit file changed while reading")
        finally:
            os.close(fd)
    except OSError as exc:
        raise ClientError(f"cannot read audit log: {exc.strerror or exc}") from exc
    finally:
        os.close(dir_fd)
    lines = data.split(b"\n")
    if start:
        lines = lines[1:]  # the first piece is a cut half line, or empty when the byte before `start` was a newline
    agree = mismatch = run = spoof = stamped = invalid = bad = 0
    last_bad: Any = None
    for raw in lines:
        if not raw.strip():
            continue
        try:
            rec = json.loads(raw.decode("utf-8"), parse_constant=_no_json_constant)
        except (ValueError, RecursionError):  # UnicodeDecodeError and a rejected NaN/Infinity are ValueErrors
            rec = None
        if not isinstance(rec, dict):
            bad += 1
            continue
        if rec.get("event") == "refusal" and rec.get("action") in ("verify", "stamp"):
            spoof += 1
        elif rec.get("event") == "verify" and rec.get("outcome") == "ok" and rec.get("hive") == "invalid":
            invalid, run = invalid + 1, 0  # a broken claim is not a clean run
        elif (
            rec.get("event") == "verify"
            and rec.get("outcome") == "ok"
            and isinstance(rec.get("agree"), bool)
            and rec.get("daemon_mark") in ("above", "not_above", "unknown")
        ):
            if rec["agree"]:
                agree, run = agree + 1, run + 1
                stamped += rec["daemon_mark"] != "unknown"
            else:
                mismatch, run, last_bad = mismatch + 1, 0, rec.get("time")
    last = "none" if mismatch == 0 else "-" if last_bad is None else _cell(last_bad)
    print(
        f"compared={agree + mismatch} agree={agree} mismatch={mismatch} consecutive={run} stamped={stamped} "
        f"invalid={invalid} bad={bad} truncated={int(start > 0)} last_mismatch={last} spoof_refused={spoof}"
    )
    return 0


def _pid_int(raw: str) -> int:
    if len(raw) > 10 or re.fullmatch(r"[1-9][0-9]*", raw) is None or int(raw) > 2**31 - 1:
        raise argparse.ArgumentTypeError(f"invalid pid: {raw[:20]!r} (want 1..{2**31 - 1}, digits only)")
    return int(raw)


def _hive_name(raw: str) -> str:
    if re.fullmatch(r"[A-Za-z0-9 '._-]{1,64}", raw) is None or raw.strip() == "" or raw in (".", ".."):
        raise argparse.ArgumentTypeError(f"invalid session name: {raw[:20]!r}")
    return raw


def _positive_float(raw: str) -> float:
    try:
        val = float(raw)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid number: {raw!r}") from exc
    if not math.isfinite(val) or val <= 0:
        raise argparse.ArgumentTypeError(f"value must be finite and > 0, got {val}")
    return val


def _port_int(raw: str) -> int:
    try:
        val = int(raw)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid port: {raw!r}") from exc
    if not (1 <= val <= 65535):
        raise argparse.ArgumentTypeError(f"port must be in 1..65535, got {val}")
    return val


def build_parser() -> argparse.ArgumentParser:
    """Build CLI argument parser supporting common options before or after the subcommand."""
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--home", default=argparse.SUPPRESS, help="Daemon home directory (default: LOOPKIT_A2A_HOME or ~/.loopkit/a2a).")
    common.add_argument("--port", type=_port_int, default=argparse.SUPPRESS, help=f"Daemon port (default: {DEFAULT_PORT}).")
    common.add_argument("--session", default=argparse.SUPPRESS, help="Caller session name for X-Loopkit-Session.")

    parser = argparse.ArgumentParser(
        prog="a2a.py",
        parents=[common],
        description="Client for the localhost loopkit A2A subagent daemon.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_serve = sub.add_parser("serve", parents=[common], help="Start the localhost A2A daemon via uv.")
    p_serve.set_defaults(func=_cmd_serve)

    p_send = sub.add_parser("send", parents=[common], help="Send a task to the daemon.")
    p_send.add_argument("--backend", choices=("agy", "claude"), default="agy", help="Backend to run (default: agy).")
    p_send.add_argument("--model", default=None, help="Optional model name.")
    p_send.add_argument("--cwd", default=None, help="Task working directory (default: current directory).")
    p_send.add_argument("--async", dest="is_async", action="store_true", help="Return immediately with the task id.")
    p_send.add_argument("--brief-file", default=None, help="Read brief from file, or - for stdin.")
    p_send.add_argument("--timeout", type=_positive_float, default=DEFAULT_TIMEOUT, help="Wait timeout in seconds.")
    p_send.add_argument("--poll-interval", type=_positive_float, default=DEFAULT_POLL_INTERVAL, help="Poll interval in seconds.")
    p_send.add_argument("--json", action="store_true", help="Print raw task JSON.")
    p_send.add_argument("brief", nargs="*", help="Brief text (refused locally if > 8000 chars).")
    p_send.set_defaults(func=_cmd_send)

    p_wait = sub.add_parser("wait", parents=[common], help="Wait for one or more async tasks.")
    p_wait.add_argument("--timeout", type=_positive_float, default=DEFAULT_TIMEOUT, help="Wait timeout in seconds.")
    p_wait.add_argument("--poll-interval", type=_positive_float, default=DEFAULT_POLL_INTERVAL, help="Poll interval in seconds.")
    p_wait.add_argument("--json", action="store_true", help="Print raw task list JSON.")
    p_wait.add_argument("task_ids", nargs="+", help="Task IDs to wait for.")
    p_wait.set_defaults(func=_cmd_wait)

    p_steer = sub.add_parser("steer", parents=[common], help="Send a follow-up message on an existing task.")
    p_steer.add_argument("--brief-file", default=None, help="Read follow-up text from file, or - for stdin.")
    p_steer.add_argument("--timeout", type=_positive_float, default=DEFAULT_TIMEOUT, help="Request timeout in seconds.")
    p_steer.add_argument("--json", action="store_true", help="Print raw task JSON.")
    p_steer.add_argument("task_id", help="Existing task ID.")
    p_steer.add_argument("text", nargs="*", help="Follow-up message text.")
    p_steer.set_defaults(func=_cmd_steer)

    p_cancel = sub.add_parser("cancel", parents=[common], help="Cancel a running task.")
    p_cancel.add_argument("--timeout", type=_positive_float, default=30.0, help="Request timeout in seconds.")
    p_cancel.add_argument("--json", action="store_true", help="Print raw task JSON.")
    p_cancel.add_argument("task_id", help="Task ID to cancel.")
    p_cancel.set_defaults(func=_cmd_cancel)

    p_status = sub.add_parser("status", parents=[common], help="List tasks known to the daemon.")
    p_status.add_argument("--timeout", type=_positive_float, default=30.0, help="Request timeout in seconds.")
    p_status.add_argument("--json", action="store_true", help="Print raw task list JSON.")
    p_status.set_defaults(func=_cmd_status)

    p_smoke = sub.add_parser("smoke", parents=[common], help="Run agy, claude, and refused-caller smoke checks.")
    p_smoke.add_argument("--cwd", default=None, help="Workspace cwd for smoke tasks (default: current directory).")
    p_smoke.add_argument("--timeout", type=_positive_float, default=DEFAULT_TIMEOUT, help="Timeout per check in seconds.")
    p_smoke.add_argument("--poll-interval", type=_positive_float, default=DEFAULT_POLL_INTERVAL, help="Poll interval in seconds.")
    p_smoke.set_defaults(func=_cmd_smoke)

    sub.add_parser("sessions", parents=[common], help="List live registered sessions.").set_defaults(func=_cmd_sessions)
    sub.add_parser("register", parents=[common], help="Register the calling session with the daemon.").set_defaults(func=_cmd_register)

    p_stamp = sub.add_parser("stamp", parents=[common], help="Stamp a native message right before sending it.")
    p_stamp.add_argument("--to", required=True, help="Recipient session name.")
    p_verify = sub.add_parser("verify", parents=[common], help="Verify a received message; exit 0 above, 3 not_above, 4 unknown.")
    p_verify.add_argument("--sender-pid", type=_pid_int, required=True, help="Sender pid from the host wrapper.")
    p_verify.add_argument("--hive-mark", choices=tuple(MARK_EXIT), default=None, help="The old hive's mark, passed to the daemon for the audit only.")
    p_verify.add_argument("--hive-sender", type=_hive_name, default=None, help="The old hive's sender name (needs --hive-mark).")
    sub.add_parser("shadow-report", parents=[common], help="Count hive/daemon agreement in the audit log.").set_defaults(func=_cmd_shadow_report)
    for p in (p_stamp, p_verify):
        grp = p.add_mutually_exclusive_group(required=True)
        grp.add_argument("--text-file", default=None, help="File holding the exact message text.")
        grp.add_argument("--sha256", default=None, help="SHA-256 hex of the exact message text (UTF-8 bytes).")
    p_stamp.set_defaults(func=_cmd_stamp)
    p_verify.set_defaults(func=_cmd_verify)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not hasattr(args, "home"):
        args.home = None
    if not hasattr(args, "port"):
        args.port = DEFAULT_PORT
    if not hasattr(args, "session"):
        args.session = None
    try:
        return int(args.func(args))
    except ClientError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
