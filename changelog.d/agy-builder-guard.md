`code_edit_guard.py` names the repo's configured `builder` in its refusal reason.

| Change | Where |
| --- | --- |
| When `.claude/loopkit.json` sets `"builder": "agy"`, the L2/L3 main-thread code-edit refusal tells the session to dispatch agy (`agy --dangerously-skip-permissions --model <model> -p`); unset, `"sonnet"`, unknown values, and unreadable or invalid settings files keep the sonnet wording without failing open. | `hooks/code_edit_guard.py`, `tests/test_code_edit_guard.py` |
