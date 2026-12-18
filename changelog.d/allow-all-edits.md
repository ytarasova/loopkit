Every session may edit files: the code edit guard is gone (Yana, 2026-12-18: "in loopkit allow all agents make edits!!!"). The chief and the project lead no longer get refused on Edit or Write.

| Change | Where |
| --- | --- |
| Remove the Edit/Write hook and the guard | `hooks/hooks.json`, `hooks/code_edit_guard.py` |
| Remove its test | `tests/test_code_edit_guard.py` |

Upgrading: no manual action needed. A repo's `code_edit_exempt` setting is now ignored.
