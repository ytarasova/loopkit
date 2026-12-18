Handle `-h` and `--help` in `check-goal.py` and `check-pr.py` by printing the script docstring and exiting 0 before reading settings or goals.

| Change | Where |
| --- | --- |
| Handle `-h` and `--help` at the start of `main()` before loading settings or goals | `skills/write-goal/scripts/check-goal.py`, `skills/write-goal/scripts/check-pr.py` |
| Cover `-h` and `--help` without valid settings or goals for both scripts | `skills/write-goal/scripts/test_goal_kit.py` |

Upgrading: no manual action needed.
