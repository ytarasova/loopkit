`code_edit_guard.py` names the repo's configured `subagents` runner in its refusal reason.

| Change | Where |
| --- | --- |
| When `.claude/loopkit.json` sets `"subagents": "agy"`, the L2/L3 main-thread code-edit refusal tells the session to dispatch agy with the repo's `subagent_command` (default `agy --dangerously-skip-permissions -p`) and `--model <build>` when `subagent_models.build` is set; unset, `"claude"`, unknown or legacy `"builder"` values, non-string `subagent_command`, and unreadable or invalid settings files keep the sonnet wording without failing open. | `hooks/code_edit_guard.py`, `tests/test_code_edit_guard.py` |
