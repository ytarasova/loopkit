# Evidence: the heavy guard (hooks/heavy_guard.py)

Code commit: c831c42 (hook and tests; later commits change only this file).

## Plugin loading: no `hooks` key needed

`hooks/hooks.json` at the plugin root is loaded by Claude Code on its own. Sources, both in this machine's plugin store:

- `~/.claude/plugins/marketplaces/claude-plugins-official/plugins/learning-output-style/`: `.claude-plugin/plugin.json` has
  only name, version, description, author; `hooks/hooks.json` carries a `SessionStart` hook with
  `"command": "bash \"${CLAUDE_PLUGIN_ROOT}/hooks-handlers/session-start.sh\""`.
- `~/.claude/plugins/cache/claude-code-warp/warp/2.1.0/`: same shape, no `hooks` key in `plugin.json`.
- The official plugin-dev skill (`.../plugins/plugin-dev/skills/hook-development/SKILL.md`, "Plugin Hook Configuration"):
  "In plugins, define hooks in `hooks/hooks.json`". The file uses the wrapper form `{"hooks": {"PreToolUse": [...]}}`.

`claude --help` documents nothing on this; the two shipped plugins and that skill are the evidence. Not run: an
install of this plugin into a live session (the plugin is not installed from this branch).

## Live runs (the real checks list `~/.local/state/ark-heavy.lock.checks`, read only; nothing it names ran)

```
$ echo '{"tool_name":"Bash","tool_input":{"command":"make pre-queue"},"cwd":"/Users/ytarasova/Projects/ark.worktrees/copy/ptl-205-gate"}' | python3 hooks/heavy_guard.py
{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "heavy guard: `make pre-queue` is a heavy check in /Users/ytarasova/Projects/ark: run it as `heavy ptl-205-gate make pre-queue` (or `loopkit heavy ptl-205-gate ...`), so one runs at a time."}}
[exit 0]

$ echo '{"tool_name":"Bash","tool_input":{"command":"heavy ptl-205-gate make pre-queue"},"cwd":"/Users/ytarasova/Projects/ark.worktrees/copy/ptl-205-gate"}' | python3 hooks/heavy_guard.py
[exit 0]

$ echo '{"tool_name":"Bash","tool_input":{"command":"gitleaks detect --no-banner"},"cwd":"/Users/ytarasova/Projects/loopkit.worktrees/kit/0.14-heavy-guard"}' | python3 hooks/heavy_guard.py
{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "heavy guard: a full-history gitleaks scan burns every core; scan the branch only: `/opt/homebrew/bin/gitleaks detect --no-banner --redact --log-opts origin/main..HEAD`, and in ark under `heavy <who> ...`."}}
[exit 0]

$ echo '{"tool_name":"Bash","tool_input":{"command":"/opt/homebrew/bin/gitleaks detect --no-banner --redact --log-opts origin/main..HEAD"},"cwd":"/Users/ytarasova/Projects/loopkit.worktrees/kit/0.14-heavy-guard"}' | python3 hooks/heavy_guard.py
[exit 0]

$ echo '{"tool_name":"Bash","tool_input":{"command":"bunx tsc --noEmit"},"cwd":"/Users/ytarasova/Projects/loopkit.worktrees/kit/0.14-heavy-guard"}' | python3 hooks/heavy_guard.py
[exit 0]
```

## Tests (Python 3.14.5, macOS)

```
python3 -W error::DeprecationWarning -m unittest tests/test_heavy_guard.py        -> Ran 21 tests, OK
TZ=UTC python3 -W error::DeprecationWarning -m unittest tests/test_heavy_guard.py -> Ran 21 tests, OK
python3 skills/write-goal/scripts/test_goal_kit.py                                -> goal kit ok
```

CI runs the first on Python 3.10 and 3.14; 3.10 was not run locally.

## Mutation (hand mutations of hooks/heavy_guard.py, one at a time, each reverted with `git checkout`)

12 of 13 killed.

1. prefix match reduced to the first word: killed
2. repo check dropped from the list rule: killed
3. `loopkit heavy` allow clause broken: SURVIVED
4. `--log-opts` removed from the not-history flags: killed
5. `--log-opts=X` form (split on `=`) removed: killed
6. `env -u X` option argument not skipped: survived the first tests, killed after a test for it was added
7. `timeout` duration not skipped: killed
8. `nice -n N` argument not skipped: killed
9. `cd` no longer changes the folder: killed
10. `bash -c '...'` no longer recursed into: killed
11. unparseable-command gitleaks fallback off: killed
12. a bad header keeps the previous section open: survived the first tests, killed after a test for it was added
13. the `tool_name == Bash` check removed: killed

Survivor: loopkit heavy clause, equivalent mutant: a command starting with `loopkit` never matches a list line or gitleaks, so the clause changes no outcome; it is kept because the owner asked for `loopkit heavy` to be named as allowed.

Not covered: `sudo`, `xargs` and `$VAR` command names are not unwrapped; a heavy check behind them is not refused.
