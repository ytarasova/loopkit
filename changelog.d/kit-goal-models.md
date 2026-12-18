`check-goal.py` accepts five gemini models on a plan step's `Model:` line, as whole tokens, besides haiku, sonnet and opus.

| Change | Where |
| --- | --- |
| A step's `Model:` line may name `gemini-pro-orchestrator-neon`, `gemini-4-neon-high`, `gemini-4-neon-xhigh`, `gemini-4-hydrogen-high` or `gemini-4-hydrogen-low`; any other gemini name or level (`gemini-cli`, `gemini`, `gemini-4-neon-low`, `gemini-4-neon-xhigh-low`) is still refused. The no-build-on-opus-or-fable rule is unchanged. | `skills/write-goal/scripts/check-goal.py`, `skills/write-goal/models.md`, `skills/orchestrate/SKILL.md`, `README.md` |
| Test: each name accepted, ten near-misses refused | `skills/write-goal/scripts/test_goal_kit.py` |

