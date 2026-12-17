# The levels mod: progress

Tracking: https://claude.ai/artifact/XAPzKMCpw8AADsVFppehTN (frozen, pages stay frozen)

Goal ETA: 2026-12-17 14:00 EST (restated 07:35 EST). Measured: #72 ran ~2.5x its first estimate, #78 ~2x, so pieces
not yet started use first estimate x 2.5. At most three builders at once (kit lock 2 slots); releases go one at a time.

| Open piece | State | First est. | ETA released (EST) |
| --- | --- | --- | --- |
| #72 shell guard (level read, force-push, shell-write, pkill/killall) | split; kill-target rule removed | - | 08:30 |
| #78 heavy lock queue order and cleanup window | round 3, TZ-proof start time (3 rounds so far) | - | 09:30 |
| level.py/check-goal agreement (lenient level.py) | starts 08:30 | 1h, x2.5 | 11:00 |
| P2 Linear guard (L0 exempt) | starts 08:45 | 1h, x2.5 | 11:15 |
| P3 code-edit and opus-dispatch guards | starts 09:00 | 1h, x2.5 | 11:30 |
| Kill-target guard (kit/0.14-kill-guard, WIP saved) | starts 09:30 | 1h, x2.5 | 12:00 |
| Heavy guard low follow-ups (`node tsc -v` local file; `make -j8 lint`; `dash`/`ksh -c`) | starts 11:00 | 0.5h, x2.5 | 12:30 |
| P5 stale-page gate (check-page.py on main) | starts 11:15 | 1h, x2.5 | 13:45 |

ETA released means merged, tagged, release/0.14 fast-forwarded, live check from a fresh clone, signal read.

## Plan on the 0.14 line (2026-12-17 03:30 UTC)

1. Heavy lock in the kit (#59, retargeted to main): finish the review fixes on 7df1741 (verified: 25 tests OK,
   shellcheck clean), mutation, live runs, check-pr body, one fresh review, merge, tag, release.
   Estimate: 1.5h (sonnet build 45m, review 20m, ship 25m). ETA 01:00 EST.
2. PRIORITY (chief-of-agents, 2026-12-16 23:20 EST: three Ark runs went outside heavy tonight): P4, the heavy guard,
   goes first, before P1, as it needs no level. It carries the hooks scaffold itself. Built-in rule besides the list:
   `gitleaks detect|git` without `--log-opts`/`--staged` is refused in every repo. Branch kit/0.14-heavy-guard, sonnet
   builder started 23:25 EST, parallel to #59. Estimate: 3h (build 2h, review 30m, ship 30m). ETA 02:15 EST.
   Then P1 (ETA 03:15 EST), then P2, P3 and P6 in parallel (ETA 04:15 EST), then P5 after check-page.py (05:30 EST).
   Revised 23:40 EST (the owner: the 0.14 plugin is installed on this laptop ~04:30 EST once the heavy guard and P6
   have shipped, then every session restarts once): P6, the duplicate-skill guard, right after the heavy guard, ahead
   of P1. Branch kit/0.14-skill-guard, sonnet builder started 23:40 EST. Estimate: 3h. ETA released 03:00 EST
   (deadline 03:30). A sandbox install check (temp CLAUDE_CONFIG_DIR and HOME, no real install) runs in parallel:
   install commands, reload vs restart, a harmless live check, to the parent by 03:45 EST. Heavy guard additions:
   basename matching, node/bun/bunx/npx/`bun x` as interpreters, `env -u/-i/-S`; four forms tested.
3. The mod in the 0.14 plugin, as classic Claude Code hooks (Python, the kit's language), ported from kit/levels-hooks
   (887eb42) where the logic needs no 0.15 core. One PR and one release each:
   - P1 hooks scaffold, a session's level read, shell-write refusal. The level: LOOPKIT_LEVEL/SESSION/PARENT (from ade)
     first, else the master plan header's `Level:` and `Parent:` lines exactly as kit-agent-levels' P1 writes them
     (field names agreed with it before the build). Estimate: 1h. ETA 02:15 EST.
     Agreed (kit-agent-levels, 2026-12-17): the master plan `<plans_dir>/<date>-<slug>-master.md` (plans_dir from
     `.claude/loopkit.json`, default `docs/plans`) holds one header line, before the first `## `,
     `Level: L3. Parent: loopkit-orchestrator.`, read with `^Level: (L[0-3])\. Parent: (.+?)\.?$` (multiline); L0 writes
     `Level: L0. Parent: none (L0 reports to the owner).` No other file, no env from it. Which master plan: the slug
     is the branch's last segment on a `state/<slug>` branch only (plan and step branches are named per plan), else
     LOOPKIT_SESSION; resolved through the kit's own `config.goal_base`, which refuses when more than one date matches;
     no match, no level and no guard.
     Env spec (loopkit-orchestrator, as given to ade): LOOPKIT_LEVEL is `L0`..`L3`; LOOPKIT_SESSION is the tmux name;
     LOOPKIT_PARENT is empty for L0, and empty and unset both mean no parent. Env first; the master header only when
     LOOPKIT_LEVEL is unset; a level without a session is ignored. A test for each case. Files kit-agent-levels owns: skills/write-goal/scripts/*, skills/write-goal/templates/*,
     skills/write-goal/SKILL.md, skills/orchestrate/SKILL.md, skills/supervise/SKILL.md, README's skills list and levels
     paragraph. Mine: a new `hooks/` folder and plugin.json's `hooks` key. `check-page.py <slug> [<date>] [--html <file>]`:
     exit 0 prints `ok`, exit 1 one line per failure, run inside the repo.
     P1 also refuses `git push` with `--force`, `-f`, `--force-with-lease[=...]`, `--force-if-includes` or a `+refspec`,
     in every session and subagent (no level), through the heavy guard's shell-word reader (env, `bash -c`, `cd &&`,
     `git -C dir`, `git -c k=v`); deny text "never force-push without Yana: push a new branch instead, or ask"; tests
     first; a commit message that mentions `--force` is data (loopkit-orchestrator, 2026-12-17).
   - P2 Linear guard (L0 exempt). Estimate: 1h. ETA 03:15 EST.
   - P3 no code edits in an L2/L3 main thread, no opus build dispatch. Estimate: 1h. ETA 03:15 EST (parallel to P2).
   - P4 heavy guard: shell-word reader, scoped `<HEAVY_LOCK>.checks`, script and `loopkit heavy` both allowed.
     Estimate: 2h. ETA 04:15 EST (parallel to P2 and P3).
   - P6 duplicate-skill guard (`repoSkillsWin`). Estimate: 1h. ETA 04:15 EST.
   - P5 stale-page gate: calls kit-agent-levels' `check-page.py` (lands ~04:30 EST), no second checker; starts after
     it lands. Estimate: 1h. ETA 05:30 EST.

Where the run is. The master plan holds the facts, this file holds the state. Updated at every state change, then
committed and pushed, and the tracking page republished from it.

**Now (2026-12-17 01:15 EST):** loopkit 0.14.8 released: repo skills win, the duplicate-skill guard (#65, squash
9eeb413, tag v0.14.8 Latest, release/0.14 fast-forwarded; signal read from a fresh clone of the tag). The heavy guard,
#66 (replaces the closed #64), has its second review's fixes in; main is being merged into it (no force-push), then a
fresh re-review; ETA released 02:45 EST, before the 04:30 EST install. The heavy lock, #59: review fixes pushed
(5b9176b, noclobber claim), fresh re-review running; ETA 03:00 EST. Then P1 (level read, shell-write and force-push
refusal), P2, P3, then P5 after check-page.py.

## Rules in force

- ETAs always (Yana: "I always need ETAs"; standing rule from loopkit-orchestrator, 2026-12-17). This file carries
  a goal ETA and an ETA per open piece, in EST, from real durations, restated at every state change. Every message
  to the parent names the ETA of each item it mentions (merge, release, goal end), on the real clock: run `date`
  first (today's ETAs ran ~2h ahead of the clock until 07:27 EST). An item with no ETA is a defect; fix it at once.
- Files are read and changed with the Read, Edit and Write tools only; never `sed -i`, python or node file writes,
  heredocs, `>`, `>>` or `tee` into files. Bash runs programs (the owner, 2026-12-16: "this is SOP! not a one off ask").
  Every subagent prompt carries it.
- loopkit checks (`bun run typecheck`, `bun run check`, `bun test`, `bun run test:mod`) run directly, without `heavy`
  (chief-of-agents, 2026-12-16 ~23:50 UTC); `heavy <who> <command...>` is for Ark's heavy checks only. Every subagent
  prompt says so.
- Until 2026-12-17 02:00 UTC (21:00 ET): no `mise install` or anything that triggers it (the laptop's unauthenticated
  GitHub API limit is at 0); bun from PATH, else `PATH=~/.local/share/mise/installs/bun/1.4.4/bin:$PATH`. In every
  brief that runs checks (chief-of-agents, 01:18 UTC).
- No session or subagent starts a synthetic CPU burner or load generator on this laptop. A timing or flaky reproduction
  runs as one job under `heavy`, its pressure from a shrunken budget inside the test (chief-of-agents, 2026-12-17
  01:40 UTC). In every brief.
- No claude.ai artifact is published or created until the owner rules: the artifacts account changed (~02:30 UTC) and
  pages made before it answer "not found". The tracking page above is frozen; the progress file, the state branch and
  the PR bodies carry the state (chief-of-agents, 2026-12-17).
- gitleaks scans the branch only (`--log-opts origin/main..HEAD`, or the PR diff), never full history; a full-history
  scan pushed the load to 89 at 22:57 ET (chief-of-agents, 2026-12-17). In every brief.
- Until mise is fixed: gitleaks only as `/opt/homebrew/bin/gitleaks` (a bare `gitleaks` is a mise shim that installs
  and burns the API limit). In every brief that runs evidence or checks (chief-of-agents, 01:22 UTC).
- Every agent session starts through `ade new` (ADE_AGENT runs `claude --dangerously-skip-permissions`); never another
  way.
- This session writes no code: builds on sonnet (haiku when mechanical), opus orchestrates, designs and reviews.
- Linear writes go to chief-of-staff first (sub-issues only, maintenance under the agreed parent issue, Reliability track, week label).
- loopkit is public: committed files, history and PR bodies name no private detail (no home-folder paths, no
  private repo paths, no private worktree, target or skill names, nothing copied from the machine's checks list). Fixtures
  are synthetic; live runs on real files are described in words. A branch that carried such details is squashed before
  merge, and its diff grepped empty (loopkit-orchestrator, 2026-12-17). In every brief.
- The CI privacy gate shipped (0.14.9) and its signal is confirmed: the manual grep below is no longer required for
  loopkit; branches stay clean anyway (a red privacy job means a fix commit). Was: before EVERY push to loopkit: `git diff origin/main...HEAD | grep -nE
  '^\+.*(/Users/|foundry-platform|[Pp]aytm|PTL-[0-9]|PAI-[0-9]|ptl-[0-9]|ytarasova)' | grep -v 'ytarasova/loopkit'`
  must print nothing (chief-of-agents). In every brief that pushes.
- Never force-push a pushed branch without the owner: push a new branch and open a new PR instead.
- Load: the full kit suite runs ONLY as `HEAVY_LOCK=~/.local/state/kit-heavy.lock heavy <session> python3
  skills/write-goal/scripts/test_goal_kit.py` (2 slots, separate from Ark's), once per change, by the builder;
  reviewers read the builder's pasted result or CI and rerun only to check a doubted claim; single tests while
  iterating need no lock (chief-of-agents, 2026-12-17). In every builder and reviewer brief.
- Never `pkill`, `killall` or `kill` by pattern: stop only processes you started, by PID (the #72 builder's
  `pkill -f test_goal_kit.py`, ~05:30-05:58 EST 2026-12-17, may have killed other sessions' suites; reported). In
  every brief.
- Test probes go into a fixture file written with the Write tool, never a heredoc (a heredoc also trips the
  "dangerous removal" permission prompt, which stalls the session; chief-of-agents answered No to one from the #72
  builder, 2026-12-17 ~04:55 EST). In every brief.
- Commit author: loopkit's local git config sets the GitHub noreply address; never override it. Before each push,
  `git log origin/main..HEAD --format=%ae%n%ce | sort -u` shows only that address (or `fixture@example.invalid` in
  tests); an unpushed commit with another address is fixed with `git commit --amend --reset-author --no-edit` before
  the push only. Pushed history is the owner's call (loopkit-orchestrator, 2026-12-17). In every brief that pushes.
- loopkit PRs merge with `--squash` only, never `--merge` or `--rebase`; after each merge
  `git log -1 --format=%ae%n%ce origin/main` shows only noreply addresses. No rebuilding of pushed branches
  (loopkit-orchestrator, 2026-12-17). My three squash merges tonight (9eeb413, f7ae0a5, e8a3332) check out noreply.
- Restart ~04:30 EST (the plugin install): by 04:15 every branch committed and pushed (plain push), WIP and state
  included; no build, test or heavy job running at 04:20; this file says what resumes.
- No usage freeze (the owner, 22:40 ET: "there is no usage freeze - keep going").
- Version numbers: whichever piece is ready to merge first takes the next 0.14 number; nothing waits to keep an order.
  The bump (plugin.json, config.py KIT, CHANGELOG heading) is the last edit before merge, rebased on current main; the
  PR is retitled then. Each release: tag, GitHub release, fast-forward release/0.14 to main, signal, and tell
  kit-agent-levels the version and commit (loopkit-orchestrator, 2026-12-17).
- Every plan step carries an `Estimate:` line of at most 4h, ideally 1h (the owner's 0.14.6 rule).
- The `admin-approved` label: an L2 or L3 may put it on its own goal's PR once evidence is complete (review clean,
  checks green, body precheck ok), never with `queue` after it; loopkit itself needs no label (auto-ship, one review).

## Waiting on the owner

- Nothing yet.

## In flight

(2026-12-17 09:10 EST; the 0.15-era lines below this section are history.)

- PR #72, the shell guard (P1), head 8b8b5ce, 0.14.24, CI green: the kill rule is an allow list on raw words. Fresh
  delta review (Opus 5.5) running; merge and release when CLEAN.
- PR #78, the heavy lock's queue order and cleanup window (main's red 3.14 test), 0.14.25: round 3 (sonnet) makes
  `lstart` TZ- and locale-proof (`LC_ALL=C TZ=UTC` at both ends; test claims in America/New_York, checks in UTC, with
  the real ps) and adds `cleanup overdue` to `heavy status`. No merge before the TZ test is in. ETA released 10:15 EST.

## Next

1. First in the next piece: level.py and check-goal.py agreement. Direction (loopkit-orchestrator): check-goal stays
   strict; level.py stays LENIENT for the guard, as a malformed header giving no level would turn the write refusal
   off (fail open). Any `Level: L0-L3` line gives a level; with two lines the stricter one applies (any L1-L3 means
   the refusal applies). Test: every header check-goal accepts gives the same level and parent in level.py; every
   header it refuses still gives level.py a level whenever a Level line exists.
2. P2 Linear guard (L0 exempt) and P3 code-edit and no-opus-build-dispatch guards, in parallel, 1h each.
3. P5 stale-page gate: check-page.py is on main (0.14.23, #81).
4. Low follow-ups: `node tsc -v` runs a local `./tsc`; `make -j8 lint`, `dash`/`ksh -c` not caught by the heavy guard.

## What is left

| Step | Waits on | Time left |
| --- | --- | --- |
| 2 Levels and loops (PR #53) | review | 30m |
| 4 L1 skill and sweep (PR #49) | merges after #53 | 10m |
| 3 Hooks, shell file-write hook and model log (PR) | building; #53 | 1h 15m |
| 7 `loopkit heavy` and its guard | CLI merged (#54), released 0.15.4 (#57); guard after 3 | 30m |
| 5 Status line counts | moved to kit-agent-levels (draw.ts) | 0 |
| 6 Sandbox check, finish | 5 | 1h |

## Steps

- [x] Plan step 1: fold the mod into the loopkit plugin. Model: sonnet. (docs/superpowers/plans/2026-12-16-levels-mod-evidence/1.1.md, PR #50)
- [ ] Plan step 2: levels and loops. Model: sonnet.
- [ ] Plan step 3: hooks and each subagent's model. Model: sonnet.
- [ ] Plan step 4: L1 skill and the sweep. Model: sonnet.
- [ ] Plan step 5: status line counts. Moved to kit-agent-levels (its plan-3 parts edit draw.ts); step 6 checks them.
- [ ] Plan step 6: sandbox. Model: sonnet.
- [ ] Plan step 7: `loopkit heavy` and its guard. Model: sonnet.
- [ ] G1 tests, G2 plugin, G3 review, G4 merged and live, G5 sandbox

## Merges

| PR | Merge commit (go-live on main) | Signal | Read |
| --- | --- | --- | --- |
| #50 fold the mod into loopkit | 7cacf65 (main, 23:11 UTC) | CI on main at 7cacf65: success 23:11:54 UTC; plugin validate on main: passed. Failure found: an update keeps loopkit 0.15.0 without the mod (sandbox); fixed by PR #51 | read 23:15 UTC: CI green, update gap open until #51 |
| #51 loopkit 0.15.1 | fef475f (main, 23:39 UTC) | CI on main at fef475f: success. Fresh install from GitHub `ytarasova/loopkit`: loopkit 0.15.1, `hooks/hooks.json` names `../mod/hooks/loopkit.ts`, validate lists the mod's hooks. Update path 0.15.0 to 0.15.1 shown before the merge on a local clone of the same tree | read 23:40 UTC: green, gap closed |
| #54 `loopkit heavy` (step 7 CLI) | b6bcee9 (main, 00:41 UTC) | CI on main at b6bcee9: success 00:42:56 UTC. Fresh clone of main: `heavy sig true` on a temp lock exits 0 and frees its slot; `heavy status` on the real base lists both slots and the script's queue (3 waiters, in order), read-only | read 00:44 UTC: green; reads the script's live slots and queue |
| #57 loopkit 0.15.4 | 8d4ef84 (main, 00:51 UTC); tag v0.15.4, release published | CI on main at 8d4ef84: success 00:53:06 UTC. Sandbox install from GitHub (temp CLAUDE_CONFIG_DIR): loopkit 0.15.4, its cache holds `src/heavy.ts` with the queue | read 00:53 UTC: green; an install brings `loopkit heavy` |

## Resumes after the 04:30 EST restart

0. FIRST (chief-of-agents, via the parent; do not start before the restart): the heavy guard fails open when
   `git rev-parse` times out (10.4 s at load 35), so a bare `make pre-queue` in a listed worktree is allowed exactly
   when load is high. Fix: decide the repo from the folder path first: a `[repo <path>]` section matches a folder equal
   to `<path>`, under it, or under `<path>.worktrees/`; use git only when the path does not decide. Test first: a listed
   check in `<repo>.worktrees/x` refused with a fake `git` on PATH that sleeps. Keep the generic exception fail-open.
   Its own small release. Estimate: 1h. This explains the finding in item 4.
1. P1, the shell guard: PR #72, branch kit/0.14-shell-guard, head 0e16c53 (on e8a3332): `hooks/level.py` (20 tests),
   `hooks/shell_guard.py` (19 tests), mutation 12 of 12, check-pr and privacy ok. Built in full before the restart.
   After it: close the known gap first (the parent: the shell guard looks through `heavy <who> ...` like through
   env/nice/timeout, so `heavy w git push -f` is refused; the heavy guard keeps its own reading; one test), then the
   fresh review's findings (review ran before the restart, NOT CLEAN, 03:20 EST):
   - blocker: no CI ever ran (CHANGELOG conflict with main); merge main in, get CI and main's new privacy job green;
   - `git push --mirror` allowed: refuse it with `--force`;
   - `heavy <who> ...` hides the wrapped command: a `walk(..., into_heavy=True)` flag in the shared reader, heavy
     guard unchanged, `heavy status` still nothing;
   - a heredoc fed to python/node/bash (`python3 - <<'EOF'` writing a file) is not read: scan the body with the
     write patterns, or walk it for a shell;
   - arithmetic `(( n > 0 ))`, `$(( 3 > 2 ))` read as a redirect: hide them before the scan;
   - PR body claims: level.py's `config.to_top()` runs git with no timeout; imports write `__pycache__`: run hooks with
     `python3 -B` (or `sys.dont_write_bytecode`), fix the body;
   - nits: allow `/dev/tty` and `/dev/fd/*`; `python3 -Bc` cluster; deny text on `cmd > file`; `none` parent match
     exact; plan-route empty session decision; README "Not caught" (submodule foreach, `-c alias`, caffeinate,
     `gh repo sync --force`); temp HOME cleanup in tests. merge main in (merge commit, no force), bump to the next free number, squash-merge, release, signal.
   The branch's first commit 45fcd14 carries the work email (pushed before the noreply rule reached the builder): on
   the owner's list, not rewritten. Estimate: 1h after restart.
2. P2 Linear guard (L0 exempt) and P3 code-edit and opus-dispatch guards, in parallel after P1 merges. Estimate: 1h each.
3. P5 stale-page gate once kit-agent-levels' check-page.py is on main (call it, no second checker). Estimate: 1h.
Versions on main by 03:30 EST: 0.14.15 (#73, levels P2 report lines: `progress.py <slug> report <kind> [<n>]
[--none reason] text`, and a REPORTS gate in check-pr.py from 0.14.15: read it before writing a PR body) and 0.14.16
(#69). Next free: 0.14.17, set at merge after checking origin/main.

4. Finding to look at: main's test_heavy_guard.py errored once under load ~40 (45/45 on rerun), probably the hook's
   git timeout; reproduce under heavy with a shrunken budget, never with load.

## Log

- 2026-12-17 06:35 EST: loopkit 0.14.19 merged and released: the heavy guard decides the repo from the path first,
  and a lone version or help flag is allowed (#74 squash 72f2255, tag v0.14.19 Latest, release/0.14 fast-forwarded).
  Evidence: three fresh Opus 5.5 reviews, the last CLEAN; CI green. Signal from a fresh clone of the tag with the real
  list, an Ark worktree as cwd and git made to hang: `tsc --version` allowed, `make pre-queue` refused (path decided),
  `tsc -v -p x` and `bash scripts/pre-queue.sh -h` refused, `make --help` allowed. Follow-ups (low): `node tsc -v`
  runs a local `./tsc`; `make -j8 lint` and `dash`/`ksh -c` are not caught.

- 2026-12-17 02:50 EST: loopkit 0.14.12 merged and released: the heavy-check lock with slots in the kit (#59 squash
  e8a3332, tag v0.14.12 Latest, release/0.14 fast-forwarded). Evidence: three fresh reviews, the last CLEAN (its four
  low nits fixed); CI green; 30 tests; mutation 11 of 15, four survivors in one-instruction windows. Signal from a fresh
  clone of the tag on a temp lock with one slot: exit codes 0 and 7 pass through; `heavy status` lists the holder, then
  the waiter in the queue, then the slot free. kit-agent-levels' #71 takes 0.14.13.

- 2026-12-17 02:45 EST: loopkit 0.14.11 merged and released: the heavy guard (#66 squash f7ae0a5, tag v0.14.11
  Latest, release/0.14 fast-forwarded). Evidence: four fresh reviews, the last CLEAN; CI green (check-pr, kit-tests
  3.10/3.14, privacy, secrets); 45 guard tests; a live headless session saw the deny. Signal from a fresh clone of the
  tag with a synthetic list: `make pre-queue` refused, the `heavy` form allowed, a full-history gitleaks refused in any
  repo, a branch-only gitleaks and a quoted commit message allowed. Both guards the 04:30 EST install needs are out.

- 2026-12-17 01:10 EST: loopkit 0.14.8 merged and released (#65 squash 9eeb413, tag v0.14.8). Evidence: fresh review
  then fresh re-review (code clean; stale Assurance after the bump fixed in 6676369), CI green, 29 tests, mutation 14
  of 14. Signal: a fresh clone of v0.14.8 refuses `loopkit:write-goal` in a synthetic repo carrying its own
  `write-goal`, and allows `loopkit:intent`. Live session proof for classic hooks: `claude -p --plugin-dir` refused a
  full-history gitleaks with the heavy guard's reason (in #66's evidence).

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
- 2026-12-16 23:17 UTC: stopped for laptop restart: subagents stopped (step 2 builder, PR #51 reviewer); step 2 WIP pushed (0cad0f0); PR #51 at 10fafe7 awaits its confirmation review
- 2026-12-16 23:30 UTC: resumed after the laptop restart. #48 merged meanwhile. Rules in force recorded (Read/Edit/Write
  only, heavy lock, ade new). Scope: step 3 gains the shell file-write hook (B9, UC-M12, design 9); PR #49 gains the
  launcher line.
- 2026-12-16 23:38 UTC: PR #51 rebased on main by haiku (91af935: #48's bullets under Unreleased, the rest under
  0.15.1), review dispatched (opus). Step 2 builder restarted (sonnet). PR #49 rebased on main (cd2d167, sonnet):
  conflicts kept both sides, its tracker job folded into main's job 9; launcher and Read/Edit/Write lines added; to be
  re-reviewed. Work item `levels-mod` made (not approved: the owner approves from their own terminal) and
  `loopkit page` built in the shared pages folder.
- 2026-12-16 23:39 UTC: PR #51 review round 2 NOT CLEAN (#48's bullets ship in 0.15.1 too: the marketplace serves
  main); fixed (8daf8d8, haiku; kit-agent-levels agreed); round 3 CLEAN; CI green; merged as fef475f. kit-agent-levels
  tags v0.15.1 on it.
- 2026-12-16 23:40 UTC: PR #51 signal read: CI green at fef475f; a fresh install from GitHub gets loopkit 0.15.1 with
  the mod's hooks. The update gap is closed.
- 2026-12-16 23:42 UTC: PR #49 review after its rebase NOT CLEAN (CHANGELOG conflicts with main after #51; two job
  numbers; the sweep lost main's page and plan checks; tracker send form); fixes sent (sonnet).
- 2026-12-16 23:45 UTC: PR #49 fixed (e868c43, 9e9ff16, sonnet; evidence counts 7151f55 by this session); review CLEAN
  at 7151f55, no conflict with main. Held for step 2.
- 2026-12-16 23:55 UTC: step 2 built (2bcf525, sonnet, on main fef475f): test:mod 44 pass, check 489 pass 0 fail,
  validate passed. Ruling: the loop fires with `$.prompt.submit` of text that does not begin with "/" (the host refuses
  a "/" text from a plugin; `$.command.run` may not wait for an idle session); fix sent to the builder. One `sed -i`
  slip by the builder on CHANGELOG.md, rewritten with Edit; noted in its evidence.
- 2026-12-16 23:58 UTC: step 2 fire path fixed (c3433ed), PR #53 opened, review dispatched (opus). Step 3 dispatched
  (sonnet, branch kit/levels-hooks off kit/levels-loops). Scope added by the parent: step 7, `loopkit heavy` and its
  guard (B10, UC-M13, UC-M14, design 10); its CLI part dispatched (sonnet, branch kit/levels-heavy off main).
- 2026-12-17 00:00 UTC: PR #53 review NOT CLEAN: a busy session could still stack a second fire (`prompt.submit`
  resolves when queued, so the turn it queued behind released the wait), CHANGELOG/README said the mod submits a "/"
  command; nits on drop logging, slot release, missed minutes, log trim, empty folder, env-declared level, tests. All
  sent back to the sonnet builder.
- 2026-12-17 00:05 UTC: step 3 built (c0991e8, sonnet): test:mod 61 pass, validate passed; check 488 pass, 1 fail
  (the known live-shape 5 s timeout, same on the step 2 branch). Ruling: the guards must not hold Bash and Agent calls
  (a `tool.call` hook turns off a call's move to the background), so they move to `classic.PreToolUse`; sent back.
  Gap kept: each subagent's model is in levels.log only (the core's usage record has no model field).
- 2026-12-17 00:06 UTC: PR #53 review fixes pushed (721d856, sonnet): test:mod 50 pass, typecheck clean, validate
  passed, check 487 pass with 2 load timeouts that pass alone at 60 s; confirmation review dispatched (opus).
- 2026-12-17 00:07 UTC: step 3 guards moved (887eb42, sonnet): Agent, tracker and Bash guards on `classic.PreToolUse`
  (holds no call); the code-edit guard stays on `tool.call` for the file tools only (`classic.PreToolUse` has no
  `agent_id`). test:mod 61 pass, validate passed. Second `sed -i` slip by a sonnet builder (guards.ts), recorded in its
  evidence; the shell-write guard in this step refuses exactly that once a session declares a level.
- 2026-12-17 00:09 UTC: kit-agent-levels' plan-3 parts add the status line counts to draw.ts (pages out of date,
  decisions waiting, worktrees to clean up). Step 5 moved to it so draw.ts has one editor; parent told. Told it to put
  its Bash page hook on `classic.PreToolUse`, not `tool.call`.
- 2026-12-17 00:10 UTC: step 7 CLI built (72fa88c, sonnet): heavy tests 8 pass (two hold, third waits; dead pid taken
  over; SIGTERM releases, 143; exit 7 passes; status; slot count; bad name), typecheck clean, validate passed; check one
  known 5 s timeout (passes alone). PR #54 opened (CLI part; the guard is a second PR after step 3); review dispatched.
- 2026-12-17 00:13 UTC: PR #54 review NOT CLEAN: a worktree name with a space shifts the owner pid (a dead holder then
  blocks 60 min, a live long check can be taken over); blueprint `heavy.slots` unchecked (0 loops forever); nits on
  release ownership, takeover race, ownerless folder, guard matching holes, the hexagon exemption (heavy.ts moves to
  src/), missing tests, README order. Sharing slots with the script both ways confirmed by the reviewer. Fixes sent
  (sonnet). Master plan design 10 wording corrected (accepted, else the base's, else the working file).
- 2026-12-17 00:20 UTC: PR #54 fixed (3955b17, then 4af5e90 for a slot left held when the last word was empty or ended
  in whitespace); review CLEAN at 4af5e90; check 504 pass. Main moved (#52 merged), so #54 conflicts on CHANGELOG.md:
  rebase dispatched (haiku). #53 conflicts too; its confirmation review is still running.
- 2026-12-17 00:23 UTC: #54 rebased (51f9a23; range-diff shows only CHANGELOG and import context); check 515 pass.
  Change from chief-of-agents via the parent: the reference script now queues first come, first served (tickets in
  `<base>.queue`). #54's merge is held; the queue goes into it (sonnet), then a review of that diff. Design 10 updated.
- 2026-12-17 00:33 UTC: #54 queue built (50ffc5d): heavy tests 18 pass; review CLEAN (a manual run confirmed fairness
  both ways and the same `sort -n` order). Two nits taken before the merge: a non-file in the queue must not end the
  run, and the cross-tool test runs in CI from a fixture copy of the script. Gap for a follow-up: a reused pid keeps a
  dead ticket live, in both tools (a boot-time check fixes both). CI was green at 51f9a23.
- 2026-12-17 00:37 UTC: #54 nits fixed (508e3bd): heavy tests 20 pass (cross-tool both ways from the fixture copy,
  checked identical to the script but one comment line), check 520 pass. Main moved again (#55, plan 3 kept parts,
  0.15.3): #54 conflicts on CHANGELOG.md and mod/hooks/core.js; rebase dispatched (haiku). #53 and step 3 touch the
  same mod files as #55 and will need the same.
- 2026-12-17 00:44 UTC: #54 rebased (5e56db0, check 536 pass), CI green, mergeable; merged b6bcee9 at 00:41 UTC. Signal:
  CI on main green 00:42:56 UTC; a fresh clone's `loopkit heavy status` reads the live slots and the script's queue.
  Ark can move to `loopkit heavy` (parent told). The guard part of step 7 follows step 3.
- 2026-12-17 00:47 UTC: parent asks for the release (plugin.json is 0.15.3, so an update does not bring `loopkit
  heavy`): 0.15.4 bump in its own PR (haiku, branch kit/levels-release), then tag v0.15.4 and the GitHub release.
  kit-agent-levels: no collision. Follow-up F-heavy-1 (pid reuse after a reboot) written into design 10.
- 2026-12-17 00:53 UTC: PR #57 (0.15.4, haiku, 4201c4b) review CLEAN, CI green; merged 8d4ef84 at 00:51 UTC; tag
  v0.15.4 and release https://github.com/ytarasova/loopkit/releases/tag/v0.15.4. Signal: CI on main green 00:53 UTC; a
  sandbox install from GitHub gets 0.15.4 with `loopkit heavy`. kit-agent-levels told (it takes 0.15.5); parent told.
- 2026-12-17 00:54 UTC: the #53 reviewer had sat since ~00:07 on an `rm` permission prompt (waiting on the owner):
  stopped it; #53's rebase on main sent to its sonnet builder (no `rm` in briefs from now; temp files stay in the
  scratchpad), then one fresh review of the rebased head. Correction from chief-of-agents: loopkit is not installed on
  the owner's laptop yet (her install-once decision), so Ark keeps `~/.local/bin/heavy` and no session is told to
  switch (my 00:44 line "Ark can move" is withdrawn). Step 7's guard accepts the script as well as `loopkit heavy`
  (design 10, UC-M14 updated).
- 2026-12-17 00:59 UTC: #53 rebased on main (0befd7b, sonnet): loopkit.ts keeps main's `pageHooks(on)` and the levels
  wiring; test:mod 59 pass, typecheck clean, validate passed (main's pagehooks warning only); check 535 pass, 1 fail in
  report-page.test.ts that passes alone (load). Fresh review (opus) of the rebased head dispatched.
- 2026-12-17 01:01 UTC: chief-of-agents (via the parent): the script reads the slot count at every poll from
  `<base>.slots` (3 now); loopkit heavy must read the same file each poll. Order chosen: `HEAVY_SLOTS` (the script's
  own override, which beats its file, so both agree when set), the file, `LOOPKIT_HEAVY_SLOTS`, the repo setting, 2.
  Own small PR with a version bump (sonnet, branch kit/levels-heavy-slots); version number asked of kit-agent-levels.
- 2026-12-17 01:03 UTC: parent OK on the order (HEAVY_SLOTS above the file, as the script). Versions: kit-agent-levels
  keeps 0.15.5 (PR #58, open); this change ships as 0.15.6 bumped from it after #58 merges.
- 2026-12-17 01:14 UTC: laptop restarted (~01:10 UTC). State checked: worktrees intact; the slots builder had
  uncommitted work on kit/levels-heavy-slots (5 files), resumed from it; the #53 reviewer (0befd7b) resumed; PRs #53,
  #49 open; #58 open.
- 2026-12-17 01:15 UTC: #53 review at 0befd7b NOT CLEAN: all 12 earlier fixes verified (log trim run by hand: keeps
  the last 2000, loses none under the cap) and the merge with main correct; new important: a session with only
  `LOOPKIT_SESSION` set logs a false refusal at every start. Nits: level spelling differs from main's host.ts, trim races
  between sessions at the cap, `turn.complete.durationMs` unconfirmed (mod API types not on disk; root typecheck skips
  mod/), stale evidence counts, test titles, DST note. Sent to the sonnet builder. kit-agent-levels told: its host.ts
  should read the stored level via `levelOf` after #53 (follow-up, its file).
- 2026-12-17 01:18 UTC: new target from the owner (via the parent): loopkit installed once on the laptop tomorrow
  morning, one restart of all sessions, after the mod is finished. The whole mod ships as 0.15.7 after step 6 (0.15.6
  stays the slot-count release after #58's 0.15.5), tagged by 06:00 UTC. Step 6 runs the never-installed laptop path
  (marketplace add, plugin install, CLI on PATH via a clone and `bun link`) and sends the verified commands. Answered
  what the mod does in repos with no blueprint: levels hooks key on the session's level, not the repo; the heavy guard
  is silent with no blueprint naming checks. Rule: no `mise install` until 02:00 UTC; passed to both builders.
- 2026-12-17 01:20 UTC: parent OK on 0.15.7 by 06:00 UTC and the CLI by clone plus `bun link` (verify with the
  update path). Heavy guard gains a machine list, `<HEAVY_LOCK>.checks`, read at each Bash call before the repo's
  list, so Ark (no blueprint) is guarded; design 10 and UC-M14 updated. Who fills the machine file is the parent's call.
  kit-agent-levels agreed the versions (0.15.5 its, 0.15.6 and 0.15.7 mine; its F6 rides in 0.15.7 if merged first).
- 2026-12-17 01:25 UTC: two more for 0.15.7 (chief-of-agents; the owner may switch the first off): design 11, repo
  skills win (refuse `loopkit:<name>` where the repo has `.claude/skills/<name>/`, switch `repoSkillsWin`), built with
  step 7's guard; proposed Ark machine heavy list sent to the parent for main to fill in. Rule: gitleaks by full path.
- 2026-12-17 01:30 UTC: main filled the machine file (24 prefixes). Parent's questions answered and design 10 updated:
  word-by-word match; today's splitter misses quoted assignments (Ark's real pre-queue line) and `bash -c`, so the
  guard PR gets a small shell-word reader with a test per form; the machine file is scoped by `[repo <path>]`
  sections so loopkit's and ade's light checks stay bare (blocker raised by the parent, agreed).
- 2026-12-17 01:33 UTC: chief-of-agents' rules: the L0 is the tracker hand-off itself (guards.ts lets it through, tests
  kept); the L1's parent is the L0; an L3's parent may be the L1 (bd has no L2). Mod code assumes nothing about
  parents; PR #49's skills did (level table): fix and rebase dispatched (sonnet), re-review before its merge.
- 2026-12-17 01:38 UTC: one editor per file: kit-agent-levels owns orchestrate's level table and README's levels
  paragraph (its #58). #49 keeps main's text there and fixes the wording only in supervise and in orchestrate lines it
  adds ("L1 reports to L0"; "L3: its L2, or the L1 in a repo with no L2"; "Only L0 reports to the owner directly.").
  #49's rebase hit a real conflict in orchestrate (main's #52/#55); the builder merges both sides.
- 2026-12-17 01:28 UTC (clock time; the 01:30-01:38 lines above ran ahead of the clock): #53 round-3 fixes pushed
  (b52e979, sonnet): test:mod 63 pass; types from this build confirm `turn.complete.durationMs: number`, `prompt.submit`
  resolving at queue time and `clock.every` returning `{ cancel }`; a scratch tsc over those types is clean for this
  step's files; check: heavy tests timed out under load at 5 s, 0 fail at 120 s. Confirmation review dispatched.
- 2026-12-17 01:30 UTC: #53 review CLEAN at b52e979 (log trim rerun by hand at the new 2500 cap; host API quotes
  checked). Main moved (#58, 0.15.5 at 3531f40), so #53 conflicts: rebase dispatched (sonnet) with a follow-ups section
  in 2.1.md (status line's level, F6; reload clock and captured `$` checked in step 6). The slot-count builder rebases
  and adds the 0.15.6 bump; #49's builder rebases onto #58's level table.
- 2026-12-17 01:40 UTC: #49 rebased on 3531f40 (e5eaf0f, sonnet): supervise's level table equals main's orchestrate
  table; main's table and README paragraph untouched; orchestrate line 21 back to main's text; check: 3 load timeouts
  (pass alone at 60 s). Fresh review (opus) dispatched. kit-agent-levels will reword its table to "writes no code
  (plans, progress, evidence and pages excepted)", matching the code-edit guard, with F6; supervise's copy follows.
- 2026-12-17 01:36 UTC: STOP from the owner via the parent: "we only use 0.14.x!!!!". All 0.15-line building stopped;
  every subagent stopped; nothing merged; no PR, release or tag opened. Pushed state: #53 3a8a84c (rebased on 3531f40,
  review CLEAN before the rebase), #49 8095e2c (supervise rows copy kit-agent-levels' ee456eb, which will not reach
  main), step 3 kit/levels-hooks 887eb42 (no PR), slot count kit/levels-heavy-slots 039bbcd (no PR, no bump); step 7
  guard, the duplicate-skill guard and step 6 not started. State sent to the parent, who replans the 0.14.x port.
- 2026-12-17 01:40 UTC: the parent's replan, sent to the owner: everything ships on 0.14.x; this session would build
  0.14.7 (the heavy lock with slots, in the kit) and 0.14.9 (the mod in the 0.14 plugin) from the 0.15 work. The
  parent removed the worktrees levels-heavy, levels-hooks, levels-loops and levels-supervise; their branches stay on
  origin. Holding: nothing is built until the owner's answer arrives.
- 2026-12-17 01:42 UTC: GO from the owner ("okay"), overnight: build loopkit 0.14.7, the heavy-check lock with slots in
  the 0.14 kit (release/0.14), on top of 0.14.6. `bin/heavy` (bash) behaving as the reference script plus the 0.15
  review fixes; slot count HEAVY_SLOTS, then `<base>.slots`, then 2, read at every poll; FIFO queue shared with the
  script; tests on temp locks with sleep jobs and a cross-tool waiter from a fixture copy of the reference; the scoped
  `[repo ...]` checks format documented as reference only; no guard, no hooks (0.14.9 does not start). Builder
  dispatched (sonnet, branch kit/0.14.7-heavy). Merge after v0.14.6 is tagged (rebase on it), tag v0.14.7 as Latest,
  signal from a fresh clone. Care notes from the 0.14.5 session passed on (templates and checks untouched; suite with
  `-W error::DeprecationWarning`, local zone and TZ=UTC). ETA sent: ready ~23:00 EST, tagged ~23:30 EST if v0.14.6 is.
- 2026-12-17 01:53 UTC: 0.14.7 built (2ca7e7c, sonnet): `bin/heavy` (92 lines), `bin/test_heavy.py` 19 tests OK in
  both zones (cross-tool FIFO both ways against a fixture copy of the reference), kit suite ok, bash -n and shellcheck
  clean, gitleaks no leaks; config.py KIT 0.14.7 (the suite pins it to plugin.json). PR #59 to release/0.14 opened,
  review (opus) dispatched. v0.14.6 ETA 01:00 EST, so v0.14.7 about 01:30 EST.
- 2026-12-17 01:59 UTC: #59 review NOT CLEAN: CI kit-tests (3.14) timed out (a holder's 3 s sleep), check-pr red (the
  body lacked the 0.14 kit's sections); bugs: a missing `.slots` file printed an error each poll, the command lost its
  stdin, a signal left grandchildren running after the slot was freed; README install unsafe over an existing copy;
  Upgrade note silent on the reference's default of 3. Nits and test gaps too. All sent back (sonnet), with a mutation
  run per rule and live CLI runs for the check-pr body; tests move to `tests/`.
- 2026-12-17 02:05 UTC: usage freeze (chief-of-agents; weekly usage at 96%): finish the run in hand, push to #59, stop.
  The builder was cut off by an API error mid-round ("This session belongs to another account"); its uncommitted
  partial fixes were committed as `wip:` 7df1741 and pushed to #59, unverified (no tests run on it, no mutation, no live
  runs, the PR body not rewritten). #59 stays open and unmerged until the owner rules. Holding quietly.
- Renumbering (the parent): 0.14.6 is the owner's 4h-per-task rule (kit-agent-levels), 0.14.7 the levels work, so the
  heavy release (#59) becomes 0.14.8 when it resumes (plugin.json, config.py KIT, CHANGELOG heading and PR title then).
  No action under the freeze.
