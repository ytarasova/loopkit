"""Unix domain socket session registry and sender verification for the local A2A daemon."""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone
import errno
import fcntl
import json
import logging
import os
from pathlib import Path
import re
import select
import socket
import stat
import threading
import time
from typing import Any

from a2a_daemon import peer

PEER_SOCKET_NAME = "peer.sock"
PEER_LOCK_NAME = "peer.lock"
MAX_REQUEST_BYTES = 65536
READ_TIMEOUT_SECONDS = 5.0
STAMP_TTL_SECONDS = 600.0
MAX_STAMPS = 1024
MAX_WORKERS = 16
MAX_ANCESTOR_HOPS = 16
VALID_ACTIONS = frozenset({"register", "list", "stamp", "verify"})
SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")

logger = logging.getLogger("a2a_daemon.registry")
_PROCESS_STATE_LOCK = threading.Lock()


class _RequestRefusal(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class MessageStamp:
    """In-memory sender stamp for a native message SHA-256."""

    sender_card: dict[str, Any]
    recipient: str
    sha256: str
    created_at: float
    created_mono: float
    sender_start_time: int = 0


def _level_number(level: Any) -> int | None:
    return int(level[1:]) if isinstance(level, str) and peer.LEVEL_RE.fullmatch(level) else None


def session_card(session: peer.RegisteredSession) -> dict[str, Any]:
    """Build the public session card dict from a verified RegisteredSession."""
    return {
        "session_id": session.session_id,
        "name": session.name,
        "level": session.level,
        "parent": session.parent,
        "pid": session.session_pid,
        "pane_id": session.pane_id,
        "registered_at": session.registered_at,
    }


def _resolve_home_path(home: str | Path) -> Path:
    expanded = os.path.expanduser(str(home))
    abs_path = os.path.abspath(expanded)
    parent = os.path.realpath(os.path.dirname(abs_path))
    return Path(parent) / os.path.basename(abs_path)


def _open_secure_dir(path: Path) -> tuple[int, Path]:
    """Create path mode 0700 if missing and return (pinned dir_fd, realpath)."""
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
            raise RuntimeError(f"secure directory check failed for {path}: not a directory")
        if st.st_uid != os.getuid():
            raise RuntimeError(f"secure directory check failed for {path}: unexpected owner")
        if stat.S_IMODE(st.st_mode) != 0o700:
            raise RuntimeError(f"secure directory check failed for {path}: mode must be 0700")
    except BaseException:
        os.close(fd)
        raise
    return fd, Path(os.path.realpath(path))


def _write_all(fd: int, data: bytes) -> None:
    view = memoryview(data)
    while view:
        written = os.write(fd, view)
        if written <= 0:
            raise OSError("short write returned 0 bytes")
        view = view[written:]


class _PeerAuditWriter:
    """Append-only 0600 JSONL audit writer for standalone PeerSocketServer use."""

    def __init__(self, path: Path) -> None:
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

    def write_peer_event(self, record: Mapping[str, Any]) -> None:
        payload: dict[str, Any] = {"time": datetime.now(timezone.utc).isoformat(), **record}
        line = (json.dumps(payload, separators=(",", ":")) + "\n").encode("utf-8")
        with self._lock:
            if self._fd >= 0:
                _write_all(self._fd, line)

    def close(self) -> None:
        with self._lock:
            if self._fd >= 0:
                os.close(self._fd)
                self._fd = -1


def _connect_in_dir(sock: socket.socket, sock_path: Path, dir_fd: int) -> None:
    raw = os.fsencode(sock_path)
    if len(raw) < 100:
        sock.connect(os.fspath(sock_path))
        return
    with _PROCESS_STATE_LOCK:
        orig_cwd = os.open(".", os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fchdir(dir_fd)
            sock.connect(sock_path.name)
        finally:
            os.fchdir(orig_cwd)
            os.close(orig_cwd)


def _bind_in_dir(sock: socket.socket, sock_path: Path, dir_fd: int) -> None:
    raw = os.fsencode(sock_path)
    with _PROCESS_STATE_LOCK:
        old_umask = os.umask(0o177)
        try:
            if len(raw) < 100:
                sock.bind(os.fspath(sock_path))
                return
            orig_cwd = os.open(".", os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
            try:
                os.fchdir(dir_fd)
                sock.bind(sock_path.name)
            finally:
                os.fchdir(orig_cwd)
                os.close(orig_cwd)
        finally:
            os.umask(old_umask)


class SessionRegistry:
    """Thread-safe session registry and message stamp verifier backed by peer.PeerRegistry."""

    def __init__(
        self,
        *,
        tmux_socket: str | None = None,
        tmux_lookup: Callable[[], peer.TmuxSnapshot] | None = None,
        snapshot_fn: Callable[[], Mapping[int, peer.ProcInfo]] | None = None,
        level_dirs: Sequence[str] | None = None,
        clock: Callable[[], float] = time.monotonic,
        stamp_ttl: float = STAMP_TTL_SECONDS,
        max_stamps: int = MAX_STAMPS,
    ) -> None:
        raw_sock = tmux_socket if tmux_socket is not None else os.environ.get("LOOPKIT_A2A_TMUX_SOCKET")
        cleaned_sock = raw_sock.strip() if isinstance(raw_sock, str) else ""
        if cleaned_sock:
            self._peer_registry: peer.PeerRegistry | None = peer.PeerRegistry(
                tmux_socket=cleaned_sock,
                tmux_lookup=tmux_lookup,
                snapshot_fn=snapshot_fn,
                level_dirs=level_dirs,
            )
        else:
            self._peer_registry = None
        self._clock = clock
        self._stamp_ttl = stamp_ttl
        self._max_stamps = max_stamps
        self._stamps: OrderedDict[tuple[str, str], MessageStamp] = OrderedDict()
        self._lock = threading.Lock()

    @property
    def is_verified_mode(self) -> bool:
        return self._peer_registry is not None

    def _require_registry(self) -> peer.PeerRegistry:
        if self._peer_registry is None:
            raise peer.PeerIdentityError("unverified", "tmux socket is not configured")
        return self._peer_registry

    def _prune_stamps_locked(self, now_mono: float) -> None:
        expired_keys = [
            key
            for key, stamp in self._stamps.items()
            if (now_mono - stamp.created_mono) >= self._stamp_ttl
        ]
        for key in expired_keys:
            del self._stamps[key]

    @staticmethod
    def _validate_sha256(value: Any) -> str:
        if not isinstance(value, str) or not SHA256_RE.fullmatch(value):
            raise _RequestRefusal("invalid_sha256")
        return value.lower()

    @staticmethod
    def _validate_recipient(value: Any) -> str:
        if not isinstance(value, str) or not peer.SESSION_NAME_RE.fullmatch(value) or value in (".", ".."):
            raise _RequestRefusal("invalid_recipient")
        return value

    def register(self, cred: peer.PeerCred) -> dict[str, Any]:
        reg = self._require_registry()
        session, _chain = reg.register(cred)
        return session_card(session)

    def list_sessions(self) -> list[dict[str, Any]]:
        reg = self._require_registry()
        sessions = reg.list_sessions()
        ordered = sorted(sessions, key=lambda s: (s.level or "", s.name or "", s.session_id))
        return [session_card(s) for s in ordered]

    def stamp(self, cred: peer.PeerCred, *, to: Any, sha256: Any) -> MessageStamp:
        reg = self._require_registry()
        verified = reg.identify(cred)
        recipient = self._validate_recipient(to)
        norm_sha = self._validate_sha256(sha256)
        now_mono = self._clock()
        entry = MessageStamp(
            sender_card=session_card(verified.session),
            recipient=recipient,
            sha256=norm_sha,
            created_at=time.time(),
            created_mono=now_mono,
            sender_start_time=verified.session.session_start_time,
        )
        key = (recipient, norm_sha)
        with self._lock:
            self._prune_stamps_locked(now_mono)
            first = self._stamps.get(key)
            if first is not None and (
                first.sender_card["session_id"] != entry.sender_card["session_id"]
                or first.sender_card["pid"] != entry.sender_card["pid"]
                or first.sender_start_time != entry.sender_start_time
            ):
                raise _RequestRefusal("stamp_conflict")
            self._stamps[key] = entry
            self._stamps.move_to_end(key)
            while len(self._stamps) > self._max_stamps:
                self._stamps.popitem(last=False)
        return entry

    def verify(
        self,
        cred: peer.PeerCred,
        *,
        sha256: Any,
    ) -> tuple[str, dict[str, Any] | None, dict[str, Any], str]:
        reg = self._require_registry()
        verified = reg.identify(cred)
        norm_sha = self._validate_sha256(sha256)
        receiver_card = session_card(verified.session)
        receiver_name = receiver_card["name"]
        now_mono = self._clock()

        with self._lock:
            self._prune_stamps_locked(now_mono)
            stamp = self._stamps.get((receiver_name, norm_sha)) if isinstance(receiver_name, str) else None

        if stamp is None:
            return ("unknown", None, receiver_card, norm_sha)

        sender_card = stamp.sender_card
        live = next((s for s in reg.list_sessions() if s.session_id == sender_card["session_id"]), None)
        if (
            live is None
            or live.session_pid != sender_card["pid"]
            or live.session_start_time != stamp.sender_start_time
        ):
            return ("unknown", None, receiver_card, norm_sha)
        mark = self._compute_mark(reg, sender_card, receiver_card)
        return (mark, sender_card, receiver_card, norm_sha)

    @staticmethod
    def _compute_mark(
        reg: peer.PeerRegistry,
        sender_card: dict[str, Any],
        receiver_card: dict[str, Any],
    ) -> str:
        sender_name = sender_card.get("name")
        sender_level = _level_number(sender_card.get("level"))
        receiver_name = receiver_card.get("name")
        receiver_level = _level_number(receiver_card.get("level"))
        if (
            not isinstance(sender_name, str)
            or sender_level is None
            or not isinstance(receiver_name, str)
            or receiver_level is None
        ):
            return "not_above"
        if sender_name == receiver_name or sender_level >= receiver_level:
            return "not_above"

        live_by_name = {s.name: s for s in reg.list_sessions() if s.name is not None}
        cur: str | None = receiver_card.get("parent")
        seen: set[str] = {receiver_name}
        for _ in range(MAX_ANCESTOR_HOPS):
            if not cur or cur in seen:
                break
            seen.add(cur)
            if cur == sender_name:
                return "above"
            live_parent = live_by_name.get(cur)
            if live_parent is not None:
                cur = live_parent.parent
            else:
                rec = peer.resolve_level_record(cur, reg.level_dirs)
                cur = rec.parent if rec is not None else None
        return "not_above"


class PeerSocketServer:
    """Bounded threaded Unix socket server for `<home>/peer.sock`."""

    def __init__(
        self,
        *,
        home: str | Path,
        tmux_socket: str | None = None,
        audit: Any = None,
        defer_audit: bool = False,
        tmux_lookup: Callable[[], peer.TmuxSnapshot] | None = None,
        snapshot_fn: Callable[[], Mapping[int, peer.ProcInfo]] | None = None,
        level_dirs: Sequence[str] | None = None,
        peer_cred_fn: Callable[[socket.socket], peer.PeerCred] | None = None,
        clock: Callable[[], float] = time.monotonic,
        stamp_ttl: float = STAMP_TTL_SECONDS,
        max_stamps: int = MAX_STAMPS,
        max_workers: int = MAX_WORKERS,
        read_timeout: float = READ_TIMEOUT_SECONDS,
    ) -> None:
        self._peer_cred_fn = peer_cred_fn or peer.get_peer_cred
        self._max_workers = max_workers
        self._read_timeout = read_timeout
        self._stop_event = threading.Event()
        self._closed = False
        self._warned_unverified = False
        self._lock_fd: int = -1
        self._listen_sock: socket.socket | None = None
        self._socket_id: tuple[int, int] | None = None
        self._executor: ThreadPoolExecutor | None = None
        self._accept_thread: threading.Thread | None = None
        self._inflight = threading.BoundedSemaphore(max_workers * 2)

        dir_fd, resolved_home = _open_secure_dir(_resolve_home_path(home))
        self.home = resolved_home
        self.socket_path = resolved_home / PEER_SOCKET_NAME

        try:
            self._acquire_lock(dir_fd)
            self._remove_stale_socket(dir_fd)
            self._listen_sock = self._bind_socket(dir_fd)
        except BaseException:
            self._cleanup_startup()
            raise
        finally:
            os.close(dir_fd)

        self.registry = SessionRegistry(
            tmux_socket=tmux_socket,
            tmux_lookup=tmux_lookup,
            snapshot_fn=snapshot_fn,
            level_dirs=level_dirs,
            clock=clock,
            stamp_ttl=stamp_ttl,
            max_stamps=max_stamps,
        )
        if audit is not None:
            self._audit: Any = audit
            self._owns_audit = False
        elif defer_audit:
            self._audit = None
            self._owns_audit = False
        else:
            try:
                self._audit = _PeerAuditWriter(self.home / "audit.jsonl")
                self._owns_audit = True
            except BaseException:
                self._cleanup_startup()
                raise

    def _acquire_lock(self, dir_fd: int) -> None:
        flags = os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(PEER_LOCK_NAME, flags, 0o600, dir_fd=dir_fd)
        try:
            st = os.fstat(fd)
            if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or stat.S_IMODE(st.st_mode) != 0o600:
                raise RuntimeError("peer.lock must be a 0600 regular file owned by daemon user")
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as exc:
                raise RuntimeError("another daemon is already running on this home") from exc
        except BaseException:
            os.close(fd)
            raise
        self._lock_fd = fd

    def _remove_stale_socket(self, dir_fd: int) -> None:
        try:
            st_before = os.lstat(PEER_SOCKET_NAME, dir_fd=dir_fd)
        except FileNotFoundError:
            return
        if not stat.S_ISSOCK(st_before.st_mode) or st_before.st_uid != os.geteuid():
            raise RuntimeError("existing peer.sock is not a socket owned by daemon user")

        probe = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        probe.settimeout(1.0)
        try:
            _connect_in_dir(probe, self.socket_path, dir_fd)
        except OSError as exc:
            if exc.errno != errno.ECONNREFUSED:
                raise RuntimeError(f"cannot verify stale peer.sock: {exc}") from exc
        else:
            raise RuntimeError("peer.sock is already active")
        finally:
            probe.close()

        try:
            st_after = os.lstat(PEER_SOCKET_NAME, dir_fd=dir_fd)
        except FileNotFoundError:
            return
        if (
            (st_after.st_dev, st_after.st_ino) != (st_before.st_dev, st_before.st_ino)
            or not stat.S_ISSOCK(st_after.st_mode)
            or st_after.st_uid != os.geteuid()
        ):
            raise RuntimeError("peer.sock changed during stale socket check")
        os.unlink(PEER_SOCKET_NAME, dir_fd=dir_fd)

    def _bind_socket(self, dir_fd: int) -> socket.socket:
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            _bind_in_dir(sock, self.socket_path, dir_fd)
            st_bound = os.lstat(PEER_SOCKET_NAME, dir_fd=dir_fd)
            if (
                not stat.S_ISSOCK(st_bound.st_mode)
                or st_bound.st_uid != os.geteuid()
                or stat.S_IMODE(st_bound.st_mode) != 0o600
            ):
                raise RuntimeError("bound peer.sock has invalid permissions or ownership")
            self._socket_id = (st_bound.st_dev, st_bound.st_ino)
            sock.listen(64)
            sock.setblocking(False)
        except BaseException:
            sock.close()
            raise
        return sock

    def _cleanup_startup(self) -> None:
        if self._listen_sock is not None:
            self._listen_sock.close()
            self._listen_sock = None
        self._unlink_own_socket()
        if self._lock_fd >= 0:
            os.close(self._lock_fd)
            self._lock_fd = -1

    def _unlink_own_socket(self) -> None:
        if self._socket_id is None:
            return
        try:
            st = os.lstat(self.socket_path)
            if (st.st_dev, st.st_ino) == self._socket_id and stat.S_ISSOCK(st.st_mode):
                os.unlink(self.socket_path)
        except OSError:
            pass
        self._socket_id = None

    def set_audit(self, audit: Any) -> None:
        self._audit = audit
        self._owns_audit = False

    def start(self) -> None:
        if self._accept_thread is not None:
            return
        if not self.registry.is_verified_mode and not self._warned_unverified:
            logger.warning("LOOPKIT_A2A_TMUX_SOCKET is unset; peer registry answers unverified to all requests")
            self._warned_unverified = True
        self._executor = ThreadPoolExecutor(max_workers=self._max_workers, thread_name_prefix="a2a-peer")
        self._accept_thread = threading.Thread(
            target=self._accept_loop,
            name="a2a-peer-accept",
            daemon=True,
        )
        self._accept_thread.start()

    def _accept_loop(self) -> None:
        sock = self._listen_sock
        if sock is None:
            return
        while not self._stop_event.is_set():
            try:
                readable, _, _ = select.select([sock], [], [], 0.1)
            except (OSError, ValueError):
                break
            if not readable:
                continue
            try:
                conn, _addr = sock.accept()
            except OSError:
                if self._stop_event.is_set():
                    break
                continue
            if not self._inflight.acquire(blocking=False):
                self._reject_busy(conn)
                continue
            executor = self._executor
            if executor is None or self._stop_event.is_set():
                self._inflight.release()
                conn.close()
                break
            try:
                executor.submit(self._handle_connection, conn)
            except RuntimeError:
                self._inflight.release()
                conn.close()
                break

    def _reject_busy(self, conn: socket.socket) -> None:
        try:
            self._audit_event({"event": "refusal", "outcome": "refused", "action": None, "reason": "server_busy", "peer_pid": None})
            self._send_json(conn, {"ok": False, "reason": "server_busy", "peer_pid": None})
        finally:
            conn.close()

    def _audit_event(self, record: Mapping[str, Any]) -> None:
        if self._audit is not None:
            self._audit.write_peer_event(record)

    @staticmethod
    def _send_json(conn: socket.socket, payload: Mapping[str, Any]) -> None:
        try:
            conn.settimeout(2.0)
            conn.sendall((json.dumps(payload, separators=(",", ":")) + "\n").encode("utf-8"))
        except OSError:
            pass

    def _read_request_line(self, conn: socket.socket) -> bytes:
        deadline = time.monotonic() + self._read_timeout
        buf = bytearray()
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise _RequestRefusal("read_timeout")
            readable, _, _ = select.select([conn], [], [], remaining)
            if not readable:
                raise _RequestRefusal("read_timeout")
            chunk = conn.recv(4096)
            if not chunk:
                if not buf:
                    raise _RequestRefusal("empty_request")
                return bytes(buf)
            nl = chunk.find(b"\n")
            if nl != -1:
                if len(buf) + nl > MAX_REQUEST_BYTES:
                    raise _RequestRefusal("request_too_large")
                buf.extend(chunk[:nl])
                return bytes(buf)
            buf.extend(chunk)
            if len(buf) > MAX_REQUEST_BYTES:
                raise _RequestRefusal("request_too_large")

    def _handle_connection(self, conn: socket.socket) -> None:
        peer_pid: int | None = None
        safe_action: str | None = None
        try:
            cred = self._peer_cred_fn(conn)
            peer_pid = cred.pid
            raw_line = self._read_request_line(conn)
            try:
                req = json.loads(raw_line.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise _RequestRefusal("invalid_json") from exc
            if not isinstance(req, dict):
                raise _RequestRefusal("invalid_request")
            action = req.get("action")
            if not isinstance(action, str) or action not in VALID_ACTIONS:
                raise _RequestRefusal("unknown_action")
            safe_action = action

            if action == "register":
                card = self.registry.register(cred)
                self._audit_event({
                    "event": "register",
                    "outcome": "ok",
                    "peer_pid": peer_pid,
                    "session_id": card["session_id"],
                    "name": card["name"],
                    "level": card["level"],
                    "parent": card["parent"],
                    "pane_id": card["pane_id"],
                })
                self._send_json(conn, {"ok": True, "card": card})
            elif action == "list":
                cards = self.registry.list_sessions()
                self._audit_event({
                    "event": "list",
                    "outcome": "ok",
                    "peer_pid": peer_pid,
                    "count": len(cards),
                })
                self._send_json(conn, {"ok": True, "sessions": cards})
            elif action == "stamp":
                stamp = self.registry.stamp(cred, to=req.get("to"), sha256=req.get("sha256"))
                self._audit_event({
                    "event": "stamp",
                    "outcome": "ok",
                    "peer_pid": peer_pid,
                    "sender_session_id": stamp.sender_card["session_id"],
                    "sender_name": stamp.sender_card["name"],
                    "to": stamp.recipient,
                    "sha256": stamp.sha256,
                })
                self._send_json(conn, {
                    "ok": True,
                    "to": stamp.recipient,
                    "sha256": stamp.sha256,
                    "sender": stamp.sender_card,
                    "created_at": stamp.created_at,
                })
            elif action == "verify":
                mark, sender_card, receiver_card, norm_sha = self.registry.verify(
                    cred,
                    sha256=req.get("sha256"),
                )
                self._audit_event({
                    "event": "verify",
                    "outcome": "ok",
                    "peer_pid": peer_pid,
                    "receiver_session_id": receiver_card["session_id"],
                    "receiver_name": receiver_card["name"],
                    "sha256": norm_sha,
                    "mark": mark,
                    "sender_session_id": sender_card["session_id"] if sender_card else None,
                    "sender_name": sender_card["name"] if sender_card else None,
                })
                self._send_json(conn, {"ok": True, "mark": mark, "sender": sender_card})
        except peer.PeerIdentityError as exc:
            self._audit_event({
                "event": "refusal",
                "outcome": "refused",
                "action": safe_action,
                "reason": exc.reason,
                "peer_pid": peer_pid,
            })
            self._send_json(conn, {"ok": False, "reason": exc.reason, "peer_pid": peer_pid})
        except _RequestRefusal as exc:
            self._audit_event({
                "event": "refusal",
                "outcome": "refused",
                "action": safe_action,
                "reason": exc.reason,
                "peer_pid": peer_pid,
            })
            self._send_json(conn, {"ok": False, "reason": exc.reason, "peer_pid": peer_pid})
        except Exception:
            self._audit_event({
                "event": "refusal",
                "outcome": "refused",
                "action": safe_action,
                "reason": "internal_error",
                "peer_pid": peer_pid,
            })
            self._send_json(conn, {"ok": False, "reason": "internal_error", "peer_pid": peer_pid})
        finally:
            self._inflight.release()
            conn.close()

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._stop_event.set()
        if self._accept_thread is not None:
            self._accept_thread.join(timeout=2.0)
            self._accept_thread = None
        if self._executor is not None:
            self._executor.shutdown(wait=True)
            self._executor = None
        if self._listen_sock is not None:
            self._listen_sock.close()
            self._listen_sock = None
        self._unlink_own_socket()
        if self._lock_fd >= 0:
            os.close(self._lock_fd)
            self._lock_fd = -1
        if self._owns_audit and self._audit is not None:
            self._audit.close()
            self._audit = None
