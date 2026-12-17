New `builder` setting in `.claude/loopkit.json` (`"sonnet"` by default, or `"agy"`), checked by `config.py` and `check-goal.py`.

| Change | Where |
| --- | --- |
| Added `"builder": "sonnet"` to `DEFAULTS` and validation refusing values other than `"sonnet"` or `"agy"`. | `skills/write-goal/scripts/config.py` |
| Allowed `Model: agy` on build steps when `"builder": "agy"`, refusing design, review, diagnosis or orchestration titles on `Model: agy` and refusing `Model: agy` when `builder` is `"sonnet"` or unset. | `skills/write-goal/scripts/check-goal.py`, `skills/write-goal/templates/master.md`, `skills/write-goal/scripts/test_goal_kit.py` |
