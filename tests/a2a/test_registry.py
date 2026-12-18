"""Tests for the peer Unix socket session registry and sender verification.

    python3 -W error::DeprecationWarning -m unittest -v tests/a2a/test_registry.py
"""

from __future__ import annotations

from collections.abc import Mapping
import hashlib
import importlib.util
import json
import logging
import os
from pathlib import Path
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from a2a_daemon import peer  # noqa: E402
from a2a_daemon import registry  # noqa: E402

HAS_SERVER_DEPS = (
    importlib.util.find_spec("a2a") is not None
    and importlib.util.find_spec("uvicorn") is not None
)


def _make_proc(
    pid: int,
    ppid: int,
    command: str,
    *,
    uid: int | None = None,
    start_time: int = 100,
    agent: str | None = None,
    pidversion: int | None = None,
) -> peer.ProcInfo:
    resolved_uid = os.geteuid() if uid is None else uid
    resolved_agent = agent if agent is not None else peer.classify_agent(command)
    return peer.ProcInfo(
        pid=pid,
        ppid=ppid,
        uid=resolved_uid,
        start_time=start_time,
        command=command,
        agent=resolved_agent,
        pidversion=pidversion,
    )


def _connect_unix(sock_path: Path, timeout: float = 5.0) -> socket.socket:
    raw = os.fsencode(sock_path)
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.settimeout(timeout)
    if len(raw) < 100:
        sock.connect(os.fspath(sock_path))
        return sock
    # Long path fallback via /proc/self/fd or cwd
    orig_cwd = os.getcwd()
    try:
        os.chdir(sock_path.parent)
        sock.connect(sock_path.name)
    finally:
        os.chdir(orig_cwd)
    return sock


def _unix_rpc(sock_path: Path, payload: Mapping[str, object], timeout: float = 5.0) -> dict[str, object]:
    with _connect_unix(sock_path, timeout=timeout) as sock:
        sock.sendall((json.dumps(payload) + "\n").encode("utf-8"))
        chunks: list[bytes] = []
        while True:
            part = sock.recv(4096)
            if not part:
                break
            chunks.append(part)
            if b"\n" in part:
                break
    return json.loads(b"".join(chunks).decode("utf-8").strip())


def _read_audit_lines(home: Path) -> list[dict[str, object]]:
    path = home / "audit.jsonl"
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


_ABSENT = object()


class _FakeClock:
    def __init__(self, initial: float = 1000.0) -> None:
        self.now = initial

    def __call__(self) -> float:
        return self.now


class PeerRegistryServerTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory(dir="/tmp", prefix="a2ar_")
        self.addCleanup(self._tmpdir.cleanup)
        self.tmp = Path(self._tmpdir.name)
        self.home = self.tmp / "home"
        self.levels_dir = self.tmp / "ade-levels"
        self.levels_dir_2 = self.tmp / "ade-levels-2"
        self.levels_dir.mkdir(parents=True)
        self.levels_dir_2.mkdir(parents=True)

        self.tmux_socket_arg = str(self.tmp / "tmux.sock")
        self.canonical_tmux = peer.canonicalize_tmux_socket(self.tmux_socket_arg)
        self.euid = os.geteuid()
        self.clock = _FakeClock(1000.0)

        # Fake process tree:
        # 10: tmux server
        # 100 -> 101: boss (L0, parent="")
        # 200 -> 201: mid (L1, parent="boss")
        # 300 -> 301 -> 302: leaf (L2, parent="mid")
        # 400 -> 401: sibling (L2, parent="mid")
        # 500 -> 501: outside process (not under tmux)
        # 600 -> 601: unlevelled pane (no level file)
        self.procs: dict[int, peer.ProcInfo] = {
            1: _make_proc(1, 0, "launchd", start_time=1),
            10: _make_proc(10, 1, "tmux -S /tmp/t.sock", start_time=10),
            100: _make_proc(100, 10, "zsh", start_time=100),
            101: _make_proc(101, 100, "claude", start_time=101),
            200: _make_proc(200, 10, "zsh", start_time=102),
            201: _make_proc(201, 200, "claude", start_time=103),
            300: _make_proc(300, 10, "zsh", start_time=104),
            301: _make_proc(301, 300, "claude", start_time=105),
            302: _make_proc(302, 301, "python3 client.py", start_time=106),
            400: _make_proc(400, 10, "zsh", start_time=107),
            401: _make_proc(401, 400, "claude", start_time=108),
            500: _make_proc(500, 1, "zsh", start_time=109),
            501: _make_proc(501, 500, "python3 outsider.py", start_time=110),
            600: _make_proc(600, 10, "zsh", start_time=111),
            601: _make_proc(601, 600, "claude", start_time=112),
        }
        self.panes: dict[int, peer.TmuxPane] = {
            100: peer.TmuxPane("%1", 100, "boss"),
            200: peer.TmuxPane("%2", 200, "mid~term"),
            300: peer.TmuxPane("%3", 300, "leaf"),
            400: peer.TmuxPane("%4", 400, "sibling"),
            600: peer.TmuxPane("%6", 600, "plain"),
        }
        (self.levels_dir / "boss").write_text(
            "LOOPKIT_LEVEL=L0\nLOOPKIT_PARENT=\n",
            encoding="utf-8",
        )
        (self.levels_dir / "mid").write_text(
            "LOOPKIT_LEVEL=L1\nLOOPKIT_PARENT=boss\nLOOPKIT_LEVEL=L3\nLOOPKIT_PARENT=wrong\n",
            encoding="utf-8",
        )
        (self.levels_dir / "leaf").write_text(
            "LOOPKIT_LEVEL=L2\nLOOPKIT_PARENT=mid\n",
            encoding="utf-8",
        )
        (self.levels_dir / "sibling").write_text(
            "LOOPKIT_LEVEL=L2\nLOOPKIT_PARENT=mid\n",
            encoding="utf-8",
        )
        # Earlier dir hides later dir
        (self.levels_dir_2 / "leaf").write_text(
            "LOOPKIT_LEVEL=L0\nLOOPKIT_PARENT=evil\n",
            encoding="utf-8",
        )
        # Symlink level file must be ignored
        (self.levels_dir / "sym").symlink_to(self.levels_dir / "boss")

        self.current_peer_pid = 101

    def _start_server(
        self,
        *,
        home: Path | None = None,
        tmux_socket: str | None = "DEFAULT",
        stamp_ttl: float = 600.0,
        max_stamps: int = 1024,
        read_timeout: float = 5.0,
        max_workers: int = 16,
    ) -> registry.PeerSocketServer:
        resolved_tmux = self.tmux_socket_arg if tmux_socket == "DEFAULT" else tmux_socket
        srv = registry.PeerSocketServer(
            home=home or self.home,
            tmux_socket=resolved_tmux,
            tmux_lookup=lambda: peer.TmuxSnapshot(
                socket_path=self.canonical_tmux,
                server_pid=10,
                panes=dict(self.panes),
            ),
            snapshot_fn=lambda: dict(self.procs),
            level_dirs=[str(self.levels_dir), str(self.levels_dir_2)],
            peer_cred_fn=lambda _conn: peer.PeerCred(pid=self.current_peer_pid, uid=self.euid),
            clock=self.clock,
            stamp_ttl=stamp_ttl,
            max_stamps=max_stamps,
            read_timeout=read_timeout,
            max_workers=max_workers,
        )
        srv.start()
        self.addCleanup(srv.close)
        return srv

    def _rpc(self, sock_path: Path, pid: int, payload: Mapping[str, object]) -> dict[str, object]:
        self.current_peer_pid = pid
        return _unix_rpc(sock_path, payload)

    def test_register_recognised_session_and_list_prunes_dead(self) -> None:
        srv = self._start_server()
        sock_path = srv.socket_path

        # Request claims boss/L0, daemon must derive leaf/L2/mid from host-owned level record.
        reg_leaf = self._rpc(
            sock_path,
            302,
            {"action": "register", "name": "boss", "level": "L0", "parent": ""},
        )
        self.assertTrue(reg_leaf["ok"], reg_leaf)
        card = reg_leaf["card"]
        assert isinstance(card, dict)
        self.assertEqual(
            set(card.keys()),
            {"session_id", "name", "level", "parent", "pid", "pane_id", "registered_at"},
        )
        self.assertEqual(card["session_id"], "leaf")
        self.assertEqual(card["name"], "leaf")
        self.assertEqual(card["level"], "L2")
        self.assertEqual(card["parent"], "mid")
        self.assertEqual(card["pid"], 301)
        self.assertEqual(card["pane_id"], "%3")
        self.assertIsInstance(card["registered_at"], float)

        # Register mid (with duplicate keys in file: first wins) and unlevelled pane (symlink ignored).
        reg_mid = self._rpc(sock_path, 201, {"action": "register"})
        self.assertTrue(reg_mid["ok"], reg_mid)
        mid_card = reg_mid["card"]
        assert isinstance(mid_card, dict)
        self.assertEqual(mid_card["name"], "mid")
        self.assertEqual(mid_card["level"], "L1")
        self.assertEqual(mid_card["parent"], "boss")

        self.panes[600] = peer.TmuxPane("%6", 600, "sym")
        reg_sym = self._rpc(sock_path, 601, {"action": "register"})
        self.assertTrue(reg_sym["ok"], reg_sym)
        sym_card = reg_sym["card"]
        assert isinstance(sym_card, dict)
        self.assertTrue(str(sym_card["session_id"]).startswith("sess-"))
        self.assertIsNone(sym_card["name"])
        self.assertIsNone(sym_card["level"])
        self.assertIsNone(sym_card["parent"])

        listed = self._rpc(sock_path, 302, {"action": "list"})
        self.assertTrue(listed["ok"], listed)
        sessions = listed["sessions"]
        assert isinstance(sessions, list)
        self.assertEqual(len(sessions), 3)

        # Kill mid (pid 201) -> list prunes dead session.
        del self.procs[201]
        listed_after = self._rpc(sock_path, 302, {"action": "list"})
        self.assertTrue(listed_after["ok"], listed_after)
        sessions_after = listed_after["sessions"]
        assert isinstance(sessions_after, list)
        self.assertEqual({s["session_id"] for s in sessions_after}, {"leaf", sym_card["session_id"]})

    def test_outside_process_claim_refused_and_audited(self) -> None:
        srv = self._start_server()
        sock_path = srv.socket_path
        self.assertTrue(self._rpc(sock_path, 301, {"action": "register"})["ok"])

        for action, payload in [
            ("register", {"action": "register", "name": "boss", "level": "L0"}),
            ("stamp", {"action": "stamp", "from": "boss", "to": "leaf", "sha256": "a" * 64}),
            ("verify", {"action": "verify", "name": "leaf", "sha256": "a" * 64}),
        ]:
            with self.subTest(action=action):
                resp = self._rpc(sock_path, 501, payload)
                self.assertFalse(resp["ok"])
                self.assertEqual(set(resp.keys()), {"ok", "reason", "peer_pid"})
                self.assertEqual(resp["peer_pid"], 501)
                self.assertIn(resp["reason"], {"not_in_tmux_pane", "no_registered_ancestor"})

        audit = _read_audit_lines(self.home)
        refusals = [line for line in audit if line["event"] == "refusal"]
        self.assertEqual(len(refusals), 3)
        for item in refusals:
            self.assertEqual(item["outcome"], "refused")
            self.assertEqual(item["peer_pid"], 501)
            self.assertTrue(item["reason"])

    def test_stamp_and_verify_above_not_above_unknown_and_no_text_in_audit(self) -> None:
        srv = self._start_server()
        sock_path = srv.socket_path

        boss_card = self._rpc(sock_path, 101, {"action": "register"})["card"]
        mid_card = self._rpc(sock_path, 201, {"action": "register"})["card"]
        leaf_card = self._rpc(sock_path, 301, {"action": "register"})["card"]
        sib_card = self._rpc(sock_path, 401, {"action": "register"})["card"]
        assert isinstance(boss_card, dict)
        assert isinstance(mid_card, dict)
        assert isinstance(leaf_card, dict)
        assert isinstance(sib_card, dict)

        h1 = hashlib.sha256(b"from mid").hexdigest()
        h2 = hashlib.sha256(b"from boss").hexdigest()
        h3 = hashlib.sha256(b"from sibling").hexdigest()
        h4 = hashlib.sha256(b"from leaf to mid").hexdigest()
        h5 = hashlib.sha256(b"from leaf to self").hexdigest()
        h_none = hashlib.sha256(b"unstamped").hexdigest()

        self.assertTrue(self._rpc(sock_path, 201, {"action": "stamp", "to": "leaf", "sha256": h1})["ok"])
        v1 = self._rpc(sock_path, 302, {"action": "verify", "sha256": h1, "sender_pid": 201})
        self.assertTrue(v1["ok"])
        self.assertEqual(v1["mark"], "above")
        self.assertEqual(v1["sender"], mid_card)

        self.assertTrue(self._rpc(sock_path, 101, {"action": "stamp", "to": "leaf", "sha256": h2})["ok"])
        v2 = self._rpc(sock_path, 302, {"action": "verify", "sha256": h2, "sender_pid": 101})
        self.assertEqual(v2["mark"], "above")
        self.assertEqual(v2["sender"], boss_card)

        self.assertTrue(self._rpc(sock_path, 401, {"action": "stamp", "to": "leaf", "sha256": h3})["ok"])
        v3 = self._rpc(sock_path, 302, {"action": "verify", "sha256": h3, "sender_pid": 401})
        self.assertEqual(v3["mark"], "not_above")
        self.assertEqual(v3["sender"], sib_card)

        self.assertTrue(self._rpc(sock_path, 302, {"action": "stamp", "to": "mid", "sha256": h4})["ok"])
        v4 = self._rpc(sock_path, 201, {"action": "verify", "sha256": h4, "sender_pid": 301})
        self.assertEqual(v4["mark"], "not_above")
        self.assertEqual(v4["sender"], leaf_card)

        self.assertTrue(self._rpc(sock_path, 302, {"action": "stamp", "to": "leaf", "sha256": h5})["ok"])
        v5 = self._rpc(sock_path, 302, {"action": "verify", "sha256": h5, "sender_pid": 301})
        self.assertEqual(v5["mark"], "not_above")
        self.assertEqual(v5["sender"], leaf_card)

        # Unstamped hash -> unknown
        v_none = self._rpc(sock_path, 302, {"action": "verify", "sha256": h_none, "sender_pid": 101})
        self.assertEqual(v_none["mark"], "unknown")
        self.assertIsNone(v_none["sender"])

        # Copied stamp addressed to leaf cannot be verified by sibling even if sibling claims name="leaf"
        v_copied = self._rpc(sock_path, 401, {"action": "verify", "sha256": h2, "name": "leaf", "sender_pid": 101})
        self.assertEqual(v_copied["mark"], "unknown")
        self.assertIsNone(v_copied["sender"])

        # Reject non-sha256 text and never leak that text into audit.jsonl
        secret_text = "TOP_SECRET_MESSAGE_BODY_MUST_NOT_APPEAR"
        bad_stamp = self._rpc(sock_path, 101, {"action": "stamp", "to": "leaf", "sha256": secret_text})
        self.assertFalse(bad_stamp["ok"])
        self.assertEqual(bad_stamp["reason"], "invalid_sha256")
        self.assertEqual(set(bad_stamp.keys()), {"ok", "reason", "peer_pid"})

        raw_audit = (self.home / "audit.jsonl").read_text(encoding="utf-8")
        self.assertNotIn(secret_text, raw_audit)
        self.assertIn(h1, raw_audit)

    def _register(self, sock_path: Path, *pids: int) -> None:
        for pid in pids:
            self.assertTrue(self._rpc(sock_path, pid, {"action": "register"})["ok"])

    def _verify(self, sock_path: Path, receiver_pid: int, sha: str, sender_pid: int) -> dict[str, object]:
        return self._rpc(sock_path, receiver_pid, {"action": "verify", "sha256": sha, "sender_pid": sender_pid})

    def test_stamp_is_single_use(self) -> None:
        srv = self._start_server()
        sock_path = srv.socket_path
        self._register(sock_path, 101, 301)
        h = hashlib.sha256(b"approved").hexdigest()
        self.assertTrue(self._rpc(sock_path, 101, {"action": "stamp", "to": "leaf", "sha256": h})["ok"])
        self.assertEqual(self._verify(sock_path, 301, h, 101)["mark"], "above")
        replay = self._verify(sock_path, 301, h, 101)
        self.assertEqual(replay["mark"], "unknown")
        self.assertIsNone(replay["sender"])

    def _hive_verify(self, sock_path: Path, text: bytes, hive: object, *, stamp: bool = True, sender_pid: int = 101) -> tuple[dict[str, object], dict[str, object]]:
        """Stamp sender -> leaf (unless stamp is False), verify with a hive claim; return (reply, last audit line)."""
        h = hashlib.sha256(text).hexdigest()
        if stamp:
            self.assertTrue(self._rpc(sock_path, sender_pid, {"action": "stamp", "to": "leaf", "sha256": h})["ok"])
        req: dict[str, object] = {"action": "verify", "sha256": h, "sender_pid": sender_pid}
        if hive is not _ABSENT:
            req["hive"] = hive
        reply = self._rpc(sock_path, 301, req)
        return reply, _read_audit_lines(self.home)[-1]

    def test_hive_claim_agree_disagree_absent_invalid(self) -> None:
        srv = self._start_server()
        sock_path = srv.socket_path
        self._register(sock_path, 101, 301)
        _, line = self._hive_verify(sock_path, b"a", {"mark": "above", "sender": "boss"})
        self.assertEqual((line["hive_mark"], line["hive_sender"], line["agree"]), ("above", "boss", True))
        _, line = self._hive_verify(sock_path, b"b", {"mark": "not_above", "sender": "boss"})
        self.assertIs(line["agree"], False)
        _, line = self._hive_verify(sock_path, b"c", {"mark": "above", "sender": "other"})
        self.assertIs(line["agree"], False)
        _, line = self._hive_verify(sock_path, b"d", {"mark": "above", "sender": None})
        self.assertIs(line["agree"], False)
        # unknown on both sides, both senders null: agreement
        _, line = self._hive_verify(sock_path, b"e", {"mark": "unknown", "sender": None}, stamp=False)
        self.assertEqual((line["mark"], line["hive_mark"], line["hive_sender"], line["agree"]), ("unknown", "unknown", None, True))
        # no claim: no claim fields at all
        _, line = self._hive_verify(sock_path, b"f", _ABSENT)
        for key in ("hive", "hive_mark", "hive_sender", "daemon_mark", "agree"):
            self.assertNotIn(key, line)
        # invalid claims are ignored and noted
        for n, bad in enumerate((
            "above", [], {"mark": "above"}, {"mark": "maybe", "sender": None}, {"mark": "above", "sender": 5},
            {"mark": "above", "sender": "x" * 65}, {"mark": "above", "sender": "boss", "extra": 1}, {"mark": 1, "sender": None}, None,
            {"mark": "above", "sender": "."}, {"mark": "above", "sender": ".."}, {"mark": "above", "sender": ""},
            {"mark": "above", "sender": "   "}, {"mark": "above", "sender": "boss\n"}, {"mark": ["above"], "sender": None},
        )):
            reply, line = self._hive_verify(sock_path, f"bad{n}".encode(), bad)
            self.assertEqual(reply["mark"], "above", bad)
            self.assertEqual(line["hive"], "invalid", bad)
            for key in ("hive_mark", "hive_sender", "daemon_mark", "agree"):
                self.assertNotIn(key, line)

    def test_hive_claim_never_changes_mark_or_single_use(self) -> None:
        srv = self._start_server()
        sock_path = srv.socket_path
        self._register(sock_path, 101, 301)
        lie = {"mark": "not_above", "sender": "leaf"}
        reply, _ = self._hive_verify(sock_path, b"x", lie)
        self.assertEqual(reply["mark"], "above")
        self.assertEqual(reply["sender"]["name"], "boss")  # type: ignore[index]
        self.assertEqual(set(reply), {"ok", "mark", "sender"})
        replay, _ = self._hive_verify(sock_path, b"x", {"mark": "above", "sender": "boss"}, stamp=False)
        self.assertEqual(replay["mark"], "unknown")
        # a claimed "above" cannot make an unstamped text above
        fake, _ = self._hive_verify(sock_path, b"never stamped", {"mark": "above", "sender": "boss"}, stamp=False)
        self.assertEqual(fake["mark"], "unknown")

    def test_hive_audit_line_has_no_text(self) -> None:
        srv = self._start_server()
        sock_path = srv.socket_path
        self._register(sock_path, 101, 301)
        secret = b"TOP_SECRET_HIVE_TEXT"
        self._hive_verify(sock_path, secret, {"mark": "above", "sender": "boss"})
        raw = (self.home / "audit.jsonl").read_text(encoding="utf-8")
        self.assertNotIn(secret.decode(), raw)
        self.assertIn(hashlib.sha256(secret).hexdigest(), raw)

    def test_invalid_hive_claim_is_never_written_to_the_audit_file(self) -> None:
        srv = self._start_server()
        sock_path = srv.socket_path
        self._register(sock_path, 101, 301)
        canary = "CANARY_IN_CLAIM_9f3a"
        for n, claim in enumerate((
            {"mark": "above", "sender": canary + "\n"}, {"mark": canary, "sender": None},
            {"mark": "above", "sender": "boss", canary: 1}, [canary], canary,
        )):
            self._hive_verify(sock_path, f"canary{n}".encode(), claim)
        self.assertNotIn(canary, (self.home / "audit.jsonl").read_text(encoding="utf-8"))

    def test_hive_agree_uses_the_effective_mark(self) -> None:
        srv = self._start_server()
        sock_path = srv.socket_path
        self._register(sock_path, 601, 301)  # 601 is a registered session with no level record
        _, line = self._hive_verify(sock_path, b"u1", {"mark": "unknown", "sender": None}, sender_pid=601)
        self.assertEqual((line["mark"], line["daemon_mark"], line["agree"]), ("not_above", "unknown", True))
        _, line = self._hive_verify(sock_path, b"u2", {"mark": "not_above", "sender": "plain"}, sender_pid=601)
        self.assertEqual((line["daemon_mark"], line["agree"]), ("unknown", False))
        self._register(sock_path, 101)
        _, line = self._hive_verify(sock_path, b"u3", {"mark": "above", "sender": "boss"})
        self.assertEqual((line["daemon_mark"], line["agree"]), ("above", True))
        _, line = self._hive_verify(sock_path, b"u4", {"mark": "unknown", "sender": None}, stamp=False)
        self.assertEqual((line["daemon_mark"], line["agree"]), ("unknown", True))
        # a forged-looking "above" on an unstamped text is a mismatch, never an agreement
        _, line = self._hive_verify(sock_path, b"u5", {"mark": "above", "sender": "boss"}, stamp=False)
        self.assertEqual((line["daemon_mark"], line["agree"]), ("unknown", False))

    def test_stamp_is_bound_to_its_sender(self) -> None:
        srv = self._start_server()
        sock_path = srv.socket_path
        self._register(sock_path, 101, 201, 301)
        h = hashlib.sha256(b"approved").hexdigest()
        self.assertTrue(self._rpc(sock_path, 101, {"action": "stamp", "to": "leaf", "sha256": h})["ok"])
        # The same text claimed to come from another session is unknown, and costs the real stamp nothing.
        self.assertEqual(self._verify(sock_path, 301, h, 201)["mark"], "unknown")
        # A stamp by another session does not block or replace the real one.
        self.assertTrue(self._rpc(sock_path, 201, {"action": "stamp", "to": "leaf", "sha256": h})["ok"])
        verified = self._verify(sock_path, 301, h, 101)
        self.assertEqual(verified["mark"], "above")
        sender = verified["sender"]
        assert isinstance(sender, dict)
        self.assertEqual(sender["name"], "boss")
        # A pid that is no registered session is unknown; a non-pid is refused.
        self.assertEqual(self._verify(sock_path, 301, h, 999)["mark"], "unknown")
        bad = self._rpc(sock_path, 301, {"action": "verify", "sha256": h, "sender_pid": "boss"})
        self.assertEqual(bad["reason"], "invalid_sender_pid")

    def test_repeat_stamp_keeps_first_created_time(self) -> None:
        srv = self._start_server()
        sock_path = srv.socket_path
        self._register(sock_path, 101, 301)
        h = hashlib.sha256(b"approved").hexdigest()
        first = self._rpc(sock_path, 101, {"action": "stamp", "to": "leaf", "sha256": h})
        self.clock.now += 500.0
        again = self._rpc(sock_path, 101, {"action": "stamp", "to": "leaf", "sha256": h})
        self.assertEqual(first["created_at"], again["created_at"])
        self.clock.now += 101.0  # 601s after the first stamp: expired despite the repeat
        self.assertEqual(self._verify(sock_path, 301, h, 101)["mark"], "unknown")

    def test_dead_sender_stamp_is_dropped(self) -> None:
        srv = self._start_server()
        sock_path = srv.socket_path
        self._register(sock_path, 101, 201, 301)
        h = hashlib.sha256(b"last words").hexdigest()
        self.assertTrue(self._rpc(sock_path, 201, {"action": "stamp", "to": "leaf", "sha256": h})["ok"])
        del self.procs[201]
        h2 = hashlib.sha256(b"next").hexdigest()
        self.assertTrue(self._rpc(sock_path, 101, {"action": "stamp", "to": "leaf", "sha256": h2})["ok"])
        self.assertEqual(len(srv.registry._stamps), 1)
        self.assertEqual(self._verify(sock_path, 301, h, 201)["mark"], "unknown")

    def _cred(self, pid: int) -> peer.PeerCred:
        return peer.PeerCred(pid=pid, uid=self.euid)

    def _after_list_once(self, reg: registry.SessionRegistry, action) -> None:  # type: ignore[no-untyped-def]
        """Run `action` once, right after the next list_sessions() of the peer registry returns."""
        inner = reg._peer_registry
        assert inner is not None
        real = inner.list_sessions
        state = {"armed": True}

        def wrapped():  # type: ignore[no-untyped-def]
            out = real()
            if state["armed"]:
                state["armed"] = False
                action()
            return out

        inner.list_sessions = wrapped  # type: ignore[method-assign]

    def test_concurrent_register_and_stamp_is_not_pruned(self) -> None:
        reg = self._start_server().registry
        for pid in (101, 301):
            reg.register(self._cred(pid))
        h1, h2 = hashlib.sha256(b"one").hexdigest(), hashlib.sha256(b"two").hexdigest()

        def register_and_stamp() -> None:
            reg.register(self._cred(201))
            reg.stamp(self._cred(201), to="leaf", sha256=h2)

        self._after_list_once(reg, register_and_stamp)
        reg.stamp(self._cred(101), to="leaf", sha256=h1)
        self.assertIn(("leaf", "mid", h2), reg._stamps)
        self.assertIn(("leaf", "boss", h1), reg._stamps)

    def test_dying_sender_stamp_does_not_overwrite_successor(self) -> None:
        reg = self._start_server().registry
        for pid in (101, 301):
            reg.register(self._cred(pid))
        h = hashlib.sha256(b"same text").hexdigest()
        succ: dict[str, peer.RegisteredSession] = {}
        inner = reg._peer_registry
        assert inner is not None
        real_identify = inner.identify
        state = {"armed": True}

        def identify(cred):  # type: ignore[no-untyped-def]
            out = real_identify(cred)
            if state["armed"]:
                state["armed"] = False
                del self.procs[101]
                self.procs[102] = _make_proc(102, 100, "claude", start_time=200)
                reg.register(self._cred(102))
                reg.stamp(self._cred(102), to="leaf", sha256=h)
                succ["s"] = next(s for s in inner.list_sessions() if s.session_pid == 102)
            return out

        inner.identify = identify  # type: ignore[method-assign]
        with self.assertRaises(peer.PeerIdentityError):
            reg.stamp(self._cred(101), to="leaf", sha256=h)
        self.assertIs(reg._stamps[("leaf", "boss", h)].sender_session, succ["s"])

    def _kill(self, reg: registry.SessionRegistry, *pids: int) -> None:
        """Remove fake processes and let the peer registry prune the dead sessions."""
        for pid in pids:
            del self.procs[pid]
        inner = reg._peer_registry
        assert inner is not None
        inner.list_sessions()

    def test_stamp_refused_when_sender_dies_after_snapshot(self) -> None:
        reg = self._start_server().registry
        for pid in (101, 301):
            reg.register(self._cred(pid))
        self._after_list_once(reg, lambda: self._kill(reg, 101))
        with self.assertRaises(peer.PeerIdentityError):
            reg.stamp(self._cred(101), to="leaf", sha256=hashlib.sha256(b"x").hexdigest())
        self.assertEqual(len(reg._stamps), 0)

    def test_stamp_refused_when_recipient_dies_after_snapshot(self) -> None:
        reg = self._start_server().registry
        for pid in (101, 301):
            reg.register(self._cred(pid))
        self._after_list_once(reg, lambda: self._kill(reg, 301, 302))
        with self.assertRaises(registry._RequestRefusal):
            reg.stamp(self._cred(101), to="leaf", sha256=hashlib.sha256(b"x").hexdigest())
        self.assertEqual(len(reg._stamps), 0)

    def test_verify_with_dying_recipient_consumes_nothing_and_keeps_successor_stamp(self) -> None:
        reg = self._start_server().registry
        for pid in (101, 301):
            reg.register(self._cred(pid))
        h = hashlib.sha256(b"same text").hexdigest()
        reg.stamp(self._cred(101), to="leaf", sha256=h)

        def recipient_dies() -> None:
            self._kill(reg, 301, 302)

        self._after_list_once(reg, recipient_dies)
        self.assertEqual(reg.verify(self._cred(302), sha256=h, sender_pid=101)[0], "unknown")
        self.assertEqual(len(reg._stamps), 1)  # the dead recipient's stamp was not consumed here

        def successor_stamped() -> None:
            self._kill(reg, 303)
            self.procs[304] = _make_proc(304, 300, "claude", start_time=400)
            reg.register(self._cred(304))
            reg.stamp(self._cred(101), to="leaf", sha256=h)

        self.procs[303] = _make_proc(303, 300, "claude", start_time=300)
        reg.register(self._cred(303))
        reg.stamp(self._cred(101), to="leaf", sha256=h)
        self._after_list_once(reg, successor_stamped)
        self.assertEqual(reg.verify(self._cred(303), sha256=h, sender_pid=101)[0], "unknown")
        self.assertIn(("leaf", "boss", h), reg._stamps)
        self.assertEqual(reg.verify(self._cred(304), sha256=h, sender_pid=101)[0], "above")

    def test_global_cap_evicts_busiest_senders_oldest_stamp(self) -> None:
        reg = self._start_server(max_stamps=3).registry
        for pid in (101, 201, 301, 401):
            reg.register(self._cred(pid))
        sha = [hashlib.sha256(str(i).encode()).hexdigest() for i in range(4)]
        reg.stamp(self._cred(401), to="leaf", sha256=sha[0])  # quiet sender, oldest stamp
        reg.stamp(self._cred(101), to="leaf", sha256=sha[1])
        reg.stamp(self._cred(101), to="leaf", sha256=sha[2])
        reg.stamp(self._cred(201), to="leaf", sha256=sha[3])
        self.assertEqual(
            set(reg._stamps),
            {("leaf", "sibling", sha[0]), ("leaf", "boss", sha[2]), ("leaf", "mid", sha[3])},
        )

    def test_level_dir_symlink_stops_and_empty_entry_is_skipped(self) -> None:
        empty = self.tmp / "empty-levels"
        empty.mkdir()
        link = self.tmp / "link-levels"
        link.symlink_to(empty)
        for entry in (str(link), str(link) + "/"):
            self.assertIsNone(peer.resolve_level_record("leaf", [entry, str(self.levels_dir_2)]))
        rec = peer.resolve_level_record("leaf", ["", str(self.levels_dir)])
        assert rec is not None
        self.assertEqual(rec.level, "L2")

    def test_restarted_recipient_cannot_verify_predecessor_stamp(self) -> None:
        reg = self._start_server().registry
        for pid in (101, 301):
            reg.register(self._cred(pid))
        h = hashlib.sha256(b"for the old leaf").hexdigest()
        reg.stamp(self._cred(101), to="leaf", sha256=h)
        del self.procs[301], self.procs[302]
        self.procs[303] = _make_proc(303, 300, "claude", start_time=300)
        reg.register(self._cred(303))
        mark, sender, _card, _sha = reg.verify(self._cred(303), sha256=h, sender_pid=101)
        self.assertEqual(mark, "unknown")
        self.assertIsNone(sender)
        self.assertEqual(len(reg._stamps), 0)

    def test_verify_with_dying_sender_keeps_successor_stamp(self) -> None:
        reg = self._start_server().registry
        for pid in (101, 301):
            reg.register(self._cred(pid))
        h = hashlib.sha256(b"same text").hexdigest()
        reg.stamp(self._cred(101), to="leaf", sha256=h)

        def sender_dies_successor_stamps() -> None:
            del self.procs[101]
            self.procs[102] = _make_proc(102, 100, "claude", start_time=200)
            reg.register(self._cred(102))
            reg.stamp(self._cred(102), to="leaf", sha256=h)

        self._after_list_once(reg, sender_dies_successor_stamps)
        mark, _sender, _card, _sha = reg.verify(self._cred(302), sha256=h, sender_pid=101)
        self.assertEqual(mark, "unknown")
        self.assertIn(("leaf", "boss", h), reg._stamps)
        self.assertEqual(reg.verify(self._cred(302), sha256=h, sender_pid=102)[0], "above")

    def test_one_sender_cannot_evict_another_senders_stamps(self) -> None:
        reg = self._start_server().registry
        for pid in (101, 201, 301):
            reg.register(self._cred(pid))
        h_mid = hashlib.sha256(b"mid").hexdigest()
        reg.stamp(self._cred(201), to="leaf", sha256=h_mid)
        for i in range(registry.MAX_STAMPS_PER_SENDER + 10):
            reg.stamp(self._cred(101), to="leaf", sha256=hashlib.sha256(str(i).encode()).hexdigest())
        self.assertEqual(len(reg._stamps), registry.MAX_STAMPS_PER_SENDER + 1)
        self.assertIn(("leaf", "mid", h_mid), reg._stamps)

    def test_stamp_for_unregistered_recipient_refused(self) -> None:
        srv = self._start_server()
        sock_path = srv.socket_path
        self._register(sock_path, 101)
        resp = self._rpc(sock_path, 101, {"action": "stamp", "to": "leaf", "sha256": "a" * 64})
        self.assertFalse(resp["ok"])
        self.assertEqual(resp["reason"], "unknown_recipient")
        self.assertEqual(len(srv.registry._stamps), 0)

    def test_stamp_is_bound_to_the_registered_session_object(self) -> None:
        srv = self._start_server()
        sock_path = srv.socket_path
        self._register(sock_path, 101, 301)
        h = hashlib.sha256(b"approved").hexdigest()
        self.assertTrue(self._rpc(sock_path, 101, {"action": "stamp", "to": "leaf", "sha256": h})["ok"])
        stamp = next(iter(srv.registry._stamps.values()))
        card = stamp.sender_card
        card["name"] = "evil"
        self.assertEqual(stamp.sender_card["name"], "boss")
        # The boss pane's session dies and a new one registers in the same pane: the old stamp is void.
        del self.procs[101]
        self.procs[102] = _make_proc(102, 100, "claude", start_time=200)
        self._register(sock_path, 102)
        self.assertEqual(self._verify(sock_path, 301, h, 102)["mark"], "unknown")

    def test_level_must_fall_at_every_hop(self) -> None:
        # leaf (L2) -> odd (L3) -> boss (L0): boss is an ancestor and lower than leaf, but odd is not lower.
        (self.levels_dir / "leaf").write_text("LOOPKIT_LEVEL=L2\nLOOPKIT_PARENT=odd\n", encoding="utf-8")
        (self.levels_dir / "odd").write_text("LOOPKIT_LEVEL=L3\nLOOPKIT_PARENT=boss\n", encoding="utf-8")
        srv = self._start_server()
        sock_path = srv.socket_path
        self._register(sock_path, 101, 301)
        h = hashlib.sha256(b"approved").hexdigest()
        self.assertTrue(self._rpc(sock_path, 101, {"action": "stamp", "to": "leaf", "sha256": h})["ok"])
        self.assertEqual(self._verify(sock_path, 301, h, 101)["mark"], "not_above")

    def test_level_records_are_read_fresh_at_verify(self) -> None:
        srv = self._start_server()
        sock_path = srv.socket_path
        self._register(sock_path, 101, 201, 301)
        h = hashlib.sha256(b"approved").hexdigest()
        self.assertTrue(self._rpc(sock_path, 201, {"action": "stamp", "to": "leaf", "sha256": h})["ok"])
        (self.levels_dir / "mid").write_text("LOOPKIT_LEVEL=L3\nLOOPKIT_PARENT=boss\n", encoding="utf-8")
        self.assertEqual(self._verify(sock_path, 301, h, 201)["mark"], "not_above")

    def test_level_file_that_is_a_fifo_or_world_writable_is_ignored(self) -> None:
        os.mkfifo(self.levels_dir / "pipe")
        result: list[object] = []
        t = threading.Thread(target=lambda: result.append(peer.resolve_level_record("pipe", [str(self.levels_dir)])))
        t.start()
        t.join(timeout=3.0)
        self.assertFalse(t.is_alive(), "a FIFO level file hung the resolver")
        self.assertEqual(result, [None])

        os.chmod(self.levels_dir / "boss", 0o666)
        self.assertIsNone(peer.resolve_level_record("boss", [str(self.levels_dir)]))
        os.chmod(self.levels_dir / "boss", 0o644)
        self.assertIsNotNone(peer.resolve_level_record("boss", [str(self.levels_dir)]))
        os.chmod(self.levels_dir, 0o777)
        self.addCleanup(os.chmod, self.levels_dir, 0o755)
        self.assertIsNone(peer.resolve_level_record("boss", [str(self.levels_dir)]))

    def test_verify_unknown_when_sender_session_is_gone_or_replaced(self) -> None:
        srv = self._start_server()
        sock_path = srv.socket_path
        for pid in (201, 301):
            self.assertTrue(self._rpc(sock_path, pid, {"action": "register"})["ok"])
        h = hashlib.sha256(b"liveness").hexdigest()
        self.assertTrue(self._rpc(sock_path, 201, {"action": "stamp", "to": "leaf", "sha256": h})["ok"])
        self.assertEqual(self._verify(sock_path, 301, h, 201)["mark"], "above")
        self.assertTrue(self._rpc(sock_path, 201, {"action": "stamp", "to": "leaf", "sha256": h})["ok"])

        # Same pid reused by a different process (new start time).
        self.procs[201] = _make_proc(201, 200, "claude", start_time=999)
        gone = self._verify(sock_path, 301, h, 201)
        self.assertEqual(gone["mark"], "unknown")
        self.assertIsNone(gone["sender"])

    def test_above_needs_lower_level_than_receiver(self) -> None:
        # sibling claims leaf as its parent, but both are L2: ancestor yet not above.
        (self.levels_dir / "sibling").write_text("LOOPKIT_LEVEL=L2\nLOOPKIT_PARENT=leaf\n", encoding="utf-8")
        srv = self._start_server()
        sock_path = srv.socket_path
        for pid in (301, 401):
            self.assertTrue(self._rpc(sock_path, pid, {"action": "register"})["ok"])
        h = hashlib.sha256(b"equal level").hexdigest()
        self.assertTrue(self._rpc(sock_path, 301, {"action": "stamp", "to": "sibling", "sha256": h})["ok"])
        self.assertEqual(self._verify(sock_path, 401, h, 301)["mark"], "not_above")

    def test_server_busy_when_workers_are_saturated(self) -> None:
        srv = self._start_server(max_workers=1, read_timeout=5.0)
        # inflight capacity is max_workers * 2 = 2: hold both slots with silent connections.
        for _ in range(2):
            held = _connect_unix(srv.socket_path)
            self.addCleanup(held.close)
        time.sleep(0.3)
        resp = self._rpc(srv.socket_path, 101, {"action": "list"})
        self.assertFalse(resp["ok"])
        self.assertEqual(resp["reason"], "server_busy")
        self.assertEqual(set(resp.keys()), {"ok", "reason", "peer_pid"})
        self.assertIn("server_busy", [line.get("reason") for line in _read_audit_lines(self.home)])

    def test_stamp_expires_after_10_minutes_and_is_bounded(self) -> None:
        srv = self._start_server(stamp_ttl=600.0, max_stamps=3)
        sock_path = srv.socket_path
        self.assertTrue(self._rpc(sock_path, 101, {"action": "register"})["ok"])
        self.assertTrue(self._rpc(sock_path, 301, {"action": "register"})["ok"])

        h_ttl = hashlib.sha256(b"ttl").hexdigest()
        self.clock.now = 1000.0
        self.assertTrue(self._rpc(sock_path, 101, {"action": "stamp", "to": "leaf", "sha256": h_ttl})["ok"])

        h_live = hashlib.sha256(b"live").hexdigest()
        self.assertTrue(self._rpc(sock_path, 101, {"action": "stamp", "to": "leaf", "sha256": h_live})["ok"])
        self.clock.now = 1599.0
        self.assertEqual(self._verify(sock_path, 302, h_live, 101)["mark"], "above")
        self.clock.now = 1600.1
        v_expired = self._verify(sock_path, 302, h_ttl, 101)
        self.assertEqual(v_expired["mark"], "unknown")
        self.assertIsNone(v_expired["sender"])

        # Bounded capacity: max_stamps=3 evicts oldest when 4th is inserted
        hashes = [hashlib.sha256(f"m{i}".encode()).hexdigest() for i in range(4)]
        for h in hashes:
            self.clock.now += 1.0
            self.assertTrue(self._rpc(sock_path, 101, {"action": "stamp", "to": "leaf", "sha256": h})["ok"])

        self.assertEqual(self._verify(sock_path, 302, hashes[0], 101)["mark"], "unknown")
        self.assertEqual(self._verify(sock_path, 302, hashes[3], 101)["mark"], "above")

    def test_two_registrations_of_one_pane_refused(self) -> None:
        srv = self._start_server()
        sock_path = srv.socket_path

        first = self._rpc(sock_path, 301, {"action": "register"})
        self.assertTrue(first["ok"])

        dup_pid = self._rpc(sock_path, 301, {"action": "register"})
        self.assertFalse(dup_pid["ok"])
        self.assertEqual(dup_pid["reason"], "duplicate_pid")
        self.assertEqual(set(dup_pid.keys()), {"ok", "reason", "peer_pid"})

        # Different PID (pane root 300) in the same pane %3
        dup_pane = self._rpc(sock_path, 300, {"action": "register"})
        self.assertFalse(dup_pane["ok"])
        self.assertEqual(dup_pane["reason"], "duplicate_pane")
        self.assertEqual(set(dup_pane.keys()), {"ok", "reason", "peer_pid"})

        # Once 301 exits, 300 (or new process in %3) can register cleanly
        del self.procs[301]
        self.procs[303] = _make_proc(303, 300, "claude", start_time=150)
        rereg = self._rpc(sock_path, 303, {"action": "register"})
        self.assertTrue(rereg["ok"], rereg)

    def test_oversized_request_and_read_timeout_refused(self) -> None:
        srv = self._start_server(read_timeout=0.2)
        sock_path = srv.socket_path

        # Oversized request (> 65536 bytes)
        with _connect_unix(sock_path) as sock:
            big = b'{"action":"list","pad":"' + (b"x" * 70000) + b'"}\n'
            try:
                sock.sendall(big)
            except OSError:
                pass
            resp_raw = sock.recv(4096)
        resp = json.loads(resp_raw.decode("utf-8").strip())
        self.assertFalse(resp["ok"])
        self.assertEqual(resp["reason"], "request_too_large")
        self.assertEqual(set(resp.keys()), {"ok", "reason", "peer_pid"})

        # Partial request with no newline -> read_timeout
        with _connect_unix(sock_path, timeout=2.0) as sock:
            sock.sendall(b'{"action":"list"')
            resp_raw = sock.recv(4096)
        timeout_resp = json.loads(resp_raw.decode("utf-8").strip())
        self.assertFalse(timeout_resp["ok"])
        self.assertEqual(timeout_resp["reason"], "read_timeout")

    def test_socket_security_stale_socket_long_path_and_two_daemons_on_one_home(self) -> None:
        srv = self._start_server()
        self.assertEqual(stat.S_IMODE(os.lstat(self.home).st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(os.lstat(srv.socket_path).st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(os.lstat(self.home / "audit.jsonl").st_mode), 0o600)

        # Second daemon on the same home must refuse without disrupting the first
        with self.assertRaises(RuntimeError):
            registry.PeerSocketServer(
                home=self.home,
                tmux_socket=self.tmux_socket_arg,
                tmux_lookup=lambda: peer.TmuxSnapshot(self.canonical_tmux, 10, dict(self.panes)),
                snapshot_fn=lambda: dict(self.procs),
                level_dirs=[str(self.levels_dir)],
            )
        self.assertTrue(self._rpc(srv.socket_path, 101, {"action": "register"})["ok"])

        # Insecure home mode refused
        bad_home = self.tmp / "bad_home"
        bad_home.mkdir(mode=0o755)
        os.chmod(bad_home, 0o755)
        with self.assertRaises(RuntimeError):
            registry.PeerSocketServer(home=bad_home, tmux_socket=self.tmux_socket_arg)

        # Non-socket at peer.sock refused and not unlinked
        file_home = self.tmp / "file_home"
        file_home.mkdir(mode=0o700)
        sentinel = file_home / "peer.sock"
        sentinel.write_text("keep", encoding="utf-8")
        with self.assertRaises(RuntimeError):
            registry.PeerSocketServer(home=file_home, tmux_socket=self.tmux_socket_arg)
        self.assertEqual(sentinel.read_text(encoding="utf-8"), "keep")

        # Symlink at peer.sock refused and not unlinked
        sym_home = self.tmp / "sym_home"
        sym_home.mkdir(mode=0o700)
        sym_path = sym_home / "peer.sock"
        sym_path.symlink_to(self.home / "peer.sock")
        with self.assertRaises(RuntimeError):
            registry.PeerSocketServer(home=sym_home, tmux_socket=self.tmux_socket_arg)
        self.assertTrue(sym_path.is_symlink())

        # Stale unbound socket is verified and replaced
        stale_home = self.tmp / "stale_home"
        stale_home.mkdir(mode=0o700)
        stale_sock_path = stale_home / "peer.sock"
        s_stale = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s_stale.bind(os.fspath(stale_sock_path))
        s_stale.close()
        stale_srv = self._start_server(home=stale_home)
        self.assertEqual(stat.S_IMODE(os.lstat(stale_srv.socket_path).st_mode), 0o600)
        self.assertTrue(self._rpc(stale_srv.socket_path, 101, {"action": "list"})["ok"])

        # Long (>104 byte) path works via dir_fd fallback
        long_home = self.tmp / ("very_long_directory_name_" * 5)
        self.assertGreater(len(os.fsencode(long_home / "peer.sock")), 104)
        long_srv = self._start_server(home=long_home)
        self.assertEqual(stat.S_IMODE(os.lstat(long_srv.socket_path).st_mode), 0o600)
        self.assertTrue(self._rpc(long_srv.socket_path, 101, {"action": "list"})["ok"])

    def test_unverified_mode_warns_once_and_refuses_all_actions(self) -> None:
        orig_env = os.environ.pop("LOOPKIT_A2A_TMUX_SOCKET", None)
        if orig_env is not None:
            self.addCleanup(os.environ.__setitem__, "LOOPKIT_A2A_TMUX_SOCKET", orig_env)
        unv_home = self.tmp / "unverified_home"
        with self.assertLogs("a2a_daemon.registry", level=logging.WARNING) as cm:
            srv = self._start_server(home=unv_home, tmux_socket=None)
        self.assertEqual(len(cm.output), 1)
        self.assertIn("unverified", cm.output[0].lower())

        for payload in [
            {"action": "register"},
            {"action": "list"},
            {"action": "stamp", "to": "leaf", "sha256": "a" * 64},
            {"action": "verify", "sha256": "a" * 64},
        ]:
            resp = self._rpc(srv.socket_path, 101, payload)
            self.assertFalse(resp["ok"])
            self.assertEqual(resp["reason"], "unverified")
            self.assertEqual(set(resp.keys()), {"ok", "reason", "peer_pid"})

    def test_audit_records_every_event_once(self) -> None:
        srv = self._start_server()
        sock_path = srv.socket_path
        h = hashlib.sha256(b"audit").hexdigest()

        self._rpc(sock_path, 101, {"action": "register"})
        self._rpc(sock_path, 301, {"action": "register"})
        self._rpc(sock_path, 301, {"action": "list"})
        self._rpc(sock_path, 101, {"action": "stamp", "to": "leaf", "sha256": h})
        self._verify(sock_path, 301, h, 101)
        self._rpc(sock_path, 501, {"action": "register"})

        lines = _read_audit_lines(self.home)
        self.assertEqual(
            [line["event"] for line in lines],
            ["register", "register", "list", "stamp", "verify", "refusal"],
        )
        self.assertEqual(
            [line["outcome"] for line in lines],
            ["ok", "ok", "ok", "ok", "ok", "refused"],
        )


@unittest.skipUnless(shutil.which("tmux"), "tmux not installed")
class RealTmuxRegistryTests(unittest.TestCase):
    def test_real_tmux_session_register_list_stamp_verify(self) -> None:
        with tempfile.TemporaryDirectory(dir="/tmp", prefix="a2atmux_") as tmpdir:
            tmp = Path(tmpdir)
            home = tmp / "home"
            levels = tmp / "ade-levels"
            levels.mkdir(mode=0o700)
            (levels / "alpha").write_text("LOOPKIT_LEVEL=L1\nLOOPKIT_PARENT=boss\n", encoding="utf-8")
            tmux_sock = tmp / "tmux.sock"

            srv = registry.PeerSocketServer(
                home=home,
                tmux_socket=str(tmux_sock),
                level_dirs=[str(levels)],
            )
            srv.start()
            try:
                subprocess.run(
                    ["tmux", "-S", str(tmux_sock), "new-session", "-d", "-s", "alpha", "sleep 30"],
                    check=True,
                    timeout=10.0,
                )
                pane_id = subprocess.check_output(
                    ["tmux", "-S", str(tmux_sock), "display-message", "-p", "-t", "alpha", "#{pane_id}"],
                    text=True,
                    timeout=5.0,
                ).strip()
                out_file = tmp / "client_out.json"
                client_script = tmp / "client.py"
                h = hashlib.sha256(b"hello alpha").hexdigest()
                client_script.write_text(
                    "import hashlib, json, os, socket, sys\n"
                    "from pathlib import Path\n"
                    "sock_path, out_path, sha = sys.argv[1], sys.argv[2], sys.argv[3]\n"
                    "def rpc(payload):\n"
                    "    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:\n"
                    "        s.settimeout(5.0)\n"
                    "        s.connect(sock_path)\n"
                    "        s.sendall((json.dumps(payload) + '\\n').encode('utf-8'))\n"
                    "        buf = bytearray()\n"
                    "        while b'\\n' not in buf:\n"
                    "            p = s.recv(4096)\n"
                    "            if not p: break\n"
                    "            buf.extend(p)\n"
                    "    return json.loads(buf.decode('utf-8').strip())\n"
                    "res = {'reg': rpc({'action': 'register'})}\n"
                    "res['list'] = rpc({'action': 'list'})\n"
                    "res['stamp'] = rpc({'action': 'stamp', 'to': 'alpha', 'sha256': sha})\n"
                    "res['verify'] = rpc({'action': 'verify', 'sha256': sha, 'sender_pid': res['reg']['card']['pid']})\n"
                    "Path(out_path).write_text(json.dumps(res), encoding='utf-8')\n",
                    encoding="utf-8",
                )
                subprocess.run(
                    [
                        "tmux",
                        "-S",
                        str(tmux_sock),
                        "respawn-pane",
                        "-k",
                        "-t",
                        pane_id,
                        f"{sys.executable} {client_script} {srv.socket_path} {out_file} {h}",
                    ],
                    check=True,
                    timeout=10.0,
                )
                deadline = time.monotonic() + 10.0
                while not out_file.exists() and time.monotonic() < deadline:
                    time.sleep(0.05)
                self.assertTrue(out_file.exists(), "tmux pane client did not finish")
                data = json.loads(out_file.read_text(encoding="utf-8"))
                self.assertTrue(data["reg"]["ok"], data["reg"])
                self.assertEqual(data["reg"]["card"]["name"], "alpha")
                self.assertEqual(data["reg"]["card"]["level"], "L1")
                self.assertEqual(data["reg"]["card"]["parent"], "boss")
                self.assertEqual(data["reg"]["card"]["pane_id"], pane_id)
                self.assertTrue(data["list"]["ok"])
                self.assertTrue(data["stamp"]["ok"])
                self.assertEqual(data["verify"]["mark"], "not_above")
            finally:
                subprocess.run(
                    ["tmux", "-S", str(tmux_sock), "kill-server"],
                    check=False,
                    capture_output=True,
                    timeout=5.0,
                )
                srv.close()


@unittest.skipUnless(HAS_SERVER_DEPS, "a2a-sdk and uvicorn not installed")
class ServerServeIntegrationTests(unittest.TestCase):
    def test_serve_runs_peer_socket_and_blocks_second_daemon_without_clobbering_token(self) -> None:
        import uvicorn  # pyright: ignore[reportMissingImports]
        from a2a_daemon import server as a2a_server

        with tempfile.TemporaryDirectory(dir="/tmp", prefix="a2asrv_") as tmpdir:
            tmp = Path(tmpdir)
            home = tmp / "home"
            probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            probe.bind(("127.0.0.1", 0))
            port1 = probe.getsockname()[1]
            probe.close()

            probe2 = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            probe2.bind(("127.0.0.1", 0))
            port2 = probe2.getsockname()[1]
            probe2.close()

            servers: list[object] = []
            orig_server_cls = uvicorn.Server

            class _CaptureServer(orig_server_cls):  # type: ignore[misc]
                def __init__(self, config: object) -> None:
                    super().__init__(config)  # type: ignore[arg-type]
                    servers.append(self)

            err_box: list[BaseException] = []
            orig_cls = uvicorn.Server
            uvicorn.Server = _CaptureServer  # type: ignore[assignment]
            try:
                def _run() -> None:
                    try:
                        a2a_server.serve(home=home, port=port1)
                    except BaseException as exc:
                        err_box.append(exc)

                t = threading.Thread(target=_run, daemon=True)
                t.start()
                deadline = time.monotonic() + 10.0
                while (not servers or not getattr(servers[0], "started", False)) and time.monotonic() < deadline:
                    self.assertEqual(err_box, [])
                    time.sleep(0.02)
                self.assertTrue(servers and getattr(servers[0], "started", False))

                sock_path = home / "peer.sock"
                self.assertTrue(sock_path.exists())
                self.assertEqual(stat.S_IMODE(os.lstat(sock_path).st_mode), 0o600)
                token_before = (home / "token").read_text(encoding="utf-8")

                # Peer socket answers (unverified since tmux_socket was not set)
                resp = _unix_rpc(sock_path, {"action": "list"})
                self.assertFalse(resp["ok"])
                self.assertEqual(resp["reason"], "unverified")

                # Second daemon on the same home refuses and preserves token
                with self.assertRaises(RuntimeError):
                    a2a_server.serve(home=home, port=port2)
                self.assertEqual((home / "token").read_text(encoding="utf-8"), token_before)
            finally:
                uvicorn.Server = orig_cls  # type: ignore[assignment]
                if servers:
                    setattr(servers[0], "should_exit", True)
                t.join(timeout=5.0)

            self.assertEqual(err_box, [])
            self.assertFalse((home / "peer.sock").exists())


class EffectiveMarkTests(unittest.TestCase):
    """The mark a client prints, and the hive agreement computed from it, for sender cards of every shape."""

    @staticmethod
    def _card(name: object, level: object, pid: object = 7) -> dict[str, object]:
        return {"name": name, "level": level, "pid": pid}

    def test_unknown_unless_name_level_pid_and_a_real_mark_are_all_valid(self) -> None:
        eff = registry._effective_mark
        self.assertEqual(eff("above", self._card("boss", "L0"), 7), "above")
        self.assertEqual(eff("not_above", self._card("boss", "L3"), 7), "not_above")
        for mark, card, pid in (
            ("above", self._card("boss", None), 7), ("above", self._card("boss", "L4"), 7), ("above", self._card("boss", "l0"), 7),
            ("above", self._card("   ", "L0"), 7), ("above", self._card(".", "L0"), 7), ("above", self._card("..", "L0"), 7),
            ("above", self._card("a/b", "L0"), 7), ("above", self._card(None, "L0"), 7),
            ("above", self._card("boss", "L0", pid=8), 7), ("above", self._card("boss", "L0", pid=True), 1),
            ("above", self._card("boss", "L0", pid=1), True), ("above", self._card("boss", "L0", pid=7), 7.0),
            ("above", self._card("boss", "L0", pid="7"), 7),("above", self._card("boss", "L0", pid=None), None),
            ("unknown", self._card("boss", "L0"), 7), ("maybe", self._card("boss", "L0"), 7), ("above", None, 7),
        ):
            self.assertEqual(eff(mark, card, pid), "unknown", (mark, card, pid))  # type: ignore[arg-type]

    def test_agree_needs_the_name_only_when_the_effective_mark_is_known(self) -> None:
        def fields(claim: object, mark: str, card: dict[str, object] | None, pid: object = 7) -> dict[str, object]:
            return registry._hive_audit_fields({"hive": claim, "sender_pid": pid}, mark, card)

        boss = self._card("boss", "L0")
        got = fields({"mark": "above", "sender": "boss"}, "above", boss)  # a levelled sender with a valid name
        self.assertEqual((got["daemon_mark"], got["agree"]), ("above", True))
        for card in (self._card("boss", None), self._card("   ", "L0"), self._card(".", "L0"), self._card("boss", "L4")):
            # unknown to the client: the old hive must claim unknown with no sender; the card's name must not leak into the comparison
            got = fields({"mark": "unknown", "sender": None}, "not_above", card)
            self.assertEqual((got["daemon_mark"], got["agree"]), ("unknown", True), card)
            got = fields({"mark": "not_above", "sender": "boss"}, "not_above", card)
            self.assertEqual((got["daemon_mark"], got["agree"]), ("unknown", False), card)
        got = fields({"mark": "unknown", "sender": "boss"}, "unknown", boss)
        self.assertEqual((got["daemon_mark"], got["agree"]), ("unknown", False))
        # the asked pid, not the card's own, decides: a different pid and a bool pid are both unknown
        for card, pid in ((self._card("boss", "L0", pid=8), 7), (self._card("boss", "L0", pid=1), True)):
            got = fields({"mark": "above", "sender": "boss"}, "above", card, pid=pid)
            self.assertEqual((got["daemon_mark"], got["agree"]), ("unknown", False), (card, pid))


if __name__ == "__main__":
    unittest.main()
