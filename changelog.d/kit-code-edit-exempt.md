Allow repos to exempt configured levels (for example `chief`) from the code-edit guard via `code_edit_exempt` in `.claude/loopkit.json`.

| Change | Where |
| --- | --- |
| Default and validate `code_edit_exempt` setting | `skills/write-goal/scripts/config.py` |
| Allow repo code edits when session level is in `code_edit_exempt` | `hooks/code_edit_guard.py` |
| Test listed vs unlisted `chief` exemptions | `tests/test_code_edit_guard.py` |

Upgrading: no manual action needed; default `code_edit_exempt` is `[]`. Set `"code_edit_exempt": ["chief"]` in `.claude/loopkit.json` where a repo exempts `chief`.

