Adopt the `product engineer` (`product-engineer`) role name and `max_product_engineers` setting alias alongside existing aliases, update role wording across skills, templates, `README.md`, and guard messages, and launch goals via `ade goal <goal.txt>`.

| Change | Where |
| --- | --- |
| Map `product-engineer` to `L3` alongside `epic`/`worker`/`L3` in `hooks/level.py` and `config.py`; accept and validate `max_product_engineers` with `max_epics`/`max_l3` aliases (new key wins) | `hooks/level.py`, `skills/write-goal/scripts/config.py`, `skills/write-goal/scripts/new-goal.py`, `skills/write-goal/scripts/check-goal.py`, `hooks/code_edit_guard.py` |
| Update skills, templates, and `README.md` to `chief`, `project lead`, and `product engineer` (`product-engineer` token), drop the `worker` level from docs while keeping `epic` as a work size, and start goals via `ade goal <goal.txt>` | `skills/orchestrate/SKILL.md`, `skills/orchestrate/hive-rule.md`, `skills/agy/SKILL.md`, `skills/supervise/SKILL.md`, `skills/write-goal/SKILL.md`, `skills/write-goal/models.md`, `skills/write-goal/owner-reader.md`, `skills/write-goal/templates/brief.md`, `skills/write-goal/templates/master.md`, `skills/write-goal/templates/goal-pr.md`, `skills/write-goal/templates/goal-production.md`, `skills/analysis-synthesis/SKILL.md`, `skills/adopt/SKILL.md`, `skills/adopt/rollout.md`, `skills/optimize/SKILL.md`, `README.md` |
| Test `product-engineer` -> `L3` in env, plan headers, code-edit guard, `new-goal.py`, and `max_product_engineers` precedence | `tests/test_level.py`, `tests/test_code_edit_guard.py`, `skills/write-goal/scripts/test_goal_kit.py` |

Upgrading: `product-engineer` and `max_product_engineers` are accepted alongside `epic`, `worker`, `max_epics`, and `max_l3`; no existing config breaks.
