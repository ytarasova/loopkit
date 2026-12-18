# Ark migration notes

## What to delete
- Any vendored loopkit tests (`test_goal_kit.py`, any `test_*` under `skills/*/scripts`, or copies of loopkit's `tests/`), plus any CI job running `test_goal_kit.py`.
- Any `fitness` entry under `assurance` in `.claude/loopkit.json`.
- Any CI check-wait or merge/release gates blocking landings (CI workflows remain informational; local verification gates merge and release).
- Any manual mutation testing, seeded-fault, or time-box instructions from local repo docs or templates.

## Settings (`.claude/loopkit.json`)
- `max_epics`: `2` (default; falls back to legacy `max_l3` when unset; enforced in `ade`).
- `code_edit_exempt`: `[]` (default; chief/lead main threads do not edit code; epics edit in their own or sibling linked worktrees).
- `assurance`: remove `fitness` and keep the real local checks (such as `tests`, `coverage`, `mutation`, `lint`, `typecheck`, `violations`, `security`).
- `mutation_levels`: `["R2"]` where automated diff mutation runs at R2 only (default `["R1", "R2"]`).

## Skill and workflow changes
- **No subagents:** no session dispatches subagents for build, fix, probe, research, plan, spec, or review.
- **Interactive sessions:** leads start sizeable `epic` (`L3`) sessions on Neon (`agy`), Sonnet, or Opus (chosen by complexity) via `ade new` and steer via `ade send <session> <text>` (`hive_send` stays Claude-to-Claude).
- **Lead review & PRs:** project leads review in their own thread (R2 always; R1 touching checks, test gates, or shared code batched; R0 none); fix rounds return to the epic. New PR bodies include `Built by: <builder>`; level words `chief`, `lead`, `epic`, `worker` work alongside `L0`..`L3`.
