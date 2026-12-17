#!/usr/bin/env python3
"""loopkit Linear guard: a PreToolUse hook (Linear MCP tools). In an L1, L2 or L3 session (main thread and subagents
alike) a tracker write goes up to the L0 through the session's parent (an L3 to its L2, or its L1 where the repo has no L2; an L2 to its L1; an L1 to
the L0), by SendMessage: it is refused (exit 0 + a deny JSON on stdout). L0, and a session with no
level (see level.py), are untouched; so are reads (get, list, search).

A Linear tool is any whose name holds "linear" (case ignored). It is a read, and passes, only when the first word of the
part after the last `__` (camelCase and non-alphanumerics split, lowercased) is get, list, search, whoami or extract.
Every other Linear tool is a write and is refused: a list of reads cannot miss a new write verb
(share_issue, merge_diff, mark_notification, ...), and a verb in the server's prefix does not matter.
Any internal error is allowed (exit 0, one line on stderr). Never writes a file (no .pyc either).
"""

import sys

sys.dont_write_bytecode = True  # before the imports below: a hook writes no file, not even a .pyc

import json  # noqa: E402
import os  # noqa: E402
import re  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

READS = {"get", "list", "search", "whoami", "extract"}
DENY = ("loopkit: issue-tracker writes go up to the L0 through your parent: an L3 to its L2 (its L1 where the repo has no L2), "
        "an L2 to its L1, an L1 to the L0. "
        "SendMessage it to that parent: \"linear: <what, which issue, why, source link>\". "
        "Nothing was written.")


def tracker_write(tool):
    """Whether tool is a Linear write: "linear" in the name and the part after the last `__` does not start with a read word."""
    if "linear" not in tool.lower():
        return False
    words = re.split(r"[^a-z0-9]+", re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", tool.rsplit("__", 1)[-1]).lower())
    return next((w for w in words if w), "") not in READS


def main():
    try:
        from level import level  # inside the try: an import error allows the call, with one stderr line
        data = json.load(sys.stdin)
        deny = tracker_write(data["tool_name"]) and (lv := level(data.get("cwd") or os.getcwd())) and lv["level"] != "L0"
    except Exception as e:  # fail open
        print(f"linear_guard: {type(e).__name__}: {e}; allowing", file=sys.stderr)
        return
    if deny:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                 "permissionDecisionReason": DENY}}))


if __name__ == "__main__":
    main()
