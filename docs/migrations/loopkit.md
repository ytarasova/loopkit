# loopkit migration notes

## What to delete
- CI merge and release wait gates (`scripts/release.py` and `.github/workflows/release.yml` no longer block on CI checks; workflows run as information only, and local verification gates merge).
- Heavy/redundant non-security test bulk and manual mutation/seeded-fault instructions (`loopkit` keeps its slimmed local suite via `scripts/run-kit-tests`, while `scripts/copy_kit.py` excludes `test_*` and `tests/` from any copy into adopting repos).
- Any `fitness` assurance name or subagent-dispatch rules in templates and skills.

## Settings (`.claude/loopkit.json`)
- `max_product_engineers`: `2` (default; accepts `max_epics` and `max_l3` aliases; enforced in `ade`).
- `code_edit_exempt`: `[]` (default; `product-engineer`/`L3` sessions edit in their own or sibling linked worktrees in the same parent folder; nested repos inherit an outer repo's `code_edit_exempt` when they define none).
- `assurance` & privacy: `"mutation": "none"` and `"push_state": false` (public repository; local state stays unpushed).

## Skill and workflow changes
- **No subagents:** intake, goal drafting, building, and lead review run directly in interactive sessions via `ade goal <goal.txt>` and `ade send` (`hive_send` stays Claude-to-Claude). Use `/loopkit:lead` (legacy `/loopkit:orchestrate` points there for one release).
- **Product engineers & models:** `product-engineer` (`L3`) sessions are sizeable Neon (`agy`), Sonnet, or Opus builders chosen by complexity by the project lead.
- **Lead review & PRs:** project leads review in their own thread (R2 always; R1 touching checks, test gates, or shared code batched; R0 none); fix rounds return to the product engineer. New PR bodies carry `Built by: <builder>`; level words `chief`, `lead`, `product-engineer` (plus legacy `epic`, `worker`) are accepted alongside `L0`..`L3`.
