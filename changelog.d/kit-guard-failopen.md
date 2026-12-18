`hooks/code_edit_guard.py` now fails closed with default settings on any configuration error instead of failing open.

| Change | Where |
| --- | --- |
| Catch `(SystemExit, Exception)` and validate a dict result in `repo_config()` so config errors (such as `RecursionError` on deeply nested JSON, `ImportError`, `TypeError`, or a non-dict config) fall back to `{}` and deny main-thread code edits with the default settings and wording. | `hooks/code_edit_guard.py`, `tests/test_code_edit_guard.py` |

Upgrading: nothing to change.

