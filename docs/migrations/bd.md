# bd migration notes

## What to delete
- Any vendored loopkit tests (`test_goal_kit.py`, any `test_*` under `skills/*/scripts`, or copies of loopkit's `tests/`), plus any CI job running `test_goal_kit.py`.
- Any `fitness` entry under `assurance` in `.claude/loopkit.json`.
- Any CI merge or release gates blocking landings (CI workflows remain informational; local verification gates merge).
- Any manual mutation testing or seeded-fault instructions.

## Settings (`.claude/loopkit.json`)
- `max_epics`: `2` (default; falls back to legacy `max_l3` when unset; enforced in `ade`).
- `code_edit_exempt`: `["chief"]` (exempts `chief`/`L0` main threads in `bd` and nested repos/modules such as `wiki/work/ptm` that define no `code_edit_exempt` of their own; `.git` is never exempt).
- `assurance`: remove `fitness` and keep real local checks; set `"mutation": "none"` if the repo does not run automated mutation testing.

## Skill and workflow changes
- **No subagents:** no session dispatches subagents for build, fix, probe, research, plan, spec, or review.
- **Interactive sessions:** leads start sizeable `epic` (`L3`) sessions on Neon (`agy`), Sonnet, or Opus (chosen by complexity) via `ade new` and steer via `ade send <session> <text>` (`hive_send` stays Claude-to-Claude).
- **Lead review & PRs:** project leads review in their own thread (R2 always; R1 touching checks, test gates, or shared code batched; R0 none); fix rounds return to the epic. New PR bodies include `Built by: <builder>`; level words `chief`, `lead`, `epic`, `worker` work alongside `L0`..`L3`.
