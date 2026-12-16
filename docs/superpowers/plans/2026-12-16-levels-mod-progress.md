# The levels mod: progress

Tracking: https://claude.ai/artifact/XAPzKMCpw8AADsVFppehTN (slug f442054d-db91-4b0b-977b-328a072c5d31) ETA: 2026-12-17 00:30 EST

Where the run is. The master plan holds the facts, this file holds the state. Updated at every state change, then
committed and pushed, and the tracking page republished from it.

**Now (2026-12-16 23:16 UTC):** PR #51 review NOT CLEAN (CHANGELOG: 0.15.1 must carry what was Unreleased); haiku fixing. PR #49 held for step 2; step 2 building.

## Waiting on the owner

- Nothing yet.

## In flight

- Step 1 fold: branch kit/levels-mod, this worktree, Model: sonnet, 40m.
- Step 4 review of PR #49: fresh-context, Model: opus, 15m.

## What is left

| Step | Waits on | Time left |
| --- | --- | --- |
| 4 L1 skill and sweep (PR #49) | review; merges after 2 | 15m |
| 2 Levels and loops (PR) | 1 | 1h 15m |
| 3 Hooks and model log (PR) | 2 | 1h 15m |
| 5 Status line counts (PR) | 3, #48 merged | 45m |
| 6 Sandbox check, finish | 5 | 1h |

## Steps

- [x] Plan step 1: fold the mod into the loopkit plugin. Model: sonnet. (docs/superpowers/plans/2026-12-16-levels-mod-evidence/1.1.md, PR #50)
- [ ] Plan step 2: levels and loops. Model: sonnet.
- [ ] Plan step 3: hooks and each subagent's model. Model: sonnet.
- [ ] Plan step 4: L1 skill and the sweep. Model: sonnet.
- [ ] Plan step 5: status line counts. Model: sonnet.
- [ ] Plan step 6: sandbox. Model: sonnet.
- [ ] G1 tests, G2 plugin, G3 review, G4 merged and live, G5 sandbox

## Merges

| PR | Merge commit (go-live on main) | Signal | Read |
| --- | --- | --- | --- |
| #50 fold the mod into loopkit | 7cacf65 (main, 23:11 UTC) | CI on main at 7cacf65: success 23:11:54 UTC; plugin validate on main: passed. Failure found: an update keeps loopkit 0.15.0 without the mod (sandbox); fixed by PR #51 | read 23:15 UTC: CI green, update gap open until #51 |

## Log

- 2026-12-16 22:40 UTC: goal, master plan, progress written; spec and design read.
- 2026-12-16 22:50 UTC: steps 1 and 4 dispatched (sonnet). kit-agent-levels answered the page JSON shape for step 5 (Page.received[], what, acked; pagesFrom, checkPage).
- 2026-12-16 22:52 UTC: tracking page created.
- 2026-12-16 22:59 UTC: step 4 built (sha 3f5f3f5, sonnet), PR #49 opened, review dispatched (opus). Local check: only 5 s timeouts under load (5 and 6, varying); CI is the gate.
- 2026-12-16 23:01 UTC: PR #49 review NOT CLEAN (6 important, 13 nits: L1 as L2 where none, roll call takes L2 reports, tracker hand-off in both skills, claim checks, routing via L0); all sent back to the sonnet builder
- 2026-12-16 23:02 UTC: PR #49 review fixes pushed (8af1eda, sonnet); re-review dispatched (opus)
- 2026-12-16 23:03 UTC: step 1 built (86124fc, sonnet): validate clean, build:mod unchanged, check green but load timeouts; mod tests lost their runner, test:mod entry being added
- 2026-12-16 23:05 UTC: PR #50 opened for step 1 (b2d949b; test:mod 32 pass); step 2 dispatched (sonnet, branch kit/levels-loops); PR #49 second fixes 2871fd2
- 2026-12-16 23:05 UTC: PR #49 review CLEAN at 2871fd2 (round 3), CI green, mergeable; held until step 2 merges so main never documents a missing command
- 2026-12-16 23:08 UTC: PR #50 review NOT CLEAN: serve path broken by the fold ($.plugin.root is the repo root now), test layout not the shipped one, mod manifest version; fixes sent to sonnet builder. Root version bump left to plan 2's release (told kit-agent-levels)
- 2026-12-16 23:09 UTC: PR #50 review fixes pushed (fa63444, sonnet): serve path, shipped-layout test (old path now fails 2 tests), mod manifest 0.2.0; confirmation review dispatched
- 2026-12-16 23:10 UTC: PR #50 round-2 review CLEAN at fa63444; evidence and review in the PR body; CI running
- 2026-12-16 23:12 UTC: PR #50 merged, 7cacf65 on main 23:11 UTC (go-live); signal window opened
- 2026-12-16 23:15 UTC: PR #51 opened: loopkit 0.15.1 (haiku); sandbox reproduced the update gap on main and showed 0.15.1 fixes it. Heavy-check lock rule acked and passed to builders
- 2026-12-16 23:16 UTC: PR #51 review NOT CLEAN: version bump correct, CHANGELOG placement wrong (Unreleased content ships in 0.15.1); fix sent (haiku); kit-agent-levels told where #48's bullets go. Heavy-lock rule now the heavy command, passed on
