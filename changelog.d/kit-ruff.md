| Change | Where |
| --- | --- |
| `ruff check .` runs the bug-finding rules (pyflakes F and syntax errors E9) locally in about 0.2 s and in CI's new `lint` job, ruff pinned to 0.15.20. `ruff.toml` sets the rules and target py310. The seven findings it had (two unused imports, three f-strings with no placeholder, two unused variables) are fixed. | `ruff.toml`, `.github/workflows/ci.yml`, `skills/write-goal/SKILL.md`, `scripts/release.py`, `skills/write-goal/scripts/check-goal.py`, `skills/write-goal/scripts/test_goal_kit.py`, `tests/test_heavy.py`, `tests/test_release.py` |

Upgrading: nothing to change. A repo with its own copy of the kit may add `ruff check .` to its checks.

