"""loopkit level: which level (L0-L3) this session is, for the hooks that act only on a level session.

level(cwd) is {"level", "session", "parent"} or None (no level). Reads nothing but env, git and the master plan; writes nothing.
  env     LOOPKIT_LEVEL (L0..L3) with LOOPKIT_SESSION (the tmux name) and LOOPKIT_PARENT (empty or unset: no parent).
          A level with no session, or an invalid level, is no level.
  plan    only when LOOPKIT_LEVEL is unset: the header of the goal's master plan, <plans_dir>/<date>-<slug>-master.md,
          "Level: L3. Parent: <session>." (read leniently: any Level line gives a level; two lines, the higher). The slug is the branch's last segment on a `state/<slug>` branch, else LOOPKIT_SESSION.
          No single master plan, or no header match, is no level.
"""

import sys

sys.dont_write_bytecode = True  # before the imports below: a hook writes no file, not even a .pyc (config's included)

import os  # noqa: E402
import re  # noqa: E402
import subprocess  # noqa: E402

GIT_SECONDS = 10  # a hung git must not hang the session; the timeout is no level
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skills", "write-goal", "scripts"))
# Lenient on purpose (check-goal is the strict one): any Level line gives a level, in any case, bold or not, with or
# without a parent; with two Level lines the higher level (the stricter for the guards) wins.
LEVEL = re.compile(r"^[ \t>*_#-]*level[ \t*_]*:[ \t*_]*(L[0-3](?:/L[0-3])*)\b", re.M | re.I)  # "L2/L3" reads L3, like two lines
PARENT = re.compile(r"Parent: (.+?)\.?$")  # on the rest of the Level line, like check-goal's one-line pattern


def from_header(head):
    top = lambda m: max(m.group(1).upper().split("/"))  # noqa: E731
    best = max(LEVEL.finditer(head), key=top, default=None)
    if not best:
        return None
    p = PARENT.search(head[best.end():].split("\n", 1)[0])
    parent = p.group(1) if p else ""
    return {"level": top(best), "parent": "" if parent == "none" or parent.startswith("none ") else parent}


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
        with open(config.goal_base(config.load(), slug) + "-master.md", encoding="utf-8") as f:
            head = re.split(r"^## ", f.read(), maxsplit=1, flags=re.M)[0]
    except (SystemExit, OSError, ValueError, subprocess.SubprocessError):  # goal_base and load exit; no plan; no git
        return None
    got = from_header(head)
    return got and {"level": got["level"], "session": session, "parent": got["parent"]}


def level(cwd):
    env = os.environ
    session = env.get("LOOPKIT_SESSION", "")
    if "LOOPKIT_LEVEL" in env:
        if not re.fullmatch(r"L[0-3]", env["LOOPKIT_LEVEL"]) or not session:
            return None
        return {"level": env["LOOPKIT_LEVEL"], "session": session, "parent": env.get("LOOPKIT_PARENT", "")}
    return from_plan(cwd, session)
