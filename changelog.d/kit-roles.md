Roles and models, as text in the skills: at most three Claude layers (L1 on Opus, L2 and L3 on Sonnet), every session started on an explicit model, and relays that send blockers, decisions and rulings at once and the rest in digests.

| Change | Where |
| --- | --- |
| Layers, intake and goal creation by L1 and one fresh Opus subagent, the owner approving only scope changes, outward specs and R2, Opus only for intake, goal drafting, design decisions and R2 review. | `skills/supervise`, `skills/orchestrate`, `skills/intent`, `skills/write-goal` |
| Sessions start with an explicit `--model`; the supervisor's roll call switches an L2 or L3 session found on Opus; the brief names the session's model. | `skills/supervise`, `skills/orchestrate`, `skills/write-goal/templates/brief.md` |
| Workers follow `.claude/loopkit.json` `"subagents"` (`"claude"` default, or `"agy"` with `subagent_models.build` / `--risk` and Claude Code Sonnet on 429); an R2 review runs on Opus, not agy. | `skills/agy`, `skills/supervise`, `skills/orchestrate`, `skills/write-goal/templates/brief.md` |
| No serial waits: independent work runs at once, ready drafts are readied, waits name what they wait on. | `skills/supervise`, `skills/orchestrate`, `skills/write-goal/templates/brief.md` |
| Workers stop their background servers by pid; the L3 starts long-lived stacks; a worker idle 10 minutes is stopped. | `skills/supervise`, `skills/orchestrate`, `skills/write-goal/templates/brief.md` |
| The write-goal Common mistakes table moves to `references/mistakes.md`, to keep SKILL.md under 500 lines. | `skills/write-goal` |

Upgrading: nothing to change.

