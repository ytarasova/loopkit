The kit's scan timing tests no longer depend on how fast the machine is.

| Change | Where |
| --- | --- |
| The adversarial-input checks of `check-pr.py` (secret scan, image scan, comment scan, mutation rule, release-notes rule) compare the best-of-3 CPU time on an input with the best-of-3 on its half-size twin and fail when the ratio reaches 3 (linear is about 2, quadratic about 4), instead of the fixed 10 s CPU bounds (a stopgap from the main fix, which had replaced a 3 s bound that a slow shared runner crossed). A half-size run under 20 ms fails with "input too small to time". One helper, `grows_linearly`, serves all five sites. | `skills/write-goal/scripts/test_goal_kit.py` |

Upgrading: nothing to change.
