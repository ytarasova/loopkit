# The levels mod: progress

Tracking: https://claude.ai/artifact/XAPzKMCpw8AADsVFppehTN (slug f442054d-db91-4b0b-977b-328a072c5d31) ETA: 2026-12-17 00:30 EST

Where the run is. The master plan holds the facts, this file holds the state. Updated at every state change, then
committed and pushed, and the tracking page republished from it.

**Now (2026-12-16 22:52 UTC):** steps 1 (fold) and 4 (L1 skill) building on sonnet subagents; tracking page up.

## Waiting on the owner

- Nothing yet.

## In flight

- Step 1 fold: branch kit/levels-mod, this worktree, Model: sonnet, 40m.
- Step 4 L1 skill: branch kit/levels-supervise, worktree loopkit.worktrees/kit/levels-supervise, Model: sonnet, 40m.

## What is left

| Step | Waits on | Time left |
| --- | --- | --- |
| 1 Fold the mod into loopkit (PR) | nothing | 45m |
| 4 L1 skill and sweep (PR) | nothing (parallel with 1) | 45m |
| 2 Levels and loops (PR) | 1 | 1h 15m |
| 3 Hooks and model log (PR) | 2 | 1h 15m |
| 5 Status line counts (PR) | 3, #48 merged | 45m |
| 6 Sandbox check, finish | 5 | 1h |

## Steps

- [ ] Plan step 1: fold the mod into the loopkit plugin. Model: sonnet.
- [ ] Plan step 2: levels and loops. Model: sonnet.
- [ ] Plan step 3: hooks and each subagent's model. Model: sonnet.
- [ ] Plan step 4: L1 skill and the sweep. Model: sonnet.
- [ ] Plan step 5: status line counts. Model: sonnet.
- [ ] Plan step 6: sandbox. Model: sonnet.
- [ ] G1 tests, G2 plugin, G3 review, G4 merged and live, G5 sandbox

## Merges

| PR | Merge commit (go-live on main) | Signal | Read |
| --- | --- | --- | --- |

## Log

- 2026-12-16 22:40 UTC: goal, master plan, progress written; spec and design read.
- 2026-12-16 22:50 UTC: steps 1 and 4 dispatched (sonnet). kit-agent-levels answered the page JSON shape for step 5 (Page.received[], what, acked; pagesFrom, checkPage).
- 2026-12-16 22:52 UTC: tracking page created.
