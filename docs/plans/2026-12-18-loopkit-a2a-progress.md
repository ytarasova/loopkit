# A2A subagent daemon (phase 1b): progress

Tracking: https://claude.ai/artifact/RFTh4A7NWcVX6wkyvF6oPs ETA: 2026-12-18 00:30 EST

Where the run is. The master plan holds the facts, this file holds the state, and the goal text carries neither.

**Now (2026-12-18 01:43 UTC):** step 1 done (guard is possible); step 2 building on agy; hive retirement added as plan 2

Watched: 2026-12-18 01:43 UTC

Times in this file come from the clock: `progress.py loopkit-a2a now|log|approve|view|watch|dispatch|report`.

## Waiting on the owner

- Nothing. (Auto-start after the hive: you said yes, 2026-12-18 01:55 UTC.)

## In flight

- Step 2 scoped re-read (fixes in 82ffa74): branch `kit-a2a-1b`, `agy-run --level review`, gemini-4-neon-xhigh, 10m.
- Step 3 agy backend: branch `kit-a2a-agy`, its own worktree, gemini-pro-orchestrator-neon, 45m.
- Step 4 Claude backend: branch `kit-a2a-claude`, its own worktree, gemini-pro-orchestrator-neon, 40m.
- Step 5 client and skill: branch `kit-a2a-client`, its own worktree, `agy-run --level build`, gemini-pro-orchestrator-neon, 30m.
- Plan 2 step 1 registry: branch `kit-a2a-registry`, its own worktree, `agy-run --level build`, gemini-pro-orchestrator-neon, 30m.

## What is left

- Plan 1 ETA: 2026-12-18 00:30 EST

| Step | Waits on | Time left |
| --- | --- | --- |
| 1. Diagnose agy over ACP | nothing | 45m |
| 2. Daemon shell and refused-caller test | 1 | 1h |
| 3. agy backend and guard | 2 | 1h 30m |
| 4. Claude backend | 3 | 1h |
| 5. Client, skill and live smoke | 4 | 1h |
| Plan 2 step 1. Registry and sender check | 1.2 | 1h 30m |
| Plan 2 step 2. Send and list | 2.1 | 1h 30m |
| Plan 2 step 3. Rule and skills | 2.2 | 1h |
| Plan 2 step 4. Daemon starts by itself once the hive is off | 2.3 | 45m |
| Plan 2 step 5. Switch the hive off | 2.4, G5 (100 live matches) | 45m |

- Plan 2 ETA: 2026-12-18 12:00 EST

## Steps

A step is ticked only with its evidence file, `docs/plans/2026-12-18-loopkit-a2a-evidence/<plan>.<step>.md`, named on its line and passing `check-pr.py`, with its landing, its `Live:` sha and its `Signal reading:`.

- [x] Baselines read (when: the Log)
- [ ] Plan 1 step 1: diagnose agy over ACP
- [ ] Plan 1 step 2: daemon shell and refused-caller test
- [ ] Plan 1 step 3: agy backend and guard
- [ ] Plan 1 step 4: Claude backend
- [ ] Plan 1 step 5: client, skill and live smoke
- [ ] G1 Refused callers
- [ ] G2 Guard
- [ ] G3 Cost of a task
- [ ] Plan 2 step 1: registry and sender check
- [ ] Plan 2 step 2: send and list
- [ ] Plan 2 step 3: rule and skills
- [ ] Plan 2 step 4: daemon starts by itself once the hive is off
- [ ] Plan 2 step 5: switch the hive off
- [ ] G4 Sender trust
- [ ] G5 Agreement

## Owner corrections

| When | Their words | Kit change |
| --- | --- | --- |

## Reports

## Rulings

- Ruling: the goal files are written from a local, uncommitted goal template, not by adopting loopkit in its own repo; adopting is a wider change than this goal; the files may lack a repo-specific line.
- Ruling: tests that need packages run in their own CI job; the kit suite stays stdlib; a second place to read a red.

## Log

- 2026-12-18 01:18 UTC: plan written; baseline 13.59 Claude dollars per merged PR (7 days, 98 PRs).
