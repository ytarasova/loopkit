Update skills, templates, and the code-edit guard refusal text for a lead-led, no-subagent agent hierarchy, retire adopting-repo kit tests, and remove manual mutation testing.

| Change | Where |
| --- | --- |
| Remove subagent dispatch across skills and templates (lead reviews in its own thread; all sessions interactive and visible via `ade new`, no `agy -p`/one-shot `agy-run`/hidden background processes; leads steer via `ade send <session> <text>` instead of raw `tmux`, while `hive_send` stays Claude-to-Claude; sizeable epics on Neon, Sonnet, or Opus chosen by the lead; hourly lead report to chief; `max_epics` = 2 / `max_l3` fallback; idle lead stops itself). | `skills/orchestrate/SKILL.md`, `skills/supervise/SKILL.md`, `skills/agy/SKILL.md`, `skills/write-goal/SKILL.md`, `skills/write-goal/templates/brief.md`, `skills/write-goal/templates/goal-pr.md`, `skills/write-goal/templates/goal-production.md`, `skills/analysis-synthesis/SKILL.md`, `skills/intent/SKILL.md`, `skills/optimize/SKILL.md` |
| Remove adopting-repo `test_goal_kit.py` prove-it and `fitness` assurance wording (add "What a repo can delete" list), remove manual mutation testing / seeded faults / time boxes / `Not run:` lines, and update `code_edit_guard.py` refusal text only. | `skills/adopt/SKILL.md`, `skills/adopt/CONSTITUTION.md`, `skills/adopt/rollout.md`, `skills/write-goal/references/evidence.md`, `hooks/code_edit_guard.py` |

Upgrading: adopting repos may delete any vendored kit test copy, CI job running `test_goal_kit.py`, and `fitness` assurance entry in `.claude/loopkit.json`.

