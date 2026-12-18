#!/usr/bin/env python3
"""Stdlib CLI client for the localhost A2A subagent daemon."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from typing import Any
import urllib.error
import urllib.request
import uuid

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 7401
MAX_BRIEF_CHARS = 8000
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
        self.code = code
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
    """Read bearer token from <home>/token without following symlinks."""
    token_path = home / "token"
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(token_path, flags)
    except OSError as exc:
        raise ClientError(f"cannot read daemon token at {token_path}: {exc.strerror or exc}") from exc
    try:
        with os.fdopen(fd, "r", encoding="utf-8") as handle:
            token = handle.read().strip()
    except OSError as exc:
        raise ClientError(f"failed reading daemon token at {token_path}: {exc}") from exc
    if not token:
        raise ClientError(f"daemon token file is empty: {token_path}")
    return token


def resolve_session(session: str | None = None) -> str:
    """Resolve caller session identifier for X-Loopkit-Session."""
    for candidate in (session, os.environ.get("LOOPKIT_SESSION"), os.environ.get("CLAUDE_SESSION_ID")):
        if candidate and candidate.strip():
            return candidate.strip()[:128]
    return f"cli-{os.getpid()}"


def _scrub_token(text: str, token: str | None) -> str:
    if token:
        return text.replace(token, "[REDACTED]")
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
    """Minimal stdlib JSON-RPC 2.0 client over HTTP/1.1 without proxy interference."""

    def __init__(self, *, host: str = DEFAULT_HOST, port: int = DEFAULT_PORT, token: str, session: str) -> None:
        self.host = host
        self.port = port
        self._token = token
        self.session = session
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    @property
    def url(self) -> str:
        return f"http://{self.host}:{self.port}/"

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
        body = json.dumps(payload).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "A2A-Version": "1.0",
            "X-Loopkit-Session": self.session,
        }
        if send_auth:
            headers["Authorization"] = f"Bearer {self._token}"

        req = urllib.request.Request(self.url, data=body, headers=headers, method="POST")
        try:
            with self._opener.open(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            err_body = ""
            try:
                err_body = exc.read().decode("utf-8", errors="replace")
            except OSError:
                err_body = exc.reason if isinstance(exc.reason, str) else ""
            finally:
                exc.close()
            msg = err_body
            try:
                parsed = json.loads(err_body)
                if isinstance(parsed, dict) and "error" in parsed:
                    err_val = parsed["error"]
                    msg = err_val.get("message", str(err_val)) if isinstance(err_val, dict) else str(err_val)
            except ValueError:
                pass
            msg = _scrub_token(msg or str(exc.reason or exc.code), self._token)
            raise HttpError(exc.code, msg) from None
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            reason = getattr(exc, "reason", exc)
            raise ClientError(_scrub_token(f"request failed: {reason}", self._token)) from None

        try:
            decoded = json.loads(raw)
        except ValueError as exc:
            raise ClientError(f"invalid JSON response from daemon: {exc}") from None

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
    meta = chosen.get("metadata") if isinstance(chosen.get("metadata"), dict) else {}
    output_path = meta.get("output_path")
    tokens = meta.get("tokens") if isinstance(meta.get("tokens"), dict) else None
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
    try:
        raw = audit_path.read_text(encoding="utf-8")
    except OSError:
        return mapping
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
) -> dict[str, dict[str, Any]]:
    deadline = time.monotonic() + timeout
    done: dict[str, dict[str, Any]] = {}
    pending = list(dict.fromkeys(task_ids))

    while pending:
        remaining: list[str] = []
        for tid in pending:
            result = client.rpc("GetTask", {"id": tid}, timeout=min(30.0, max(1.0, timeout)))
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


def _format_tokens(tokens: dict[str, Any] | None) -> str:
    if not tokens:
        return "input=0 output=0 total=0"
    inp = tokens.get("input", 0)
    out = tokens.get("output", 0)
    tot = tokens.get("total", (inp + out) if isinstance(inp, int) and isinstance(out, int) else 0)
    return f"input={inp} output={out} total={tot}"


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
    client = A2AClient(host=DEFAULT_HOST, port=args.port, token=token, session=session)
    return client, home, token


def _cmd_serve(args: argparse.Namespace) -> int:
    uv_bin = shutil.which("uv")
    if not uv_bin:
        raise ClientError("uv executable not found on PATH")
    env = dict(os.environ)
    if getattr(args, "home", None) is not None:
        env["LOOPKIT_A2A_HOME"] = str(args.home)

    cmd = [uv_bin, "run", "--with-requirements", "a2a_daemon/requirements.txt", "python"]
    if args.port == DEFAULT_PORT:
        cmd.extend(["-m", "a2a_daemon.server"])
    else:
        cmd.extend(["-c", f"from a2a_daemon.server import serve; serve(port={int(args.port)})"])

    proc = subprocess.run(cmd, cwd=str(REPO_ROOT), env=env)
    return proc.returncode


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

    params: dict[str, Any] = {
        "message": {
            "messageId": uuid.uuid4().hex,
            "role": "ROLE_USER",
            "parts": [{"text": brief}],
        },
        "metadata": metadata,
    }
    if args.is_async:
        params["configuration"] = {"returnImmediately": True}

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
        done = _poll_until_done(client, [task_id], timeout=args.timeout, poll_interval=args.poll_interval)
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
    params: dict[str, Any] = {
        "message": {
            "messageId": uuid.uuid4().hex,
            "role": "ROLE_USER",
            "taskId": args.task_id,
            "parts": [{"text": text}],
        },
        "metadata": {
            "caller_has_api_key": bool(os.environ.get("ANTHROPIC_API_KEY")),
        },
    }
    try:
        result = client.rpc("SendMessage", params, timeout=args.timeout)
    except (RpcError, HttpError) as exc:
        reason = _scrub_token(exc.message, token)
        print(f"steer refused for task {args.task_id}: {reason}", file=sys.stderr)
        return 1

    task = _unwrap_task(result)
    state = (task.get("status") or {}).get("state")
    if state not in TERMINAL_STATES:
        task = _poll_until_done(client, [args.task_id], timeout=args.timeout, poll_interval=DEFAULT_POLL_INTERVAL)[
            args.task_id
        ]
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
    while True:
        params: dict[str, Any] = {"includeArtifacts": True, "pageSize": 100}
        if page_token:
            params["pageToken"] = page_token
        result = client.rpc("ListTasks", params, timeout=args.timeout)
        if not isinstance(result, dict):
            raise ClientError("unexpected ListTasks response")
        batch = result.get("tasks") or []
        if isinstance(batch, list):
            tasks.extend(item for item in batch if isinstance(item, dict))
        next_tok = result.get("nextPageToken")
        if not isinstance(next_tok, str) or not next_tok:
            break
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
        status = task.get("status") if isinstance(task.get("status"), dict) else {}
        state = _format_state(status.get("state") if isinstance(status.get("state"), str) else None)
        meta = task.get("metadata") if isinstance(task.get("metadata"), dict) else {}
        backend = str(meta.get("backend") or audit_backends.get(tid) or "-")
        age = _format_age(status.get("timestamp") if isinstance(status.get("timestamp"), str) else None)
        _, _, tok_dict = _extract_summary_artifact(task)
        tok_total = str(tok_dict.get("total", "-")) if tok_dict else "-"
        rows.append((tid, state, backend, age, tok_total))

    widths = [max(len(r[idx]) for r in rows) for idx in range(5)]
    for r in rows:
        print("  ".join(r[idx].ljust(widths[idx]) for idx in range(5)).rstrip())
    return 0


def _cmd_smoke(args: argparse.Namespace) -> int:
    client, _, token = _make_client(args)
    cwd = os.path.abspath(args.cwd or os.getcwd())
    caller_has_api_key = bool(os.environ.get("ANTHROPIC_API_KEY"))
    all_ok = True

    for backend in ("agy", "claude"):
        params = {
            "message": {
                "messageId": uuid.uuid4().hex,
                "role": "ROLE_USER",
                "parts": [{"text": f"Verify smoke task for {backend}"}],
            },
            "metadata": {
                "backend": backend,
                "cwd": cwd,
                "caller_has_api_key": caller_has_api_key,
            },
        }
        try:
            result = client.rpc("SendMessage", params, timeout=args.timeout)
            task = _unwrap_task(result)
            tid = str(task.get("id", ""))
            if (task.get("status") or {}).get("state") not in TERMINAL_STATES:
                task = _poll_until_done(client, [tid], timeout=args.timeout, poll_interval=args.poll_interval)[tid]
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


def _positive_float(raw: str) -> float:
    try:
        val = float(raw)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid number: {raw!r}") from exc
    if val <= 0:
        raise argparse.ArgumentTypeError(f"value must be > 0, got {val}")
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
