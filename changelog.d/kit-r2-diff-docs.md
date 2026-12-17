`check-pr.py` reads only the changed lines of a docs file against `risk_r2_diff`, so one edited entry no longer reads R2 because an unchanged line of its section matches.

| Change | Where |
| --- | --- |
| In a file matched by `not_code` or under `plans_dir`, `risk_r2_diff` is matched against the added and removed lines only, not the context lines `git diff -W` pulls in. Every other file keeps the whole hunk, so a change inside a risky function is still R2. | `skills/write-goal/scripts/check-pr.py`, `skills/write-goal/SKILL.md` |
| A test: a docs edit beside a matching unchanged heading reads R1, a docs edit whose own line matches is R2, a code edit inside a matching function is R2. | `skills/write-goal/scripts/test_goal_kit.py` |

Upgrading: a docs-only PR that was graded R2 only because an unchanged line near its edit matched a `risk_r2_diff` pattern may now claim R0 or R1. Nothing else changes.

