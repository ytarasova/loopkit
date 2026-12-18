`progress.py` records each step's runner and model on its dispatch and finish lines.

| Change | Where |
| --- | --- |
| `dispatch <plan>.<step>` accepts optional `--runner <name>` and `--model <id>` flags (each one token of letters, digits, `.`, `_` and `-`, may not start with `-`, refused otherwise) and appends `; runner <name>, model <id>` to the Log stamp; without flags the line is unchanged. `report finish <n> --step <plan>.<step>` reads runner and model from the step's latest dispatch stamp and appends them at the end of the finish line. | `skills/write-goal/scripts/progress.py`, `skills/write-goal/templates/progress.md`, `skills/write-goal/scripts/test_goal_kit.py` |
