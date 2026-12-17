# Claude start guard: live evidence

The hook run as Claude Code runs it: hook JSON on stdin, in a synthetic temp repo, level from the env.

## At L3, starting a session is refused, with what to do instead

```
$ echo '{"tool_name":"Bash","tool_input":{"command":"cd /tmp/x && claude -p hi"},"cwd":"/tmp/synthetic-repo"}' | LOOPKIT_LEVEL=L3 LOOPKIT_SESSION=x python3 hooks/shell_guard.py
{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "starting a claude session is the owner's alone (an interactive one can raise a folder-trust prompt; -p runs skip the dispatch and model guards). Instead: a headless review becomes an Agent-tool subagent with a named model; a -p --plugin-dir live check becomes piping hook JSON into the hook script; read Linear with your Linear tool if you have one, otherwise ask chief-of-staff."}}
[exit 0]
```

Through tmux or a launcher the same text carries one more sentence: "to see a mod live, prove it with the mod's own test
suite; a live render is the owner's, ask your parent". Refused at L0, L1, L2 and L3: `tmux new-session -d claude`,
`tmux new -d -s x \; send-keys -t s 'claude -p x' Enter` (a tmux command sequence is read piece by piece),
`tmux send-keys c l a u d e Enter` (the typed words are joined with no separator), `tmux split -h claude` (an unabbreviated
name), `tmux display-popup -E claude`, `tmux run-shell 'claude -p x'`, `tmux -c claude`, `script -qc claude /dev/null`,
`npx --package=@anthropic-ai/claude-code claude`, `bun x`/`npm exec`/`yarn dlx` of the package, `"$(which claude)" -p x`,
`bash -c '$(which claude) -p x'`, and a native install path (`~/.local/share/claude/versions/<ver> -p x`).
`claude plugin ...`, `claude agents --json`, `claude --version`, `claude --help`, `which claude`, `pgrep -f claude`,
`tmux send-keys -t s 'ls' Enter`, `tmux send-keys 'echo claude' Enter` and a repo with no level pass (tests
`test_claude_commands_that_start_no_session_are_allowed`, `test_other_tmux_commands_are_allowed`,
`test_send_keys_types_its_words_joined_with_no_separator`, `test_a_claude_session_is_allowed_with_no_level`).

## `ade new` is refused at L3 only

`test_ade_new_is_refused_at_L3_only`: refused at L3 with "an L3 goal never starts sessions; ask your parent (SendMessage) to start one"; allowed at L2, L1, L0 and with no level.

## Tests

Red on the previous head (2149302, the merge of 0.14.47) with the round-3 tests, green with the change:

```
$ python3 -m unittest tests/test_shell_guard.py     (2149302 plus the new tests)
Ran 57 tests
FAILED (failures=11)
$ python3 -W error::DeprecationWarning -m unittest tests/test_shell_guard.py tests/test_heavy_guard.py tests/test_level.py
Ran 160 tests
OK
```

## Mutation

Round 1 (the first design): 5 of 5 killed. Round 2 (every-level scope, tmux, launchers, `ade new`): 10 of 10 killed. Round 3, on the tmux sequence, the typed keys and the abbreviations, one mutant per copy of the tree: `;` no longer ends a tmux command, a `\;` or `';'` argument not hidden from the reader, `Enter` no longer a newline, typed words joined with a space, no prefix resolution, the `send` alias dropped. 5 of 6 killed.

```
Survivor: the `send` alias dropped, it is equivalent: `send` is also a unique prefix of `send-keys`, so prefix resolution gives the same answer.
```

## Replay

The last 24 h of real Bash commands, all projects (main thread and subagents), deduplicated, read-only, run through the rule at L3: about 37,500 unique commands, about 13,900 mentioning the word claude. 63 refused, no crash, and the same 63 as the run on 27c0610 (0 new, 0 gone). By shape: `claude -p` after `cd X &&` or an assignment 25, tmux launches of claude 36 (`tmux new-session -d ... "claude ..."`, `tmux new ...`, and one `tmux send-keys -l "claude --dangerously-skip-permissions ..."` loop), bare 0, `-c`/`-r` 0, launcher forms 0, and 2 commands that look up help of a subcommand (`claude agents --help`, `claude attach --help`, `claude logs --help`), refused since the allow-list is strict. Refused commands that look legitimate: those 2 only; each of the other 61 starts a session.
