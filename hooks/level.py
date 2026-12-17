"""loopkit level: which level (L0-L3) this session is, for the hooks that act only on a level session.

level(cwd) is {"level", "session", "parent"} or None (no level). Reads nothing but env, git and the master plan; writes nothing.
  env     LOOPKIT_LEVEL (L0..L3) with LOOPKIT_SESSION (the tmux name) and LOOPKIT_PARENT (empty or unset: no parent).
          A level with no session, or an invalid level, is no level.
  plan    only when LOOPKIT_LEVEL is unset: the header of the goal's master plan, <plans_dir>/<date>-<slug>-master.md,
          "Level: L3. Parent: <session>." With several dated masters for the slug, the strictest (highest L) gives the level and its
          parent. The slug is the branch's last segment on a `state/<slug>` branch, else LOOPKIT_SESSION.
          No master plan, or no header match in any, is no level.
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


def level(cwd):
    env = os.environ
    session = env.get("LOOPKIT_SESSION", "")
    if "LOOPKIT_LEVEL" in env:
        if not re.fullmatch(r"L[0-3]", env["LOOPKIT_LEVEL"]) or not session:
            return None
        return {"level": env["LOOPKIT_LEVEL"], "session": session, "parent": env.get("LOOPKIT_PARENT", "")}
    return from_plan(cwd, session)
