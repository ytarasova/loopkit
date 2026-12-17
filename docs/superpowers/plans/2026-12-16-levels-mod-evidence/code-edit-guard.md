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

## Mutation: 8 of 8 killed

Each mutant applied by hand to `hooks/code_edit_guard.py`, `tests/test_code_edit_guard.py` run, the mutant reverted.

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

```
mutation: 8 of 8 killed
```
