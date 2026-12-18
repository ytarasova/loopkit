"""Tests for scripts/a2a.py against a stdlib fake A2A JSON-RPC server.

    python3 -W error::DeprecationWarning -m unittest tests/test_a2a_client.py
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import errno
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import json
import os
from pathlib import Path
import re
import signal
import socket
import stat
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
from types import ModuleType, SimpleNamespace
from typing import Any
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "a2a.py")


def _load_a2a_module() -> ModuleType:
    spec = importlib.util.spec_from_file_location("a2a_client_mod", SCRIPT)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class FakeA2AServer:
    """Minimal stdlib JSON-RPC A2A server mimicking a2a_daemon/server.py."""

    def __init__(self, home: str, token: str) -> None:
        self.home = home
        self.token = token
        self.lock = threading.Lock()
        self.requests: list[dict[str, object]] = []
        self.tasks: dict[str, dict[str, object]] = {}
        self.task_polls_remaining: dict[str, int] = {}
        self.task_counter = 0
        self.allow_unauthenticated = False
        self.force_http_status: int | None = None
        self.force_redirect_location: str | None = None
        self.fail_next_send_reason: str | None = None
        self.send_delay = 0.0
        self.get_task_delay = 0.0
        self.send_returns_working = False
        self.list_next_page_token = ""
        self.custom_tokens: dict[str, object] | None = None

        outer = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, format: str, *args: object) -> None:  # noqa: A002
                return

            def _send_json(self, status: int, payload: dict[str, object]) -> None:
                raw = json.dumps(payload).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(raw)

            def do_POST(self) -> None:
                length = int(self.headers.get("Content-Length", "0"))
                raw_body = self.rfile.read(length) if length > 0 else b""
                headers_lower = {k.lower(): v for k, v in self.headers.items()}

                with outer.lock:
                    parsed_body = None
                    try:
                        parsed_body = json.loads(raw_body.decode("utf-8")) if raw_body else None
                    except Exception:
                        parsed_body = None
                    outer.requests.append(
                        {
                            "path": self.path,
                            "headers": headers_lower,
                            "body": parsed_body,
                            "raw_body_len": len(raw_body),
                        }
                    )
                    forced_status = outer.force_http_status
                    redirect_loc = outer.force_redirect_location
                    allow_unauth = outer.allow_unauthenticated

                if forced_status is not None:
                    self._send_json(forced_status, {"error": f"forced error token_echo={outer.token}"})
                    return

                if redirect_loc is not None:
                    self.send_response(302)
                    self.send_header("Location", redirect_loc)
                    self.send_header("Content-Length", "0")
                    self.send_header("Connection", "close")
                    self.end_headers()
                    return

                auth = headers_lower.get("authorization", "")
                if not allow_unauth and auth != f"Bearer {outer.token}":
                    self._send_json(401, {"error": "missing or invalid bearer token"})
                    return

                if headers_lower.get("a2a-version") != "1.0":
                    self._send_json(400, {"error": "missing or invalid A2A-Version header"})
                    return

                if len(raw_body) > 65536:
                    self._send_json(413, {"error": "request body exceeds 64 KiB limit"})
                    return

                if not isinstance(parsed_body, dict):
                    self._send_json(400, {"error": "invalid json body"})
                    return

                rpc_id = parsed_body.get("id")
                method = parsed_body.get("method")
                params = parsed_body.get("params") or {}

                if method == "SendMessage":
                    status, resp = outer._handle_send(rpc_id, params)
                elif method == "GetTask":
                    status, resp = outer._handle_get_task(rpc_id, params)
                elif method == "ListTasks":
                    status, resp = outer._handle_list_tasks(rpc_id, params)
                elif method == "CancelTask":
                    status, resp = outer._handle_cancel_task(rpc_id, params)
                else:
                    status, resp = 200, {
                        "jsonrpc": "2.0",
                        "id": rpc_id,
                        "error": {"code": -32601, "message": "Method not found"},
                    }
                self._send_json(status, resp)

        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self._httpd.server_address[1]
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()

    def close(self) -> None:
        self._httpd.shutdown()
        self._httpd.server_close()
        self._thread.join(timeout=5.0)

    def reset(self) -> None:
        with self.lock:
            self.requests.clear()
            self.tasks.clear()
            self.task_polls_remaining.clear()
            self.task_counter = 0
            self.allow_unauthenticated = False
            self.force_http_status = None
            self.force_redirect_location = None
            self.fail_next_send_reason = None
            self.send_delay = 0.0
            self.get_task_delay = 0.0
            self.send_returns_working = False
            self.list_next_page_token = ""
            self.custom_tokens = None
        audit_path = os.path.join(self.home, "audit.jsonl")
        try:
            os.unlink(audit_path)
        except FileNotFoundError:
            pass

    def _now_iso(self) -> str:
        return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

    def _append_audit(self, task_id: str, backend: str) -> None:
        audit_path = os.path.join(self.home, "audit.jsonl")
        fd = os.open(audit_path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        try:
            os.chmod(audit_path, 0o600)
            line = (json.dumps({"task_id": task_id, "backend": backend}) + "\n").encode("utf-8")
            os.write(fd, line)
        finally:
            os.close(fd)

    def _handle_send(self, rpc_id: object, params: dict[str, object]) -> tuple[int, dict[str, object]]:
        msg = params.get("message")
        if not isinstance(msg, dict):
            return 200, {"jsonrpc": "2.0", "id": rpc_id, "error": {"code": -32602, "message": "missing message"}}

        task_id_in = msg.get("taskId")
        metadata = params.get("metadata")
        if not isinstance(metadata, dict):
            metadata = {}

        if task_id_in:
            return 200, {
                "jsonrpc": "2.0",
                "id": rpc_id,
                "error": {
                    "code": -32004,
                    "message": "follow-up messages on an existing task are not supported",
                },
            }

        backend = str(metadata.get("backend", "agy"))
        model = metadata.get("model")
        caller_has_key = metadata.get("caller_has_api_key", False)

        with self.lock:
            send_delay = self.send_delay
            send_returns_working = self.send_returns_working
            custom_tokens = dict(self.custom_tokens) if self.custom_tokens is not None else None

        if send_delay > 0:
            time.sleep(send_delay)

        with self.lock:
            self.task_counter += 1
            task_id = f"task_{self.task_counter}"
            forced_fail = self.fail_next_send_reason
            self.fail_next_send_reason = None

        if forced_fail:
            failed = self._make_failed_task(task_id, forced_fail)
            with self.lock:
                self.tasks[task_id] = failed
                self._append_audit(task_id, backend)
            return 200, {"jsonrpc": "2.0", "id": rpc_id, "result": {"task": failed}}

        if backend == "claude" and caller_has_key is True:
            failed = self._make_failed_task(
                task_id, "claude backend refused when caller has API key"
            )
            with self.lock:
                self.tasks[task_id] = failed
                self._append_audit(task_id, backend)
            return 200, {"jsonrpc": "2.0", "id": rpc_id, "result": {"task": failed}}

        cfg = params.get("configuration")
        return_immediately = (isinstance(cfg, dict) and bool(cfg.get("returnImmediately"))) or send_returns_working

        out_path = os.path.join(self.home, "out", f"{task_id}.md")
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(f"full output for {task_id} ({backend})\n")

        tokens_payload: dict[str, object] = (
            custom_tokens if custom_tokens is not None else {"input": 12.0, "output": 8.0, "total": 20.0}
        )
        completed_task: dict[str, object] = {
            "id": task_id,
            "contextId": f"ctx_{task_id}",
            "status": {"state": "TASK_STATE_COMPLETED", "timestamp": self._now_iso()},
            "artifacts": [
                {
                    "artifactId": f"art_{task_id}",
                    "name": "summary",
                    "parts": [{"text": f"summary {task_id} backend={backend} model={model or 'default'}"}],
                    "metadata": {
                        "output_path": out_path,
                        "tokens": tokens_payload,
                    },
                }
            ],
        }

        if return_immediately:
            working_task: dict[str, object] = {
                "id": task_id,
                "contextId": f"ctx_{task_id}",
                "status": {"state": "TASK_STATE_WORKING", "timestamp": self._now_iso()},
            }
            with self.lock:
                self.tasks[task_id] = completed_task
                self.task_polls_remaining[task_id] = 1 if send_returns_working else 2
                self._append_audit(task_id, backend)
            return 200, {"jsonrpc": "2.0", "id": rpc_id, "result": {"task": working_task}}

        with self.lock:
            self.tasks[task_id] = completed_task
            self._append_audit(task_id, backend)
        return 200, {"jsonrpc": "2.0", "id": rpc_id, "result": {"task": completed_task}}

    def _make_failed_task(self, task_id: str, reason: str) -> dict[str, object]:
        return {
            "id": task_id,
            "contextId": f"ctx_{task_id}",
            "status": {
                "state": "TASK_STATE_FAILED",
                "message": {"parts": [{"text": reason}]},
                "timestamp": self._now_iso(),
            },
        }

    def _handle_get_task(self, rpc_id: object, params: dict[str, object]) -> tuple[int, dict[str, object]]:
        task_id = str(params.get("id", ""))
        with self.lock:
            delay = self.get_task_delay
        if delay > 0:
            time.sleep(delay)
        with self.lock:
            task = self.tasks.get(task_id)
            if task is None:
                return 200, {
                    "jsonrpc": "2.0",
                    "id": rpc_id,
                    "error": {"code": -32001, "message": f"Task not found: {task_id}"},
                }
            rem = self.task_polls_remaining.get(task_id, 0)
            if rem > 0:
                self.task_polls_remaining[task_id] = rem - 1
                working = {
                    "id": task_id,
                    "contextId": task.get("contextId", ""),
                    "status": {"state": "TASK_STATE_WORKING", "timestamp": self._now_iso()},
                }
                return 200, {"jsonrpc": "2.0", "id": rpc_id, "result": working}
            return 200, {"jsonrpc": "2.0", "id": rpc_id, "result": task}

    def _handle_list_tasks(self, rpc_id: object, params: dict[str, object]) -> tuple[int, dict[str, object]]:
        del params
        with self.lock:
            items = list(self.tasks.values())
            next_tok = self.list_next_page_token
        return 200, {
            "jsonrpc": "2.0",
            "id": rpc_id,
            "result": {
                "tasks": items,
                "nextPageToken": next_tok,
                "pageSize": len(items),
                "totalSize": len(items),
            },
        }

    def _handle_cancel_task(self, rpc_id: object, params: dict[str, object]) -> tuple[int, dict[str, object]]:
        task_id = str(params.get("id", ""))
        with self.lock:
            task = self.tasks.get(task_id)
            if task is None:
                return 200, {
                    "jsonrpc": "2.0",
                    "id": rpc_id,
                    "error": {"code": -32001, "message": f"Task not found: {task_id}"},
                }
            canceled: dict[str, object] = {
                "id": task_id,
                "contextId": task.get("contextId", ""),
                "status": {"state": "TASK_STATE_CANCELED", "timestamp": self._now_iso()},
            }
            self.tasks[task_id] = canceled
            self.task_polls_remaining.pop(task_id, None)
        return 200, {"jsonrpc": "2.0", "id": rpc_id, "result": canceled}


class A2AClientTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = os.path.realpath(cls.tmp.name)
        cls.home = os.path.join(cls.root, "a2a_home")
        cls.workdir = os.path.join(cls.root, "repo")
        cls.bindir = os.path.join(cls.root, "bin")
        os.makedirs(cls.home, mode=0o700)
        os.chmod(cls.home, 0o700)
        os.makedirs(os.path.join(cls.home, "out"), mode=0o700)
        os.makedirs(cls.workdir)
        os.makedirs(cls.bindir)

        cls.token = "canary_secret_token_" + ("ab" * 22)
        token_path = os.path.join(cls.home, "token")
        with open(token_path, "w", encoding="utf-8") as f:
            f.write(cls.token + "\n")
        os.chmod(token_path, 0o600)

        cls.server = FakeA2AServer(cls.home, cls.token)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.close()
        cls.tmp.cleanup()

    def setUp(self) -> None:
        self.server.reset()

    def _base_env(self, extra: dict[str, str] | None = None, *, drop_api_key: bool = True) -> dict[str, str]:
        env = dict(os.environ)
        if drop_api_key:
            env.pop("ANTHROPIC_API_KEY", None)
        env["LOOPKIT_A2A_HOME"] = self.home
        env["LOOPKIT_SESSION"] = "sess_default"
        if extra:
            env.update(extra)
        return env

    def _run(
        self,
        args: list[str],
        *,
        extra_env: dict[str, str] | None = None,
        stdin_text: str | None = None,
        drop_api_key: bool = True,
        with_port: bool = True,
        timeout: float | None = None,
    ) -> subprocess.CompletedProcess[str]:
        cmd = [sys.executable, SCRIPT]
        if with_port:
            cmd.extend(["--port", str(self.server.port)])
        cmd.extend(args)
        return subprocess.run(
            cmd,
            input=stdin_text,
            capture_output=True,
            text=True,
            env=self._base_env(extra_env, drop_api_key=drop_api_key),
            cwd=self.workdir,
            timeout=timeout,
        )

    def _assert_token_absent(self, res: subprocess.CompletedProcess[str]) -> None:
        self.assertNotIn(self.token, res.stdout)
        self.assertNotIn(self.token, res.stderr)

    def test_send_blocking_agy_and_claude_headers_and_metadata(self) -> None:
        res = self._run(["send", "--cwd", self.workdir, "Inspect module"])
        self.assertEqual(res.returncode, 0, res.stderr)
        self._assert_token_absent(res)
        self.assertIn("summary task_1 backend=agy model=default", res.stdout)
        self.assertIn("task_1.md", res.stdout)
        self.assertIn("tokens: input=12 output=8 total=20", res.stdout)

        self.assertEqual(len(self.server.requests), 1)
        req = self.server.requests[0]
        headers = req["headers"]
        assert isinstance(headers, dict)
        self.assertEqual(headers.get("authorization"), f"Bearer {self.token}")
        self.assertEqual(headers.get("a2a-version"), "1.0")
        self.assertEqual(headers.get("x-loopkit-session"), "sess_default")
        self.assertNotIn("origin", headers)

        body = req["body"]
        assert isinstance(body, dict)
        self.assertEqual(body["method"], "SendMessage")
        meta = body["params"]["metadata"]
        self.assertEqual(meta["backend"], "agy")
        self.assertEqual(meta["cwd"], self.workdir)
        self.assertIs(meta["caller_has_api_key"], False)
        self.assertNotIn("model", meta)

        res_c = self._run(
            ["send", "--backend", "claude", "--model", "sonnet", "--cwd", self.workdir, "Verify tests"]
        )
        self.assertEqual(res_c.returncode, 0, res_c.stderr)
        self._assert_token_absent(res_c)
        self.assertIn("summary task_2 backend=claude model=sonnet", res_c.stdout)
        meta_c = self.server.requests[1]["body"]["params"]["metadata"]  # type: ignore[index]
        self.assertEqual(meta_c["backend"], "claude")
        self.assertEqual(meta_c["model"], "sonnet")
        self.assertIs(meta_c["caller_has_api_key"], False)

    def test_caller_has_api_key_sent_and_claude_refusal_handled(self) -> None:
        res = self._run(
            ["send", "--backend", "claude", "--cwd", self.workdir, "Check code"],
            extra_env={"ANTHROPIC_API_KEY": "sk-ant-dummy-value"},
            drop_api_key=False,
        )
        self.assertNotEqual(res.returncode, 0)
        self._assert_token_absent(res)
        self.assertIn("caller has API key", res.stderr)
        meta = self.server.requests[0]["body"]["params"]["metadata"]  # type: ignore[index]
        self.assertIs(meta["caller_has_api_key"], True)

    def test_local_brief_cap_and_brief_file(self) -> None:
        too_long = "x" * 8001
        res = self._run(["send", "--cwd", self.workdir, too_long])
        self.assertNotEqual(res.returncode, 0)
        self.assertEqual(len(self.server.requests), 0)
        self.assertIn("8000", res.stderr)
        self.assertNotIn(too_long, res.stderr)
        self.assertNotIn(too_long, res.stdout)

        res_empty = self._run(["send", "--cwd", self.workdir, "   "])
        self.assertNotEqual(res_empty.returncode, 0)
        self.assertEqual(len(self.server.requests), 0)

        exact = "y" * 8000
        res_exact = self._run(["send", "--cwd", self.workdir, exact])
        self.assertEqual(res_exact.returncode, 0, res_exact.stderr)
        self.assertEqual(len(self.server.requests), 1)

        brief_path = os.path.join(self.root, "brief.txt")
        with open(brief_path, "w", encoding="utf-8") as f:
            f.write("from file brief")
        res_file = self._run(["send", "--cwd", self.workdir, "--brief-file", brief_path])
        self.assertEqual(res_file.returncode, 0, res_file.stderr)
        sent_text = self.server.requests[-1]["body"]["params"]["message"]["parts"][0]["text"]  # type: ignore[index]
        self.assertEqual(sent_text, "from file brief")

        res_stdin = self._run(["send", "--cwd", self.workdir, "--brief-file", "-"], stdin_text="stdin brief")
        self.assertEqual(res_stdin.returncode, 0, res_stdin.stderr)
        sent_stdin = self.server.requests[-1]["body"]["params"]["message"]["parts"][0]["text"]  # type: ignore[index]
        self.assertEqual(sent_stdin, "stdin brief")

        res_stdin_over = self._run(
            ["send", "--cwd", self.workdir, "--brief-file", "-"],
            stdin_text="z" * 8001,
        )
        self.assertNotEqual(res_stdin_over.returncode, 0)
        self.assertEqual(len(self.server.requests), 3)

    def test_send_async_and_wait(self) -> None:
        r1 = self._run(["send", "--async", "--cwd", self.workdir, "First task"])
        r2 = self._run(["send", "--async", "--cwd", self.workdir, "Second task"])
        self.assertEqual(r1.returncode, 0, r1.stderr)
        self.assertEqual(r2.returncode, 0, r2.stderr)
        self._assert_token_absent(r1)
        self._assert_token_absent(r2)

        tid1 = r1.stdout.strip()
        tid2 = r2.stdout.strip()
        self.assertEqual(tid1, "task_1")
        self.assertEqual(tid2, "task_2")

        cfg1 = self.server.requests[0]["body"]["params"]["configuration"]  # type: ignore[index]
        self.assertIs(cfg1["returnImmediately"], True)

        wait_res = self._run(["wait", tid1, tid2, "--poll-interval", "0.02", "--timeout", "5"])
        self.assertEqual(wait_res.returncode, 0, wait_res.stderr)
        self._assert_token_absent(wait_res)
        self.assertIn("summary task_1", wait_res.stdout)
        self.assertIn("summary task_2", wait_res.stdout)
        self.assertIn("task_1.md", wait_res.stdout)
        self.assertIn("task_2.md", wait_res.stdout)

        get_calls = [r for r in self.server.requests if r["body"]["method"] == "GetTask"]  # type: ignore[index]
        self.assertGreaterEqual(len(get_calls), 4)

    def test_wait_failure_and_timeout(self) -> None:
        self.server.fail_next_send_reason = "simulated task failure"
        r_fail = self._run(["send", "--async", "--cwd", self.workdir, "Will fail"])
        self.assertEqual(r_fail.returncode, 0, r_fail.stderr)
        failed_id = r_fail.stdout.strip()

        w_fail = self._run(["wait", failed_id, "--poll-interval", "0.02", "--timeout", "2"])
        self.assertNotEqual(w_fail.returncode, 0)
        self.assertIn("simulated task failure", w_fail.stdout + w_fail.stderr)

        r_slow = self._run(["send", "--async", "--cwd", self.workdir, "Slow task"])
        slow_id = r_slow.stdout.strip()
        with self.server.lock:
            self.server.task_polls_remaining[slow_id] = 100
        w_timeout = self._run(["wait", slow_id, "--poll-interval", "0.05", "--timeout", "0.1"])
        self.assertNotEqual(w_timeout.returncode, 0)
        self.assertIn("timed out", w_timeout.stderr.lower())

    def test_steer_refused_and_cap(self) -> None:
        r_send = self._run(["send", "--cwd", self.workdir, "Initial"])
        self.assertEqual(r_send.returncode, 0, r_send.stderr)

        r_steer_refused = self._run(["steer", "task_1", "Change direction"])
        self.assertNotEqual(r_steer_refused.returncode, 0)
        self._assert_token_absent(r_steer_refused)
        self.assertIn("refused", r_steer_refused.stderr.lower())
        self.assertIn("follow-up messages on an existing task are not supported", r_steer_refused.stderr)

        steer_req = self.server.requests[-1]
        self.assertEqual(steer_req["headers"]["x-loopkit-session"], "sess_default")  # type: ignore[index]
        steer_params = steer_req["body"]["params"]  # type: ignore[index]
        self.assertEqual(steer_params["message"]["taskId"], "task_1")
        self.assertIs(steer_params["metadata"]["caller_has_api_key"], False)

        before_count = len(self.server.requests)
        r_steer_long = self._run(["steer", "task_1", "a" * 8001])
        self.assertNotEqual(r_steer_long.returncode, 0)
        self.assertEqual(len(self.server.requests), before_count)

    def test_cancel_existing_and_missing(self) -> None:
        self._run(["send", "--async", "--cwd", self.workdir, "Cancelable"])
        r_cancel = self._run(["cancel", "task_1"])
        self.assertEqual(r_cancel.returncode, 0, r_cancel.stderr)
        self._assert_token_absent(r_cancel)
        self.assertIn("task_1", r_cancel.stdout)
        self.assertIn("canceled", r_cancel.stdout.lower())

        r_missing = self._run(["cancel", "task_missing"])
        self.assertNotEqual(r_missing.returncode, 0)
        self.assertIn("Task not found", r_missing.stderr)

    def test_status_lists_tasks_empty_and_unreachable(self) -> None:
        r_empty = self._run(["status"])
        self.assertEqual(r_empty.returncode, 0, r_empty.stderr)
        self.assertIn("no tasks", r_empty.stdout.lower())

        self._run(["send", "--cwd", self.workdir, "Task A"])
        self._run(["send", "--backend", "claude", "--cwd", self.workdir, "Task B"])

        r_status = self._run(["status"])
        self.assertEqual(r_status.returncode, 0, r_status.stderr)
        self._assert_token_absent(r_status)
        self.assertIn("task_1", r_status.stdout)
        self.assertIn("task_2", r_status.stdout)
        self.assertIn("completed", r_status.stdout)
        self.assertIn("agy", r_status.stdout)
        self.assertIn("claude", r_status.stdout)
        self.assertIn("20", r_status.stdout)

        # Unreachable port -> clear error, non-zero exit
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.bind(("127.0.0.1", 0))
            unused_port = sock.getsockname()[1]
        r_down = self._run(["--port", str(unused_port), "status"], with_port=False)
        self.assertNotEqual(r_down.returncode, 0)
        self._assert_token_absent(r_down)
        self.assertTrue(r_down.stderr.strip())

    def test_smoke_runs_agy_claude_and_refused_call(self) -> None:
        res = self._run(["smoke", "--cwd", self.workdir])
        self.assertEqual(res.returncode, 0, res.stderr)
        self._assert_token_absent(res)
        self.assertIn("agy", res.stdout.lower())
        self.assertIn("claude", res.stdout.lower())
        self.assertIn("refused", res.stdout.lower())

        self.assertEqual(len(self.server.requests), 3)
        backends_seen = []
        unauth_seen = False
        for req in self.server.requests:
            headers = req["headers"]
            assert isinstance(headers, dict)
            if "authorization" not in headers:
                unauth_seen = True
            else:
                meta = req["body"]["params"]["metadata"]  # type: ignore[index]
                backends_seen.append(meta["backend"])
        self.assertEqual(backends_seen, ["agy", "claude"])
        self.assertTrue(unauth_seen)

        # If server fails to refuse unauthenticated request, smoke must fail
        self.server.reset()
        self.server.allow_unauthenticated = True
        res_bad = self._run(["smoke", "--cwd", self.workdir])
        self.assertNotEqual(res_bad.returncode, 0)
        self._assert_token_absent(res_bad)

    def test_serve_invokes_uv_with_requirements(self) -> None:
        fake_uv = os.path.join(self.bindir, "uv")
        uv_log = os.path.join(self.root, "uv_call.json")
        with open(fake_uv, "w", encoding="utf-8") as f:
            f.write(
                f"#!{sys.executable}\n"
                "import json, os, sys\n"
                f"with open({uv_log!r}, 'w', encoding='utf-8') as out:\n"
                "    json.dump({'cwd': os.getcwd(), 'argv': sys.argv[1:], "
                "'home': os.environ.get('LOOPKIT_A2A_HOME')}, out)\n"
            )
        os.chmod(fake_uv, os.stat(fake_uv).st_mode | stat.S_IXUSR)

        custom_home = os.path.join(self.root, "custom_serve_home")
        res = self._run(
            ["--home", custom_home, "--port", "7499", "serve"],
            extra_env={"PATH": self.bindir + os.pathsep + os.environ.get("PATH", "")},
            with_port=False,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        with open(uv_log, encoding="utf-8") as f:
            recorded = json.load(f)

        self.assertEqual(os.path.realpath(recorded["cwd"]), os.path.realpath(ROOT))
        self.assertEqual(recorded["home"], custom_home)
        argv = recorded["argv"]
        self.assertEqual(argv[:4], ["run", "--no-project", "--with-requirements", "a2a_daemon/requirements.txt"])
        self.assertIn("a2a_daemon.server", " ".join(argv))
        self.assertIn("7499", " ".join(argv))

    def test_token_never_leaks_on_http_errors(self) -> None:
        for status_code in (401, 403, 500):
            self.server.force_http_status = status_code
            res = self._run(["status"])
            self.assertNotEqual(res.returncode, 0)
            self._assert_token_absent(res)
        self.assertEqual(len(self.server.requests), 3)

    def test_session_header_precedence(self) -> None:
        res_env = self._run(
            ["status"],
            extra_env={"LOOPKIT_SESSION": "env_session_name"},
        )
        self.assertEqual(res_env.returncode, 0, res_env.stderr)
        self.assertEqual(self.server.requests[-1]["headers"]["x-loopkit-session"], "env_session_name")  # type: ignore[index]

        res_flag = self._run(
            ["--session", "flag_session_name", "status"],
            extra_env={"LOOPKIT_SESSION": "env_session_name"},
        )
        self.assertEqual(res_flag.returncode, 0, res_flag.stderr)
        self.assertEqual(self.server.requests[-1]["headers"]["x-loopkit-session"], "flag_session_name")  # type: ignore[index]

        env_no_session = dict(os.environ)
        env_no_session.pop("LOOPKIT_SESSION", None)
        env_no_session.pop("CLAUDE_SESSION_ID", None)
        env_no_session.pop("ANTHROPIC_API_KEY", None)
        env_no_session["LOOPKIT_A2A_HOME"] = self.home
        res_fallback = subprocess.run(
            [sys.executable, SCRIPT, "--port", str(self.server.port), "status"],
            capture_output=True,
            text=True,
            env=env_no_session,
            cwd=self.workdir,
        )
        self.assertEqual(res_fallback.returncode, 0, res_fallback.stderr)
        fallback_hdr = self.server.requests[-1]["headers"]["x-loopkit-session"]  # type: ignore[index]
        self.assertTrue(fallback_hdr)

    def test_float_tokens_coerced_and_bool_rejected(self) -> None:
        self.server.custom_tokens = {"input": 0.0, "output": 0.0, "total": 0.0}
        res_zero = self._run(["send", "--cwd", self.workdir, "Zero tokens"])
        self.assertEqual(res_zero.returncode, 0, res_zero.stderr)
        self.assertIn("tokens: input=0 output=0 total=0", res_zero.stdout)
        self.assertNotIn("0.0", res_zero.stdout)

        st_zero = self._run(["status"])
        self.assertEqual(st_zero.returncode, 0, st_zero.stderr)
        self.assertNotIn("0.0", st_zero.stdout)

        self.server.reset()
        self.server.custom_tokens = {"input": 12.0, "output": 8.0}
        res_sum = self._run(["send", "--cwd", self.workdir, "Sum float tokens"])
        self.assertEqual(res_sum.returncode, 0, res_sum.stderr)
        self.assertIn("tokens: input=12 output=8 total=20", res_sum.stdout)

        st_sum = self._run(["status"])
        self.assertEqual(st_sum.returncode, 0, st_sum.stderr)
        self.assertIn("20", st_sum.stdout)

        mod = _load_a2a_module()
        self.assertEqual(mod._format_tokens({"input": True, "output": 5}), "input=0 output=5 total=0")
        self.assertEqual(
            mod._format_tokens({"input": float("nan"), "output": 1.5, "total": float("inf")}),
            "input=0 output=0 total=0",
        )

    def test_astral_brief_no_ascii_inflation_and_body_cap(self) -> None:
        brief = "\U0001f600" * 6000
        res = self._run(["send", "--cwd", self.workdir, brief])
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(len(self.server.requests), 1)
        self.assertLessEqual(int(self.server.requests[-1]["raw_body_len"]), 65536)  # type: ignore[arg-type]

        mod = _load_a2a_module()
        client = mod.A2AClient(port=self.server.port, token=self.token, session="s")
        with self.assertRaises(mod.ClientError):
            client.rpc("SendMessage", {"blob": "a" * 70000})
        self.assertEqual(len(self.server.requests), 1)

    def test_serve_forwards_sigterm_and_sigint_to_process_group(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            real_tmp = os.path.realpath(tmp_dir)
            bindir = os.path.join(real_tmp, "bin")
            os.makedirs(bindir)
            fake_uv = os.path.join(bindir, "uv")
            pid_file = os.path.join(real_tmp, "pids.json")
            with open(fake_uv, "w", encoding="utf-8") as f:
                f.write(
                    f"#!{sys.executable}\n"
                    "import os, signal, subprocess, sys\n"
                    "signal.signal(signal.SIGINT, signal.SIG_DFL)\n"
                    f"tmp_pid = {pid_file + '.tmp'!r}\n"
                    f"pid_path = {pid_file!r}\n"
                    "child_code = (\n"
                    "    'import json, os, signal, sys, time; '\n"
                    "    'signal.signal(signal.SIGINT, signal.SIG_DFL); '\n"
                    "    'f = open(sys.argv[1], \"w\", encoding=\"utf-8\"); '\n"
                    "    'json.dump({\"uv_pid\": os.getppid(), \"child_pid\": os.getpid()}, f); '\n"
                    "    'f.close(); '\n"
                    "    'os.replace(sys.argv[1], sys.argv[2]); '\n"
                    "    'time.sleep(60)'\n"
                    ")\n"
                    "child = subprocess.Popen([sys.executable, '-c', child_code, tmp_pid, pid_path])\n"
                    "raise SystemExit(child.wait())\n"
                )
            os.chmod(fake_uv, os.stat(fake_uv).st_mode | stat.S_IXUSR)

            for sig in (signal.SIGTERM, signal.SIGINT):
                if os.path.exists(pid_file):
                    os.unlink(pid_file)
                env = self._base_env({"PATH": bindir + os.pathsep + os.environ.get("PATH", "")})
                a2a_proc = subprocess.Popen(
                    [sys.executable, SCRIPT, "serve"],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    env=env,
                    cwd=self.workdir,
                )
                uv_pid: int | None = None
                child_pid: int | None = None
                try:
                    deadline = time.monotonic() + 5.0
                    while time.monotonic() < deadline:
                        if os.path.exists(pid_file):
                            with open(pid_file, encoding="utf-8") as pf:
                                pid_data = json.load(pf)
                            uv_pid = int(pid_data["uv_pid"])
                            child_pid = int(pid_data["child_pid"])
                            break
                        if a2a_proc.poll() is not None:
                            break
                        time.sleep(0.05)
                    self.assertIsNotNone(uv_pid, f"fake uv did not start for signal {sig}")
                    self.assertIsNotNone(child_pid, f"grandchild did not start for signal {sig}")

                    os.kill(a2a_proc.pid, sig)
                    _, stderr = a2a_proc.communicate(timeout=5)

                    kill_deadline = time.monotonic() + 2.0
                    uv_alive = True
                    child_alive = True
                    while time.monotonic() < kill_deadline and (uv_alive or child_alive):
                        for name, pid in (("uv", uv_pid), ("child", child_pid)):
                            assert pid is not None
                            try:
                                os.kill(pid, 0)
                            except ProcessLookupError:
                                if name == "uv":
                                    uv_alive = False
                                else:
                                    child_alive = False
                        if uv_alive or child_alive:
                            time.sleep(0.05)

                    self.assertFalse(uv_alive, f"uv_pid {uv_pid} remained alive after {sig}")
                    self.assertFalse(child_alive, f"child_pid {child_pid} remained alive after {sig}")
                    if sig == signal.SIGINT:
                        self.assertNotIn("Traceback", stderr)
                finally:
                    for pid in (child_pid, uv_pid, a2a_proc.pid):
                        if pid is not None:
                            try:
                                os.kill(pid, signal.SIGKILL)
                            except ProcessLookupError:
                                pass
                    if a2a_proc.poll() is None:
                        a2a_proc.wait(timeout=5)

    def test_serve_resolves_relative_home_flag_and_env(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            real_tmp = os.path.realpath(tmp_dir)
            bindir = os.path.join(real_tmp, "bin")
            os.makedirs(bindir)
            fake_uv = os.path.join(bindir, "uv")
            uv_log = os.path.join(real_tmp, "uv_home.json")
            with open(fake_uv, "w", encoding="utf-8") as f:
                f.write(
                    f"#!{sys.executable}\n"
                    "import json, os\n"
                    f"with open({uv_log!r}, 'w', encoding='utf-8') as out:\n"
                    "    json.dump({'home': os.environ.get('LOOPKIT_A2A_HOME')}, out)\n"
                )
            os.chmod(fake_uv, os.stat(fake_uv).st_mode | stat.S_IXUSR)
            path_env = bindir + os.pathsep + os.environ.get("PATH", "")

            res_flag = self._run(
                ["--home", "./rel_flag_home", "serve"],
                extra_env={"PATH": path_env},
                with_port=False,
            )
            self.assertEqual(res_flag.returncode, 0, res_flag.stderr)
            with open(uv_log, encoding="utf-8") as f:
                self.assertEqual(json.load(f)["home"], os.path.join(self.workdir, "rel_flag_home"))

            res_env = self._run(
                ["serve"],
                extra_env={"PATH": path_env, "LOOPKIT_A2A_HOME": "./rel_env_home"},
                with_port=False,
            )
            self.assertEqual(res_env.returncode, 0, res_env.stderr)
            with open(uv_log, encoding="utf-8") as f:
                self.assertEqual(json.load(f)["home"], os.path.join(self.workdir, "rel_env_home"))

    def test_timeout_validation_and_shared_deadline(self) -> None:
        for bad_args in (
            ["wait", "task_1", "--timeout", "nan"],
            ["wait", "task_1", "--timeout", "inf"],
            ["wait", "task_1", "--poll-interval", "nan"],
        ):
            res_bad = self._run(bad_args)
            self.assertEqual(res_bad.returncode, 2)
            self.assertNotIn("Traceback", res_bad.stderr)

        r_async = self._run(["send", "--async", "--cwd", self.workdir, "Slow poll"])
        self.assertEqual(r_async.returncode, 0, r_async.stderr)
        tid = r_async.stdout.strip()
        with self.server.lock:
            self.server.task_polls_remaining[tid] = 5
            self.server.get_task_delay = 1.2
        t0 = time.monotonic()
        res_wait = self._run(["wait", tid, "--timeout", "0.25", "--poll-interval", "0.05"])
        elapsed = time.monotonic() - t0
        self.assertNotEqual(res_wait.returncode, 0)
        self.assertLess(elapsed, 0.8)

        self.server.reset()
        self.server.send_delay = 0.25
        self.server.send_returns_working = True
        self.server.get_task_delay = 0.25
        res_send = self._run(["send", "--cwd", self.workdir, "--timeout", "0.35", "--poll-interval", "0.02", "deadline test"])
        self.assertNotEqual(res_send.returncode, 0)
        self.assertIn("timed out", res_send.stderr.lower())

    def test_rpc_catches_http_and_header_errors_without_leaking_token(self) -> None:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as srv_sock:
            srv_sock.bind(("127.0.0.1", 0))
            srv_sock.listen(1)
            raw_port = srv_sock.getsockname()[1]
            payload = f"BAD_STATUS {self.token}\r\n\r\n".encode("ascii")

            def _serve_bad() -> None:
                conn, _ = srv_sock.accept()
                try:
                    conn.recv(4096)
                    conn.sendall(payload)
                finally:
                    conn.close()

            th = threading.Thread(target=_serve_bad, daemon=True)
            th.start()
            res = self._run(["--port", str(raw_port), "status"], with_port=False)
            th.join(timeout=5)
        self.assertNotEqual(res.returncode, 0)
        self.assertNotIn("Traceback", res.stderr)
        self._assert_token_absent(res)

        mod = _load_a2a_module()
        with self.assertRaises(TypeError):
            mod.A2AClient(host="127.0.0.1", port=self.server.port, token=self.token, session="s")
        rpc_err = mod.RpcError(-32000, "msg")
        self.assertFalse(hasattr(rpc_err, "code"))

        client_nl = mod.A2AClient(port=self.server.port, token="canary_nl_tok\r\nX-Evil: 1", session="s")
        with self.assertRaises(mod.ClientError) as cm_nl:
            client_nl.rpc("ListTasks", {})
        self.assertNotIn("canary_nl_tok", str(cm_nl.exception))
        self.assertNotIn("X-Evil", str(cm_nl.exception))

        client_uni = mod.A2AClient(port=self.server.port, token="canary_uni_tok\u2603", session="s")
        with self.assertRaises(mod.ClientError) as cm_uni:
            client_uni.rpc("ListTasks", {})
        self.assertNotIn("canary_uni_tok", str(cm_uni.exception))

    def test_status_scrubs_rows_and_breaks_repeated_page_token(self) -> None:
        leak_id = f"leak_{self.token}"
        with self.server.lock:
            self.server.tasks[leak_id] = {
                "id": leak_id,
                "contextId": "ctx_leak",
                "status": {"state": "TASK_STATE_COMPLETED", "timestamp": self.server._now_iso()},
            }
            self.server.list_next_page_token = "loop_page"

        res = self._run(["status"], timeout=5)
        self.assertEqual(res.returncode, 0, res.stderr)
        self._assert_token_absent(res)
        self.assertIn("[REDACTED]", res.stdout)
        self.assertLessEqual(len(self.server.requests), 2)

    def test_read_token_hardening(self) -> None:
        mod = _load_a2a_module()
        with tempfile.TemporaryDirectory() as tmp_dir:
            real_tmp = os.path.realpath(tmp_dir)

            sym_home = os.path.join(real_tmp, "sym_home")
            os.symlink(self.home, sym_home)
            with self.assertRaises(mod.ClientError):
                mod.read_token(Path(sym_home))

            bad_mode_home = os.path.join(real_tmp, "home_755")
            os.makedirs(bad_mode_home, mode=0o755)
            os.chmod(bad_mode_home, 0o755)
            tok_in_bad_home = os.path.join(bad_mode_home, "token")
            with open(tok_in_bad_home, "w", encoding="utf-8") as f:
                f.write("validtoken123\n")
            os.chmod(tok_in_bad_home, 0o600)
            with self.assertRaises(mod.ClientError):
                mod.read_token(Path(bad_mode_home))

            ok_home = os.path.join(real_tmp, "ok_home")
            os.makedirs(ok_home, mode=0o700)
            os.chmod(ok_home, 0o700)
            tok_path = os.path.join(ok_home, "token")

            with open(tok_path, "w", encoding="utf-8") as f:
                f.write("validtoken123\n")
            os.chmod(tok_path, 0o644)
            with self.assertRaises(mod.ClientError):
                mod.read_token(Path(ok_home))
            os.unlink(tok_path)

            os.mkfifo(tok_path, 0o600)
            os.chmod(tok_path, 0o600)
            with self.assertRaises(mod.ClientError):
                mod.read_token(Path(ok_home))
            os.unlink(tok_path)

            with open(tok_path, "wb") as f:
                f.write(b"\xff\xfe\n")
            os.chmod(tok_path, 0o600)
            with self.assertRaises(mod.ClientError):
                mod.read_token(Path(ok_home))

            for bad_tok in (
                "secret_canary_val with space\n",
                "secret_canary_val\r\n",
                "secret_canary_val\nsecond\n",
                "secret_canary_val\x00x\n",
            ):
                with open(tok_path, "w", encoding="utf-8") as f:
                    f.write(bad_tok)
                os.chmod(tok_path, 0o600)
                with self.assertRaises(mod.ClientError) as cm:
                    mod.read_token(Path(ok_home))
                self.assertNotIn("secret_canary_val", str(cm.exception))

            sym_audit_dir = os.path.join(real_tmp, "sym_audit_dir")
            os.makedirs(sym_audit_dir, mode=0o700)
            target_audit = os.path.join(real_tmp, "target_audit.jsonl")
            with open(target_audit, "w", encoding="utf-8") as f:
                f.write(json.dumps({"task_id": "t_sym", "backend": "agy"}) + "\n")
            os.chmod(target_audit, 0o600)
            os.symlink(target_audit, os.path.join(sym_audit_dir, "audit.jsonl"))
            self.assertEqual(mod._load_audit_backends(Path(sym_audit_dir)), {})

        opened_fds: list[int] = []
        real_open = os.open

        def spy_open(*args: object, **kwargs: object) -> int:
            fd = real_open(*args, **kwargs)  # type: ignore[arg-type]
            opened_fds.append(fd)
            return fd

        with mock.patch("os.open", side_effect=spy_open), mock.patch("os.fdopen", side_effect=OSError("fdopen failed")):
            with self.assertRaises(mod.ClientError):
                mod.read_token(Path(self.home))
        self.assertEqual(len(opened_fds), 1)
        with self.assertRaises(OSError) as fd_cm:
            os.fstat(opened_fds[0])
        self.assertEqual(fd_cm.exception.errno, errno.EBADF)

    def test_client_does_not_follow_redirects(self) -> None:
        sink_requests: list[str] = []

        class SinkHandler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: object) -> None:  # noqa: A002
                return

            def do_GET(self) -> None:
                sink_requests.append(f"GET {self.path}")
                self.send_response(200)
                self.send_header("Content-Length", "2")
                self.end_headers()
                self.wfile.write(b"{}")

            def do_POST(self) -> None:
                sink_requests.append(f"POST {self.path}")
                self.send_response(200)
                self.send_header("Content-Length", "2")
                self.end_headers()
                self.wfile.write(b"{}")

        sink = ThreadingHTTPServer(("127.0.0.1", 0), SinkHandler)
        sink_thread = threading.Thread(target=sink.serve_forever, daemon=True)
        sink_thread.start()
        try:
            sink_port = sink.server_address[1]
            self.server.force_redirect_location = f"http://127.0.0.1:{sink_port}/steal"
            res = self._run(["status"])
            self.assertNotEqual(res.returncode, 0)
            self._assert_token_absent(res)
            self.assertEqual(sink_requests, [])
        finally:
            sink.shutdown()
            sink.server_close()
            sink_thread.join(timeout=5)

    def test_serve_sanitizes_env_and_passes_no_project(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            real_tmp = os.path.realpath(tmp_dir)
            bindir = os.path.join(real_tmp, "bin")
            os.makedirs(bindir)
            fake_uv = os.path.join(bindir, "uv")
            uv_log = os.path.join(real_tmp, "uv_env.json")
            with open(fake_uv, "w", encoding="utf-8") as f:
                f.write(
                    f"#!{sys.executable}\n"
                    "import json, os, sys\n"
                    "keys = ['PYTHONPATH', 'VIRTUAL_ENV', 'PYTHONSTARTUP', 'PYTHONHOME', 'UV_PROJECT_ENVIRONMENT']\n"
                    f"with open({uv_log!r}, 'w', encoding='utf-8') as out:\n"
                    "    json.dump({'argv': sys.argv[1:], 'env': {k: os.environ.get(k) for k in keys}}, out)\n"
                )
            os.chmod(fake_uv, os.stat(fake_uv).st_mode | stat.S_IXUSR)

            res = self._run(
                ["serve"],
                extra_env={
                    "PATH": bindir + os.pathsep + os.environ.get("PATH", ""),
                    "PYTHONPATH": "/tmp/hijack",
                    "VIRTUAL_ENV": "/tmp/hijack_venv",
                    "PYTHONSTARTUP": "/tmp/hijack_startup.py",
                    "UV_PROJECT_ENVIRONMENT": "/tmp/hijack_uv_env",
                },
                with_port=False,
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            with open(uv_log, encoding="utf-8") as f:
                recorded = json.load(f)
            self.assertEqual(
                recorded["argv"][:4],
                ["run", "--no-project", "--with-requirements", "a2a_daemon/requirements.txt"],
            )
            self.assertEqual(recorded["env"]["PYTHONPATH"], os.path.realpath(ROOT))
            for key in ("VIRTUAL_ENV", "PYTHONSTARTUP", "UV_PROJECT_ENVIRONMENT"):
                self.assertIsNone(recorded["env"][key])

            mod = _load_a2a_module()
            fake_proc = mock.Mock()
            fake_proc.pid = 999999
            fake_proc.wait.return_value = 0
            with (
                mock.patch.dict(
                    os.environ,
                    {
                        "PATH": bindir + os.pathsep + os.environ.get("PATH", ""),
                        "PYTHONHOME": "/tmp/hijack_home",
                    },
                ),
                mock.patch.object(mod.subprocess, "Popen", return_value=fake_proc) as popen_mock,
            ):
                rc = mod.main(["serve"])
            self.assertEqual(rc, 0)
            passed_env = popen_mock.call_args.kwargs["env"]
            self.assertNotIn("PYTHONHOME", passed_env)

    def test_skill_uses_base_relative_script_and_documents_allow_txt(self) -> None:
        skill_path = os.path.join(ROOT, "skills", "a2a", "SKILL.md")
        with open(skill_path, encoding="utf-8") as f:
            text = f.read()
        self.assertEqual(re.findall(r"(?<!<base>/\.\./\.\./)scripts/a2a\.py", text), [])
        for cmd in ("serve", "send", "wait", "steer", "cancel", "status", "smoke"):
            self.assertIn(f"<base>/../../scripts/a2a.py {cmd}", text)
        self.assertIn("~/.loopkit/a2a/allow.txt", text)
        for cmd in ("sessions", "register", "stamp", "verify", "shadow-report"):
            self.assertIn(f"<base>/../../scripts/a2a.py {cmd}", text)
        for word in ("stamped=", "invalid=", "bad=", "truncated=", "daemon_mark", "measurement"):
            self.assertIn(word, text)


class PeerClientTests(unittest.TestCase):
    """sessions/register/stamp/verify against a fake unix-socket peer server (no daemon)."""

    def setUp(self) -> None:
        # short path: AF_UNIX paths are capped near 104 bytes on macOS
        self.home = tempfile.mkdtemp(prefix="a2a", dir="/tmp")
        os.chmod(self.home, 0o700)
        self.sock_path = os.path.join(self.home, "peer.sock")
        self.requests: list[dict[str, object]] = []
        self.reply: Any = b""
        self.srv: socket.socket | None = None

    def tearDown(self) -> None:
        if self.srv is not None:
            self.srv.close()
        shutil.rmtree(self.home, ignore_errors=True)

    def _mkdtemp(self) -> str:
        path = tempfile.mkdtemp(prefix="a2a", dir="/tmp")
        self.addCleanup(shutil.rmtree, path, True)
        return path

    def _serve(self, reply: object, mode: int = 0o600) -> None:
        self.reply = reply if isinstance(reply, bytes) or callable(reply) else json.dumps(reply).encode("utf-8") + b"\n"
        self.srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.srv.bind(self.sock_path)
        os.chmod(self.sock_path, mode)
        self.srv.listen(4)

        def loop() -> None:
            assert self.srv is not None
            while True:
                try:
                    conn, _ = self.srv.accept()
                except OSError:
                    return
                with conn:
                    data = b""
                    while not data.endswith(b"\n"):
                        chunk = conn.recv(4096)
                        if not chunk:
                            break
                        data += chunk
                    if not data:
                        continue
                    self.requests.append(json.loads(data))
                    try:
                        if callable(self.reply):
                            self.reply(conn)
                        else:
                            conn.sendall(self.reply)
                    except OSError:
                        pass

        threading.Thread(target=loop, daemon=True).start()

    def _run(self, *args: str, home: str | None = None, timeout: float = 30) -> subprocess.CompletedProcess[str]:
        env = dict(os.environ, LOOPKIT_A2A_HOME=home or self.home)
        return subprocess.run([sys.executable, SCRIPT, *args], capture_output=True, text=True, env=env, timeout=timeout)

    def _text(self, data: bytes) -> tuple[str, str]:
        path = os.path.join(self.home, "msg.txt")
        with open(path, "wb") as fh:
            fh.write(data)
        return path, hashlib.sha256(data).hexdigest()

    def test_sessions_table(self) -> None:
        self._serve({"ok": True, "sessions": [
            {"name": "alpha", "level": "L2", "parent": "boss", "pid": 11, "pane_id": "%3"},
            {"name": "b", "level": "L3", "parent": None, "pid": 2222, "pane_id": None},
        ]})
        res = self._run("sessions")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(self.requests, [{"action": "list"}])
        lines = res.stdout.splitlines()
        self.assertEqual(lines[0].split(), ["NAME", "LEVEL", "PARENT", "PID", "PANE"])
        self.assertEqual(lines[1].split(), ["alpha", "L2", "boss", "11", "%3"])
        self.assertEqual(lines[2].split(), ["b", "L3", "-", "2222", "-"])

    def test_register(self) -> None:
        self._serve({"ok": True, "card": {"name": "me", "level": "L3", "parent": "p", "pid": 5, "pane_id": "%1"}})
        res = self._run("register")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(self.requests, [{"action": "register"}])
        self.assertEqual(res.stdout.strip(), "registered name=me level=L3 parent=p pid=5 pane=%1")

    def test_stamp_hashes_exact_bytes(self) -> None:
        self._serve({"ok": True, "to": "bob", "sha256": "x"})
        for data in ("héllo wörld \u2603 \U0001f600\n".encode(), b"plain", b"plain\n", b"plain\r\n"):
            path, digest = self._text(data)
            res = self._run("stamp", "--to", "bob", "--text-file", path)
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertEqual(self.requests[-1], {"action": "stamp", "to": "bob", "sha256": digest})
            self.assertIn(digest, res.stdout)
        self.assertNotEqual(hashlib.sha256(b"plain").hexdigest(), hashlib.sha256(b"plain\n").hexdigest())

    def test_stamp_with_sha256_lowercased_and_validated(self) -> None:
        self._serve({"ok": True, "to": "bob"})
        res = self._run("stamp", "--to", "bob", "--sha256", "AB" * 32)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(self.requests[-1]["sha256"], "ab" * 32)
        bad = self._run("stamp", "--to", "bob", "--sha256", "abc")
        self.assertEqual(bad.returncode, 1)
        self.assertEqual(len(self.requests), 1)

    def test_verify_marks_and_exit_codes(self) -> None:
        path, digest = self._text(b"hi\n")
        sender = {"name": "boss", "level": "L1", "parent": None, "pid": 77, "pane_id": "%0"}
        self._serve({})
        for mark, code in (("above", 0), ("not_above", 3)):
            self.reply = json.dumps({"ok": True, "mark": mark, "sender": sender}).encode() + b"\n"
            res = self._run("verify", "--text-file", path, "--sender-pid", "77")
            self.assertEqual(res.returncode, code, res.stderr)
            self.assertEqual(res.stdout.strip(), f"mark {mark} sender=boss level=L1")
        self.assertEqual(self.requests[-1], {"action": "verify", "sha256": digest, "sender_pid": 77})
        self.reply = json.dumps({"ok": True, "mark": "unknown", "sender": None}).encode() + b"\n"
        res = self._run("verify", "--sha256", digest, "--sender-pid", "77")
        self.assertEqual((res.returncode, res.stdout.strip()), (4, "mark unknown"))

    def test_verify_hive_flags_pass_through_and_change_nothing(self) -> None:
        sender = {"name": "boss", "level": "L1", "parent": None, "pid": 77, "pane_id": "%0"}
        self._serve({"ok": True, "mark": "above", "sender": sender})
        base = ("verify", "--sha256", "0" * 64, "--sender-pid", "77")
        plain = self._run(*base)
        res = self._run(*base, "--hive-mark", "not_above", "--hive-sender", "someone else")
        self.assertEqual((res.returncode, res.stdout), (plain.returncode, plain.stdout))
        self.assertEqual(self.requests[-1]["hive"], {"mark": "not_above", "sender": "someone else"})
        self.assertNotIn("hive", self.requests[0])
        self._run(*base, "--hive-mark", "unknown")
        self.assertEqual(self.requests[-1]["hive"], {"mark": "unknown", "sender": None})
        count = len(self.requests)
        for extra in (("--hive-mark", "maybe"), ("--hive-mark", "above", "--hive-sender", "a/b"),
                      ("--hive-mark", "above", "--hive-sender", "x" * 65), ("--hive-sender", "boss"),
                      ("--hive-mark", "above", "--hive-sender", "   "), ("--hive-mark", "above", "--hive-sender", "."),
                      ("--hive-mark", "above", "--hive-sender", ".."), ("--hive-mark", "above", "--hive-sender", "")):
            bad = self._run(*base, *extra)
            self.assertEqual(bad.returncode, 2, extra)
            self.assertNotEqual(bad.stderr, "")
        self.assertEqual(len(self.requests), count)

    def test_verify_usage_error_comes_before_the_text_is_read(self) -> None:
        self._serve({"ok": True, "mark": "unknown", "sender": None})
        missing = os.path.join(self.home, "nope.txt")
        for digest in (("--text-file", missing), ("--sha256", "zz")):
            res = self._run("verify", *digest, "--sender-pid", "77", "--hive-sender", "boss")
            self.assertEqual(res.returncode, 2, res.stderr)
        self.assertEqual(self.requests, [])

    def _audit(self, lines: list[object], raw_tail: bytes = b"") -> None:
        with open(os.path.join(self.home, "audit.jsonl"), "wb") as fh:
            for item in lines:
                fh.write((item if isinstance(item, str) else json.dumps(item)).encode() + b"\n")
            fh.write(raw_tail)
        os.chmod(os.path.join(self.home, "audit.jsonl"), 0o600)

    @staticmethod
    def _v(agree: object, t: str, mark: object = "above", **extra: object) -> dict[str, object]:
        return {"time": t, "event": "verify", "outcome": "ok", "agree": agree, "daemon_mark": mark, **extra}

    def _report(self) -> str:
        res = self._run("shadow-report")
        self.assertEqual(res.returncode, 0, res.stderr)
        return res.stdout.strip()

    def test_shadow_report_counts_and_mismatch_restarts_run(self) -> None:
        v = self._v
        self._audit([
            v(True, "t1"), {"time": "t2", "event": "verify", "outcome": "ok"},  # no claim: not compared
            v(False, "t3"), v(True, "t4", "unknown"), "not json", "[1,2]", '"str"', "   ",
            {"time": "t5", "event": "refusal", "action": "verify", "reason": "x"},
            {"time": "t6", "event": "refusal", "action": "stamp", "reason": "x"},
            {"time": "t7", "event": "refusal", "action": None, "reason": "x"},
            {"time": "t8", "event": "stamp", "outcome": "ok"},
            v(True, "t9", "not_above"), v(False, "t10"), v("yes", "t11"), v(True, "t12"), v(True, "t13", "unknown"),
        ], raw_tail=b'{"time":"partial')
        # bad: "not json", "[1,2]", '"str"' and the cut last line; "   " is blank; v("yes") is a verify line without a bool
        self.assertEqual(self._report(), "compared=7 agree=5 mismatch=2 consecutive=2 stamped=3 invalid=0 bad=4 truncated=0 last_mismatch=t10 spoof_refused=2")
        self._audit([v(True, "a"), v(True, "b", "unknown")])
        self.assertEqual(self._report(), "compared=2 agree=2 mismatch=0 consecutive=2 stamped=1 invalid=0 bad=0 truncated=0 last_mismatch=none spoof_refused=0")
        self._audit([])
        self.assertEqual(self._report(), "compared=0 agree=0 mismatch=0 consecutive=0 stamped=0 invalid=0 bad=0 truncated=0 last_mismatch=none spoof_refused=0")

    def test_shadow_report_ignores_non_verify_lines_int_agree_and_unknown_marks(self) -> None:
        v = self._v
        self._audit([
            {"time": "a", "event": "list", "outcome": "ok", "agree": True, "daemon_mark": "above"},
            {"time": "b", "event": "register", "outcome": "ok", "agree": True, "daemon_mark": "above"},
            {"time": "c", "event": "stamp", "outcome": "ok", "agree": False, "daemon_mark": "above"},
            v(1, "d"), v(0, "e"), v(True, "f", "maybe"), v(True, "g", None),
            {"time": "h", "event": "verify", "outcome": "refused", "agree": True, "daemon_mark": "above"},
            {"time": "i", "event": "verify", "agree": True, "daemon_mark": "above"},
        ])
        self.assertEqual(self._report(), "compared=0 agree=0 mismatch=0 consecutive=0 stamped=0 invalid=0 bad=0 truncated=0 last_mismatch=none spoof_refused=0")

    def test_shadow_report_invalid_claim_resets_the_run_and_a_timeless_mismatch_prints_dash(self) -> None:
        v = self._v
        self._audit([v(True, "a"), v(True, "b"), {"time": "c", "event": "verify", "outcome": "ok", "hive": "invalid"}, v(True, "d")])
        self.assertEqual(self._report(), "compared=3 agree=3 mismatch=0 consecutive=1 stamped=3 invalid=1 bad=0 truncated=0 last_mismatch=none spoof_refused=0")
        self._audit([v(True, "a"), {"event": "verify", "outcome": "ok", "agree": False, "daemon_mark": "above"}])
        self.assertTrue(self._report().endswith("last_mismatch=- spoof_refused=0"))

    def test_shadow_report_unreadable_is_exit_1(self) -> None:
        self.assertEqual(self._run("shadow-report").returncode, 1)  # missing
        path = os.path.join(self.home, "audit.jsonl")
        target = os.path.join(self.home, "real.jsonl")
        with open(target, "w") as fh:
            fh.write('{"event":"verify","agree":true}\n')
        os.chmod(target, 0o600)  # so only O_NOFOLLOW can refuse the link
        os.symlink(target, path)
        res = self._run("shadow-report")
        self.assertEqual(res.returncode, 1)
        self.assertNotIn("compared", res.stdout)
        os.unlink(path)
        os.mkdir(path)
        self.assertEqual(self._run("shadow-report").returncode, 1)
        os.rmdir(path)
        self._audit([self._v(True, "a")])
        os.chmod(path, 0o644)  # the log must be exactly 0600
        res = self._run("shadow-report")
        self.assertEqual(res.returncode, 1)
        self.assertNotIn("compared", res.stdout)
        os.chmod(path, 0o600)
        self.assertIn("compared=1", self._report())

    def test_shadow_report_refuses_a_foreign_owner(self) -> None:
        self._audit([self._v(True, "a")])
        mod = _load_a2a_module()
        real_fstat = os.fstat

        def fstat_owned_by_other(*, home: bool, log: bool) -> Any:
            def fake(fd: int) -> Any:
                st = real_fstat(fd)
                foreign = home if stat.S_ISDIR(st.st_mode) else log
                return SimpleNamespace(st_mode=st.st_mode, st_size=st.st_size, st_uid=st.st_uid + 1 if foreign else st.st_uid)
            return fake

        def run(**foreign: bool) -> tuple[int, str, str]:
            with mock.patch.dict(os.environ, {"LOOPKIT_A2A_HOME": self.home}), mock.patch.object(os, "fstat", fstat_owned_by_other(**foreign)):
                with mock.patch("sys.stdout") as out, mock.patch("sys.stderr") as err:
                    code = mod.main(["shadow-report"])
            return code, "".join(c.args[0] for c in out.write.call_args_list), "".join(c.args[0] for c in err.write.call_args_list)

        code, stdout, _ = run(home=False, log=False)
        self.assertEqual(code, 0)
        self.assertIn("compared=1", stdout)
        for foreign, message in (({"home": True, "log": False}, "home is not"), ({"home": False, "log": True}, "audit log is not")):
            code, stdout, stderr = run(**foreign)  # each owner check alone refuses
            self.assertEqual(code, 1, foreign)
            self.assertNotIn("compared", stdout)
            self.assertIn(message, stderr, foreign)

    def test_shadow_report_refuses_a_symlinked_or_open_home(self) -> None:
        self._audit([self._v(True, "a")])
        link = os.path.join(self._mkdtemp(), "home")
        os.symlink(self.home, link)
        res = self._run("shadow-report", home=link)
        self.assertEqual(res.returncode, 1, res.stderr)
        self.assertNotIn("compared", res.stdout)
        os.chmod(self.home, 0o755)
        try:
            res = self._run("shadow-report")
            self.assertEqual(res.returncode, 1, res.stderr)
            self.assertNotIn("compared", res.stdout)
        finally:
            os.chmod(self.home, 0o700)

    def test_shadow_report_excludes_bytes_beyond_the_size_it_saw(self) -> None:
        first = json.dumps(self._v(True, "a")).encode() + b"\n"
        self._audit([self._v(True, "a"), self._v(False, "b"), self._v(True, "c")])
        mod = _load_a2a_module()
        real_fstat = os.fstat

        def small(fd: int) -> Any:  # the log "grew" by two lines after the size was taken
            st = real_fstat(fd)
            return SimpleNamespace(st_mode=st.st_mode, st_uid=st.st_uid, st_size=len(first) if stat.S_ISREG(st.st_mode) else st.st_size)

        real_read = os.read

        def short_read(fd: int, n: int) -> bytes:  # several reads, so a request that ignores what was already read over-reads
            return real_read(fd, min(n, len(first) - 10))

        with mock.patch.dict(os.environ, {"LOOPKIT_A2A_HOME": self.home}), mock.patch.object(os, "fstat", small), mock.patch.object(os, "read", short_read), mock.patch("sys.stdout") as out:
            self.assertEqual(mod.main(["shadow-report"]), 0)
        self.assertIn("compared=1 agree=1 mismatch=0 consecutive=1 stamped=1 invalid=0 bad=0 ", "".join(c.args[0] for c in out.write.call_args_list))

    def test_shadow_report_a_log_that_changes_while_it_reads_fails_closed(self) -> None:
        self._audit([self._v(True, "a"), self._v(True, "b")])
        mod = _load_a2a_module()
        real_fstat = os.fstat

        def run(factor: int) -> tuple[int, str, str]:
            def big(fd: int) -> Any:  # the log "shrank" after the size was taken
                st = real_fstat(fd)
                return SimpleNamespace(st_mode=st.st_mode, st_uid=st.st_uid, st_size=st.st_size * factor if stat.S_ISREG(st.st_mode) else st.st_size)

            with mock.patch.dict(os.environ, {"LOOPKIT_A2A_HOME": self.home}), mock.patch.object(os, "fstat", big):
                with mock.patch("sys.stdout") as out, mock.patch("sys.stderr") as err:
                    code = mod.main(["shadow-report"])
            return code, "".join(c.args[0] for c in out.write.call_args_list), "".join(c.args[0] for c in err.write.call_args_list)

        code, stdout, stderr = run(3)  # early EOF
        self.assertEqual(code, 1)
        self.assertEqual(stdout, "")
        self.assertIn("error: audit file changed while reading", stderr)
        # a log over the window that shrank below the start of the window: the seek lands past the end
        with open(os.path.join(self.home, "audit.jsonl"), "wb") as fh:
            fh.write(b"x\n")
        code, stdout, stderr = run(3 << 20)
        self.assertEqual((code, stdout), (1, ""))
        self.assertIn("error: audit file changed while reading", stderr)

    def test_shadow_report_a_log_of_exactly_the_window_is_not_truncated(self) -> None:
        tail = 4 << 20
        a = json.dumps(self._v(True, "a")).encode() + b"\n"
        path = os.path.join(self.home, "audit.jsonl")
        for extra, truncated in ((0, 0), (1, 1)):
            with open(path, "wb") as fh:
                fh.write(a + b"x" * (tail - len(a) - 1 + extra) + b"\n")
            os.chmod(path, 0o600)
            self.assertEqual(os.path.getsize(path), tail + extra)
            self.assertIn(f"bad=1 truncated={truncated} ", self._report())

    def test_shadow_report_unreadable_lines_are_bad_not_compared(self) -> None:
        # json.loads(bytes) would accept a raw surrogate (surrogatepass); a strict utf-8 decode must not
        surrogate = b'{"time":"s","event":"verify","outcome":"ok","agree":true,"daemon_mark":"above","x":"\xed\xa0\x80"}\n'
        nan = b'{"time":"n","event":"verify","outcome":"ok","agree":true,"daemon_mark":"above","x":NaN}\n'
        self._audit([self._v(True, "a")], raw_tail=b"\xc3\x28 not utf-8\n" + surrogate + nan + b"[" * 500_000 + b"\n")  # deep enough for a RecursionError
        self.assertEqual(self._report(), "compared=1 agree=1 mismatch=0 consecutive=1 stamped=1 invalid=0 bad=4 truncated=0 last_mismatch=none spoof_refused=0")

    def test_shadow_report_a_broken_claim_counts_only_on_an_ok_line(self) -> None:
        self._audit([{"event": "verify", "outcome": "refused", "hive": "invalid"}, {"event": "verify", "hive": "invalid"}])
        self.assertIn("invalid=0 bad=0", self._report())

    def test_shadow_report_refuses_a_fifo_without_hanging(self) -> None:
        os.mkfifo(os.path.join(self.home, "audit.jsonl"), 0o600)
        res = self._run("shadow-report", timeout=10)
        self.assertEqual(res.returncode, 1, res.stderr)
        self.assertNotIn("compared", res.stdout)

    def test_shadow_report_reads_only_the_tail(self) -> None:
        line = json.dumps(self._v(False, "old")) + "\n"
        pad = json.dumps({"time": "p", "event": "list", "pad": "x" * 900}) + "\n"
        with open(os.path.join(self.home, "audit.jsonl"), "wb") as fh:
            fh.write(line.encode() * 10)  # far outside the last 4 MiB
            fh.write(pad.encode() * (4 * 1024 * 1024 // len(pad) + 50))
            fh.write(json.dumps(self._v(True, "new")).encode() + b"\n")
        os.chmod(os.path.join(self.home, "audit.jsonl"), 0o600)
        self.assertEqual(self._report(), "compared=1 agree=1 mismatch=0 consecutive=1 stamped=1 invalid=0 bad=0 truncated=1 last_mismatch=none spoof_refused=0")

    def test_shadow_report_keeps_a_complete_first_line_and_drops_a_cut_one(self) -> None:
        tail = 4 << 20
        a = json.dumps(self._v(True, "a")).encode() + b"\n"
        b = json.dumps(self._v(True, "b")).encode() + b"\n"
        path = os.path.join(self.home, "audit.jsonl")

        def write(head: bytes, window_len: int) -> None:
            filler = b"x" * (window_len - len(head) - len(a) - len(b) - 1) + b"\n"  # one non-JSON line between a and b
            with open(path, "wb") as fh:
                fh.write(head + a + filler + b)
            os.chmod(path, 0o600)

        # the window opens exactly at the start of line a (the byte before it is a newline): a is complete and counts
        write(b"q\n", tail + 2)
        self.assertEqual(os.path.getsize(path), tail + 2)
        self.assertEqual(self._report(), "compared=2 agree=2 mismatch=0 consecutive=2 stamped=2 invalid=0 bad=1 truncated=1 last_mismatch=none spoof_refused=0")
        # the window opens 5 bytes into line a: the cut half line is dropped, not counted as bad
        write(b"", tail + 5)
        self.assertEqual(os.path.getsize(path), tail + 5)
        self.assertEqual(self._report(), "compared=1 agree=1 mismatch=0 consecutive=1 stamped=1 invalid=0 bad=1 truncated=1 last_mismatch=none spoof_refused=0")

    def test_verify_odd_reply_is_unknown(self) -> None:
        self._serve({"ok": True, "mark": "above"})  # above without a sender
        res = self._run("verify", "--sha256", "0" * 64, "--sender-pid", "5")
        self.assertEqual((res.returncode, res.stdout.strip()), (4, "mark unknown"))
        self.reply = json.dumps({"ok": True, "mark": "trusted", "sender": {"name": "x"}}).encode() + b"\n"
        res = self._run("verify", "--sha256", "0" * 64, "--sender-pid", "5")
        self.assertEqual(res.returncode, 4)

    def test_refusal_is_one_line(self) -> None:
        self._serve({"ok": False, "reason": "unknown_recipient", "peer_pid": 1})
        res = self._run("stamp", "--to", "nobody", "--sha256", "0" * 64)
        self.assertEqual(res.returncode, 1)
        self.assertEqual(res.stderr.strip(), "error: daemon refused: unknown_recipient")
        self.assertEqual(res.stdout, "")
        res = self._run("verify", "--sha256", "0" * 64, "--sender-pid", "5")
        self.assertEqual(res.returncode, 1)
        self.assertEqual(len(res.stderr.strip().splitlines()), 1)

    def test_oversize_reply_refused(self) -> None:
        self._serve(b"x" * 200000)
        res = self._run("sessions")
        self.assertEqual(res.returncode, 1)
        self.assertEqual(res.stderr.strip(), "error: peer reply exceeds 65536 bytes")
        self.assertNotIn("Traceback", res.stderr)

    def test_garbage_reply_refused(self) -> None:
        self._serve(b"not json\n")
        res = self._run("sessions")
        self.assertEqual((res.returncode, res.stderr.strip()), (1, "error: peer reply is not valid JSON"))

    def test_group_writable_socket_refused(self) -> None:
        self._serve({"ok": True, "sessions": []}, mode=0o660)
        res = self._run("sessions")
        self.assertEqual(res.returncode, 1)
        self.assertIn("not mode 0600", res.stderr)
        self.assertEqual(self.requests, [])

    def test_unowned_socket_refused(self) -> None:
        self._serve({"ok": True, "sessions": []})
        mod = _load_a2a_module()
        real = os.lstat(self.sock_path)
        fake = mock.Mock(st_mode=real.st_mode, st_uid=real.st_uid + 1)
        with mock.patch.object(mod.os, "lstat", return_value=fake):
            with self.assertRaises(mod.ClientError) as cm:
                mod._peer_call(Path(self.home), {"action": "list"})
        self.assertIn("unexpected owner", str(cm.exception))
        self.assertEqual(self.requests, [])

    def test_non_socket_refused(self) -> None:
        with open(self.sock_path, "w", encoding="utf-8") as fh:
            fh.write("x")
        os.chmod(self.sock_path, 0o600)
        res = self._run("sessions")
        self.assertEqual((res.returncode, res.stderr.strip()), (1, "error: peer socket path is not a socket"))

    def test_missing_socket_message(self) -> None:
        res = self._run("sessions")
        self.assertEqual(res.returncode, 1)
        self.assertRegex(res.stderr.strip(), r"^error: daemon not running: start it with .*a2a\.py serve$")

    def _refused(self, res: subprocess.CompletedProcess[str]) -> None:
        self.assertEqual(res.returncode, 1, res.stderr)
        self.assertEqual(len(res.stderr.strip().splitlines()), 1, res.stderr)
        self.assertNotIn("Traceback", res.stderr)
        self.assertEqual(self.requests, [])

    def test_symlinked_home_refused(self) -> None:
        self._serve({"ok": True, "sessions": []})
        link = os.path.join(self._mkdtemp(), "h")
        os.symlink(self.home, link)
        self._refused(self._run("sessions", home=link))

    def test_loose_home_refused(self) -> None:
        self._serve({"ok": True, "sessions": []})
        for mode in (0o770, 0o707, 0o777, 0o750):
            os.chmod(self.home, mode)
            self._refused(self._run("sessions"))

    def test_symlink_at_peer_sock_refused(self) -> None:
        self.sock_path = os.path.join(self.home, "real.sock")
        self._serve({"ok": True, "sessions": []})
        os.symlink("real.sock", os.path.join(self.home, "peer.sock"))
        self._refused(self._run("sessions"))

    def test_socket_mode_must_be_exactly_0600(self) -> None:
        self._serve({"ok": True, "sessions": []}, mode=0o644)
        self._refused(self._run("sessions"))

    def test_long_unix_path_works(self) -> None:
        root = self._mkdtemp()
        home = os.path.join(root, "d" * 50, "e" * 50, "home")
        os.makedirs(home)
        os.chmod(home, 0o700)
        self.assertGreater(len(home), 108)
        link = os.path.join(root, "l")  # short alias so the fake server can bind
        os.symlink(home, link)
        self.sock_path = os.path.join(link, "peer.sock")
        self._serve({"ok": True, "sessions": []})
        res = self._run("sessions", home=home)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(self.requests, [{"action": "list"}])

    def test_peer_uid_mismatch_refused(self) -> None:
        self._serve({"ok": True, "sessions": []})
        mod = _load_a2a_module()
        with mock.patch.object(mod, "_peer_uid", return_value=os.geteuid() + 1):
            with self.assertRaises(mod.ClientError) as cm:
                mod._peer_call(Path(self.home), {"action": "list"})
        self.assertIn("not ours", str(cm.exception))
        self.assertEqual(self.requests, [])

    def test_socket_mode_700_and_sticky_refused(self) -> None:
        self._serve({"ok": True, "sessions": []}, mode=0o700)
        self._refused(self._run("sessions"))
        try:
            os.chmod(self.sock_path, 0o1600)
        except OSError:
            self.skipTest("sticky bit on a socket is not allowed here")
        self._refused(self._run("sessions"))

    def test_sticky_home_refused(self) -> None:
        self._serve({"ok": True, "sessions": []})
        os.chmod(self.home, 0o1700)
        self._refused(self._run("sessions"))

    def test_cwd_restored_after_success_and_connect_failure(self) -> None:
        mod = _load_a2a_module()
        before = os.getcwd()
        self._serve({"ok": True, "sessions": []})
        mod._peer_call(Path(self.home), {"action": "list"})
        self.assertEqual(os.getcwd(), before)
        # fresh home with a socket bound but never listening (no serve thread, so no
        # blocked accept() keeping a listener alive on Linux): ECONNREFUSED
        dead_home = self._mkdtemp()
        os.chmod(dead_home, 0o700)
        dead = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.addCleanup(dead.close)
        dead.bind(os.path.join(dead_home, "peer.sock"))
        os.chmod(os.path.join(dead_home, "peer.sock"), 0o600)
        with self.assertRaisesRegex(mod.ClientError, "refused"):
            mod._peer_call(Path(dead_home), {"action": "list"})
        self.assertEqual(os.getcwd(), before)

    def test_connection_refused_is_one_line(self) -> None:
        self.srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.srv.bind(self.sock_path)  # bound, never listening
        os.chmod(self.sock_path, 0o600)
        res = self._run("sessions")
        self.assertEqual((res.returncode, len(res.stderr.strip().splitlines())), (1, 1), res.stderr)
        self.assertRegex(res.stderr.strip(), r"^error: peer socket error: .*refused")

    def test_non_utf8_reply_refused(self) -> None:
        self._serve(b"\xff\xfe\n")
        res = self._run("sessions")
        self.assertEqual((res.returncode, res.stderr.strip()), (1, "error: peer reply is not valid JSON"))

    def test_peer_uid_per_platform(self) -> None:
        mod = _load_a2a_module()

        def sock_returning(raw: bytes) -> Any:
            return mock.Mock(getsockopt=mock.Mock(return_value=raw))

        def xucred(version: int, uid: int, size: int = 76) -> bytes:
            return (struct.pack("=II", version, uid) + b"\0" * size)[:size]

        with mock.patch.object(mod.sys, "platform", "darwin"):
            self.assertEqual(mod._peer_uid(sock_returning(xucred(0, 501))), 501)
            for bad in (xucred(0, 501, 12), xucred(1, 501), xucred(0, 501, 80)):
                with self.assertRaises(mod.ClientError):
                    mod._peer_uid(sock_returning(bad))
            with self.assertRaises(mod.ClientError):
                mod._peer_uid(mock.Mock(getsockopt=mock.Mock(side_effect=OSError("x"))))
        with mock.patch.object(mod.sys, "platform", "linux"), mock.patch.object(mod.socket, "SO_PEERCRED", 17, create=True):
            self.assertEqual(mod._peer_uid(sock_returning(struct.pack("=iII", 99, 2**31 + 5, 7))), 2**31 + 5)
        for other in ("openbsd7", "freebsd14", "win32"):
            with mock.patch.object(mod.sys, "platform", other):
                with self.assertRaises(mod.ClientError) as cm:
                    mod._peer_uid(sock_returning(b"\0" * 12))
                self.assertIn("unsupported platform", str(cm.exception))

    def test_text_digest_caps_a_growing_file(self) -> None:
        mod = _load_a2a_module()
        path, _ = self._text(b"a" * ((1 << 20) + 10))
        real = os.fstat(os.open(path, os.O_RDONLY))
        fake = mock.Mock(st_mode=real.st_mode, st_size=5)  # a file that grew after the size check
        with mock.patch.object(mod.os, "fstat", return_value=fake):
            with self.assertRaises(mod.ClientError) as cm:
                mod._text_digest(argparse.Namespace(sha256=None, text_file=path))
        self.assertIn("exceeds", str(cm.exception))

    def test_verify_sender_name_must_match_daemon_rule(self) -> None:
        good = {"name": "boss", "level": "L1", "parent": None, "pid": 77, "pane_id": None}
        self._serve({})
        for name in ("a\nb", "\n", "\x00", "a\x00", "\u202e", "x\u202ey", "   ", "", ".", "..", "\x1b[31m", "x" * 65, "é"):
            for mark in ("above", "not_above"):
                with self.subTest(name=name, mark=mark):
                    self.reply = json.dumps({"ok": True, "mark": mark, "sender": dict(good, name=name)}).encode() + b"\n"
                    res = self._run("verify", "--sha256", "0" * 64, "--sender-pid", "77")
                    self.assertEqual((res.returncode, res.stdout.strip()), (4, "mark unknown"), res.stderr)
        self.reply = json.dumps({"ok": True, "mark": "above", "sender": dict(good, name="a b.c_d-e'f" + "x" * 53)}).encode() + b"\n"
        res = self._run("verify", "--sha256", "0" * 64, "--sender-pid", "77")
        self.assertEqual(res.returncode, 0, res.stderr)

    def test_nul_in_paths_is_a_one_line_error(self) -> None:
        mod = _load_a2a_module()
        with self.assertRaises(mod.ClientError):
            mod._peer_call(Path("a\0b"), {"action": "list"})
        with self.assertRaises(mod.ClientError):
            mod._text_digest(argparse.Namespace(sha256=None, text_file="a\0b"))

    def test_text_file_fifo_refused_without_hanging(self) -> None:
        self._serve({"ok": True, "to": "bob"})
        fifo = os.path.join(self.home, "fifo")
        os.mkfifo(fifo)
        self._refused(self._run("stamp", "--to", "bob", "--text-file", fifo, timeout=5))

    def test_text_file_symlink_dir_device_and_huge_refused(self) -> None:
        self._serve({"ok": True, "to": "bob"})
        real, _ = self._text(b"hello")
        link = os.path.join(self.home, "lnk")
        os.symlink(real, link)
        big = os.path.join(self.home, "big")
        with open(big, "wb") as fh:
            fh.truncate((1 << 20) + 1)
        for bad in (link, self.home, "/dev/null", big):
            with self.subTest(bad=bad):
                self._refused(self._run("stamp", "--to", "bob", "--text-file", bad))

    def test_text_file_at_cap_is_hashed(self) -> None:
        self._serve({"ok": True, "to": "bob"})
        path, digest = self._text(b"a" * (1 << 20))
        res = self._run("stamp", "--to", "bob", "--text-file", path)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(self.requests[-1]["sha256"], digest)

    def test_verify_odd_shapes_are_unknown(self) -> None:
        good = {"name": "boss", "level": "L1", "parent": None, "pid": 77, "pane_id": None}
        cases: list[object] = [
            {"ok": True, "mark": "above", "sender": {}},
            {"ok": True, "mark": "above", "sender": dict(good, name=None)},
            {"ok": True, "mark": "above", "sender": dict(good, name="")},
            {"ok": True, "mark": "above", "sender": dict(good, name=5)},
            {"ok": True, "mark": "above", "sender": dict(good, pid=78)},
            {"ok": True, "mark": "above", "sender": dict(good, pid="77")},
            {"ok": True, "mark": "above", "sender": dict(good, pid=77.0)},
            {"ok": True, "mark": "above", "sender": dict(good, level="L9")},
            {"ok": True, "mark": "above", "sender": dict(good, level="L1\n")},
            {"ok": True, "mark": "above", "sender": dict(good, level=None)},
            {"ok": True, "mark": "not_above", "sender": {}},
            {"ok": True, "mark": "above", "sender": [good]},
            {"ok": True, "mark": [], "sender": good},
            {"ok": True, "mark": {}, "sender": good},
            {"ok": True, "mark": 1, "sender": good},
            {"ok": True, "mark": "unknown", "sender": good},
            {"ok": 1, "mark": "above", "sender": good},
            {"ok": "true", "mark": "above", "sender": good},
            [good],
            "above",
            None,
        ]
        self._serve({})
        for reply in cases:
            with self.subTest(reply=reply):
                self.reply = json.dumps(reply).encode() + b"\n"
                res = self._run("verify", "--sha256", "0" * 64, "--sender-pid", "77")
                self.assertEqual((res.returncode, res.stdout.strip()), (4, "mark unknown"), res.stderr)
        self.reply = json.dumps({"ok": True, "mark": "above", "sender": dict(good, pid=True)}).encode() + b"\n"
        res = self._run("verify", "--sha256", "0" * 64, "--sender-pid", "1")
        self.assertEqual((res.returncode, res.stdout.strip()), (4, "mark unknown"))

    def test_odd_json_and_framing_refused(self) -> None:
        self._serve({})
        for raw in (
            b'{"ok": true, "sessions": [], "x": NaN}\n',
            b'{"ok": true, "sessions": [], "x": Infinity}\n',
            b"[" * 60000 + b"\n",
            b'{"ok": true, "sessions": []}',  # EOF without the newline
        ):
            with self.subTest(raw=raw[:30]):
                self.reply = raw
                res = self._run("sessions")
                self.assertEqual(res.returncode, 1, res.stderr)
                self.assertEqual(len(res.stderr.strip().splitlines()), 1, res.stderr)
                self.assertNotIn("Traceback", res.stderr)

    def test_slow_drip_reply_times_out_in_budget(self) -> None:
        def drip(conn: socket.socket) -> None:
            for _ in range(100):
                conn.sendall(b"x")
                time.sleep(0.1)

        self._serve(drip)
        mod = _load_a2a_module()
        started = time.monotonic()
        with mock.patch.object(mod, "PEER_TIMEOUT", 0.5):
            with self.assertRaises(mod.ClientError) as cm:
                mod._peer_call(Path(self.home), {"action": "list"})
        self.assertLess(time.monotonic() - started, 2.0)
        self.assertIn("timed out", str(cm.exception))

    def test_cell_scalars_escapes_and_length(self) -> None:
        mod = _load_a2a_module()
        cell = mod._cell
        self.assertEqual(cell(None), "-")
        self.assertEqual(cell(""), "-")
        self.assertEqual(cell(42), "42")
        self.assertEqual(cell("abc"), "abc")
        for odd in (["x"], {"a": 1}, True, 1.5):
            self.assertEqual(cell(odd), "-")
        self.assertEqual(cell("a\nb\x1b[31mc\u202ed\x00"), "ab[31mcd")
        self.assertEqual(cell("x" * 200), "x" * 80)
        self.assertEqual(cell("x level=L0"), '"x level=L0"')
        self.assertEqual(cell("\n"), "-")

    def test_sessions_quotes_names_with_spaces(self) -> None:
        self._serve({"ok": True, "sessions": [{"name": "x level=L0", "level": "L3", "parent": None, "pid": 1, "pane_id": None}]})
        res = self._run("sessions")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn('"x level=L0"', res.stdout)

    def test_sender_pid_forms_refused(self) -> None:
        for raw in ("+5", "1_000", " 5", "5 ", "007", "0", "-3", "\u0663", "2147483648", "9" * 5000, "5\n"):
            with self.subTest(raw=raw[:12]):
                res = self._run("verify", "--sha256", "0" * 64, "--sender-pid", raw)
                self.assertEqual(res.returncode, 2, res.stderr)
        self._serve({"ok": True, "mark": "unknown"})
        res = self._run("verify", "--sha256", "0" * 64, "--sender-pid", "2147483647")
        self.assertEqual(res.returncode, 4, res.stderr)

    def test_stamp_reply_to_must_match(self) -> None:
        self._serve({"ok": True, "to": "eve"})
        res = self._run("stamp", "--to", "bob", "--sha256", "0" * 64)
        self.assertEqual((res.returncode, res.stdout), (1, ""))
        self.assertEqual(len(res.stderr.strip().splitlines()), 1)


if __name__ == "__main__":
    unittest.main()
