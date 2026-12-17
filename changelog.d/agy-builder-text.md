Skills, templates, `adopt` and the README now name the repo's `builder` setting (`"sonnet"` by default, or `"agy"`) and document how an agy builder step starts, edits files, is watched, and falls back to sonnet.

| Change | Where |
| --- | --- |
| Build steps now go to the repo's `builder` (`"sonnet"` by default, haiku when mechanical, or `"agy"`) instead of a fixed sonnet subagent; added "An agy builder" covering the start command (`agy --dangerously-skip-permissions --model <model> -p`), why `--model` is named, what the flag turns off, the file-edit rule, 10-minute watch and sonnet fallback, and reporting. | `skills/write-goal/SKILL.md`, `skills/write-goal/models.md`, `skills/write-goal/subagents.md`, `skills/write-goal/templates/goal-pr.md`, `skills/write-goal/templates/goal-production.md`, `skills/orchestrate/SKILL.md`, `skills/supervise/SKILL.md`, `skills/adopt/SKILL.md`, `skills/adopt/rollout.md`, `README.md` |
