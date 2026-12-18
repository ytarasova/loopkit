`code_edit_guard.py` names the repo's configured `subagents` runner in its refusal reason.

| Change | Where |
| --- | --- |
| When `.claude/loopkit.json` sets `"subagents": "agy"`, the L2/L3 main-thread code-edit refusal tells the session to dispatch `agy (<command> --model <id> -p)` using `subagent_command` (default `agy --dangerously-skip-permissions`, stripping a single trailing ` -p` from older settings) and `subagent_models.build` (or `<the step's model>` when it is a risk table, missing, or not a non-empty string); unset, `"claude"`, unknown or legacy `"builder"` values, non-string `subagent_command`, and unreadable or invalid settings files keep the sonnet wording without failing open. | `hooks/code_edit_guard.py`, `tests/test_code_edit_guard.py` |
