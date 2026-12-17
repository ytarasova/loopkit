"""loopkit level: which level (L0-L3) this session is, for the hooks that act only on a level session.

level(cwd) is {"level", "session", "parent"} or None (no level). Reads nothing but env, tmux, ade's level file, git and the master plan; writes nothing.
Order: env, then ade's level file, then the master plan. A source that gives no level falls to the next (env does not).
  env     LOOPKIT_LEVEL (L0..L3) with LOOPKIT_SESSION (the tmux name) and LOOPKIT_PARENT (empty or unset: no parent).
          A level with no session, or an invalid level, is no level.
  ade    only when LOOPKIT_LEVEL is unset and TMUX is set (a running session has none of the LOOPKIT_* env: ade sets it
          only at session start): `tmux -S <socket> display-message -p -t $TMUX_PANE '#{socket_path}|#{session_name}'`
          (the socket must be TMUX's; with no TMUX_PANE, no level: `#S` answers for the latest client), the name stripped of a trailing `~term` and fitting
          loopkit's session pattern. The file is <levels>/<name>, lines LOOPKIT_LEVEL=L0..L3 and LOOPKIT_PARENT=<session>;
          other lines are ignored, the first of each key counts. <levels> is $ADE_STATE/ade-levels when ADE_STATE is set,
          else ~/.local/state/ade-levels (where ade writes), and only if it has no such file, $XDG_STATE_HOME/ade-levels.
          Any tmux error or timeout, or a missing or damaged file, is no level from this source.
  plan    only when no level came from the env or ade: the header of the goal's master plan, <plans_dir>/<date>-<slug>-master.md,
          "Level: L3. Parent: <session>." With several dated masters for the slug, the strictest (highest L) gives the level and
          its parent (on a tie the newest file's). The slug is the branch's last segment on a `state/<slug>` branch, else
          LOOPKIT_SESSION. No master plan, or no header match in any, is no level.
"""

import sys

sys.dont_write_bytecode = True  # before the imports below: a hook writes no file, not even a .pyc (config's included)

import os  # noqa: E402
import re  # noqa: E402
import subprocess  # noqa: E402

GIT_SECONDS = 10  # a hung git must not hang the session; the timeout is no level
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skills", "write-goal", "scripts"))
HEADER = re.compile(r"^Level: (L[0-3])\. Parent: (.+?)\.?$", re.M)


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
        plans = config.load()["plans_dir"]
        # every dated master of the slug, not only a single one: a second dated file must not remove the level
        masters = sorted((os.path.join(plans, n) for n in os.listdir(plans)
                          if re.fullmatch(rf"\d{{4}}-\d\d-\d\d-{re.escape(slug)}-master\.md", n)), reverse=True)  # newest first
    except (SystemExit, OSError, ValueError, subprocess.SubprocessError):  # load exits; no plans folder; no git
        return None
    found = [m for m in map(plan_level, masters) if m]
    if not found:
        return None
    lv, parent = max(found, key=lambda m: int(m[0][1]))  # the strictest (highest L); on a tie the newest file
    return {"level": lv, "session": session, "parent": "" if parent == "none" or parent.startswith("none ") else parent}


def plan_level(path):
    """(level, parent) from one master plan's header (before its first `## `), or None."""
    try:
        with open(path, encoding="utf-8") as f:
            head = re.split(r"^## ", f.read(), maxsplit=1, flags=re.M)[0]
    except (OSError, ValueError):
        return None
    m = HEADER.search(head)
    return (m.group(1), m.group(2)) if m else None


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


def from_ade():
    """ade's level file for this tmux session: LOOPKIT_LEVEL=L0..L3 and LOOPKIT_PARENT=.. lines; the first of each counts."""
    try:
        name = ade_session()
        if not name:
            return None
        env = os.environ
        if env.get("ADE_STATE"):
            bases = [env["ADE_STATE"]]
        else:
            bases = [os.path.expanduser("~/.local/state")] + ([env["XDG_STATE_HOME"]] if env.get("XDG_STATE_HOME") else [])
        for base in bases:
            path = os.path.join(base, "ade-levels", name)
            if os.path.isfile(path):
                break
        else:
            return None
        got = {}
        with open(path, encoding="utf-8") as f:
            for line in f.read().split("\n"):
                k, eq, v = line.partition("=")
                if eq and k in ("LOOPKIT_LEVEL", "LOOPKIT_PARENT"):
                    got.setdefault(k, v)
    except (OSError, ValueError, subprocess.SubprocessError):  # no tmux, a hung tmux, no or damaged file: no level here
        return None
    if not re.fullmatch(r"L[0-3]", got.get("LOOPKIT_LEVEL", "")):
        return None
    return {"level": got["LOOPKIT_LEVEL"], "session": name, "parent": got.get("LOOPKIT_PARENT", "")}


def level(cwd):
    env = os.environ
    session = env.get("LOOPKIT_SESSION", "")
    if "LOOPKIT_LEVEL" in env:
        if not re.fullmatch(r"L[0-3]", env["LOOPKIT_LEVEL"]) or not session:
            return None
        return {"level": env["LOOPKIT_LEVEL"], "session": session, "parent": env.get("LOOPKIT_PARENT", "")}
    return from_ade() or from_plan(cwd, session)
