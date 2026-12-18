New `subagents` setting in `.claude/loopkit.json` (`"claude"` by default, or `"agy"` for all work dispatched below L3), with `subagent_command`, `subagent_models`, `subagent_models_allowed`, and `review_model_differs`, checked by `config.py` and `check-goal.py`.

| Change | Where |
| --- | --- |
| Added `subagents`, `subagent_command`, `subagent_models`, `subagent_models_allowed`, and `review_model_differs` to `DEFAULTS`, with validation refusing unknown values, the old `builder` key, empty start commands, missing agy models, disallowed or invalid model regexes, and equal build/review models when `review_model_differs` is true. | `skills/write-goal/scripts/config.py` |
| Allowed `Model: agy` on any step when `"subagents": "agy"` and refused `Model: agy` with a line naming `subagents` when `"claude"` or unset, keeping existing `haiku`, `sonnet`, and `opus` rules unchanged. | `skills/write-goal/scripts/check-goal.py`, `skills/write-goal/templates/master.md`, `skills/write-goal/scripts/test_goal_kit.py` |
