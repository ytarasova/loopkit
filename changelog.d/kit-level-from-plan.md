Fall back to default `docs/plans` in `hooks/level.py` `from_plan()` when `.claude/loopkit.json` is malformed, invalid, or cannot be loaded.

| Change | Where |
| --- | --- |
| Catch `(SystemExit, Exception)` around `config.load()` in `from_plan()` and fall back to `{"plans_dir": "docs/plans"}` | `hooks/level.py` |
| Cover all four new level words (`chief`, `lead`, `epic`, `worker`) and broken/invalid/deeply-nested `.claude/loopkit.json` fallback in `from_plan()` | `tests/test_level.py` |

Upgrading: no manual action needed.
