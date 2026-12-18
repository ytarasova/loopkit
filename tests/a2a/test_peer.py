"""Stdlib integration tests for kernel-backed Unix socket caller identity.

    python3 -W error::DeprecationWarning -m unittest -v tests/a2a/test_peer.py
"""

from __future__ import annotations

import dataclasses
import inspect
import json
import os
from pathlib import Path
import select
import shutil
import socket
import socketserver
import stat
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from a2a_daemon import peer  # noqa: E402


_SUBPROCESS_REPL = """
import json, os, socket, subprocess, sys

def rpc(sock_path, payload):
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
        s.settimeout(5.0)
        s.connect(sock_path)
        s.sendall((json.dumps(payload) + "\\n").encode("utf-8"))
        chunks = []
        while True:
            part = s.recv(4096)
            if not part:
                break
            chunks.append(part)
            if b"\\n" in part:
                break
    return json.loads(b"".join(chunks).decode("utf-8").strip())

print(json.dumps({"ready": os.getpid()}), flush=True)
for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    req = json.loads(line)
    cmd = req["cmd"]
    if cmd == "rpc":
        print(json.dumps(rpc(req["socket"], req["payload"])), flush=True)
    elif cmd == "spawn_rpc":
        argv = req["argv"]
        code = (
            "import json, socket, sys\\n"
            "with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:\\n"
            "    s.settimeout(5.0)\\n"
            "    s.connect(sys.argv[1])\\n"
            "    s.sendall((sys.argv[2] + '\\\\n').encode('utf-8'))\\n"
            "    chunks = []\\n"
            "    while True:\\n"
            "        part = s.recv(4096)\\n"
            "        if not part: break\\n"
            "        chunks.append(part)\\n"
            "        if b'\\\\n' in part: break\\n"
            "    print(b''.join(chunks).decode('utf-8').strip())\\n"
        )
        out = subprocess.check_output(
            [*argv, sys.executable, "-c", code, req["socket"], json.dumps(req["payload"])],
            text=True,
            timeout=10.0,
        )
        print(out.strip(), flush=True)
    elif cmd == "quit":
        break
"""


def _write_wrapper(directory: Path, name: str) -> str:
    """Write a non-exec shell wrapper so the wrapper pid stays in ps ancestry."""
    path = directory / name
    path.write_text('#!/bin/sh\n"$@"\n', encoding="utf-8")
    os.chmod(path, stat.S_IRWXU)
    return str(path)


class _TestHandler(socketserver.BaseRequestHandler):
    def handle(self) -> None:
        srv: _TestPeerServer = self.server  # type: ignore[assignment]
        cred_pid: int | None = None
        try:
            self.request.settimeout(5.0)
            cred = peer.get_peer_cred(self.request)
            cred_pid = cred.pid
            buf = bytearray()
            while len(buf) < 65536:
                chunk = self.request.recv(4096)
                if not chunk:
                    break
                nl = chunk.find(b"\n")
                if nl != -1:
                    buf.extend(chunk[:nl])
                    break
                buf.extend(chunk)
            msg = json.loads(bytes(buf).decode("utf-8"))
            action = msg.get("action")
            if action == "register":
                session, chain = srv.registry.register(cred)
                resp: dict[str, object] = {
                    "ok": True,
                    "session_id": session.session_id,
                    "session_pid": session.session_pid,
                    "pane_id": session.pane_id,
                    "pane_pid": session.pane_pid,
                    "tmux_socket": session.tmux_socket,
                    "peer_pid": cred.pid,
                    "chain": [dataclasses.asdict(p) for p in chain],
                }
            elif action == "identify":
                verified = srv.registry.identify(cred)
                resp = {
                    "ok": True,
                    "session_id": verified.session.session_id,
                    "session_pid": verified.session.session_pid,
                    "pane_id": verified.session.pane_id,
                    "pane_pid": verified.session.pane_pid,
                    "tmux_socket": verified.session.tmux_socket,
                    "peer_pid": verified.peer_pid,
                    "chain": [dataclasses.asdict(p) for p in verified.chain],
                }
            else:
                resp = {"ok": False, "reason": "unknown_action", "peer_pid": cred_pid}
        except peer.PeerIdentityError as exc:
            resp = {"ok": False, "reason": exc.reason, "detail": exc.detail, "peer_pid": cred_pid}
        try:
            self.request.sendall((json.dumps(resp) + "\n").encode("utf-8"))
        except OSError:
            pass


class _TestPeerServer(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True

    def __init__(self, socket_path: Path, registry: peer.PeerRegistry) -> None:
        self.registry = registry
        if os.path.exists(socket_path):
            os.unlink(socket_path)
        super().__init__(os.fspath(socket_path), _TestHandler)


def _make_proc(
    pid: int,
    ppid: int,
    command: str,
    *,
    uid: int | None = None,
    start_time: int = 100,
    agent: str | None = None,
    exe_path: str | None = None,
    pidversion: int | None = None,
) -> peer.ProcInfo:
    resolved_uid = os.geteuid() if uid is None else uid
    resolved_agent = agent if agent is not None else peer.classify_agent(command, exe_path=exe_path)
    return peer.ProcInfo(
        pid=pid,
        ppid=ppid,
        uid=resolved_uid,
        start_time=start_time,
        command=command,
        agent=resolved_agent,
        exe_path=exe_path,
        pidversion=pidversion,
    )


class PeerIdentityTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory(dir="/tmp", prefix="a2ap_")
        self.addCleanup(self._tmpdir.cleanup)
        self.tmp = Path(self._tmpdir.name)
        self.socket_path = self.tmp / "peer.sock"
        self.tmux_socket_arg = str(self.tmp / "tmux.sock")
        self.canonical_tmux_socket = peer.canonicalize_tmux_socket(self.tmux_socket_arg)
        self.server_pid = os.getpid()
        self.panes: dict[int, peer.TmuxPane] = {}
        self._stdout_bufs: dict[int, bytearray] = {}
        self.registry = peer.PeerRegistry(
            tmux_socket=self.tmux_socket_arg,
            tmux_lookup=lambda: peer.TmuxSnapshot(
                socket_path=self.canonical_tmux_socket,
                server_pid=self.server_pid,
                panes=dict(self.panes),
            ),
            level_dirs=[str(self.tmp / "ade-levels")],
        )
        self.server = _TestPeerServer(self.socket_path, self.registry)
        self.thread = threading.Thread(
            target=self.server.serve_forever,
            kwargs={"poll_interval": 0.05},
            daemon=True,
        )
        self.thread.start()
        self.addCleanup(self._stop_server)

    def _stop_server(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2.0)

    def _read_line(self, proc: subprocess.Popen[bytes], timeout: float = 10.0) -> str:
        assert proc.stdout is not None
        fd = proc.stdout.fileno()
        buf = self._stdout_bufs.setdefault(proc.pid, bytearray())
        deadline = time.monotonic() + timeout
        while True:
            nl = buf.find(b"\n")
            if nl != -1:
                line = bytes(buf[: nl + 1])
                del buf[: nl + 1]
                return line.decode("utf-8", errors="replace")
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                self.fail(f"timed out reading line from worker {proc.pid}")
            readable, _, _ = select.select([fd], [], [], remaining)
            if not readable:
                self.fail(f"timed out waiting for stdout from worker {proc.pid}")
            chunk = os.read(fd, 4096)
            if not chunk:
                rest = bytes(buf)
                buf.clear()
                return rest.decode("utf-8", errors="replace")
            buf.extend(chunk)

    def _drain_stderr(self, proc: subprocess.Popen[bytes], timeout: float = 0.5) -> str:
        if proc.stderr is None:
            return ""
        fd = proc.stderr.fileno()
        chunks: list[bytes] = []
        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            readable, _, _ = select.select([fd], [], [], remaining)
            if not readable:
                break
            chunk = os.read(fd, 4096)
            if not chunk:
                break
            chunks.append(chunk)
        return b"".join(chunks).decode("utf-8", errors="replace")

    def _spawn_worker(self, argv_prefix: list[str] | None = None) -> subprocess.Popen[bytes]:
        argv = [*(argv_prefix or []), sys.executable, "-c", _SUBPROCESS_REPL]
        proc = subprocess.Popen(
            argv,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            bufsize=0,
        )

        def _cleanup() -> None:
            if proc.poll() is None:
                try:
                    if proc.stdin and not proc.stdin.closed:
                        proc.stdin.write((json.dumps({"cmd": "quit"}) + "\n").encode("utf-8"))
                        proc.stdin.flush()
                        proc.stdin.close()
                except OSError:
                    pass
                try:
                    proc.wait(timeout=2.0)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=2.0)
            for stream in (proc.stdin, proc.stdout, proc.stderr):
                if stream is not None and not stream.closed:
                    try:
                        stream.close()
                    except OSError:
                        pass

        self.addCleanup(_cleanup)
        ready_line = self._read_line(proc, timeout=5.0)
        if not ready_line:
            self.fail(f"worker exited early: {self._drain_stderr(proc)}")
        ready = json.loads(ready_line)
        self.assertIn("ready", ready)
        return proc

    def _send_cmd(self, proc: subprocess.Popen[bytes], obj: dict[str, object]) -> dict[str, object]:
        assert proc.stdin is not None
        proc.stdin.write((json.dumps(obj) + "\n").encode("utf-8"))
        proc.stdin.flush()
        line = self._read_line(proc, timeout=10.0)
        if not line:
            self.fail(f"worker produced no output: {self._drain_stderr(proc)}")
        return json.loads(line)

    def test_identity_core_surface_and_docstring_limit(self) -> None:
        for removed in (
            "PeerServer",
            "request_peer",
            "main",
            "extract_tmux_socket_from_chain",
            "parse_tmux_env",
        ):
            self.assertFalse(hasattr(peer, removed), f"{removed} should not exist on peer")
        doc = (peer.__doc__ or "").lower()
        self.assertIn("subagent", doc)
        self.assertIn("pid", doc)
        self.assertIn("parent", doc)

    def test_session_id_is_daemon_minted_not_caller_supplied(self) -> None:
        sig = inspect.signature(peer.PeerRegistry.register)
        self.assertEqual(list(sig.parameters.keys()), ["self", "peer"])

        proc_a = self._spawn_worker()
        self.panes[proc_a.pid] = peer.TmuxPane("%1", proc_a.pid, "unleveled")

        reg = self._send_cmd(
            proc_a,
            {
                "cmd": "rpc",
                "socket": str(self.socket_path),
                "payload": {
                    "action": "register",
                    "label": "hijack-boss",
                    "session_id": "hijack-boss",
                    "pid": 1,
                    "pane_id": "%999",
                },
            },
        )
        self.assertTrue(reg["ok"], reg)
        session_id = str(reg["session_id"])
        self.assertTrue(session_id.startswith("sess-"), session_id)
        self.assertNotEqual(session_id, "hijack-boss")
        self.assertEqual(reg["session_pid"], proc_a.pid)
        self.assertEqual(reg["pane_id"], "%1")
        self.assertEqual(reg["pane_pid"], proc_a.pid)

        direct = self._send_cmd(
            proc_a,
            {
                "cmd": "rpc",
                "socket": str(self.socket_path),
                "payload": {"action": "identify", "session_id": "other"},
            },
        )
        self.assertTrue(direct["ok"], direct)
        self.assertEqual(direct["session_id"], session_id)
        self.assertEqual(direct["peer_pid"], proc_a.pid)

        child = self._send_cmd(
            proc_a,
            {
                "cmd": "spawn_rpc",
                "argv": [],
                "socket": str(self.socket_path),
                "payload": {"action": "identify"},
            },
        )
        self.assertTrue(child["ok"], child)
        self.assertEqual(child["session_id"], session_id)
        self.assertEqual(child["session_pid"], proc_a.pid)
        self.assertNotEqual(child["peer_pid"], proc_a.pid)

        proc_u = self._spawn_worker()
        self.panes[proc_u.pid] = peer.TmuxPane("%2", proc_u.pid, "unleveled-2")
        spoof = self._send_cmd(
            proc_u,
            {
                "cmd": "rpc",
                "socket": str(self.socket_path),
                "payload": {"action": "identify", "session_id": session_id},
            },
        )
        self.assertFalse(spoof["ok"])
        self.assertEqual(spoof["reason"], "no_registered_ancestor")

    def test_session_id_from_host_level_record(self) -> None:
        levels_dir = self.tmp / "ade-levels"
        levels_dir.mkdir(parents=True)
        (levels_dir / "worker-alpha").write_text(
            "LOOPKIT_LEVEL=L2\nLOOPKIT_PARENT=boss\n",
            encoding="utf-8",
        )
        (levels_dir / "bad-level").write_text(
            "LOOPKIT_LEVEL=L9\nLOOPKIT_PARENT=boss\n",
            encoding="utf-8",
        )
        (levels_dir / "sym-level").symlink_to(levels_dir / "worker-alpha")

        procs = {
            10: _make_proc(10, 1, "tmux -S /tmp/t.sock", start_time=50),
            100: _make_proc(100, 10, "zsh", start_time=100),
            101: _make_proc(101, 100, "claude", start_time=101),
            200: _make_proc(200, 10, "zsh", start_time=100),
            201: _make_proc(201, 200, "claude", start_time=101),
            300: _make_proc(300, 10, "zsh", start_time=100),
            301: _make_proc(301, 300, "claude", start_time=101),
            400: _make_proc(400, 10, "zsh", start_time=100),
            401: _make_proc(401, 400, "claude", start_time=101),
        }
        panes = {
            100: peer.TmuxPane("%1", 100, "worker-alpha~term"),
            200: peer.TmuxPane("%2", 200, "worker-alpha"),
            300: peer.TmuxPane("%3", 300, "sym-level"),
            400: peer.TmuxPane("%4", 400, "bad-level"),
        }
        reg = peer.PeerRegistry(
            tmux_socket=self.tmux_socket_arg,
            tmux_lookup=lambda: peer.TmuxSnapshot(self.canonical_tmux_socket, 10, panes),
            snapshot_fn=lambda: dict(procs),
            level_dirs=[str(levels_dir)],
        )

        s1, _ = reg.register(peer.PeerCred(pid=101, uid=os.geteuid()))
        self.assertEqual(s1.session_id, "worker-alpha")

        with self.assertRaises(peer.PeerIdentityError) as dup_ctx:
            reg.register(peer.PeerCred(pid=201, uid=os.geteuid()))
        self.assertEqual(dup_ctx.exception.reason, "duplicate_session")

        s3, _ = reg.register(peer.PeerCred(pid=301, uid=os.geteuid()))
        self.assertTrue(s3.session_id.startswith("sess-"), s3.session_id)

        s4, _ = reg.register(peer.PeerCred(pid=401, uid=os.geteuid()))
        self.assertTrue(s4.session_id.startswith("sess-"), s4.session_id)

    def test_tmux_socket_required_and_canonicalized(self) -> None:
        with self.assertRaises(TypeError):
            peer.PeerRegistry()  # type: ignore[call-arg]
        with self.assertRaises(ValueError):
            peer.PeerRegistry(tmux_socket="   ")

        by_name = peer.canonicalize_tmux_socket("default")
        tmux_tmp = os.environ.get("TMUX_TMPDIR") or "/tmp"
        by_path = peer.canonicalize_tmux_socket(f"{tmux_tmp}/tmux-{os.geteuid()}/default")
        self.assertEqual(by_name, by_path)

    def test_tmux_server_pid_must_be_in_chain(self) -> None:
        procs = {
            10: _make_proc(10, 1, "tmux -S /tmp/t.sock", start_time=50),
            99: _make_proc(99, 1, "tmux -S /tmp/other.sock", start_time=50),
            100: _make_proc(100, 10, "zsh", start_time=100),
            101: _make_proc(101, 100, "claude", start_time=101),
            102: _make_proc(102, 101, "python3 caller.py", start_time=102),
        }
        server_pid_ref = [99]
        reg = peer.PeerRegistry(
            tmux_socket=self.tmux_socket_arg,
            tmux_lookup=lambda: peer.TmuxSnapshot(
                self.canonical_tmux_socket,
                server_pid_ref[0],
                {100: peer.TmuxPane("%1", 100, "alpha")},
            ),
            snapshot_fn=lambda: dict(procs),
            level_dirs=[],
        )

        with self.assertRaises(peer.PeerIdentityError) as reg_ctx:
            reg.register(peer.PeerCred(pid=102, uid=os.geteuid()))
        self.assertEqual(reg_ctx.exception.reason, "tmux_server_mismatch")

        server_pid_ref[0] = 10
        reg.register(peer.PeerCred(pid=102, uid=os.geteuid()))

        server_pid_ref[0] = 99
        with self.assertRaises(peer.PeerIdentityError) as id_ctx:
            reg.identify(peer.PeerCred(pid=102, uid=os.geteuid()))
        self.assertEqual(id_ctx.exception.reason, "tmux_server_mismatch")

    @unittest.skipUnless(shutil.which("tmux"), "tmux not installed")
    def test_list_tmux_panes_live_dead_and_errors(self) -> None:
        sock = self.tmp / "live_tmux.sock"
        tmux_env = {k: v for k, v in os.environ.items() if k != "TMUX"}
        self.addCleanup(
            lambda: subprocess.run(
                ["tmux", "-S", str(sock), "kill-server"],
                capture_output=True,
                check=False,
                timeout=5.0,
                env=tmux_env,
            )
        )
        start = subprocess.run(
            ["tmux", "-S", str(sock), "-f", "/dev/null", "new-session", "-d", "-s", "alpha-sess", "sleep 30"],
            capture_output=True,
            text=True,
            timeout=5.0,
            env=tmux_env,
        )
        self.assertEqual(start.returncode, 0, start.stderr)

        snap = peer.list_tmux_panes(str(sock))
        self.assertEqual(snap.socket_path, os.path.realpath(sock))
        self.assertGreater(snap.server_pid, 0)
        self.assertEqual(len(snap.panes), 1)
        pane = next(iter(snap.panes.values()))
        self.assertEqual(pane.session_name, "alpha-sess")

        chain = peer.walk_ancestry(pane.pane_pid)
        self.assertIn(snap.server_pid, [p.pid for p in chain[1:]])

        # Second window with remain-on-exit whose process exits becomes a dead pane.
        subprocess.run(
            ["tmux", "-S", str(sock), "set-option", "-g", "remain-on-exit", "on"],
            check=True,
            capture_output=True,
            timeout=5.0,
            env=tmux_env,
        )
        subprocess.run(
            ["tmux", "-S", str(sock), "new-window", "-d", "-t", "alpha-sess", "-n", "deadwin", "true"],
            check=True,
            capture_output=True,
            timeout=5.0,
            env=tmux_env,
        )
        deadline = time.monotonic() + 3.0
        saw_dead = False
        while time.monotonic() < deadline:
            out = subprocess.check_output(
                ["tmux", "-S", str(sock), "list-panes", "-a", "-F", "#{pane_dead}"],
                text=True,
                timeout=5.0,
                env=tmux_env,
            )
            if "1" in out.splitlines():
                saw_dead = True
                break
            time.sleep(0.05)
        self.assertTrue(saw_dead, "expected dead pane with remain-on-exit")

        snap2 = peer.list_tmux_panes(str(sock))
        self.assertEqual(set(snap2.panes.keys()), {pane.pane_pid})

        missing = self.tmp / "does_not_exist.sock"
        with self.assertRaises(peer.PeerIdentityError) as err_ctx:
            peer.list_tmux_panes(str(missing))
        self.assertEqual(err_ctx.exception.reason, "tmux_error")

    def test_peer_uid_mismatch_refused(self) -> None:
        other_uid = os.geteuid() + 1

        class _MockSock:
            def getsockopt(self, level: int, optname: int, buflen: int = 0) -> bytes:
                del buflen
                if level == peer.SOL_LOCAL and optname == peer.LOCAL_PEERTOKEN:
                    return struct.pack("5IiII", other_uid, other_uid, 20, other_uid, 20, os.getpid(), 1000, 1)
                if level == socket.SOL_SOCKET and optname == peer.SO_PEERCRED:
                    return struct.pack("iII", os.getpid(), other_uid, 0)
                if level == socket.SOL_SOCKET and peer.SO_PEERPIDFD is not None and optname == peer.SO_PEERPIDFD:
                    raise OSError("SO_PEERPIDFD unsupported in mock")
                raise AssertionError(f"unexpected getsockopt({level}, {optname})")

        with self.assertRaises(peer.PeerIdentityError) as sock_ctx:
            peer.get_peer_cred(_MockSock())  # type: ignore[arg-type]
        self.assertEqual(sock_ctx.exception.reason, "uid_mismatch")

        with mock.patch.object(peer.sys, "platform", "linux"), mock.patch.object(peer, "SO_PEERPIDFD", 61):
            with self.assertRaises(peer.PeerIdentityError) as linux_sock_ctx:
                peer.get_peer_cred(_MockSock())  # type: ignore[arg-type]
        self.assertEqual(linux_sock_ctx.exception.reason, "uid_mismatch")

        procs = {
            10: _make_proc(10, 1, "tmux -S /tmp/t.sock", start_time=50),
            100: _make_proc(100, 10, "zsh", start_time=100),
            101: _make_proc(101, 100, "claude", start_time=101),
        }
        reg = peer.PeerRegistry(
            tmux_socket=self.tmux_socket_arg,
            tmux_lookup=lambda: peer.TmuxSnapshot(
                self.canonical_tmux_socket,
                10,
                {100: peer.TmuxPane("%1", 100, "alpha")},
            ),
            snapshot_fn=lambda: dict(procs),
            level_dirs=[],
        )
        with self.assertRaises(peer.PeerIdentityError) as cred_ctx:
            reg.register(peer.PeerCred(pid=101, uid=other_uid))
        self.assertEqual(cred_ctx.exception.reason, "uid_mismatch")

        procs[101] = _make_proc(101, 100, "claude", uid=other_uid, start_time=101)
        with self.assertRaises(peer.PeerIdentityError) as proc_ctx:
            reg.register(peer.PeerCred(pid=101, uid=os.geteuid()))
        self.assertEqual(proc_ctx.exception.reason, "uid_mismatch")

    def test_pid_reuse_detected_by_start_time_and_dead_entries_dropped(self) -> None:
        procs: dict[int, peer.ProcInfo] = {
            10: _make_proc(10, 1, "tmux -S /tmp/t.sock", start_time=50),
            100: _make_proc(100, 10, "zsh", start_time=100, pidversion=10),
            200: _make_proc(200, 100, "claude", start_time=100, pidversion=1),
            300: _make_proc(300, 200, "python3 caller.py", start_time=101, pidversion=2),
        }
        panes: dict[int, peer.TmuxPane] = {
            100: peer.TmuxPane("%1", 100, "alpha"),
        }
        reg = peer.PeerRegistry(
            tmux_socket=self.tmux_socket_arg,
            tmux_lookup=lambda: peer.TmuxSnapshot(self.canonical_tmux_socket, 10, dict(panes)),
            snapshot_fn=lambda: dict(procs),
            level_dirs=[],
        )

        # 1) Same command ("claude"), changed start_time -> pid_reused and dead entry dropped.
        reg.register(peer.PeerCred(pid=300, uid=os.geteuid(), pidversion=2))
        procs[200] = _make_proc(200, 100, "claude", start_time=200, pidversion=1)
        procs[300] = _make_proc(300, 200, "python3 caller.py", start_time=201, pidversion=2)
        with self.assertRaises(peer.PeerIdentityError) as reuse_ctx:
            reg.identify(peer.PeerCred(pid=300, uid=os.geteuid(), pidversion=2))
        self.assertEqual(reuse_ctx.exception.reason, "pid_reused")

        with self.assertRaises(peer.PeerIdentityError) as gone_ctx:
            reg.identify(peer.PeerCred(pid=300, uid=os.geteuid(), pidversion=2))
        self.assertEqual(gone_ctx.exception.reason, "no_registered_ancestor")

        # Re-registering succeeds because stale pane/pid entries were dropped.
        s2, _ = reg.register(peer.PeerCred(pid=300, uid=os.geteuid(), pidversion=2))
        self.assertEqual(s2.session_pid, 200)

        # 2) pane_pid reused in the same second (pidversion changed, same command) -> pid_reused and evicted.
        procs[100] = _make_proc(100, 10, "zsh", start_time=100, pidversion=99)
        with self.assertRaises(peer.PeerIdentityError) as pane_reuse_ctx:
            reg.identify(peer.PeerCred(pid=300, uid=os.geteuid(), pidversion=2))
        self.assertEqual(pane_reuse_ctx.exception.reason, "pid_reused")

        # 3) Dead session removed from snapshot -> new session on same pane registers cleanly.
        procs[100] = _make_proc(100, 10, "zsh", start_time=100, pidversion=10)
        procs[200] = _make_proc(200, 100, "claude", start_time=100, pidversion=1)
        procs[300] = _make_proc(300, 200, "python3 caller.py", start_time=101, pidversion=2)
        reg.register(peer.PeerCred(pid=300, uid=os.geteuid(), pidversion=2))
        del procs[200]
        del procs[300]
        procs[201] = _make_proc(201, 100, "claude", start_time=300, pidversion=3)
        procs[301] = _make_proc(301, 201, "python3 caller.py", start_time=301, pidversion=4)
        s3, _ = reg.register(peer.PeerCred(pid=301, uid=os.geteuid(), pidversion=4))
        self.assertEqual(s3.session_pid, 201)

        # 4) Recycled parent newer than child stops walk_ancestry before stitching.
        procs[400] = _make_proc(400, 10, "zsh", start_time=500)
        procs[401] = _make_proc(401, 400, "python3 child.py", start_time=450)
        chain = peer.walk_ancestry(401, procs=procs)
        self.assertEqual([p.pid for p in chain], [401])

        # 5) Pane below registered session (_pane_idx < reg_idx) -> pane_mismatch.
        procs[500] = _make_proc(500, 10, "zsh", start_time=100)
        procs[501] = _make_proc(501, 500, "claude", start_time=101, pidversion=5)
        procs[502] = _make_proc(502, 501, "zsh", start_time=102)
        procs[503] = _make_proc(503, 502, "python3 caller.py", start_time=103, pidversion=6)
        panes[500] = peer.TmuxPane("%5", 500, "beta")
        reg.register(peer.PeerCred(pid=503, uid=os.geteuid(), pidversion=6))
        del panes[500]
        panes[502] = peer.TmuxPane("%5", 502, "beta")
        with self.assertRaises(peer.PeerIdentityError) as below_ctx:
            reg.identify(peer.PeerCred(pid=503, uid=os.geteuid(), pidversion=6))
        self.assertEqual(below_ctx.exception.reason, "pane_mismatch")

    def test_single_ps_snapshot_and_zombie_skipped(self) -> None:
        sample = "\n".join(
            [
                "    1     0     0 Ss   Thu Dec 17 01:07:50 2026     /sbin/launchd",
                " 2032     1    -2 Ss   Wed Dec 16 20:10:24 2026     /usr/libexec/dhcp6d",
                " 3000     1   501 Z    Thu Dec 17 01:08:00 2026     <defunct>",
                " 3001     1   501 Z+   Thu Dec 17 01:08:00 2026     [python3] <defunct>",
                " 3002     1   501 S    Thu Dec 17 01:08:05 2026     /usr/bin/python3 worker.py",
            ]
        )
        fake_res = subprocess.CompletedProcess(args=["ps"], returncode=0, stdout=sample, stderr="")
        with mock.patch("a2a_daemon.peer.subprocess.run", return_value=fake_res) as run_mock:
            procs = peer.snapshot_processes()

        self.assertEqual(run_mock.call_count, 1)
        cmd = run_mock.call_args.args[0]
        env = run_mock.call_args.kwargs["env"]
        self.assertIn("-ww", cmd)
        self.assertEqual(env["LC_ALL"], "C")
        self.assertIn(1, procs)
        self.assertIn(2032, procs)
        self.assertEqual(procs[2032].uid, -2)
        self.assertIn(3002, procs)
        self.assertNotIn(3000, procs)
        self.assertNotIn(3001, procs)

    def test_classify_agent_interpreter_flags_and_exe_path(self) -> None:
        for removed in ("_INTERP_FLAGS", "_INTERP_MAP", "ENV_ARG_FLAGS"):
            self.assertFalse(hasattr(peer, removed), f"{removed} should be removed")
        cases = [
            ("node -r preload /opt/pkg/claude-code/cli.js", None, None, "claude"),
            ("node --max-old-space-size 4096 /opt/pkg/claude-code/cli.js", None, None, "claude"),
            ("python3 -W ignore /usr/local/bin/agy-run", None, None, "agy"),
            ("python3 -Xa=W /usr/local/bin/agy-run", None, None, "agy"),
            ("python3 -Wignore:X /usr/local/bin/agy-run", None, None, "agy"),
            ("sh +eo errexit agy", None, None, "agy"),
            ("bash -O extglob claude", None, None, "claude"),
            ("env -iu FOO claude", None, None, "claude"),
            ("env --split-string=claude", None, None, "claude"),
            ("deno run agy", None, None, "agy"),
            ("bun run claude", None, None, "claude"),
            ("node --max-http-header-size 16384 claude-code/cli.js", None, None, "claude"),
            ("/opt/my apps/agy-run --flag", None, None, "agy"),
            ("node /opt/my apps/claude-code/cli.js", None, None, "claude"),
            ("/opt/my apps/claude --print", None, None, "claude"),
            ("env -u ANTHROPIC_API_KEY claude", None, None, "claude"),
            ("env -C /tmp -u KEY node -r preload /opt/claude-code/cli.js", None, None, "claude"),
            ("sh -o errexit /tmp/agy", None, None, "agy"),
            ("antigravity --version", None, None, "agy"),
            ("claude-2.1.7 --print", None, None, "claude"),
            ('node -r "broken /opt/claude-code/cli.js', None, None, "claude"),
            ("python3 innocent.py", "/usr/local/bin/claude", None, "claude"),
            ("innocent -r preload /opt/claude-code/cli.js", "/usr/bin/node", None, "claude"),
            ("python3 client.py claude", None, None, "claude"),
            ("python3 client.py agy", None, None, "agy"),
            ("python3 client.py worker", None, None, None),
            ("python3 strategy.py legacy", None, None, None),
            ("env -u ANTHROPIC_API_KEY python3 caller.py", None, None, None),
        ]
        for command, exe_path, argv, expected in cases:
            with self.subTest(command=command, exe_path=exe_path):
                self.assertEqual(peer.classify_agent(command, exe_path=exe_path, argv=argv), expected)

    def test_real_socket_intervening_agy_and_flag_hidden_agent_refused(self) -> None:
        proc_a = self._spawn_worker()
        self.panes[proc_a.pid] = peer.TmuxPane("%1", proc_a.pid, "sess-a")
        reg = self._send_cmd(
            proc_a,
            {
                "cmd": "rpc",
                "socket": str(self.socket_path),
                "payload": {"action": "register"},
            },
        )
        self.assertTrue(reg["ok"], reg)

        fake_agy = _write_wrapper(self.tmp, "agy")
        spaced_dir = self.tmp / "dir with spaces"
        spaced_dir.mkdir()
        spaced_agy = _write_wrapper(spaced_dir, "agy")
        for argv in (
            [fake_agy],
            [spaced_agy],
            ["env", "-u", "FOO", fake_agy],
            ["sh", "-o", "errexit", fake_agy],
        ):
            with self.subTest(argv=argv):
                refused = self._send_cmd(
                    proc_a,
                    {
                        "cmd": "spawn_rpc",
                        "argv": argv,
                        "socket": str(self.socket_path),
                        "payload": {"action": "identify"},
                    },
                )
                self.assertFalse(refused["ok"], refused)
                self.assertEqual(refused["reason"], "intervening_agent")

    def test_real_socket_intervening_second_claude_refused(self) -> None:
        fake_claude = _write_wrapper(self.tmp, "claude")
        worker = self._spawn_worker([fake_claude])
        chain = peer.walk_ancestry(worker.pid)
        self.assertEqual(chain[0].pid, worker.pid)
        self.assertEqual(chain[0].agent, "claude")
        claude_pid = chain[0].pid
        self.panes[claude_pid] = peer.TmuxPane("%3", claude_pid, "sess-c1")

        reg = self._send_cmd(
            worker,
            {
                "cmd": "rpc",
                "socket": str(self.socket_path),
                "payload": {"action": "register"},
            },
        )
        self.assertTrue(reg["ok"], reg)
        self.assertEqual(reg["session_pid"], claude_pid)

        normal = self._send_cmd(
            worker,
            {
                "cmd": "spawn_rpc",
                "argv": [],
                "socket": str(self.socket_path),
                "payload": {"action": "identify"},
            },
        )
        self.assertTrue(normal["ok"], normal)
        self.assertEqual(normal["session_id"], reg["session_id"])

        nested = self._send_cmd(
            worker,
            {
                "cmd": "spawn_rpc",
                "argv": [fake_claude],
                "socket": str(self.socket_path),
                "payload": {"action": "identify"},
            },
        )
        self.assertFalse(nested["ok"], nested)
        self.assertEqual(nested["reason"], "intervening_agent")

    def test_ephemeral_child_register_binds_pane_root(self) -> None:
        pane_root = self._spawn_worker()
        self.panes[pane_root.pid] = peer.TmuxPane("%4", pane_root.pid, "plain-pane")

        reg = self._send_cmd(
            pane_root,
            {
                "cmd": "spawn_rpc",
                "argv": [],
                "socket": str(self.socket_path),
                "payload": {"action": "register"},
            },
        )
        self.assertTrue(reg["ok"], reg)
        self.assertEqual(reg["session_pid"], pane_root.pid)
        self.assertEqual(reg["pane_pid"], pane_root.pid)

        second_child = self._send_cmd(
            pane_root,
            {
                "cmd": "spawn_rpc",
                "argv": [],
                "socket": str(self.socket_path),
                "payload": {"action": "identify"},
            },
        )
        self.assertTrue(second_child["ok"], second_child)
        self.assertEqual(second_child["session_id"], reg["session_id"])

    def test_top_level_agy_session_can_register_and_blocks_nested_agent(self) -> None:
        fake_agy = _write_wrapper(self.tmp, "agy")
        fake_claude = _write_wrapper(self.tmp, "claude")
        worker = self._spawn_worker([fake_agy])
        self.panes[worker.pid] = peer.TmuxPane("%5", worker.pid, "agy-pane")

        reg = self._send_cmd(
            worker,
            {
                "cmd": "rpc",
                "socket": str(self.socket_path),
                "payload": {"action": "register"},
            },
        )
        self.assertTrue(reg["ok"], reg)
        self.assertEqual(reg["session_pid"], worker.pid)

        child = self._send_cmd(
            worker,
            {
                "cmd": "spawn_rpc",
                "argv": [],
                "socket": str(self.socket_path),
                "payload": {"action": "identify"},
            },
        )
        self.assertTrue(child["ok"], child)
        self.assertEqual(child["session_id"], reg["session_id"])

        nested = self._send_cmd(
            worker,
            {
                "cmd": "spawn_rpc",
                "argv": [fake_claude],
                "socket": str(self.socket_path),
                "payload": {"action": "identify"},
            },
        )
        self.assertFalse(nested["ok"], nested)
        self.assertEqual(nested["reason"], "intervening_agent")

    def test_duplicate_pid_and_duplicate_pane_refused_without_leaking_ids(self) -> None:
        fake_claude = _write_wrapper(self.tmp, "claude")
        pane_sh_path = self.tmp / "pane_sh"
        pane_sh_path.write_text(f'#!/bin/sh\n"{fake_claude}" "$@"\n', encoding="utf-8")
        os.chmod(pane_sh_path, stat.S_IRWXU)
        worker = self._spawn_worker([str(pane_sh_path)])
        pane_pid = worker.pid
        self.panes[pane_pid] = peer.TmuxPane("%77", pane_pid, "secret-pane")

        first = self._send_cmd(
            worker,
            {
                "cmd": "rpc",
                "socket": str(self.socket_path),
                "payload": {"action": "register"},
            },
        )
        self.assertTrue(first["ok"], first)
        session_id = str(first["session_id"])
        self.assertNotEqual(first["session_pid"], pane_pid)
        self.assertEqual(first["pane_pid"], pane_pid)

        dup_pid = self._send_cmd(
            worker,
            {
                "cmd": "rpc",
                "socket": str(self.socket_path),
                "payload": {"action": "register"},
            },
        )
        self.assertFalse(dup_pid["ok"])
        self.assertEqual(dup_pid["reason"], "duplicate_pid")
        self.assertNotIn(session_id, str(dup_pid.get("detail", "")))

        # Pane root (different PID from claude_pid) sharing pane %77 hits duplicate_pane.
        with self.assertRaises(peer.PeerIdentityError) as dup_pane_ctx:
            self.registry.register(peer.PeerCred(pid=pane_pid, uid=os.geteuid()))
        self.assertEqual(dup_pane_ctx.exception.reason, "duplicate_pane")
        self.assertNotIn(session_id, dup_pane_ctx.exception.detail)
        self.assertNotIn("%77", dup_pane_ctx.exception.detail)
        self.assertNotIn(self.canonical_tmux_socket, dup_pane_ctx.exception.detail)

    def test_gone_pid_and_exited_connector_refused(self) -> None:
        dead = subprocess.Popen([sys.executable, "-c", "pass"])
        dead.wait(timeout=5.0)
        with self.assertRaises(peer.PeerIdentityError) as ctx:
            peer.walk_ancestry(dead.pid)
        self.assertEqual(ctx.exception.reason, "pid_gone")

        pipe_script = (
            "import os, select, socket, subprocess, sys\n"
            "r_ready, w_ready = os.pipe()\n"
            "r_go, w_go = os.pipe()\n"
            "connector_code = (\n"
            "    'import os, select, socket, sys\\n'\n"
            "    's = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)\\n'\n"
            "    's.settimeout(5.0)\\n'\n"
            "    's.connect(sys.argv[1])\\n'\n"
            "    'r_go = int(sys.argv[2])\\n'\n"
            "    'w_ready = int(sys.argv[3])\\n'\n"
            "    'pid = os.fork()\\n'\n"
            "    'if pid == 0:\\n'\n"
            "    '    os.close(w_ready)\\n'\n"
            "    '    ready, _, _ = select.select([r_go], [], [], 5.0)\\n'\n"
            "    '    if not ready:\\n'\n"
            "    '        raise TimeoutError(\"timed out waiting for go signal\")\\n'\n"
            "    '    os.read(r_go, 1)\\n'\n"
            "    '    os.close(r_go)\\n'\n"
            "    '    s.sendall(b\"{\\\\\"action\\\\\": \\\\\"identify\\\\\"}\\\\n\")\\n'\n"
            "    '    chunks = []\\n'\n"
            "    '    while True:\\n'\n"
            "    '        part = s.recv(4096)\\n'\n"
            "    '        if not part:\\n'\n"
            "    '            break\\n'\n"
            "    '        chunks.append(part)\\n'\n"
            "    '        if b\"\\\\n\" in part:\\n'\n"
            "    '            break\\n'\n"
            "    '    out = b\"\".join(chunks).decode(\"utf-8\").strip()\\n'\n"
            "    '    s.close()\\n'\n"
            "    '    print(out, flush=True)\\n'\n"
            "    '    os._exit(0)\\n'\n"
            "    'os.close(r_go)\\n'\n"
            "    'os.write(w_ready, str(os.getpid()).encode() + b\"\\\\n\")\\n'\n"
            "    'os.close(w_ready)\\n'\n"
            "    's.close()\\n'\n"
            "    'os._exit(0)\\n'\n"
            ")\n"
            "os.set_inheritable(r_go, True)\n"
            "os.set_inheritable(w_ready, True)\n"
            "p = subprocess.Popen([sys.executable, '-c', connector_code, sys.argv[1], str(r_go), str(w_ready)], pass_fds=(r_go, w_ready))\n"
            "os.close(r_go)\n"
            "os.close(w_ready)\n"
            "ready, _, _ = select.select([r_ready], [], [], 5.0)\n"
            "if not ready:\n"
            "    raise TimeoutError('timed out waiting for connector ready')\n"
            "os.read(r_ready, 64)\n"
            "os.close(r_ready)\n"
            "p.wait(timeout=5.0)\n"
            "os.write(w_go, b'x')\n"
            "os.close(w_go)\n"
        )
        out = subprocess.check_output(
            [sys.executable, "-c", pipe_script, str(self.socket_path)],
            text=True,
            timeout=10.0,
        )
        resp = json.loads(out.strip())
        self.assertFalse(resp["ok"])
        self.assertEqual(resp["reason"], "pid_gone")

    def test_peer_cred_required_and_macos_pid_signed(self) -> None:
        euid = os.geteuid()
        procs = {
            10: _make_proc(10, 1, "tmux -S /tmp/t.sock", start_time=50),
            100: _make_proc(100, 10, "zsh", start_time=100),
            101: _make_proc(101, 100, "claude", start_time=101),
        }
        reg = peer.PeerRegistry(
            tmux_socket=self.tmux_socket_arg,
            tmux_lookup=lambda: peer.TmuxSnapshot(
                self.canonical_tmux_socket,
                10,
                {100: peer.TmuxPane("%1", 100, "alpha")},
            ),
            snapshot_fn=lambda: dict(procs),
            level_dirs=[],
        )
        for bad in (101, True, None):
            with self.subTest(method="register", bad=bad):
                with self.assertRaises(TypeError):
                    reg.register(bad)  # type: ignore[arg-type]
        for bad in (101, False, "101"):
            with self.subTest(method="identify", bad=bad):
                with self.assertRaises(TypeError):
                    reg.identify(bad)  # type: ignore[arg-type]

        class _NegPidSock:
            def getsockopt(self, level: int, optname: int, buflen: int = 0) -> bytes:
                del level, optname, buflen
                return struct.pack("5IiII", euid, euid, 20, euid, 20, -1, 1000, 1)

        with mock.patch.object(peer.sys, "platform", "darwin"):
            with self.assertRaises(peer.PeerIdentityError) as ctx:
                peer.get_peer_cred(_NegPidSock())  # type: ignore[arg-type]
        self.assertEqual(ctx.exception.reason, "invalid_peer_pid")

    def test_concurrent_registrations_and_aba_drop_safe(self) -> None:
        euid = os.geteuid()

        # Part A: slow registration A snapshots before B registers, must not prune B.
        procs_a: dict[int, peer.ProcInfo] = {
            10: _make_proc(10, 1, "tmux -S /tmp/t.sock", start_time=50),
            100: _make_proc(100, 10, "zsh", start_time=100),
            101: _make_proc(101, 100, "claude", start_time=101),
            102: _make_proc(102, 101, "python3 caller.py", start_time=102),
        }
        panes_a: dict[int, peer.TmuxPane] = {
            100: peer.TmuxPane("%1", 100, "sess-a"),
            200: peer.TmuxPane("%2", 200, "sess-b"),
        }
        a_snapshotted = threading.Event()
        b_registered = threading.Event()

        def snap_fn_a() -> dict[int, peer.ProcInfo]:
            snap = dict(procs_a)
            if threading.current_thread().name == "reg-a":
                a_snapshotted.set()
            return snap

        def tmux_fn_a() -> peer.TmuxSnapshot:
            if threading.current_thread().name == "reg-a":
                self.assertTrue(b_registered.wait(timeout=5.0))
            return peer.TmuxSnapshot(self.canonical_tmux_socket, 10, dict(panes_a))

        reg_a_inst = peer.PeerRegistry(
            tmux_socket=self.tmux_socket_arg,
            tmux_lookup=tmux_fn_a,
            snapshot_fn=snap_fn_a,
            level_dirs=[],
        )

        out_a: list[peer.RegisteredSession] = []
        err_a: list[BaseException] = []
        out_b: list[peer.RegisteredSession] = []
        err_b: list[BaseException] = []

        def run_a() -> None:
            try:
                sess, _ = reg_a_inst.register(peer.PeerCred(pid=102, uid=euid))
                out_a.append(sess)
            except BaseException as exc:  # pragma: no cover - test capture
                err_a.append(exc)

        def run_b() -> None:
            try:
                sess, _ = reg_a_inst.register(peer.PeerCred(pid=202, uid=euid))
                out_b.append(sess)
            except BaseException as exc:  # pragma: no cover - test capture
                err_b.append(exc)

        t_a = threading.Thread(target=run_a, name="reg-a", daemon=True)
        t_a.start()
        self.assertTrue(a_snapshotted.wait(timeout=5.0))

        procs_a[200] = _make_proc(200, 10, "zsh", start_time=110)
        procs_a[201] = _make_proc(201, 200, "claude", start_time=111)
        procs_a[202] = _make_proc(202, 201, "python3 caller.py", start_time=112)

        t_b = threading.Thread(target=run_b, name="reg-b", daemon=True)
        t_b.start()
        t_b.join(timeout=5.0)
        self.assertEqual(err_b, [])
        self.assertEqual(len(out_b), 1)
        b_registered.set()

        t_a.join(timeout=5.0)
        self.assertEqual(err_a, [])
        self.assertEqual(len(out_a), 1)

        self.assertEqual(reg_a_inst.identify(peer.PeerCred(pid=102, uid=euid)).session, out_a[0])
        self.assertEqual(reg_a_inst.identify(peer.PeerCred(pid=202, uid=euid)).session, out_b[0])

        # Part B: _drop_locked identity check prevents ABA deletion of replacement session on same pane.
        procs_b: dict[int, peer.ProcInfo] = {
            10: _make_proc(10, 1, "tmux -S /tmp/t.sock", start_time=50),
            100: _make_proc(100, 10, "zsh", start_time=100, pidversion=10),
            101: _make_proc(101, 100, "claude", start_time=101, pidversion=1),
            102: _make_proc(102, 101, "python3 caller.py", start_time=102, pidversion=2),
        }
        panes_b: dict[int, peer.TmuxPane] = {100: peer.TmuxPane("%1", 100, "sess-aba")}
        id_in_tmux = threading.Event()
        allow_id_finish = threading.Event()

        def tmux_fn_b() -> peer.TmuxSnapshot:
            if threading.current_thread().name == "id-stale":
                id_in_tmux.set()
                self.assertTrue(allow_id_finish.wait(timeout=5.0))
            return peer.TmuxSnapshot(self.canonical_tmux_socket, 10, dict(panes_b))

        reg_b_inst = peer.PeerRegistry(
            tmux_socket=self.tmux_socket_arg,
            tmux_lookup=tmux_fn_b,
            snapshot_fn=lambda: dict(procs_b),
            level_dirs=[],
        )
        reg_b_inst.register(peer.PeerCred(pid=102, uid=euid))
        procs_b[100] = _make_proc(100, 10, "zsh", start_time=100, pidversion=11)

        stale_exc: list[BaseException] = []

        def run_stale() -> None:
            try:
                reg_b_inst.identify(peer.PeerCred(pid=102, uid=euid))
            except BaseException as exc:
                stale_exc.append(exc)

        t_stale = threading.Thread(target=run_stale, name="id-stale", daemon=True)
        t_stale.start()
        self.assertTrue(id_in_tmux.wait(timeout=5.0))

        del procs_b[101]
        del procs_b[102]
        procs_b[201] = _make_proc(201, 100, "claude", start_time=201, pidversion=3)
        procs_b[202] = _make_proc(202, 201, "python3 caller.py", start_time=202, pidversion=4)
        s2, _ = reg_b_inst.register(peer.PeerCred(pid=202, uid=euid))

        allow_id_finish.set()
        t_stale.join(timeout=5.0)
        self.assertEqual(len(stale_exc), 1)
        self.assertIsInstance(stale_exc[0], peer.PeerIdentityError)
        assert isinstance(stale_exc[0], peer.PeerIdentityError)
        self.assertEqual(stale_exc[0].reason, "pid_reused")

        self.assertEqual(reg_b_inst.identify(peer.PeerCred(pid=202, uid=euid)).session, s2)
        procs_b[301] = _make_proc(301, 100, "claude", start_time=301, pidversion=5)
        with self.assertRaises(peer.PeerIdentityError) as dup_ctx:
            reg_b_inst.register(peer.PeerCred(pid=301, uid=euid))
        self.assertEqual(dup_ctx.exception.reason, "duplicate_pane")


if __name__ == "__main__":
    unittest.main()
