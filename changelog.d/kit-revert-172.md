| Change | Where |
| --- | --- |
| The ratio check for the kit's scan timing tests is reverted: it flaked on main's release CI (the secret-scan input on Python 3.10). The 10 s CPU bounds are back until a steadier check exists. | `skills/write-goal/scripts/test_goal_kit.py` |

Upgrading: nothing to change.

