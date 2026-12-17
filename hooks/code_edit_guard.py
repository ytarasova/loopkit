#!/usr/bin/env python3
"""loopkit code-edit guard: a PreToolUse hook (Edit, Write, MultiEdit, NotebookEdit): the main thread of an L2 or L3 session
writes no code.

Reads the hook JSON on stdin. Refuses (exit 0 + a deny JSON on stdout) a write to a file in a git working tree when
  - the session is L2 or L3 (see level.py), and
  - the call is the main thread's: a subagent's input carries `agent_id`, and a subagent edits freely.
Also, in any level session (L0 to L3), main thread or subagent, a change or removal of the `Level:` header line of a
`*-master.md` file is refused: a session does not change its own level (adding the line to a plan with none is allowed).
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
import re  # noqa: E402
import subprocess  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from level import GIT_SECONDS, HEADER, level  # noqa: E402

TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")
LEVEL_LINE = ("loopkit: a session does not change its own level. Only the parent session changes the Level line of a "
              "master plan; ask it (ade send <parent>) if it is wrong.")
REASON = ("loopkit: this {} session's main thread writes no code. The owner: \"can we make sure we don't use opus models "
          "for actual buildin\" and \"that should be part of loopkit\". Dispatch a sonnet subagent (haiku when "
          "mechanical) for this edit; plans, progress, evidence and page files are yours.")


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


def level_line(text):
    """The `Level: Ln. Parent: ..` header line of a master plan (before its first `## `), or None."""
    text = re.sub(r"\r\n?", "\n", text)  # CRLF and a lone CR are line ends, as level.py's text-mode read sees them
    m = HEADER.search(re.split(r"^## ", text, maxsplit=1, flags=re.M)[0])
    return m.group(0) if m else None


def changes_level_line(tool, ti, path):
    """The plan's current Level line when the Edit, MultiEdit or Write changes or removes it (adding one is fine), else None."""
    try:
        with open(path, encoding="utf-8") as f:
            now = f.read()
    except FileNotFoundError:
        return None  # a new plan
    before = level_line(now)
    if before is None:
        return None
    if tool == "Write":
        after = ti.get("content", "")
    else:
        after = now
        for e in ti.get("edits") or [ti]:  # MultiEdit: each edit applies to the result of the one before
            after = after.replace(e.get("old_string", ""), e.get("new_string", "")) if e.get("replace_all") \
                else after.replace(e.get("old_string", ""), e.get("new_string", ""), 1)
    return before if level_line(after) != before else None


def judge(data):
    """The refusal reason for a hook input, or None."""
    ti = data.get("tool_input") or {}
    tool, file = data.get("tool_name"), ti.get("file_path") or ti.get("notebook_path")
    if tool not in TOOLS or not file:
        return None
    cwd = data.get("cwd") or os.getcwd()
    path = os.path.realpath(os.path.join(cwd, file))
    master = path.lower().endswith("-master.md") and tool != "NotebookEdit"  # lower: a case-insensitive disk
    if data.get("agent_id") and not master:
        return None  # a subagent's edit of any other file: no level to read
    lv = level(cwd)
    if not lv:
        return None
    before = changes_level_line(tool, ti, path) if master else None
    if before:
        parent = HEADER.search(before).group(2)  # the plan's current parent session may re-parent it, in its main thread
        if data.get("agent_id") or lv["session"] != parent:
            return LEVEL_LINE  # any level: the goal's own session, its subagents, peers
        return None
    if data.get("agent_id") or lv["level"] not in ("L2", "L3"):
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
