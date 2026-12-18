`code_edit_guard.py` names the repo's configured `subagents` runner in its refusal reason.

| Change | Where |
| --- | --- |
| When `.claude/loopkit.json` sets `"subagents": "agy"`, the L2/L3 main-thread code-edit refusal tells the session to dispatch `agy (<command> --model <id> -p)` using a validated `subagent_command` (default `agy --dangerously-skip-permissions` when unset) and `subagent_models.build` (or `<the step's model>` when it is a risk table, missing, or not a valid model ID of at most 128 characters); unset, `"claude"`, unknown or legacy `"builder"` values, invalid or blank `subagent_command` (including commands with `-p`, `--print`, `--model`, control characters, shell metacharacters, unbalanced quotes, or over 256 characters), and unreadable or invalid settings files keep the sonnet wording without failing open. | `hooks/code_edit_guard.py`, `tests/test_code_edit_guard.py` |
