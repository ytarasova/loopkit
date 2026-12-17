#!/usr/bin/env python3
"""loopkit Linear guard: a PreToolUse hook (Linear MCP tools). In an L1, L2 or L3 session (main thread and subagents
alike) a tracker write goes to the L0 first: it is refused (exit 0 + a deny JSON on stdout). L0, and a session with no
level (see level.py), are untouched; so are reads (get, list, search).

A tool call is a tracker write when its name holds "linear" (case ignored) and one word of the name (camelCase and
non-alphanumerics split, lowercased) is create, update, delete, save, set, add, assign, comment, archive, move or remove.
Any internal error is allowed (exit 0, one line on stderr). Never writes a file (no .pyc either).
"""

import sys

sys.dont_write_bytecode = True  # before the imports below: a hook writes no file, not even a .pyc

import json  # noqa: E402
import os  # noqa: E402
import re  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from level import level  # noqa: E402

VERBS = {"create", "update", "delete", "save", "set", "add", "assign", "comment", "archive", "move", "remove"}
DENY = ("loopkit: issue-tracker writes go to the L0 first. The owner: \"tell chief-of-agents to coordinate with you on "
        "linear changes!\" Send it: ade send chief-of-staff \"linear: <what, which issue, why, source link>\". "
        "Nothing was written.")


def tracker_write(tool):
    """Whether tool is a Linear write: "linear" in the name and a write verb as one of its words."""
    if "linear" not in tool.lower():
        return False
    return any(w in VERBS for w in re.split(r"[^a-z0-9]+", re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", tool).lower()))


def main():
    try:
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
