Rename the `orchestrator` role and skill to `lead` (`project lead` in prose), moving `skills/orchestrate/SKILL.md` to `skills/lead/SKILL.md` with a one-release pointer at `skills/orchestrate/SKILL.md`.

| Change | Where |
| --- | --- |
| Move `skills/orchestrate/SKILL.md` to `skills/lead/SKILL.md` (`name: lead`) and leave a thin `skills/orchestrate/SKILL.md` pointer (`renamed to lead: use /loopkit:lead`); keep `skills/orchestrate/hive-rule.md` in place | `skills/lead/SKILL.md`, `skills/orchestrate/SKILL.md`, `skills/orchestrate/hive-rule.md`, `tests/test_hive.py` |
| Accept `lead_model` as an alias for `"orchestrator"` in `config.py`, `--lead-model` alongside `--orchestrator` in `new-goal.py`, and `Lead:` alongside `Orchestrator:` (plus `lead` in `NOT_BUILD`) in `check-goal.py`; keep `gemini-pro-orchestrator-neon` and `.claude/loopkit.json` `"orchestrator"` intact | `skills/write-goal/scripts/config.py`, `skills/write-goal/scripts/new-goal.py`, `skills/write-goal/scripts/check-goal.py` |
| Update role wording from `orchestrator` to `project lead` across skills, templates, and `README.md` | `skills/supervise/SKILL.md`, `skills/write-goal/SKILL.md`, `skills/write-goal/models.md`, `skills/write-goal/templates/master.md`, `skills/adopt/SKILL.md`, `skills/adopt/rollout.md`, `skills/intent/template.md`, `skills/optimize/contract.md`, `README.md` |

Upgrading: `/loopkit:orchestrate` points to `/loopkit:lead` for one release; existing `"orchestrator"` settings, `Orchestrator:` headers, and `--orchestrator` flags keep working.
