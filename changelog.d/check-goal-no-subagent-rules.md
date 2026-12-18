`check-goal.py` drops its three subagent-era rules (Yana, 2026-12-18: "yes!!!"): a master plan no longer needs a lead model under "## Models", a step no longer needs a "Model:" line, and a step on opus or fable is no longer refused as a build step. No subagent runs a step; the session holding the goal builds every step.

| Change | Where |
| --- | --- |
| Remove the lead-model, per-step model and big-model-step checks and their patterns | `skills/write-goal/scripts/check-goal.py` |

Upgrading: no manual action needed. Goals that failed only these rules now pass.
