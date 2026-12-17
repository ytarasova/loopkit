# Claude start guard: live evidence

The hook run as Claude Code runs it: hook JSON on stdin, in a synthetic temp repo, level from the env.

## At L3, starting a session is refused, with what to do instead

```
$ echo '{"tool_name":"Bash","tool_input":{"command":"cd /tmp/x && claude -p hi"},"cwd":"/tmp/synthetic-repo"}' | LOOPKIT_LEVEL=L3 LOOPKIT_SESSION=x python3 hooks/shell_guard.py
{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "starting a claude session is the owner's alone (an interactive one can raise a folder-trust prompt; -p runs skip the dispatch and model guards). Instead: a headless review becomes an Agent-tool subagent with a named model; a -p --plugin-dir live check becomes piping hook JSON into the hook script; read Linear with your Linear tool if you have one, otherwise ask chief-of-staff."}}
[exit 0]
```

The same text is refused at L0, L1 and L2, and for `tmux new-session -d claude`, `tmux send-keys -t s claude Enter`,
`script -q /dev/null claude`, `npx @anthropic-ai/claude-code`, `node .../@anthropic-ai/claude-code/cli.js` and
`$(which claude) -p x`. `claude plugin ...`, `claude agents --json`, `claude --version`, `claude --help`, `which claude`,
`pgrep -f claude`, `tmux send-keys -t s 'ls' Enter` and a repo with no level pass (tests
`test_claude_commands_that_start_no_session_are_allowed`, `test_other_tmux_commands_are_allowed`,
`test_a_claude_session_is_allowed_with_no_level`).

## `ade new` is refused at L3 only

`test_ade_new_is_refused_at_L3_only`: refused at L3 with "an L3 goal never starts sessions; ask your parent (SendMessage) to start one"; allowed at L2, L1, L0 and with no level.

## Tests

Red on the previous head (808bef9) with the new tests, green with the change:

```
$ python3 -m unittest tests/test_shell_guard.py     (808bef9 plus the new tests)
Ran 49 tests
FAILED (failures=6)
$ python3 -W error::DeprecationWarning -m unittest tests/test_shell_guard.py tests/test_heavy_guard.py tests/test_level.py
Ran 152 tests
OK
```

## Mutation

Round 1 (the first design): 5 of 5 killed. Round 2 (this fold), on the L0 to L3 scope, the tmux paths, the launchers and `ade new`, one mutant per copy of the tree, each run against the new tests: `send-keys` unknown, `-t` not a value option of `new-window`, `-L` not a tmux option with a value, the `script` file word read as the command, the node package directory misspelled, `command -v` dropped from the substituted-which form, `pnpm dlx` misread, `ade new` refused at L2 too, `ade` of any subcommand refused, the claude scope limited to L2 and L3. Each failed a test: 10 of 10 killed.

## Replay

The last 24 h of real Bash commands, all projects (main thread and subagents), deduplicated, read-only, run through the rule at L3: about 36,900 unique commands, about 13,600 mentioning the word claude. 63 refused, no crash. By shape: `claude -p` after `cd X &&` or an assignment 25 (as in round 1), tmux launches of claude 36 (`tmux new-session -d ... "claude ..."`, `tmux new ...`, and one `tmux send-keys -l "claude --dangerously-skip-permissions ..."` loop), bare 0, `-c`/`-r` 0, launcher forms (script, npx, node, `$(which claude)`) 0, and 2 commands that look up help of a subcommand (`claude agents --help`, `claude attach --help`, `claude logs --help`), refused now that the allow-list is strict. Refused commands that look legitimate: those 2 only; each of the other 61 starts a session.
