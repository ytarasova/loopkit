An L3 goal session may run on Sonnet. A master plan headed `Level: L3.` may name `Orchestrator: Sonnet 5.5`; Opus and Fable stay allowed, and other levels are unchanged.

| Change | Where |
| --- | --- |
| `check-goal.py` accepts a Sonnet orchestrator on an L3 master plan only. | `skills/write-goal/scripts/check-goal.py` |
| The goal templates say the session "plans, dispatches, reports" instead of "orchestrates". | `skills/write-goal/templates/goal-pr.md`, `goal-production.md` |
| The models page says an L3 may run on Sonnet. | `skills/write-goal/models.md` |

Upgrade note: nothing to do. An existing goal checks as before; to put an L3 on Sonnet, scaffold it with `new-goal.py --orchestrator "Sonnet 5.5"`.
