#!/usr/bin/env python3
"""loopkit code-edit guard: a PreToolUse hook (Edit, Write, MultiEdit, NotebookEdit): the main thread of an L2 or L3 session
writes no code.

Reads the hook JSON on stdin. Refuses (exit 0 + a deny JSON on stdout) a write to a file in a git working tree when
  - the session is L2 or L3 (see level.py), and
  - the call is the main thread's: a subagent's input carries `agent_id`, and a subagent edits freely.
Allowed in the main thread, by the path relative to the repo top: <plans_dir>/ (config.py, default docs/plans),
docs/superpowers/plans/ and .claude/loopkit/; the pages folder (LOOPKIT_PAGES, else <git-common-dir>/loopkit/pages),
which is inside .git/ (the rest of .git/ is refused); and any path in no git tree (scratch, memory). L0, L1 and a session
with no level are untouched.
One path is judged first: the release go, exactly <git-common-dir>/loopkit-release-go of the repo the path is in (realpath).
It is the L2's to write (allowed in its main thread), and an L3 never writes it: refused in its main thread and in its
subagents (`agent_id`), so no L3 gives itself a go. Every other path, `loopkit-release-go2` and `loopkit-release-go/x`
included, is judged as above. The file is `file_path` or `notebook_path`; a relative one is resolved against cwd. A path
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
REASON = ("loopkit: this {} session's main thread writes no code. The owner: \"can we make sure we don't use opus models "
          "for actual buildin\" and \"that should be part of loopkit\". Dispatch a sonnet subagent (haiku when "
          "mechanical) for this edit; plans, progress, evidence and page files are yours.")


GO_FILE = "loopkit-release-go"
GO = "loopkit: an L3 session never writes the release go; ask your L2 for 'go #<n>'."


def git(d, *args):
    return subprocess.run(["git", "-C", d, "rev-parse", "--path-format=absolute", *args], capture_output=True, text=True,
                          timeout=GIT_SECONDS)


def plans_dir(top):
    """The repo's configured plans folder (config.py's plans_dir, default docs/plans), relative to its top."""
    try:
        os.chdir(top)
        import config  # the kit's own loader, as level.py reaches it
        plans = os.path.normpath(config.load()["plans_dir"]).strip("/")  # "./notes/plans/" is notes/plans
        return plans if plans not in ("", ".") else "docs/plans"
    except (SystemExit, OSError, ValueError, KeyError, AttributeError):  # a bad config: the default
        return "docs/plans"


def may_write(path):
    """Whether a main-thread write to the absolute path is the session's own, or in no git working tree."""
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
            return True  # not in a git working tree
        top = None
    pages = os.path.realpath(os.environ.get("LOOPKIT_PAGES") or os.path.join(common.strip(), "loopkit", "pages"))
    if path.startswith(pages + "/"):
        return True
    if top is None:
        return False
    rel = os.path.relpath(path, top)
    return any(rel.startswith(p + "/") for p in (plans_dir(top), "docs/superpowers/plans", ".claude/loopkit"))


def is_go(path):
    """Whether the absolute path is exactly <git-common-dir>/loopkit-release-go of the repo it is in."""
    if os.path.basename(path) != GO_FILE:
        return False
    d = os.path.dirname(path)
    while not os.path.isdir(d) and d != "/":
        d = os.path.dirname(d)
    r = git(d, "--git-common-dir")
    return r.returncode == 0 and os.path.join(os.path.realpath(r.stdout.strip()), GO_FILE) == path


def judge(data):
    """The refusal reason for a hook input, or None."""
    ti = data.get("tool_input") or {}
    file = ti.get("file_path") or ti.get("notebook_path")
    if data.get("tool_name") not in TOOLS or not file:
        return None
    cwd = data.get("cwd") or os.getcwd()
    lv = level(cwd)
    if not lv or lv["level"] not in ("L2", "L3"):
        return None
    path = os.path.realpath(os.path.join(cwd, file))
    if is_go(path):  # the L2's to write; no L3 gives itself a go, subagents included
        return GO if lv["level"] == "L3" else None
    if data.get("agent_id"):
        return None
    return None if may_write(path) else REASON.format(lv["level"])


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
