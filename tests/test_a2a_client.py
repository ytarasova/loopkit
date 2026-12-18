"""Tests for scripts/a2a.py against a stdlib fake A2A JSON-RPC server.

    python3 -W error::DeprecationWarning -m unittest tests/test_a2a_client.py
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import stat
import subprocess
import sys
import tempfile
import threading
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "a2a.py")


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
        self.allow_steer = False
        self.allow_unauthenticated = False
        self.force_http_status: int | None = None
        self.fail_next_send_reason: str | None = None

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
                        }
                    )
                    forced_status = outer.force_http_status
                    allow_unauth = outer.allow_unauthenticated

                if forced_status is not None:
                    self._send_json(forced_status, {"error": f"forced error token_echo={outer.token}"})
                    return

                if "origin" in headers_lower:
                    self._send_json(403, {"error": "origin header is not allowed"})
                    return

                host = headers_lower.get("host", "").lower()
                port = outer.port
                if host not in (f"127.0.0.1:{port}", f"localhost:{port}"):
                    self._send_json(403, {"error": "invalid or missing host header"})
                    return

                auth = headers_lower.get("authorization", "")
                if not allow_unauth and auth != f"Bearer {outer.token}":
                    self._send_json(401, {"error": "missing or invalid bearer token"})
                    return

                if headers_lower.get("a2a-version") != "1.0":
                    self._send_json(400, {"error": "missing or invalid A2A-Version header"})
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
            self.allow_steer = False
            self.allow_unauthenticated = False
            self.force_http_status = None
            self.fail_next_send_reason = None

    def _now_iso(self, offset_seconds: int = 0) -> str:
        ts = datetime.now(timezone.utc) - timedelta(seconds=offset_seconds)
        return ts.isoformat().replace("+00:00", "Z")

    def _handle_send(self, rpc_id: object, params: dict[str, object]) -> tuple[int, dict[str, object]]:
        msg = params.get("message")
        if not isinstance(msg, dict):
            return 200, {"jsonrpc": "2.0", "id": rpc_id, "error": {"code": -32602, "message": "missing message"}}

        task_id_in = msg.get("taskId")
        metadata = params.get("metadata")
        if not isinstance(metadata, dict):
            metadata = {}

        if task_id_in:
            with self.lock:
                allow = self.allow_steer
                existing = self.tasks.get(str(task_id_in))
            if not allow:
                return 200, {
                    "jsonrpc": "2.0",
                    "id": rpc_id,
                    "error": {
                        "code": -32004,
                        "message": "follow-up messages on an existing task are not supported",
                    },
                }
            if existing is None:
                return 200, {
                    "jsonrpc": "2.0",
                    "id": rpc_id,
                    "error": {"code": -32001, "message": f"Task not found: {task_id_in}"},
                }
            parts = msg.get("parts") or []
            prompt_text = ""
            if isinstance(parts, list) and parts and isinstance(parts[0], dict):
                prompt_text = str(parts[0].get("text", ""))
            out_path = os.path.join(self.home, "out", f"{task_id_in}.md")
            os.makedirs(os.path.dirname(out_path), exist_ok=True)
            with open(out_path, "w", encoding="utf-8") as f:
                f.write(f"steered: {prompt_text}\n")
            updated_task: dict[str, object] = {
                "id": str(task_id_in),
                "contextId": existing.get("contextId", "ctx_1"),
                "status": {"state": "TASK_STATE_COMPLETED", "timestamp": self._now_iso()},
                "artifacts": [
                    {
                        "artifactId": "art_steer",
                        "name": "summary",
                        "parts": [{"text": f"steered ok: {prompt_text}"}],
                        "metadata": {
                            "output_path": out_path,
                            "tokens": {"input": 4, "output": 6, "total": 10},
                        },
                    }
                ],
                "metadata": existing.get("metadata", {}),
            }
            with self.lock:
                self.tasks[str(task_id_in)] = updated_task
            return 200, {"jsonrpc": "2.0", "id": rpc_id, "result": {"task": updated_task}}

        allowed_keys = {"backend", "model", "cwd", "caller_has_api_key"}
        unknown = set(metadata.keys()) - allowed_keys
        if unknown:
            return 200, {
                "jsonrpc": "2.0",
                "id": rpc_id,
                "result": {
                    "task": {
                        "id": "task_bad_meta",
                        "contextId": "ctx_err",
                        "status": {
                            "state": "TASK_STATE_FAILED",
                            "message": {"parts": [{"text": "unknown metadata key"}]},
                            "timestamp": self._now_iso(),
                        },
                    }
                },
            }

        backend = str(metadata.get("backend", "agy"))
        model = metadata.get("model")
        caller_has_key = metadata.get("caller_has_api_key", False)
        parts = msg.get("parts") or []
        brief = ""
        if isinstance(parts, list) and parts and isinstance(parts[0], dict):
            brief = str(parts[0].get("text", ""))

        with self.lock:
            self.task_counter += 1
            task_id = f"task_{self.task_counter}"
            forced_fail = self.fail_next_send_reason
            self.fail_next_send_reason = None

        if forced_fail:
            failed = self._make_failed_task(task_id, backend, model, forced_fail)
            with self.lock:
                self.tasks[task_id] = failed
            return 200, {"jsonrpc": "2.0", "id": rpc_id, "result": {"task": failed}}

        if backend == "claude" and caller_has_key is True:
            failed = self._make_failed_task(
                task_id, backend, model, "claude backend refused when caller has API key"
            )
            with self.lock:
                self.tasks[task_id] = failed
            return 200, {"jsonrpc": "2.0", "id": rpc_id, "result": {"task": failed}}

        if len(brief) > 8000:
            failed = self._make_failed_task(task_id, backend, model, "brief exceeds 8000 character limit")
            with self.lock:
                self.tasks[task_id] = failed
            return 200, {"jsonrpc": "2.0", "id": rpc_id, "result": {"task": failed}}

        cfg = params.get("configuration")
        return_immediately = isinstance(cfg, dict) and bool(cfg.get("returnImmediately"))

        out_path = os.path.join(self.home, "out", f"{task_id}.md")
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(f"full output for {task_id} ({backend})\n")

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
                        "tokens": {"input": 12, "output": 8, "total": 20},
                    },
                }
            ],
            "metadata": {"backend": backend},
        }

        if return_immediately:
            working_task: dict[str, object] = {
                "id": task_id,
                "contextId": f"ctx_{task_id}",
                "status": {"state": "TASK_STATE_WORKING", "timestamp": self._now_iso()},
                "metadata": {"backend": backend},
            }
            with self.lock:
                self.tasks[task_id] = completed_task
                self.task_polls_remaining[task_id] = 2
            return 200, {"jsonrpc": "2.0", "id": rpc_id, "result": {"task": working_task}}

        with self.lock:
            self.tasks[task_id] = completed_task
        return 200, {"jsonrpc": "2.0", "id": rpc_id, "result": {"task": completed_task}}

    def _make_failed_task(
        self, task_id: str, backend: str, model: object, reason: str
    ) -> dict[str, object]:
        return {
            "id": task_id,
            "contextId": f"ctx_{task_id}",
            "status": {
                "state": "TASK_STATE_FAILED",
                "message": {"parts": [{"text": reason}]},
                "timestamp": self._now_iso(),
            },
            "metadata": {"backend": backend, **({"model": model} if model else {})},
        }

    def _handle_get_task(self, rpc_id: object, params: dict[str, object]) -> tuple[int, dict[str, object]]:
        task_id = str(params.get("id", ""))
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
                    "metadata": task.get("metadata", {}),
                }
                return 200, {"jsonrpc": "2.0", "id": rpc_id, "result": working}
            return 200, {"jsonrpc": "2.0", "id": rpc_id, "result": task}

    def _handle_list_tasks(self, rpc_id: object, params: dict[str, object]) -> tuple[int, dict[str, object]]:
        del params
        with self.lock:
            items = list(self.tasks.values())
        return 200, {
            "jsonrpc": "2.0",
            "id": rpc_id,
            "result": {
                "tasks": items,
                "nextPageToken": "",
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
                "metadata": task.get("metadata", {}),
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
        self.assertIn("input=12", res.stdout)
        self.assertIn("output=8", res.stdout)
        self.assertIn("total=20", res.stdout)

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

    def test_steer_refused_accepted_and_cap(self) -> None:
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

        self.server.allow_steer = True
        r_steer_ok = self._run(["steer", "task_1", "Apply fix"])
        self.assertEqual(r_steer_ok.returncode, 0, r_steer_ok.stderr)
        self._assert_token_absent(r_steer_ok)
        self.assertIn("steered ok: Apply fix", r_steer_ok.stdout)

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
        unused_port = self.server.port + 1
        while unused_port == self.server.port:
            unused_port += 1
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
        self.assertEqual(argv[:3], ["run", "--with-requirements", "a2a_daemon/requirements.txt"])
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


if __name__ == "__main__":
    unittest.main()
