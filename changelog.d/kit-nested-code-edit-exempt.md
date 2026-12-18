Nested git repos without their own `code_edit_exempt` setting now inherit the enclosing repo's `code_edit_exempt` in `hooks/code_edit_guard.py`.

| Change | Where |
| --- | --- |
| Walk enclosing git repositories in `repo_exempt()` when `code_edit_exempt` is unset in `.claude/loopkit.json` (while keeping explicit overrides, `.git` protection, and broken-config fail-closed behaviour) | `hooks/code_edit_guard.py` |
| Cover nested repo inheritance, explicit empty override, `.git` refusal, and broken-config fail-closed behaviour | `tests/test_code_edit_guard.py` |

Upgrading: no manual action needed. A nested repo or module inside an outer repo that sets `code_edit_exempt` inherits it unless the nested repo sets or breaks its own `code_edit_exempt`.
