"""Kernel-backed Unix domain socket caller identity core for the local A2A daemon.

Session IDs are minted by the daemon or resolved from host-owned loopkit level
records, never taken from caller messages. Callers are authenticated via kernel
peer credentials, a single process snapshot, and an explicit canonicalized tmux
socket whose live server PID must sit in the caller's ancestry.

Limitation: an in-process subagent inside one Claude process shares its parent's
PID and spawns commands directly under that process, so it cannot be told from
its parent by PID ancestry alone; pair this with a hook guard or secret.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
import ctypes, errno, os, re, secrets, socket, stat, struct, subprocess, sys, threading, time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

SOL_LOCAL, LOCAL_PEERTOKEN = 0, 0x006
SO_PEERCRED, SO_PEERPIDFD = getattr(socket, "SO_PEERCRED", 17), getattr(socket, "SO_PEERPIDFD", None)
MAX_ANCESTRY_DEPTH, SUBPROCESS_TIMEOUT = 64, 5.0
_TOKEN_SPLIT_RE = re.compile(r"[\s/\\=:'\"`;()]+")
CLAUDE_BIN_RE = re.compile(r"^claude(?:-code|[-.]\d[\w.-]*|\.(?:m?js|cjs|py|sh|exe))?$")
AGY_BIN_RE = re.compile(r"^(?:agy|agy-run|antigravity)(?:[-.]\d[\w.-]*|\.(?:m?js|cjs|py|sh|exe|app))?$")
SESSION_NAME_RE = re.compile(r"^[A-Za-z0-9 '._-]{1,64}$", re.ASCII)
LEVEL_RE = re.compile(r"^L[0-3]$")
PS_LINE_RE = re.compile(r"^\s*(\d+)\s+(\d+)\s+(-?\d+)\s+(\S+)\s+([A-Z][a-z]{2}\s+[A-Z][a-z]{2}\s+\d{1,2}\s+\d{2}:\d{2}:\d{2}\s+\d{4})\s+(.*)$")
_LIBPROC = ctypes.CDLL("/usr/lib/libSystem.B.dylib") if sys.platform == "darwin" else None

@dataclass(frozen=True)
class PeerCred:
    pid: int
    uid: int
    pidversion: int | None = None

@dataclass(frozen=True)
class ProcInfo:
    pid: int
    ppid: int
    uid: int
    start_time: int
    command: str
    agent: str | None
    exe_path: str | None = None
    pidversion: int | None = None

@dataclass(frozen=True)
class TmuxPane:
    pane_id: str
    pane_pid: int
    session_name: str

@dataclass(frozen=True)
class TmuxSnapshot:
    socket_path: str
    server_pid: int
    panes: Mapping[int, TmuxPane]

@dataclass(frozen=True)
class LevelRecord:
    name: str
    level: str
    parent: str | None = None

@dataclass(frozen=True)
class RegisteredSession:
    session_id: str
    session_pid: int
    session_start_time: int
    session_pidversion: int | None
    session_command: str
    pane_id: str
    pane_pid: int
    pane_start_time: int
    pane_pidversion: int | None
    tmux_socket: str
    registered_at: float
    registered_mono: float = 0.0
    name: str | None = None
    level: str | None = None
    parent: str | None = None

@dataclass(frozen=True)
class VerifiedCaller:
    session: RegisteredSession
    peer_pid: int
    chain: tuple[ProcInfo, ...]

class PeerIdentityError(Exception):
    """Raised when a socket peer cannot be bound to a valid registered session."""
    def __init__(self, reason: str, detail: str) -> None:
        super().__init__(detail)
        self.reason, self.detail = reason, detail

def _read_exe_path(pid: int) -> str | None:
    if pid > 0 and _LIBPROC is not None:
        buf = ctypes.create_string_buffer(4096)
        return buf.value.decode("utf-8", errors="replace") if _LIBPROC.proc_pidpath(pid, buf, len(buf)) > 0 else None
    try:
        return os.readlink(f"/proc/{pid}/exe").removesuffix(" (deleted)") if pid > 0 and sys.platform.startswith("linux") else None
    except OSError:
        return None

def _read_pidversion(pid: int) -> int | None:
    if pid > 0 and _LIBPROC is not None:
        buf = ctypes.create_string_buffer(64)
        return struct.unpack_from("16sQQII", buf.raw, 0)[3] if _LIBPROC.proc_pidinfo(pid, 17, 0, buf, len(buf)) >= 40 else None
    try:
        if pid <= 0 or not sys.platform.startswith("linux"):
            return None
        raw = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
        return int(raw[raw.rfind(")") + 2 :].split()[19])
    except (OSError, ValueError, IndexError):
        return None

def get_peer_cred(conn: socket.socket) -> PeerCred:
    """Read and verify peer pid, uid, and generation token directly from the kernel."""
    if sys.platform == "darwin":
        try:
            vals = struct.unpack("5IiII", conn.getsockopt(SOL_LOCAL, LOCAL_PEERTOKEN, struct.calcsize("5IiII")))
        except OSError as exc:
            raise PeerIdentityError("peer_cred_failed", f"LOCAL_PEERTOKEN failed: {exc}") from exc
        uid, pid, pidversion = vals[1], vals[5], vals[7]
    elif sys.platform.startswith("linux"):
        try:
            pid, uid, _gid = struct.unpack("iII", conn.getsockopt(socket.SOL_SOCKET, SO_PEERCRED, struct.calcsize("iII")))
        except OSError as exc:
            raise PeerIdentityError("peer_cred_failed", f"SO_PEERCRED failed: {exc}") from exc
        if SO_PEERPIDFD is not None:
            pidfd: int | None = None
            try:
                (pidfd,) = struct.unpack("i", conn.getsockopt(socket.SOL_SOCKET, SO_PEERPIDFD, struct.calcsize("i")))
                if f"Pid:\t{pid}" not in Path(f"/proc/self/fdinfo/{pidfd}").read_text(encoding="utf-8"):
                    raise PeerIdentityError("pid_gone", "peer pidfd no longer matches pid")
            except OSError:
                pass
            finally:
                if pidfd is not None and pidfd >= 0:
                    os.close(pidfd)
        pidversion = _read_pidversion(pid) if pid > 0 else None
    else:
        raise PeerIdentityError("unsupported_platform", f"unsupported platform: {sys.platform}")
    if pid <= 0:
        raise PeerIdentityError("invalid_peer_pid", f"non-positive peer pid: {pid}")
    if uid != os.geteuid():
        raise PeerIdentityError("uid_mismatch", "peer uid does not match daemon euid")
    return PeerCred(pid=pid, uid=uid, pidversion=pidversion)

def _match_agent(tok: str) -> str | None:
    base = tok.lstrip("-").lower()
    if CLAUDE_BIN_RE.match(base):
        return "claude"
    return "agy" if AGY_BIN_RE.match(base) else None

def classify_agent(command: str, *, exe_path: str | None = None, argv: Sequence[str] | None = None) -> str | None:
    """Fail-closed agent classification across exe_path, argv, and full command line."""
    sources: list[str] = []
    if exe_path:
        sources.append(exe_path)
    if argv is not None:
        sources.extend(argv)
    if command:
        sources.append(command)
    for src in sources:
        for tok in _TOKEN_SPLIT_RE.split(src):
            if tok and (hit := _match_agent(tok)) is not None:
                return hit
    return None

def snapshot_processes(*, timeout: float = SUBPROCESS_TIMEOUT) -> dict[int, ProcInfo]:
    """Capture a single OS process table snapshot via ps -ww."""
    try:
        proc = subprocess.run(["ps", "-ww", "-eo", "pid=,ppid=,uid=,stat=,lstart=,command="], capture_output=True, text=True, check=False, timeout=timeout, env={"LC_ALL": "C", "TZ": "UTC", "PATH": os.environ.get("PATH", "/usr/bin:/bin")})
    except (subprocess.TimeoutExpired, OSError) as exc:
        raise PeerIdentityError("ps_failed", f"ps snapshot failed: {exc}") from exc
    if proc.returncode != 0:
        raise PeerIdentityError("ps_failed", f"ps exited with {proc.returncode}")
    procs: dict[int, ProcInfo] = {}
    for line in proc.stdout.splitlines():
        if not (m := PS_LINE_RE.match(line)) or m.group(4).startswith("Z") or not (cmd := m.group(6).strip()) or "<defunct>" in cmd:
            continue
        start_ts = int(datetime.strptime(" ".join(m.group(5).split()), "%a %b %d %H:%M:%S %Y").replace(tzinfo=timezone.utc).timestamp())
        pid = int(m.group(1))
        procs[pid] = ProcInfo(pid=pid, ppid=int(m.group(2)), uid=int(m.group(3)), start_time=start_ts, command=cmd, agent=classify_agent(cmd))
    return procs

def walk_ancestry(start_pid: int, *, procs: Mapping[int, ProcInfo] | None = None, enrich: bool | None = None, max_depth: int = MAX_ANCESTRY_DEPTH) -> list[ProcInfo]:
    """Walk parent pids upward from start_pid in one snapshot without crossing PID reuse."""
    should_enrich = (procs is None) if enrich is None else enrich
    table = snapshot_processes() if procs is None else procs
    if (first := table.get(start_pid)) is None:
        raise PeerIdentityError("pid_gone", f"peer pid {start_pid} is gone")
    chain, seen, cur = [first], {first.pid}, first
    while cur.ppid > 0 and cur.ppid not in seen and len(chain) < max_depth:
        if (parent := table.get(cur.ppid)) is None or parent.start_time > cur.start_time:
            break
        chain.append(parent)
        seen.add(parent.pid)
        if parent.ppid == parent.pid:
            break
        cur = parent
    if not should_enrich:
        return chain
    def _argv(pid: int) -> list[str] | None:
        try:
            return [b.decode("utf-8", errors="replace") for b in Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\x00") if b] or None if sys.platform.startswith("linux") and pid > 0 else None
        except OSError:
            return None
    return [ProcInfo(pid=p.pid, ppid=p.ppid, uid=p.uid, start_time=p.start_time, command=p.command, agent=classify_agent(p.command, exe_path=(exe := _read_exe_path(p.pid)), argv=_argv(p.pid)), exe_path=exe, pidversion=_read_pidversion(p.pid)) for p in chain]

def canonicalize_tmux_socket(tmux_socket: str) -> str:
    """Resolve an explicit tmux socket path or -L name to a canonical realpath."""
    cleaned = tmux_socket.strip() if isinstance(tmux_socket, str) else ""
    if not cleaned:
        raise ValueError("tmux_socket must be a non-empty string")
    return os.path.realpath(cleaned if "/" in cleaned else os.path.join(os.environ.get("TMUX_TMPDIR") or "/tmp", f"tmux-{os.geteuid()}", cleaned))

def list_tmux_panes(tmux_socket: str, *, timeout: float = SUBPROCESS_TIMEOUT) -> TmuxSnapshot:
    """Query live panes and server PID from an explicit canonicalized tmux socket."""
    canonical = canonicalize_tmux_socket(tmux_socket)
    try:
        proc = subprocess.run(["tmux", "-S", canonical, "list-panes", "-a", "-F", "#{pane_id}\t#{pane_pid}\t#{pane_dead}\t#{pid}\t#{session_name}"], capture_output=True, text=True, check=False, timeout=timeout)
    except (subprocess.TimeoutExpired, OSError) as exc:
        raise PeerIdentityError("tmux_error", f"tmux lookup failed: {exc}") from exc
    if proc.returncode != 0:
        raise PeerIdentityError("tmux_error", "tmux lookup returned non-zero status")
    panes, server_pid = {}, 0
    for line in proc.stdout.splitlines():
        parts = line.rstrip("\n").split("\t", 4)
        if len(parts) != 5 or parts[2] != "0":
            continue
        try:
            pane_pid, server_pid = int(parts[1]), int(parts[3])
        except ValueError:
            continue
        panes[pane_pid] = TmuxPane(pane_id=parts[0], pane_pid=pane_pid, session_name=parts[4])
    if server_pid <= 0:
        raise PeerIdentityError("tmux_error", "tmux returned no live panes or server pid")
    return TmuxSnapshot(socket_path=canonical, server_pid=server_pid, panes=panes)

def resolve_level_record(tmux_session_name: str, level_dirs: Sequence[str] | None = None) -> LevelRecord | None:
    """Resolve a host-owned loopkit level record (name, level, parent) if valid and owned by us."""
    name = tmux_session_name[:-5] if tmux_session_name.endswith("~term") else tmux_session_name
    if not SESSION_NAME_RE.fullmatch(name) or name in (".", ".."):
        return None
    dirs = list(level_dirs) if level_dirs is not None else ([os.path.join(os.environ["ADE_STATE"], "ade-levels")] if os.environ.get("ADE_STATE") else [os.path.join(os.path.expanduser("~/.local/state"), "ade-levels")] + ([os.path.join(os.environ["XDG_STATE_HOME"], "ade-levels")] if os.environ.get("XDG_STATE_HOME") else []))
    for folder in dirs:
        if not folder:
            continue
        try:
            # O_NOFOLLOW only guards the last component: strip trailing slashes so a symlinked dir is not followed
            dfd = os.open(folder.rstrip("/") or "/", os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0))
        except OSError as exc:
            if exc.errno == errno.ENOENT:
                continue
            return None
        try:
            dst = os.fstat(dfd)
            if not stat.S_ISDIR(dst.st_mode) or dst.st_uid != os.geteuid() or dst.st_mode & 0o022:
                return None
            try:
                fd = os.open(name, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOFOLLOW", 0), dir_fd=dfd)
            except OSError as exc:
                if exc.errno in (errno.ENOENT, errno.ENOTDIR):
                    continue
                return None
            try:
                fst = os.fstat(fd)
                if not stat.S_ISREG(fst.st_mode) or fst.st_uid != os.geteuid() or fst.st_mode & 0o022:
                    return None
                raw = os.read(fd, 65536).decode("utf-8", errors="replace")
            except OSError:
                return None
            finally:
                os.close(fd)
        finally:
            os.close(dfd)
        parsed: dict[str, str] = {}
        for line in raw.split("\n"):  # as hooks/level.py level_file: the first of each key counts
            key, eq, val = line.partition("=")
            if eq and key in ("LOOPKIT_LEVEL", "LOOPKIT_PARENT"):
                parsed.setdefault(key, val)
        level_val = parsed.get("LOOPKIT_LEVEL", "")
        if not LEVEL_RE.fullmatch(level_val):
            return None
        raw_parent = parsed.get("LOOPKIT_PARENT", "")
        parent_val = raw_parent if raw_parent and SESSION_NAME_RE.fullmatch(raw_parent) and raw_parent not in (".", "..") else None
        return LevelRecord(name=name, level=level_val, parent=parent_val)
    return None

def resolve_level_session(tmux_session_name: str, level_dirs: Sequence[str] | None = None) -> str | None:
    """Resolve a host-owned loopkit level session name if valid and owned by us."""
    rec = resolve_level_record(tmux_session_name, level_dirs)
    return rec.name if rec is not None else None

class PeerRegistry:
    """Thread-safe registry mapping verified process/pane roots to daemon-owned sessions."""
    def __init__(self, *, tmux_socket: str, tmux_lookup: Callable[[], TmuxSnapshot] | None = None, snapshot_fn: Callable[[], Mapping[int, ProcInfo]] | None = None, level_dirs: Sequence[str] | None = None) -> None:
        self._tmux_socket = canonicalize_tmux_socket(tmux_socket)
        self._tmux_lookup, self._snapshot_fn = tmux_lookup, snapshot_fn
        self._level_dirs = tuple(level_dirs) if level_dirs is not None else None
        self._lock = threading.Lock()
        self._by_pid: dict[int, RegisteredSession] = {}
        self._by_pane: dict[tuple[str, str], RegisteredSession] = {}

    @property
    def level_dirs(self) -> tuple[str, ...] | None:
        return self._level_dirs

    def list_sessions(self) -> tuple[RegisteredSession, ...]:
        """Prune dead registered sessions against a fresh process snapshot and return live ones."""
        snap_at = time.monotonic()
        procs = snapshot_processes() if self._snapshot_fn is None else self._snapshot_fn()
        with self._lock:
            self._prune_dead_locked(procs, snap_at)
            return tuple(self._by_pid.values())

    def is_registered(self, session: RegisteredSession) -> bool:
        """True if this exact session object is still registered (no process snapshot)."""
        with self._lock:
            return self._by_pid.get(session.session_pid) is session

    def _proc_matches(self, proc: ProcInfo | None, pid: int, start: int, pidver: int | None, cmd: str | None = None, *, live_pidver: bool = False) -> bool:
        if proc is None or proc.pid != pid or proc.start_time != start or (cmd is not None and proc.command != cmd):
            return False
        if pidver is not None and proc.pidversion is not None and proc.pidversion != pidver:
            return False
        return not (live_pidver and pidver is not None and self._snapshot_fn is None and _read_pidversion(pid) != pidver)

    def _drop_locked(self, reg: RegisteredSession) -> None:
        if self._by_pid.get(reg.session_pid) is reg:
            del self._by_pid[reg.session_pid]
        pane_key = (reg.tmux_socket, reg.pane_id)
        if self._by_pane.get(pane_key) is reg:
            del self._by_pane[pane_key]

    def _prune_dead_locked(self, procs: Mapping[int, ProcInfo], snap_at: float, *, exclude_pid: int | None = None) -> None:
        for pid, reg in list(self._by_pid.items()):
            if pid == exclude_pid or reg.registered_mono >= snap_at:
                continue
            if not self._proc_matches(procs.get(reg.session_pid), reg.session_pid, reg.session_start_time, reg.session_pidversion, reg.session_command, live_pidver=True) or not self._proc_matches(procs.get(reg.pane_pid), reg.pane_pid, reg.pane_start_time, reg.pane_pidversion, live_pidver=True):
                self._drop_locked(reg)

    def _check_cred_live(self, cred: PeerCred) -> None:
        if cred.pidversion is not None and self._snapshot_fn is None:
            if (live := _read_pidversion(cred.pid)) is None:
                raise PeerIdentityError("pid_gone", f"peer pid {cred.pid} exited")
            if live != cred.pidversion:
                raise PeerIdentityError("pid_reused", "peer pid generation changed")

    def _snapshot_and_walk(self, peer: PeerCred) -> tuple[PeerCred, Mapping[int, ProcInfo], list[ProcInfo], float]:
        if not isinstance(peer, PeerCred):
            raise TypeError(f"peer must be a PeerCred, got {type(peer).__name__}")
        cred = peer
        if cred.pid <= 0:
            raise PeerIdentityError("invalid_peer_pid", "non-positive peer pid")
        if cred.uid != os.geteuid():
            raise PeerIdentityError("uid_mismatch", "peer uid does not match daemon euid")
        snap_at = time.monotonic()
        procs = snapshot_processes() if self._snapshot_fn is None else self._snapshot_fn()
        chain = walk_ancestry(cred.pid, procs=procs, enrich=(self._snapshot_fn is None))
        if chain[0].uid != os.geteuid():
            raise PeerIdentityError("uid_mismatch", "process uid does not match daemon euid")
        if cred.pidversion is not None and chain[0].pidversion is not None and chain[0].pidversion != cred.pidversion:
            raise PeerIdentityError("pid_reused", "peer pid generation changed")
        self._check_cred_live(cred)
        return (cred, procs, chain, snap_at)

    def _lookup_pane(self, chain: Sequence[ProcInfo], *, missing_reason: str) -> tuple[TmuxSnapshot, int, TmuxPane]:
        raw = list_tmux_panes(self._tmux_socket) if self._tmux_lookup is None else self._tmux_lookup()
        snap = TmuxSnapshot(socket_path=canonicalize_tmux_socket(raw.socket_path), server_pid=raw.server_pid, panes=raw.panes)
        if snap.socket_path != self._tmux_socket:
            raise PeerIdentityError("tmux_server_mismatch", "tmux socket mismatch")
        hit = next(((i, snap.panes[p.pid]) for i, p in enumerate(chain) if p.pid in snap.panes), None)
        if hit is None:
            raise PeerIdentityError(missing_reason, "caller has no live tmux pane ancestor")
        if not any(p.pid == snap.server_pid for p in chain[hit[0] + 1 :]):
            raise PeerIdentityError("tmux_server_mismatch", "configured tmux server is not in caller ancestry")
        return (snap, hit[0], hit[1])

    def register(self, peer: PeerCred) -> tuple[RegisteredSession, tuple[ProcInfo, ...]]:
        """Register a session derived solely from peer credentials, ancestry, and tmux."""
        cred, procs, chain, snap_at = self._snapshot_and_walk(peer)
        snap, pane_idx, pane = self._lookup_pane(chain, missing_reason="not_in_tmux_pane")
        in_pane = chain[: pane_idx + 1]
        agent_indices = [i for i, proc in enumerate(in_pane) if proc.agent is not None]
        if len(agent_indices) > 1:
            raise PeerIdentityError("intervening_agent", "nested agent detected between caller and session")
        session_proc, pane_proc = in_pane[agent_indices[0] if agent_indices else pane_idx], chain[pane_idx]
        pane_key = (snap.socket_path, pane.pane_id)
        level_rec = resolve_level_record(pane.session_name, self._level_dirs)
        level_name = level_rec.name if level_rec is not None else None
        self._check_cred_live(cred)
        with self._lock:
            self._prune_dead_locked(procs, snap_at)
            if session_proc.pid in self._by_pid:
                raise PeerIdentityError("duplicate_pid", "process is already registered")
            if pane_key in self._by_pane:
                raise PeerIdentityError("duplicate_pane", "tmux pane is already registered")
            if level_name is not None and any(reg.session_id == level_name for reg in self._by_pid.values()):
                raise PeerIdentityError("duplicate_session", "level session is already registered")
            session = RegisteredSession(session_id=level_name if level_name is not None else f"sess-{secrets.token_hex(8)}", session_pid=session_proc.pid, session_start_time=session_proc.start_time, session_pidversion=session_proc.pidversion, session_command=session_proc.command, pane_id=pane.pane_id, pane_pid=pane.pane_pid, pane_start_time=pane_proc.start_time, pane_pidversion=pane_proc.pidversion, tmux_socket=snap.socket_path, registered_at=time.time(), registered_mono=time.monotonic(), name=level_rec.name if level_rec else None, level=level_rec.level if level_rec else None, parent=level_rec.parent if level_rec else None)
            self._by_pid[session.session_pid] = self._by_pane[pane_key] = session
        return (session, tuple(chain))

    def identify(self, peer: PeerCred) -> VerifiedCaller:
        """Identify a caller strictly from peer credentials, ancestry, and live tmux."""
        cred, procs, chain, snap_at = self._snapshot_and_walk(peer)
        with self._lock:
            reg_hit = next(((i, self._by_pid[p.pid]) for i, p in enumerate(chain) if p.pid in self._by_pid), None)
            if reg_hit is None:
                self._prune_dead_locked(procs, snap_at)
                raise PeerIdentityError("no_registered_ancestor", "no registered session ancestor")
            reg_idx, reg = reg_hit
            self._prune_dead_locked(procs, snap_at, exclude_pid=reg.session_pid)
            if not self._proc_matches(chain[reg_idx], reg.session_pid, reg.session_start_time, reg.session_pidversion, reg.session_command):
                self._drop_locked(reg)
                raise PeerIdentityError("pid_reused", "registered session pid was reused")
        if any(proc.agent is not None for proc in chain[:reg_idx]):
            raise PeerIdentityError("intervening_agent", "intervening agent detected below session")
        snap, pane_idx, pane = self._lookup_pane(chain, missing_reason="pane_mismatch")
        if pane_idx < reg_idx or (snap.socket_path, pane.pane_id) != (reg.tmux_socket, reg.pane_id) or pane.pane_pid != reg.pane_pid:
            raise PeerIdentityError("pane_mismatch", "caller pane does not match registered session pane")
        if not self._proc_matches(chain[pane_idx], reg.pane_pid, reg.pane_start_time, reg.pane_pidversion):
            with self._lock:
                self._drop_locked(reg)
            raise PeerIdentityError("pid_reused", "pane pid was reused")
        self._check_cred_live(cred)
        return VerifiedCaller(session=reg, peer_pid=cred.pid, chain=tuple(chain))
