# A2A subagent daemon (phase 1b): progress

Tracking: https://claude.ai/artifact/RFTh4A7NWcVX6wkyvF6oPs ETA: 2026-12-18 00:30 EST

Where the run is. The master plan holds the facts, this file holds the state, and the goal text carries neither.

**Now (2026-12-18 01:21 UTC):** step 1 (diagnose agy over ACP) running on agy, ETA 21:05 EST

Times in this file come from the clock: `progress.py loopkit-a2a now|log|approve|view|watch|dispatch|report`.

## Waiting on the owner

- Nothing.

## In flight

- Step 1 diagnosis: branch `kit-a2a-1b`, this worktree, `agy-run --level review`, gemini-4-neon-xhigh, 45m.

## What is left

- Plan 1 ETA: 2026-12-18 00:30 EST

| Step | Waits on | Time left |
| --- | --- | --- |
| 1. Diagnose agy over ACP | nothing | 45m |
| 2. Daemon shell and refused-caller test | 1 | 1h |
| 3. agy backend and guard | 2 | 1h 30m |
| 4. Claude backend | 3 | 1h |
| 5. Client, skill and live smoke | 4 | 1h |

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

## Owner corrections

| When | Their words | Kit change |
| --- | --- | --- |

## Reports

## Rulings

- Ruling: the goal files are written from a local, uncommitted goal template, not by adopting loopkit in its own repo; adopting is a wider change than this goal; the files may lack a repo-specific line.
- Ruling: tests that need packages run in their own CI job; the kit suite stays stdlib; a second place to read a red.

## Log

- 2026-12-18 01:18 UTC: plan written; baseline 13.59 Claude dollars per merged PR (7 days, 98 PRs).
