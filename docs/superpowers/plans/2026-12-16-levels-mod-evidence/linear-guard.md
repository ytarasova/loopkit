# Linear guard: live evidence

The hook run as Claude Code runs it: hook JSON on stdin, `HOME` a temp dir, `GIT_CONFIG_GLOBAL=/dev/null`, cwd a plain
folder (no repo, so the level comes from the env only). Piped JSON only; no Linear call was made. No stdout line means
allowed, exit 0.

## L3, L2 and L1 are refused

```
$ echo '{"tool_name":"mcp__claude_ai_Linear__save_issue","tool_input":{},"cwd":"/tmp"}' | LOOPKIT_LEVEL=L3 LOOPKIT_SESSION=x python3 hooks/linear_guard.py
{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "loopkit: issue-tracker writes go to the L0 first. The owner: \"tell chief-of-agents to coordinate with you on linear changes!\" Send it: ade send chief-of-staff \"linear: <what, which issue, why, source link>\". Nothing was written."}}
[exit 0]
$ echo '{"tool_name":"mcp__linear__create_comment","tool_input":{},"cwd":"/tmp"}' | LOOPKIT_LEVEL=L2 LOOPKIT_SESSION=x python3 hooks/linear_guard.py
{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "loopkit: issue-tracker writes go to the L0 first. The owner: \"tell chief-of-agents to coordinate with you on linear changes!\" Send it: ade send chief-of-staff \"linear: <what, which issue, why, source link>\". Nothing was written."}}
[exit 0]
$ echo '{"tool_name":"mcp__linear__create_comment","tool_input":{},"cwd":"/tmp"}' | LOOPKIT_LEVEL=L1 LOOPKIT_SESSION=x python3 hooks/linear_guard.py
{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "loopkit: issue-tracker writes go to the L0 first. The owner: \"tell chief-of-agents to coordinate with you on linear changes!\" Send it: ade send chief-of-staff \"linear: <what, which issue, why, source link>\". Nothing was written."}}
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

## Mutation: 5 of 5 killed

`python3 -m unittest tests/test_linear_guard.py` on each mutant of `hooks/linear_guard.py`, reverted after each:

```
L0 exemption   (!= "L0" -> != "L9")                       FAILED (failures=2)  killed
verb check     (any in VERBS -> any not in VERBS)         FAILED (failures=2)  killed
linear check   ("linear" not in name -> never skips)      FAILED (failures=1)  killed
level check    (and level(...) -> or True)                FAILED (failures=5)  killed
camelCase      (split dropped)                            FAILED (failures=1)  killed
```
