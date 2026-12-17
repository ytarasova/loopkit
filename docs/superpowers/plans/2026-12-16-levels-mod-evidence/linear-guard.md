# Linear guard: live evidence

The hook run as Claude Code runs it: hook JSON on stdin, `HOME` a temp dir, `GIT_CONFIG_GLOBAL=/dev/null`, cwd a plain
folder (no repo, so the level comes from the env only). Piped JSON only; no Linear call was made. No stdout line means
allowed, exit 0.

## L3, L2 and L1 are refused

```
$ echo '{"tool_name":"mcp__claude_ai_Linear__save_issue","tool_input":{},"cwd":"/tmp"}' | LOOPKIT_LEVEL=L3 LOOPKIT_SESSION=x python3 hooks/linear_guard.py
{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "loopkit: issue-tracker writes go to the L0 (session chief-of-staff) first. Send it: ade send chief-of-staff \"linear: <what, which issue, why, source link>\". Nothing was written."}}
[exit 0]
$ echo '{"tool_name":"mcp__linear__create_comment","tool_input":{},"cwd":"/tmp"}' | LOOPKIT_LEVEL=L2 LOOPKIT_SESSION=x python3 hooks/linear_guard.py
{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "loopkit: issue-tracker writes go to the L0 (session chief-of-staff) first. Send it: ade send chief-of-staff \"linear: <what, which issue, why, source link>\". Nothing was written."}}
[exit 0]
$ echo '{"tool_name":"mcp__linear__create_comment","tool_input":{},"cwd":"/tmp"}' | LOOPKIT_LEVEL=L1 LOOPKIT_SESSION=x python3 hooks/linear_guard.py
{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "loopkit: issue-tracker writes go to the L0 (session chief-of-staff) first. Send it: ade send chief-of-staff \"linear: <what, which issue, why, source link>\". Nothing was written."}}
[exit 0]
```

## L0, no level, a read and a non-Linear tool are allowed

```
$ echo '{"tool_name":"mcp__claude_ai_Linear__save_issue","tool_input":{},"cwd":"/tmp"}' | LOOPKIT_LEVEL=L0 LOOPKIT_SESSION=x python3 hooks/linear_guard.py
[exit 0]
$ echo '{"tool_name":"mcp__linear__create_comment","tool_input":{},"cwd":"/tmp"}' | python3 hooks/linear_guard.py
[exit 0]
$ echo '{"tool_name":"mcp__claude_ai_Linear__list_issues","tool_input":{},"cwd":"/tmp"}' | LOOPKIT_LEVEL=L3 LOOPKIT_SESSION=x python3 hooks/linear_guard.py
[exit 0]
$ echo '{"tool_name":"mcp__jira__create_issue","tool_input":{},"cwd":"/tmp"}' | LOOPKIT_LEVEL=L3 LOOPKIT_SESSION=x python3 hooks/linear_guard.py
[exit 0]
```

## Bad JSON fails open, with one stderr line

```
$ echo "not json" | LOOPKIT_LEVEL=L3 LOOPKIT_SESSION=x python3 hooks/linear_guard.py
linear_guard: JSONDecodeError: Expecting value: line 1 column 1 (char 0); allowing
[exit 0]
```

## After review round 1: an allowlist of reads

Every Linear tool is refused unless the first word of the part after the last `__` is a read word. Run with
`LOOPKIT_LEVEL=L3 LOOPKIT_SESSION=x`, cwd `/tmp`:

```
$ echo '{"tool_name":"mcp__linear-server__share_issue","tool_input":{},"cwd":"/tmp"}' | python3 hooks/linear_guard.py
{... "permissionDecision": "deny", "permissionDecisionReason": "loopkit: issue-tracker writes go to the L0 (session chief-of-staff) first. ... Nothing was written."}
[exit 0]
$ echo '{"tool_name":"mcp__linear-server__merge_diff","tool_input":{},"cwd":"/tmp"}' | python3 hooks/linear_guard.py
{... "permissionDecision": "deny" ...}
[exit 0]
$ echo '{"tool_name":"mcp__linear-server__list_issues","tool_input":{},"cwd":"/tmp"}' | python3 hooks/linear_guard.py
[exit 0]
$ echo '{"tool_name":"mcp__LINEAR__x","tool_input":{},"cwd":"/tmp"}' | python3 hooks/linear_guard.py
{... "permissionDecision": "deny" ...}
[exit 0]
```

The tests hold fixed lists of the names seen on the linear-server MCP on this laptop (40 writes, 41 reads), asserted one
by one. The read words are get, list, search, whoami and extract: `query`, `fetch`, `read` and `find` are refused. A hook
whose `level.py` fails to import allows the call with one stderr line (a test runs a copy of the hook beside a `level.py`
that raises).

## Mutation on the allowlist: 4 of 4 killed

`python3 -m unittest tests/test_linear_guard.py` on each mutant of `hooks/linear_guard.py`, reverted after each:

```
read set widened (+ "share")                       FAILED (failures=1)  killed
last `__` split -> none (whole name)               FAILED (failures=4)  killed
last `__` split -> first `__`                      FAILED (failures=4)  killed
first word -> any word of the part                 survived the first tests; killed after
                                                   two tests were added (save_list_item, update_and_get)
```

The earlier verb-list mutants (L0 exemption, "linear" check, level check, camelCase split) were run on the verb-list code
of the first head and all were killed; the L0, "linear" and level checks are unchanged by this round and not rerun.
