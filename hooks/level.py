"""loopkit level: which level (L0-L3, or chief/lead/product-engineer/epic/worker normalised to L0/L2/L3) this session is, for the hooks that act only on a level session.

level(cwd) is {"level", "session", "parent"} or None (no level). Reads nothing but env, tmux, ade's level files, git and the master plan; writes nothing.
Order: env, then ade's level file through tmux, then a level file through Orca, then the master plan. A source that gives no level falls to the next (env does not).
  env     LOOPKIT_LEVEL (L0..L3) with LOOPKIT_SESSION (the session's name) and LOOPKIT_PARENT (empty or unset: no parent).
          A level with no session, or an invalid level, is no level.
  ade     only when LOOPKIT_LEVEL is unset and TMUX is set (a running session has none of the LOOPKIT_* env: ade sets it
          only at session start): `tmux -S <socket> display-message -p -t $TMUX_PANE '#{socket_path}|#{session_name}'`
          (the socket must be TMUX's; with no TMUX_PANE, no level: `#S` answers for the latest client), the name stripped of a trailing `~term` and fitting
          loopkit's session pattern. The file is <levels>/<name>, lines LOOPKIT_LEVEL=L0..L3 and LOOPKIT_PARENT=<session>;
          other lines are ignored, the first of each key counts. <levels> is $ADE_STATE/ade-levels when ADE_STATE is set,
          else ~/.local/state/ade-levels (where ade writes), and only if it has no such file, $XDG_STATE_HOME/ade-levels.
          Any tmux error or timeout, or a missing or damaged file, is no level from this source.
  orca    only when LOOPKIT_LEVEL is unset, tmux gave no level, and ORCA_TERMINAL_HANDLE or ORCA_WORKSPACE_ID is set (a
          session in the Orca app has both and no TMUX). Every file in the same <levels> folders is read, in the same
          order (a name in an earlier folder hides that name in a later one; a name outside the session pattern is
          skipped). The file whose ORCA_TERMINAL= line equals $ORCA_TERMINAL_HANDLE says; with none, the file whose
          ORCA_WORKSPACE= line equals $ORCA_WORKSPACE_ID. Two or more files naming the terminal, or (with none naming it)
          the workspace, is no level. The session is the file's name; level and parent are its LOOPKIT_LEVEL= and
          LOOPKIT_PARENT= lines. No folder, no match, or a matched file with no valid level is no level from this
          source; a file that cannot be read matches nothing. No subprocess is run.
  plan    only when no level came from the env, ade or Orca: the header of the goal's master plan, <plans_dir>/<date>-<slug>-master.md,
          "Level: L3. Parent: <session>." The slug is the branch's last segment on a `state/<slug>` branch, else LOOPKIT_SESSION.
          No single master plan, or no header match, is no level.
"""

import sys

sys.dont_write_bytecode = True  # before the imports below: a hook writes no file, not even a .pyc (config's included)

import os  # noqa: E402
import re  # noqa: E402
import subprocess  # noqa: E402

GIT_SECONDS = 10  # a hung git must not hang the session; the timeout is no level
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skills", "write-goal", "scripts"))
# Level words normalise to their L-number so hook callers need no change (chief -> L0, lead -> L2, product-engineer/epic/worker -> L3).
LEVEL_MAP = {"L0": "L0", "L1": "L1", "L2": "L2", "L3": "L3", "chief": "L0", "lead": "L2", "product-engineer": "L3", "epic": "L3", "worker": "L3"}
HEADER = re.compile(r"^Level: (L[0-3]|chief|lead|epic|worker|product-engineer)\. Parent: (.+?)\.?$", re.M)


def from_plan(cwd, session):
    try:
        os.chdir(cwd)
        import config  # the kit's own loader: plans_dir from .claude/loopkit.json, default docs/plans
        # config.to_top() runs git with no timeout; this is the same step with one (it is the top, or no level)
        top = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True,
                             timeout=GIT_SECONDS).stdout.strip()
        os.chdir(top or ".")
        branch = subprocess.run(["git", "symbolic-ref", "--short", "-q", "HEAD"], capture_output=True, text=True,
                                timeout=GIT_SECONDS).stdout.strip()
        slug = branch.rsplit("/", 1)[-1] if branch.startswith("state/") else session
        if not slug:
            return None
        try:
            cfg = config.load()
        except (SystemExit, Exception):  # broken or invalid .claude/loopkit.json falls back to default plans_dir
            cfg = {}
        if not isinstance(cfg, dict) or not isinstance(cfg.get("plans_dir"), str) or not cfg["plans_dir"].strip():
            cfg = {"plans_dir": "docs/plans"}
        with open(config.goal_base(cfg, slug) + "-master.md", encoding="utf-8") as f:
            head = re.split(r"^## ", f.read(), maxsplit=1, flags=re.M)[0]
    except (SystemExit, OSError, ValueError, subprocess.SubprocessError):  # goal_base exits; no plan; no git
        return None
    m = HEADER.search(head)
    if not m:
        return None
    parent = m.group(2)
    return {"level": LEVEL_MAP[m.group(1)], "session": session, "parent": "" if parent == "none" or parent.startswith("none ") else parent}


def ade_session():
    """The ade session whose pane runs this hook (its ~term stripped), asked of tmux, as ade's caller_session() does."""
    env = os.environ
    sock = env.get("TMUX", "").rsplit(",", 2)[0]  # "<socket>,<pid>,<session>": the socket path may hold a comma
    if not sock:
        return None
    pane = env.get("TMUX_PANE", "")
    if not pane:  # `#S` would answer for the most recent client, not this pane's session
        return None
    p = subprocess.run(["tmux", "-S", sock, "display-message", "-p", "-t", pane, "#{socket_path}|#{session_name}"],
                       capture_output=True, text=True, timeout=GIT_SECONDS)
    out = p.stdout.rstrip("\n")
    if p.returncode or out.partition("|")[0] != sock:
        return None
    name = out.partition("|")[2]
    name = name[:-5] if name.endswith("~term") else name
    if not re.fullmatch(r"[A-Za-z0-9 '._-]{1,64}", name, re.A) or name in (".", ".."):
        return None
    return name


def level_dirs():
    """The <levels> folders, in the order they are read: ade's own, then (with no ADE_STATE) the XDG one."""
    env = os.environ
    if env.get("ADE_STATE"):
        bases = [env["ADE_STATE"]]
    else:
        bases = [os.path.expanduser("~/.local/state")] + ([env["XDG_STATE_HOME"]] if env.get("XDG_STATE_HOME") else [])
    return [os.path.join(base, "ade-levels") for base in bases]


def level_file(path):
    """A level file's KEY=value lines as a dict; the first of each key counts, other lines are ignored."""
    got = {}
    with open(path, encoding="utf-8") as f:
        for line in f.read(65536).split("\n"):  # a level file is four short lines; a huge one is not read whole
            k, eq, v = line.partition("=")
            if eq and k in ("LOOPKIT_LEVEL", "LOOPKIT_PARENT", "ORCA_TERMINAL", "ORCA_WORKSPACE"):
                got.setdefault(k, v)
    return got


def from_file(name, got):
    norm = LEVEL_MAP.get(got.get("LOOPKIT_LEVEL", ""))
    if not norm:
        return None
    return {"level": norm, "session": name, "parent": got.get("LOOPKIT_PARENT", "")}


def from_ade():
    """ade's level file for this tmux session: LOOPKIT_LEVEL=L0..L3 and LOOPKIT_PARENT=.. lines; the first of each counts."""
    try:
        name = ade_session()
        if not name:
            return None
        for d in level_dirs():
            path = os.path.join(d, name)
            if os.path.isfile(path):
                break
        else:
            return None
        got = level_file(path)
    except (OSError, ValueError, subprocess.SubprocessError):  # no tmux, a hung tmux, no or damaged file: no level here
        return None
    return from_file(name, got)


def from_orca():
    """The level file that names this session's Orca terminal, else the only one that names its Orca workspace."""
    env = os.environ
    term, space = env.get("ORCA_TERMINAL_HANDLE", ""), env.get("ORCA_WORKSPACE_ID", "")
    if not (term or space):
        return None
    files = {}  # name -> lines; a name in an earlier folder hides the same name in a later one, as for ade
    for d in level_dirs():
        try:
            names = sorted(os.listdir(d))
        except OSError:  # no folder, or one that cannot be listed
            continue
        for name in names:
            if not re.fullmatch(r"[A-Za-z0-9 '._-]{1,64}", name, re.A) or name in files:  # no session has this name; or hidden
                continue
            try:
                if os.path.isfile(os.path.join(d, name)):
                    files[name] = level_file(os.path.join(d, name))
            except (OSError, ValueError):  # an unreadable or damaged file names no terminal and no workspace
                files[name] = {}
    hit = [n for n, got in files.items() if term and got.get("ORCA_TERMINAL") == term]
    if not hit:
        hit = [n for n, got in files.items() if space and got.get("ORCA_WORKSPACE") == space]
    if len(hit) != 1:  # two files naming one terminal, or one workspace, is no level: neither is known to be this session
        return None
    return from_file(hit[0], files[hit[0]])


def level(cwd):
    env = os.environ
    session = env.get("LOOPKIT_SESSION", "")
    if "LOOPKIT_LEVEL" in env:
        norm = LEVEL_MAP.get(env["LOOPKIT_LEVEL"])
        if not norm or not session:
            return None
        return {"level": norm, "session": session, "parent": env.get("LOOPKIT_PARENT", "")}
    return from_ade() or from_orca() or from_plan(cwd, session)
