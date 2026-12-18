Exclude all loopkit tests when copying the kit into adopting repositories (`test_goal_kit.py`, any `test_*` under `skills/*/scripts`, and loopkit's `tests/`).

| Change | Where |
| --- | --- |
| Add `copy_kit.py` helper and CLI excluding `test_*`, `tests`, and `__pycache__` when copying kit files | `scripts/copy_kit.py` |
| Verify kit copies exclude `test_goal_kit.py`, synthetic `skills/*/scripts/test_*`, and `tests/` while keeping kit scripts | `tests/test_copy_kit.py` |
| Update `kit-in-a-repo` CI job to copy via `scripts/copy_kit.py` and verify no `test_*` files are copied | `.github/workflows/ci.yml` |
| State the no-kit-tests rule and list `test_goal_kit.py`, `skills/*/scripts/test_*`, and vendored `tests/` in "What a repo can delete" | `skills/adopt/SKILL.md`, `skills/adopt/rollout.md` |

Upgrading: adopting repositories may delete `test_goal_kit.py`, any `test_*` under `skills/*/scripts`, any vendored copy of loopkit's `tests/`, and any CI job running them.
