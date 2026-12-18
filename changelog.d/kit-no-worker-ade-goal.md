Drop the `worker` level from skills and templates, switch epic startup instructions to `ade goal <goal.txt>`, and keep lead-in-own-thread review with no subagents (wording only; Python code unchanged).

| Change | Where |
| --- | --- |
| Remove `worker` level wording and state three active roles (`chief`, `lead`, `epic` — one epic per goal set with `/goal`, building everything itself, no worker sessions or subagents) | `skills/orchestrate/SKILL.md`, `skills/orchestrate/hive-rule.md`, `skills/agy/SKILL.md`, `skills/supervise/SKILL.md`, `skills/write-goal/SKILL.md`, `skills/write-goal/templates/brief.md`, `skills/write-goal/templates/master.md`, `skills/write-goal/templates/goal-pr.md`, `skills/write-goal/templates/goal-production.md`, `skills/write-goal/owner-reader.md`, `skills/write-goal/models.md`, `skills/analysis-synthesis/SKILL.md` |
| Switch epic launch instructions from `ade new` plus a typed brief to `ade goal <goal.txt>` (sets `/goal` by tmux) | `skills/orchestrate/SKILL.md`, `skills/agy/SKILL.md`, `skills/supervise/SKILL.md`, `skills/write-goal/SKILL.md`, `skills/write-goal/templates/brief.md`, `skills/write-goal/templates/master.md`, `skills/write-goal/models.md` |

Upgrading: no manual action needed; code continues accepting `worker` for existing setups.
