# Code-edit guard: live evidence

The hook run as Claude Code runs it: hook JSON on stdin, `LOOPKIT_LEVEL` and `LOOPKIT_SESSION` in the env, `GIT_CONFIG_GLOBAL=/dev/null`.
`$R` is a synthetic git repo (`git init`, one empty `src/` folder); `$SCRATCH` is a folder in no git tree. No line after the command
but the exit means the write is allowed.

## L3 and L2 main thread: a write to code in the git tree is refused (an absolute path, and a relative one resolved against cwd)

```
$ echo '{"tool_name":"Write","tool_input":{"file_path":"$R/src/x.py"},"cwd":"$R"}' | LOOPKIT_LEVEL=L3 LOOPKIT_SESSION=x python3 hooks/code_edit_guard.py
{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "loopkit: this L3 session's main thread writes no code. The owner: \"can we make sure we don't use opus models for actual buildin\" and \"that should be part of loopkit\". Dispatch a sonnet subagent (haiku when mechanical) for this edit; plans, progress, evidence and page files are yours."}}
[exit 0]
$ echo '{"tool_name":"Edit","tool_input":{"file_path":"src/x.py"},"cwd":"$R"}' | LOOPKIT_LEVEL=L2 LOOPKIT_SESSION=x python3 hooks/code_edit_guard.py
{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "loopkit: this L2 session's main thread writes no code. The owner: \"can we make sure we don't use opus models for actual buildin\" and \"that should be part of loopkit\". Dispatch a sonnet subagent (haiku when mechanical) for this edit; plans, progress, evidence and page files are yours."}}
[exit 0]
$ echo '{"tool_name":"NotebookEdit","tool_input":{"notebook_path":"$R/n.ipynb"},"cwd":"$R"}' | LOOPKIT_LEVEL=L3 LOOPKIT_SESSION=x python3 hooks/code_edit_guard.py
{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "loopkit: this L3 session's main thread writes no code. The owner: \"can we make sure we don't use opus models for actual buildin\" and \"that should be part of loopkit\". Dispatch a sonnet subagent (haiku when mechanical) for this edit; plans, progress, evidence and page files are yours."}}
[exit 0]
```

## A subagent (`agent_id` set), L1, a plan file, a `.claude/loopkit/` file and a path in no git tree are allowed

```
$ echo '{"tool_name":"Write","tool_input":{"file_path":"$R/src/x.py"},"cwd":"$R","agent_id":"agent-1"}' | LOOPKIT_LEVEL=L3 LOOPKIT_SESSION=x python3 hooks/code_edit_guard.py
[exit 0]
$ echo '{"tool_name":"Write","tool_input":{"file_path":"$R/src/x.py"},"cwd":"$R"}' | LOOPKIT_LEVEL=L1 LOOPKIT_SESSION=x python3 hooks/code_edit_guard.py
[exit 0]
$ echo '{"tool_name":"Write","tool_input":{"file_path":"$R/docs/plans/p.md"},"cwd":"$R"}' | LOOPKIT_LEVEL=L3 LOOPKIT_SESSION=x python3 hooks/code_edit_guard.py
[exit 0]
$ echo '{"tool_name":"Write","tool_input":{"file_path":"$R/.claude/loopkit/x"},"cwd":"$R"}' | LOOPKIT_LEVEL=L3 LOOPKIT_SESSION=x python3 hooks/code_edit_guard.py
[exit 0]
$ echo '{"tool_name":"Write","tool_input":{"file_path":"$SCRATCH/notes.md"},"cwd":"$R"}' | LOOPKIT_LEVEL=L3 LOOPKIT_SESSION=x python3 hooks/code_edit_guard.py
[exit 0]
```

## After review round 1: `.git/` is refused (but its pages folder), and the allow rules read the path from the repo top

The reason is cut here to its first words; no line means allowed.

```
$ echo '{"tool_name":"Write","tool_input":{"file_path":"$R/.git/hooks/pre-commit"},"cwd":"$R"}' | LOOPKIT_LEVEL=L3 LOOPKIT_SESSION=x python3 hooks/code_edit_guard.py
{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "loopkit: this L3 session's main thre
[exit 0]
$ echo '{"tool_name":"Write","tool_input":{"file_path":"$R/.git/loopkit/pages/x"},"cwd":"$R"}' | LOOPKIT_LEVEL=L3 LOOPKIT_SESSION=x python3 hooks/code_edit_guard.py
[exit 0]
$ echo '{"tool_name":"Write","tool_input":{"file_path":"$R/src/plans/x.py"},"cwd":"$R"}' | LOOPKIT_LEVEL=L3 LOOPKIT_SESSION=x python3 hooks/code_edit_guard.py
{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "loopkit: this L3 session's main thre
[exit 0]
$ echo '{"tool_name":"Write","tool_input":{"file_path":"$R/src/.claude/loopkit/x"},"cwd":"$R"}' | LOOPKIT_LEVEL=L3 LOOPKIT_SESSION=x python3 hooks/code_edit_guard.py
{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "loopkit: this L3 session's main thre
[exit 0]
$ echo '{"tool_name":"Write","tool_input":{"file_path":"$R/docs/superpowers/plans/p.md"},"cwd":"$R"}' | LOOPKIT_LEVEL=L3 LOOPKIT_SESSION=x python3 hooks/code_edit_guard.py
[exit 0]
```

## Mutation: 12 of 12 killed

Each mutant applied by hand to `hooks/code_edit_guard.py` (the last to `hooks/hooks.json`), `tests/test_code_edit_guard.py` run, the mutant reverted.
Rows 9 to 12 are the round-1 rules.

| Mutant | Killed by |
|---|---|
| main-thread check removed (`agent_id` ignored) | test_subagent_allowed |
| level check widened to L1 | test_l1_l0_and_no_level_allowed |
| `plans/` exemption removed | test_session_files_allowed, test_relative_path_resolved_against_cwd |
| `/.claude/loopkit/` exemption removed | test_session_files_allowed |
| pages exemption always false | test_pages_folder_allowed |
| "in no git tree" answers refuse | test_path_in_no_git_tree_allowed, test_broken_git_fails_open, test_pages_folder_allowed, test_relative_path_resolved_against_cwd |
| `notebook_path` not read | test_notebook_path_refused |
| relative path not resolved against cwd | test_relative_path_resolved_against_cwd |
| `.git/` allowed (inside-git-dir answers allow) | test_git_dir_refused_except_pages |
| allow rules matched anywhere in the path, not from the repo top | test_allow_rules_are_relative_to_the_repo_top |
| configured `plans_dir` ignored (default only) | test_configured_plans_dir_allowed |
| missing comma in `hooks/hooks.json` | test_hooks_json_registers_the_guard |

```
mutation: 12 of 12 killed
```
