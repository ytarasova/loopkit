# ade migration notes

## What to delete
- Any vendored loopkit tests (`test_goal_kit.py`, any `test_*` under `skills/*/scripts`, or copies of loopkit's `tests/`), plus any CI job running `test_goal_kit.py`.
- Any `fitness` entry under `assurance` in `.claude/loopkit.json`.
- Any CI merge or release gates blocking landings (CI workflows remain informational; local verification gates merge).
- Any manual mutation testing or seeded-fault instructions.

## Settings (`.claude/loopkit.json`)
- `max_product_engineers`: `2` (default; accepts `max_epics` and `max_l3` aliases). `ade` enforces the concurrent product engineer limit per project lead.
- `code_edit_exempt`: `[]` (default; `chief`/`lead` write no repo code; `product-engineer` sessions edit in their own or sibling linked worktrees).
- `assurance`: remove `fitness` and keep real local checks; configure `"mutation": "none"` or `"mutation_levels": ["R2"]` as appropriate.

## Skill and workflow changes
- **No subagents:** no session dispatches subagents for build, fix, probe, research, plan, spec, or review.
- **Interactive sessions:** all product engineers run interactively via `ade goal <goal.txt>` (sets `/goal` by tmux, not `ade new` plus a typed brief) and are steered via `ade send <session> <text>` across terminal backends (`hive_send` stays Claude-to-Claude); product engineers (`product-engineer`/`L3`) run on Neon (`agy`), Sonnet, or Opus by complexity. Use `/loopkit:lead` (legacy `/loopkit:orchestrate` points there for one release).
- **Lead review & PRs:** project leads review in their own thread (R2 always; R1 touching checks, test gates, or shared code batched; R0 none); fix rounds return to the product engineer. New PR bodies include `Built by: <builder>`; level words `chief`, `lead`, `product-engineer` (plus legacy `epic`, `worker`) work alongside `L0`..`L3`.
