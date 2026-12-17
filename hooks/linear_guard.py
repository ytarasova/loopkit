#!/usr/bin/env python3
"""loopkit tracker guard (hooks/linear_guard.py): a PreToolUse hook (Linear and Jira MCP tools). In an L1, L2 or L3
session (main thread and subagents alike) a tracker write goes to the L0 first: it is refused (exit 0 + a deny JSON on
stdout). L0, and a session with no level (see level.py), are untouched; so are reads (get, list, search).

Jira: a server whose name holds the word `jira` (all its tools), or `atlassian` anywhere (EVERY tool, unless its own name
holds `confluence`; createIssueLink is a write). A Confluence tool is judged by its verb only: create or update is refused
(Confluence docs are made by the L0 or the owner), get, search, list and the rest pass. A read is get, list, search, lookup, fetch,
download, whoami or extract as the first verb word, after a leading `jira` and a leading `batch` (`jira_get_issue`,
`jira_batch_get_changelogs`); createJiraIssue, editJiraIssue, transitionJiraIssue and the rest are writes. The tracker
names are the TRACKERS tuple below.

A Linear tool is `mcp__<server>__<tool>` whose SERVER names Linear: the server, lowercased, holds `linear` anywhere
(`linear`, `claude_ai_Linear`, `mylinear`, `linearapp`, `linear-server`), as main matches it. "linear" only in the tool
part (`mcp__foo__save_linear_issue`, `update_linear_regression`) is not Linear, and passes: a tool on another server is
not a Linear write.
A Linear tool is a read, and passes, only when the first word of the part after the last `__` (camelCase and
non-alphanumerics split, lowercased) is get, list, search, whoami or extract. Every other Linear tool is a write and is
refused: a list of reads cannot miss a new write verb (share_issue, merge_diff, mark_notification, ...), and a verb in the
server's prefix does not matter. shell_guard.py applies the same refusal to a GraphQL mutation sent to api.linear.app.
Any internal error is refused at L1-L3 (exit 0, a deny, one line on stderr) and allowed at L0 and with no level. Never
writes a file (no .pyc either).
"""

import sys

sys.dont_write_bytecode = True  # before the imports below: a hook writes no file, not even a .pyc

import json  # noqa: E402
import os  # noqa: E402
import re  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

LINEAR_READS = {"get", "list", "search", "whoami", "extract"}
JIRA_READS = LINEAR_READS | {"lookup", "fetch", "download"}
# The tracker names are code, not settings: there is no settings file for this guard. One row per kind of server:
# (how the server name matches, a string the tool's own name must NOT hold (lowercased; "" = none), the read verbs).
# "linear" and "atlassian" match anywhere in the server name (a tool of a server called mylinear or linearapp is Linear's);
# "jira" is a whole word. An Atlassian server also carries Confluence, which is not a tracker.
TRACKERS = (("linear", "", LINEAR_READS), ("jira", "", JIRA_READS), ("atlassian", "", JIRA_READS))
WHOLE_WORD = ("jira",)
DENY = ("loopkit: issue-tracker writes go to the L0 (session chief-of-staff) first. "
        "Send it to chief-of-staff with SendMessage (find it with ListAgents): "
        "\"jira: <what, why, parent, owner, source>\" (\"linear: …\" is still accepted). Nothing was written.")


def tracker(tool):
    """The TRACKERS row for tool, or None: `mcp__<server>__<tool>`, the server's name (lowercased) holding the row's word
    (whole, split on `_`, `-`, `.`, for WHOLE_WORD rows), and the tool's own name not holding the row's excluded string.
    "linear" only in the TOOL part (`mcp__foo__save_linear_issue`) is not Linear: a tool on another server is not a Linear write."""
    if not tool.startswith("mcp__") or "__" not in tool[5:]:
        return None
    server, name = tool[5:].split("__", 1)[0].lower(), tool.lower().rsplit("__", 1)[-1]
    words = re.split(r"[_.\-]", server)
    return next((t for t in TRACKERS if (t[0] in words if t[0] in WHOLE_WORD else t[0] in server) and not (t[1] and t[1] in name)), None)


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
    if row[0] == "atlassian" and "confluence" in words:  # Confluence pages are made by the L0 or the owner: create and update only
        return next((w for w in words if w != "confluence"), "") in ("create", "update")
    if words[:1] == ["batch"]:  # batch_get_changelogs is a get, batch_create_issues a create
        words = words[1:]
    return (words[0] if words else "") not in row[2] and words[:3] != ["atlassian", "user", "info"]  # who am I: a read


def in_level():
    """Whether this is an L1-L3 session, for an error path: the level when it can be read, else the environment's."""
    try:
        from level import level
        lv = level(os.getcwd())
        return bool(lv) and lv["level"] != "L0"
    except Exception:
        return os.environ.get("LOOPKIT_LEVEL") in ("L1", "L2", "L3") and bool(os.environ.get("LOOPKIT_SESSION"))


def main():
    try:
        from level import level  # inside the try: an import error is an internal error
        data = json.load(sys.stdin)
        deny = tracker_write(data["tool_name"]) and (lv := level(data.get("cwd") or os.getcwd())) and lv["level"] != "L0"
    except Exception as e:  # fail closed at L1-L3 (a level session cannot send what the guard cannot judge), open elsewhere
        print(f"linear_guard: {type(e).__name__}: {e}; refusing at L1-L3", file=sys.stderr)
        deny = in_level()
    if deny:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                 "permissionDecisionReason": DENY}}))


if __name__ == "__main__":
    main()
