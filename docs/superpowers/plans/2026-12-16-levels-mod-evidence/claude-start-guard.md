# Claude start guard: live evidence

The hook run as Claude Code runs it: hook JSON on stdin, in a synthetic temp repo, level from the env.

## At L3, starting a session is refused

```
$ echo '{"tool_name":"Bash","tool_input":{"command":"cd /tmp/x && claude -p hi"},"cwd":"/tmp/synthetic-repo"}' | LOOPKIT_LEVEL=L3 LOOPKIT_SESSION=x python3 hooks/shell_guard.py
{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "starting a claude session can raise a folder-trust prompt, which is the owner's alone; dispatch a subagent with the Agent tool instead"}}
[exit 0]
```

## At L3, `claude plugin ...`, `--version` and a word that only contains "claude" are allowed; at L1 so is `claude -p x`

Each prints nothing, exit 0 (tests `test_claude_commands_that_start_no_session_are_allowed` and `test_a_claude_session_is_allowed_below_L2_and_with_no_level`).

## Tests

Red on d107993 (the new refusal test fails, the allowed cases pass trivially), green with the change:

```
$ python3 -m unittest tests/test_shell_guard.py     (on d107993 plus the new tests)
Ran 41 tests
FAILED (failures=1)
$ python3 -m unittest tests/test_shell_guard.py tests/test_heavy_guard.py tests/test_level.py
Ran 144 tests
OK
```

## Mutation

5 mutants on the new code, one at a time, each reverted: `mcp` added to the allow-list, the basename match off, the level scope widened to L1, `agents` allowed without `--json`, the subcommand-help allowance widened to a flag first. Each failed a test: 5 of 5 killed.

## Replay

The last 24 h of real Bash commands, all projects (main thread and subagents), deduplicated, read-only, run through the new rule at L3: about 34,800 unique commands, about 12,800 mentioning the word claude. 25 refused, all of them `claude -p "<prompt>"` run after `cd X &&` or an assignment (headless review and probe runs); none bare, none `-c`/`-r`. No crash. A first replay refused two help lookups of a subcommand (`claude agents --help`, `claude logs --help`); the subcommand-help allowance was added, and they pass now. Refused commands that look legitimate: 0 (every one starts a session).
