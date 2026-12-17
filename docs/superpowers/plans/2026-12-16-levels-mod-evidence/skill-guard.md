# Evidence: repo skills win (hooks/skill_guard.py)

Code commit: see the PR body's Assurance (later commits change only docs).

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
- Not verified: the Skill tool's `tool_input` field name is not in the docs; the guard reads `skill` and falls back to
  `name`. A live `claude -p --plugin-dir` run to confirm it timed out after 100 s with no output (not run to completion).

## Live runs (synthetic repo `app` with `.claude/skills/audit/SKILL.md`; `kit` is a checkout of this plugin, no repo skills)

On the owner's machine the same refusal was also run read-only in a real repo that has its own skill folder: refused,
naming that repo's skill; the same call in the plugin checkout was allowed.

```
$ cd app && echo '{"hook_event_name":"PreToolUse","tool_name":"Skill","tool_input":{"skill":"loopkit:audit"}}' | python3 "$GUARD"
{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "this repo has its own audit skill (.claude/skills/audit); use \"audit\", not \"loopkit:audit\""}}
[exit 0]

$ cd kit && echo '{"hook_event_name":"PreToolUse","tool_name":"Skill","tool_input":{"skill":"loopkit:audit"}}' | python3 "$GUARD"
[exit 0]

$ cd app && echo '{"hook_event_name":"PreToolUse","tool_name":"Skill","tool_input":{"skill":"audit"}}' | python3 "$GUARD"
[exit 0]

$ cd app && echo '{"hook_event_name":"UserPromptSubmit","prompt":"/loopkit:audit the repo"}' | python3 "$GUARD"
{"decision": "block", "reason": "this repo has its own audit skill (.claude/skills/audit); type \"/audit\", not \"loopkit:audit\""}
[exit 0]

$ cd kit && echo '{"hook_event_name":"UserPromptSubmit","prompt":"/loopkit:audit the repo"}' | python3 "$GUARD"
[exit 0]

$ cd app && echo '{"hook_event_name":"PreToolUse","tool_name":"Skill","tool_input":{"skill":"loopkit:audit"}}' | LOOPKIT_REPO_SKILLS_WIN=0 python3 "$GUARD"
[exit 0]
```

## Tests (Python 3.14.5, macOS)

```
python3 -W error::DeprecationWarning -m unittest tests/test_skill_guard.py        -> Ran 26 tests, OK
TZ=UTC python3 -W error::DeprecationWarning -m unittest tests/test_skill_guard.py -> Ran 26 tests, OK
python3 skills/write-goal/scripts/test_goal_kit.py                                -> goal kit ok
```

CI runs the first on Python 3.10 and 3.14; 3.10 was not run locally.

## Mutation (hand mutations of hooks/skill_guard.py, one at a time, each reverted with `git checkout`)

11 of 11 killed.

1. name check (`NAME`) dropped: killed (path-name test)
2. `isfile(SKILL.md)` loosened to `exists(folder)`: killed
3. `name` field fallback dropped: killed
4. plugin-option env var dropped from the switch: killed
5. error path exits 1 instead of 0: killed
6. `tool_name == Skill` check dropped: killed
7. git top level replaced by cwd: killed (subfolder test)
8. prompt prefix `/loopkit:` loosened to "contains loopkit:": survived the first tests, killed after a test for `loopkit:write-goal` with no slash was added
9. `no` dropped from the off values: survived the first tests, killed after `no` was added to the test
10. leading `/` and spaces no longer stripped from the Skill name (a review finding): killed by the test added for it
11. `GIT_DIR` / `GIT_WORK_TREE` no longer removed from git's env (a review finding): survived with only `GIT_DIR` set, killed after the test set both

Not covered: a skill named in a repo whose `.claude/skills/<name>` is a symlink is followed like a folder; a repo skill that
exists only in a parent directory above the git top level is not seen.
