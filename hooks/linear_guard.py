#!/usr/bin/env python3
"""loopkit Linear guard: a PreToolUse hook (Linear MCP tools). In an L1, L2 or L3 session (main thread and subagents
alike) a tracker write goes to the L0 first: it is refused (exit 0 + a deny JSON on stdout). L0, and a session with no
level (see level.py), are untouched; so are reads (get, list, search).

A Linear tool is `mcp__<server>__<tool>` whose SERVER names Linear: the server, lowercased and split on `_`, `-` or `.`,
holds the whole word `linear` (`linear`, `claude_ai_Linear`, `plugin_linear_linear`, `linear-server`). "linear" in the
tool part (`update_linear_regression`) or inside a word (`nonlinear`) is not Linear, and passes.
A Linear tool is a read, and passes, only when the first word of the part after the last `__` (camelCase and
non-alphanumerics split, lowercased) is get, list, search, whoami or extract. Every other Linear tool is a write and is
refused: a list of reads cannot miss a new write verb (share_issue, merge_diff, mark_notification, ...), and a verb in the
server's prefix does not matter. shell_guard.py applies the same refusal to a GraphQL mutation sent to api.linear.app.
Any internal error is allowed (exit 0, one line on stderr). Never writes a file (no .pyc either).
"""

import sys

sys.dont_write_bytecode = True  # before the imports below: a hook writes no file, not even a .pyc

import json  # noqa: E402
import os  # noqa: E402
import re  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

READS = {"get", "list", "search", "whoami", "extract"}
DENY = ("loopkit: issue-tracker writes go to the L0 (session chief-of-staff) first. "
        "Send it with SendMessage (find chief-of-staff with ListAgents): "
        "\"linear: <what, which issue, why, source link>\". Nothing was written.")


def linear_server(tool):
    """Whether tool is `mcp__<server>__<tool>` and the server holds `linear` as a whole word (split on `_`, `-`, `.`)."""
    if not tool.startswith("mcp__") or "__" not in tool[5:]:
        return False
    return "linear" in re.split(r"[_.\-]", tool[5:].split("__", 1)[0].lower())


def tracker_write(tool):
    """Whether tool is a Linear write: a Linear server and the part after the last `__` does not start with a read word."""
    if not linear_server(tool):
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
