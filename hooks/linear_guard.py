#!/usr/bin/env python3
"""loopkit tracker guard (hooks/linear_guard.py): a PreToolUse hook (Linear and Jira MCP tools). In an L1, L2 or L3
session (main thread and subagents alike) a tracker write goes to the L0 first: it is refused (exit 0 + a deny JSON on
stdout). L0, and a session with no level (see level.py), are untouched; so are reads (get, list, search).

Jira: a server whose name holds the word `jira` (all its tools), or `atlassian` (only tools whose own name holds `jira`,
so Confluence is not a tracker write). A read is get, list, search, lookup, fetch, whoami or extract as the first verb
word, after a leading `jira` (`jira_get_issue`); createJiraIssue, editJiraIssue, transitionJiraIssue and the rest are
writes. The tracker names are the TRACKERS tuple below.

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

LINEAR_READS = {"get", "list", "search", "whoami", "extract"}
JIRA_READS = LINEAR_READS | {"lookup", "fetch"}
# The tracker names are code, not settings: there is no settings file for this guard. One row per kind of server:
# (a word in the server name, a string the tool's own name must also hold (lowercased; "" = none), the read verbs).
# An Atlassian server also carries Confluence, so only its tools that name jira count.
TRACKERS = (("linear", "", LINEAR_READS), ("jira", "", JIRA_READS), ("atlassian", "jira", JIRA_READS))
DENY = ("loopkit: issue-tracker writes go to the L0 (session chief-of-staff) first. "
        "Send it to chief-of-staff with SendMessage (find it with ListAgents): "
        "\"jira: <what, why, parent, owner, source>\" (\"linear: …\" is still accepted). Nothing was written.")


def tracker(tool):
    """The TRACKERS row for tool, or None: `mcp__<server>__<tool>`, the server (lowercased, split on `_`, `-`, `.`) holding
    the row's word whole, and the tool's name holding the row's string."""
    if not tool.startswith("mcp__") or "__" not in tool[5:]:
        return None
    server, name = re.split(r"[_.\-]", tool[5:].split("__", 1)[0].lower()), tool.lower()
    return next((t for t in TRACKERS if t[0] in server and t[1] in name.rsplit("__", 1)[-1]), None)


def tracker_write(tool):
    """Whether tool is a tracker write: a tracker's tool whose part after the last `__` does not start with a read word
    (a leading `jira` is skipped: `jira_get_issue` is a get)."""
    row = tracker(tool)
    if not row:
        return False
    words = re.split(r"[^a-z0-9]+", re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", tool.rsplit("__", 1)[-1]).lower())
    words = [w for w in words if w]
    if words[:1] == ["jira"]:
        words = words[1:]
    return (words[0] if words else "") not in row[2]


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
