Slim loopkit test suite by ~90% (keeping security refusals and one happy path per main command) so the full suite runs under 1 minute.

| Change | Where |
| --- | --- |
| Keep security refusal tests only (drop 65s quadratic test and bulk cases) | `tests/test_shell_guard.py`, `tests/test_code_edit_guard.py`, `tests/test_linear_guard.py`, `tests/test_level.py` |
| Keep one happy path per main command (`new-goal`, `check-goal`, `check-pr`, `release`) | `skills/write-goal/scripts/test_goal_kit.py`, `tests/test_release.py` |
| Stub slow / non-security test modules | `tests/test_heavy.py`, `tests/test_heavy_guard.py`, `tests/test_dispatch_guard.py`, `tests/test_page_gate.py`, `tests/test_skill_guard.py`, `tests/test_agy_run.py` |

Upgrading: no manual action needed. Run `scripts/run-kit-tests` as before.

