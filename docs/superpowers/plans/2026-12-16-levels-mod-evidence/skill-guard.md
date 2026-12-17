# Evidence: repo skills win (hooks/skill_guard.py)

Code commit: the PR head named in the PR body's Assurance; the checks listed there ran on that commit.

## Hook format and the switch (docs read, Claude Code docs)

- `hooks/hooks.json` at the plugin root is auto-loaded; `plugin.json` needs no `hooks` key. The `{"hooks": {...}}` wrapper is
  required. Source: https://code.claude.com/docs/en/plugins-reference.md
- PreToolUse deny: `{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny","permissionDecisionReason":"..."}}`.
  UserPromptSubmit: stdin `prompt`; block with `{"decision":"block","reason":"..."}`. A typed `/plugin:skill` arrives as typed.
  Source: https://code.claude.com/docs/en/hooks.md
- `userConfig` is supported in `plugin.json` (type, title, description, default ...); a hook reads a value as env
  `CLAUDE_PLUGIN_OPTION_<KEY>`, key uppercased: `CLAUDE_PLUGIN_OPTION_REPOSKILLSWIN`. Source: plugins-reference.md.
  `claude plugin validate .` (claude 2.1.351) passes with the `repoSkillsWin` option declared.
- Hooks fire in subagents too; stdin then carries `agent_id`. Source: hooks.md.
- Not verified: (a) the Skill tool's `tool_input` field name is not in the docs; the guard reads `skill`, falls back to `name`,
  keeps only the first word (`loopkit:x args` is skill `x`) and drops a leading `/`. A live `claude -p --plugin-dir` run to
  confirm it timed out after 100 s with no output. (b) How a false boolean option is exported is not in the docs, so the
  guard treats the variable as off when it is set to `""`, `0`, `false`, `off` or `no`, and on when unset; the env var
  `LOOPKIT_REPO_SKILLS_WIN` with the same values is the sure switch.

## Live runs (synthetic repo `app` with `.claude/skills/write-goal/SKILL.md`; `kit` is a checkout of this plugin, no repo skills)

On the owner's machine the same refusal was also run read-only in a real repo that has its own skill folder: refused,
naming that repo's skill; the same call in the plugin checkout was allowed.

```
$ cd app && echo '{"hook_event_name":"PreToolUse","tool_name":"Skill","tool_input":{"skill":"loopkit:write-goal"}}' | python3 "$GUARD"
{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "this repo has its own write-goal skill (.claude/skills/write-goal); use \"write-goal\", not \"loopkit:write-goal\""}}
[exit 0]

$ cd app && echo '{"hook_event_name":"UserPromptSubmit","prompt":"/loopkit:write-goal the repo"}' | python3 "$GUARD"
{"decision": "block", "reason": "this repo has its own write-goal skill (.claude/skills/write-goal); type \"/write-goal\", not \"loopkit:write-goal\""}
[exit 0]

$ cd kit && echo '{"hook_event_name":"PreToolUse","tool_name":"Skill","tool_input":{"skill":"loopkit:write-goal"}}' | python3 "$GUARD"
[exit 0]

$ cd app && echo '{"hook_event_name":"PreToolUse","tool_name":"Skill","tool_input":{"skill":"write-goal"}}' | python3 "$GUARD"
[exit 0]

$ cd kit && echo '{"hook_event_name":"UserPromptSubmit","prompt":"/loopkit:write-goal the repo"}' | python3 "$GUARD"
[exit 0]

$ cd app && echo '{"hook_event_name":"PreToolUse","tool_name":"Skill","tool_input":{"skill":"loopkit:write-goal"}}' | LOOPKIT_REPO_SKILLS_WIN=0 python3 "$GUARD"
[exit 0]
```

## Tests (Python 3.14.5, macOS)

The tests run git with every `GIT_*` variable removed, no global or system git config, `HOME` in the temp dir and
`GIT_CEILING_DIRECTORIES` at the temp root, so the user's git cannot change a result.

```
python3 -W error::DeprecationWarning -m unittest tests/test_skill_guard.py        -> Ran 28 tests, OK
TZ=UTC python3 -W error::DeprecationWarning -m unittest tests/test_skill_guard.py -> Ran 28 tests, OK
python3 skills/write-goal/scripts/test_goal_kit.py                                -> goal kit ok
```

CI runs the first on Python 3.10 and 3.14; 3.10 was not run locally.

## Mutation (hand mutations of hooks/skill_guard.py, one at a time, each reverted with `git checkout`)

14 of 14 killed.

1. name check (`NAME`) dropped: killed (path-name test)
2. `isfile(SKILL.md)` loosened to `exists(folder)`: killed
3. `name` field fallback dropped: killed
4. plugin-option env var dropped from the switch: killed
5. error path exits 1 instead of 0: killed
6. `tool_name == Skill` check dropped: killed
7. git top level replaced by cwd: killed (subfolder test)
8. prompt prefix `/loopkit:` loosened to "contains loopkit:": survived the first tests, killed after a test for `loopkit:write-goal` with no slash was added
9. `no` dropped from the off values: survived the first tests, killed after `no` was added to the test
10. leading `/` no longer stripped from the Skill name (a review finding): killed by the test added for it
11. `GIT_DIR` / `GIT_WORK_TREE` no longer removed from git's env (a review finding): survived with only `GIT_DIR` set, killed after the test set both
12. `""` dropped from the off values: killed (empty-option test)
13. an unset switch variable read as `""` (so unset means off): killed
14. the Skill field split on newlines instead of whitespace, so `loopkit:write-goal foo` is not matched: killed

Not covered: a skill named in a repo whose `.claude/skills/<name>` is a symlink is followed like a folder; a repo skill that
exists only in a parent directory above the git top level is not seen.
