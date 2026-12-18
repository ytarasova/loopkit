#!/usr/bin/env python3
"""loopkit code-edit guard: a PreToolUse hook (Edit, Write, MultiEdit, NotebookEdit): the main thread of an L2 or L3 session
writes no code.

Reads the hook JSON on stdin. Refuses (exit 0 + a deny JSON on stdout) a write to a file in a git working tree when
  - the session is L2 or L3 (see level.py), and
  - the call is the main thread's: a subagent's input carries `agent_id`, and a subagent edits freely.
Allowed in the main thread, by the path relative to the repo top: <plans_dir>/ (config.py, default docs/plans),
docs/superpowers/plans/ and .claude/loopkit/; the pages folder (LOOPKIT_PAGES, else <git-common-dir>/loopkit/pages),
which is inside .git/ (the rest of .git/ is refused); and any path in no git tree (scratch, memory). L0, L1 and a session
with no level are untouched. The file is `file_path` or `notebook_path`; a relative one is resolved against cwd. A path
that does not exist yet is judged from its nearest existing folder. Any internal error, and a git that hangs (10 s) or is
missing, allows the write (exit 0, one line on stderr). Never writes a file (no .pyc either).
"""

import sys

sys.dont_write_bytecode = True  # before the imports below: a hook writes no file, not even a .pyc

import json  # noqa: E402
import os  # noqa: E402
import subprocess  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from level import GIT_SECONDS, level  # noqa: E402

TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")
ROUTE_CLAUDE = "Hand this to an epic: a Neon (agy), Sonnet or Opus goal session in its own worktree, started by the lead"
ROUTE_AGY = "Hand this to an epic: a Neon (agy), Sonnet or Opus goal session in its own worktree, started by the lead"
REASON = ("loopkit: this {} session's main thread writes no code. The owner: \"can we make sure we don't use opus models "
          "for actual buildin\" and \"that should be part of loopkit\". {} for this edit; plans, progress, evidence and "
          "page files are yours.")


def git(d, *args):
    return subprocess.run(["git", "-C", d, "rev-parse", "--path-format=absolute", *args], capture_output=True, text=True,
                          timeout=GIT_SECONDS)


def repo_config(top):
    """The repo's validated loopkit settings, or {} on any error."""
    try:
        import config  # the kit's own loader, as level.py reaches it
        cfg = config.load(top)
        return cfg if isinstance(cfg, dict) else {}
    except (SystemExit, Exception):  # any config error: defaults (fail closed)
        return {}


def plans_dir(cfg):
    """The repo's configured plans folder (config.py's plans_dir, default docs/plans), relative to its top."""
    try:
        plans = os.path.normpath(cfg["plans_dir"]).strip("/")  # "./notes/plans/" is notes/plans
        return plans if plans not in ("", ".") else "docs/plans"
    except (OSError, ValueError, KeyError, AttributeError, TypeError):
        return "docs/plans"


def check_write(path):
    """Return (allowed, repo_cfg) for the absolute path."""
    d = os.path.dirname(path)
    while not os.path.isdir(d) and d != "/":
        d = os.path.dirname(d)
    r = git(d, "--show-toplevel", "--git-common-dir")
    top, _, common = r.stdout.partition("\n")
    top, common = top.strip(), common.strip()
    if r.returncode != 0 or not top:
        g = git(d, "--is-inside-git-dir", "--git-common-dir")  # inside .git/ there is no work tree: not "outside git"
        inside, _, common = g.stdout.partition("\n")
        if g.returncode != 0 or inside.strip() != "true":
            return True, {}  # not in a git working tree
        top = None
    pages = os.path.realpath(os.environ.get("LOOPKIT_PAGES") or os.path.join(common.strip(), "loopkit", "pages"))
    if path.startswith(pages + "/"):
        return True, {}
    if top is None:
        return False, {}
    cfg = repo_config(top)
    rel = os.path.relpath(path, top)
    allowed = any(rel.startswith(p + "/") for p in (plans_dir(cfg), "docs/superpowers/plans", ".claude/loopkit"))
    return allowed, cfg


def judge(data):
    """The refusal reason for a hook input, or None."""
    ti = data.get("tool_input") or {}
    file = ti.get("file_path") or ti.get("notebook_path")
    if data.get("tool_name") not in TOOLS or data.get("agent_id") or not file:
        return None
    cwd = data.get("cwd") or os.getcwd()
    lv = level(cwd)
    if not lv or lv["level"] not in ("L2", "L3"):
        return None
    path = os.path.realpath(os.path.join(cwd, file))
    allowed, cfg = check_write(path)
    if allowed:
        return None
    route = ROUTE_AGY if cfg.get("subagents") == "agy" else ROUTE_CLAUDE
    return REASON.format(lv["level"], route)


def main():
    try:
        reason = judge(json.load(sys.stdin))
    except Exception as e:  # fail open
        print(f"code_edit_guard: {type(e).__name__}: {e}; allowing", file=sys.stderr)
        return
    if reason:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                 "permissionDecisionReason": reason}}))


if __name__ == "__main__":
    main()
