# ade migration notes

## What to delete
- Any vendored loopkit tests (`test_goal_kit.py`, any `test_*` under `skills/*/scripts`, or copies of loopkit's `tests/`), plus any CI job running `test_goal_kit.py`.
- Any `fitness` entry under `assurance` in `.claude/loopkit.json`.
- Any CI merge or release gates blocking landings (CI workflows remain informational; local verification gates merge).
- Any manual mutation testing or seeded-fault instructions.

## Settings (`.claude/loopkit.json`)
- `max_epics`: `2` (default; falls back to legacy `max_l3` when unset). `ade` enforces the concurrent epic limit per lead.
- `code_edit_exempt`: `[]` (default; `chief`/`lead` write no repo code; `epic`/`worker` edit in their own or sibling linked worktrees).
- `assurance`: remove `fitness` and keep real local checks; configure `"mutation": "none"` or `"mutation_levels": ["R2"]` as appropriate.

## Skill and workflow changes
- **No subagents:** no session dispatches subagents for build, fix, probe, research, plan, spec, or review.
- **Interactive sessions:** all sessions run interactively via `ade new` and are steered via `ade send <session> <text>` across terminal backends (`hive_send` stays Claude-to-Claude); epics (`epic`/`L3`) run on Neon (`agy`), Sonnet, or Opus by complexity.
- **Lead review & PRs:** project leads review in their own thread (R2 always; R1 touching checks, test gates, or shared code batched; R0 none); fix rounds return to the epic. New PR bodies include `Built by: <builder>`; level words `chief`, `lead`, `epic`, `worker` work alongside `L0`..`L3`.
