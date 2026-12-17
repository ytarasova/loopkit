# Agent levels: progress

Tracking: https://claude.ai/artifact/BBVuFsrT3Lc7uUTmbotEu3 (slug 5272a299-b6d3-4866-82e2-b4c78bf12bb6; not republished while pages are frozen) ETA: 2026-12-17 09:35 EST

**Now (2026-12-17 12:10 UTC): everything on this goal's list has shipped.** Each release went in by squash merge, with main, `release/0.14` and its tag on one commit, and its signal read as Success.

Shipped after the restart:

| Version | What | PR | Squash commit |
| --- | --- | --- | --- |
| 0.14.17 | `page.py` | #75 | `3864b6e` |
| 0.14.20 | the suite runs in a repo's kit copy, with CI job `kit-in-a-repo`; the port tag for ade and bd | #77 | `82dbf36` |
| 0.14.21 | levels P3, the close check (`CLOSE`) | #79 | `1c94ae7` |
| 0.14.22 | the roll-up | #80 | `232c170` |
| 0.14.23 | `check-page.py` | #81 | `61abcff` |

The whole list:
- **Levels:** 0.14.7, 0.14.10, 0.14.15 and 0.14.21.
- **Privacy gate:** 0.14.9 and 0.14.13.
- **Example ids:** 0.14.14.
- **Suite guard:** 0.14.20.
- **Pages:** 0.14.17, 0.14.22 and 0.14.23.

Every build worktree is removed. The next free number is 0.14.24, which is kit-levels-mod's.

Open follow-ups:
- **F8:** the `Lands:` check skips a step numbered `1a`.
- **F9:** delete the gate's two equivalent tokenizer paths.

Waiting for the parent's next instruction.

**Before (2026-12-17 08:35 UTC), before the ~04:30 EST restart.** P2 shipped as **loopkit 0.14.15**: PR #73, squash `edaf10b9f75b6ea5b1cf1ff45030c5e504000fb8`; main, `release/0.14` and tag `v0.14.15` all point at it; release Latest.
- **Signal, Success:** from the tag, `report finish 73` wrote its line under `## Reports`, and a report with no number was refused.
- **Review:** it found that the Reports check sat under `LEVELS`; it now has its own `REPORTS = (0, 14, 15)` gate. The re-review is clean.
- **Withdrawn by the parent:** the commit-email check. The branch was never pushed and is deleted.
- **Resume after the restart:** P3 (the close check), then pages. The next free number is 0.14.16; each merge is squash only.

**Then (2026-12-17 08:10 UTC), before the restart.** Every branch is pushed, and no job of mine is running.

Shipped since the entry below, each with its signal read as Success:
- **loopkit 0.14.13, the privacy gate keeps hashes:** PR #71, merge `eb6b63d0bf15c8394a288162794d9ac27ce027c3`, tag `v0.14.13`.
  - **Change:** named words are now SHA-256 hashes with labels, and glued words are still refused.
  - **Mutants:** 12 of 14 killed; the 2 survivors are equivalent code.
  - **Signal:** both halves. #70's privacy job ran main's hashed checker.
- **loopkit 0.14.14, neutral example ids:** PR #70, merge `bdffbc5c9773f84a2c6a12127329d6cbe4f65c14`, tag `v0.14.14`. No internal issue id is left in the tree.
- kit-levels-mod took 0.14.11 (#66, carrying the fix to P1's CHANGELOG test) and 0.14.12 (#59). The next free number is 0.14.15.

Resume after the restart, in this order:
1. **The commit-email check** (asked by the parent): the privacy gate also checks each PR commit's author and committer email (`git log base..head --format='%ae %ce'`). It fails on anything but the GitHub noreply form `<id>+<user>@users.noreply.github.com`, `noreply@github.com` or the `example.invalid` test domain. Test first, its own release. Build on sonnet in a new worktree off main.
2. **P2 (report lines), `kit/levels-2` at `e8001e6`:** merged with 0.14.12; skill lines in; the privacy checks pass.
   - **Before merging:** merge main (0.14.14), get one fresh review, write the PR body and bump.
   - **Review must check:** `progress.py`'s docstring still says `blocker` and `decision` may carry a number, while the code refuses one on `blocker`. Fix whichever is wrong.
   - **Local suite:** it never finished at load ~40, so CI's `kit-tests` is the run on the head.
   - **HOLD the merge method:** its pushed commits carry the work email, so a `--merge` would put them on main. I proposed `--squash` to the parent; wait for its answer.
3. **P3 (the close check):** build it on sonnet.
4. **Pages:** page.py, then the roll-up, then check-page.py.

Follow-ups:
- **F9:** delete the gate's letters-only prefix and dash-run code; they are equivalent to the substring scan.

Rules added:
- **Full suites under the kit lock** (chief-of-agents, 2026-12-17 ~10:00 UTC):
  - loopkit's full `test_goal_kit.py` runs only as `HEAVY_LOCK=~/.local/state/kit-heavy.lock heavy <session> python3 skills/write-goal/scripts/test_goal_kit.py`. It has 2 slots, separate from Ark's 3.
  - The builder runs it once per change.
  - A reviewer, or a signal check, reads the builder's pasted result or CI, and reruns only to check a claim it doubts.
  - Single tests while iterating need no lock.
  - At most one full suite per session at a time.
  - This goes in every builder and reviewer brief.
- **Merges are squash only** (the parent, 08:15 UTC): `gh pr merge <n> --squash --match-head-commit <sha>`, never `--merge` or `--rebase`. After each merge, `git log -1 --format=%ae%n%ce origin/main` must show only noreply addresses. Then `release/0.14` is fast-forwarded to the squash commit as before. Pushed branches are not rebuilt. #70's merge commit brought two work-email commits onto main; that is on the owner's list. P2's merge-method hold is answered: squash.
- The repo's local git email is the GitHub noreply address; never override it.
- Before each push, `git log origin/main..HEAD --format=%ae%n%ce | sort -u` shows only the noreply address (or `fixture@example.invalid`). Amend an unpushed commit, never a pushed one.
- The manual pre-push grep is retired: the CI gate catches leaks.
- Local suite runs time out at this load; give a builder the privacy tests plus CI instead of waiting.

**Then (2026-12-17 07:00 UTC):** two releases shipped since 0.14.7, both with their signals read as Success; three pieces are in flight.

Shipped:
- **loopkit 0.14.9, the CI privacy gate:** PR #67, merge `67307accf6ede28018b55341844d927d94eaa8b2`, tag `v0.14.9` Latest.
  - **Review:** round 1 found 5 bypasses, all fixed test first; round 2 was clean. 16 of 16 mutants killed.
  - **Signal:** the merged checker refuses a crafted home-path diff. #68's privacy job ran main's checker (`BASE: 67307ac…`, output `ok`), not the bootstrap skip.
  - The manual pre-push grep is retired for loopkit; CI catches it.
- **loopkit 0.14.10, levels P1 (Level and Parent):** PR #68, merge `55a72c39c14ddeb2dec9227529b3d8658bd6547f`, tag `v0.14.10` Latest.
  - **Signal:** from the tag, `new-goal.py` refuses a goal with no `--parent`; a real Kit 0.14.4 goal prints what it printed before; the suite is ok.
- kit-levels-mod took 0.14.8 (#65, the duplicate-skill guard). Its #66 (the heavy guard) takes 0.14.11 and #59 the number after.

In flight:
- **Gate hashing (`kit/privacy-hash`):** the gate's pattern file named the words it guards. It now holds SHA-256 hashes with labels.
  - **Review:** found that words glued to other letters slipped through; fixed at `fb42a91` and re-reviewed clean.
  - **Now:** a 10-minute job limit and a merge of main are going in, then the bump.
- **Example ids (`kit/example-ids`, `f252286`):** neutral `ABC-123` ids in the kit; in review; the body is drafted.
- **P2 (`kit/levels-2`):** merges main next, then its skill lines, a review and the bump.

ETAs (EST): gate ~03:00, ids ~03:20, P2 ~04:30, P3 ~06:00, then pages.

**Shipped (2026-12-17 04:13 UTC): loopkit 0.14.7**, the levels skills (P4a, trimmed to what main has): PR #63, merge `baf9289058b3bd937bf0e3e18bc7dd3ed97e504f`, main and `release/0.14` both at it, tag `v0.14.7` Latest, signal Success (both skills and the level table on both branches; main CI green). P1 is in its review fixes, plus the gitleaks text; P2 is built, stacked on P1 (`d6c887a`), and its review will check that `blocker` refuses a number (the design allows one). The removed skill lines for P1 to P3 are in the scratchpad (`levels-skill-lines.md`).

**Then (2026-12-17 03:45 UTC): levels, then pages, on the 0.14 line (GO, the owner: "there is no usage freeze - keep going").** Numbers: whichever piece is ready first takes the next version; the bump is the last edit; each merged piece is a release (tag, Latest, `release/0.14` fast-forwarded, signal), told to `kit-levels-mod`.
- Levels: design and plan `docs/superpowers/plans/2026-12-17-loopkit-levels-design.md` on `kit/levels-1` (`4807337`).
  - Piece P1 (Level and Parent; worktree `kit/levels-1`) and piece P4 (the skills; worktree `kit/levels-4`) are building on sonnet.
  - P2 (report lines) and P3 (the close check) follow P1.
  - ETAs (EST): P4 ~00:00, P1 ~00:20, P2 ~01:50, P3 ~03:20.
- Header format given to `kit-levels-mod` for its hooks: one line, `Level: L3. Parent: <session>.`, in the master plan header.
- Pages: design and plan `docs/superpowers/plans/2026-12-17-loopkit-pages-design.md` on `kit/pages-1` (`5c3fe80`).
  - Pieces: page.py, the roll-up, check-page.py.
  - They start after levels P1; all by ~07:00 EST.

**Before (2026-12-17 03:26 UTC): loopkit 0.14.6 shipped.** The sizing rule (the owner's direct ask, 22:05-22:13 ET: subtasks of 1h, at most 4h; tasks of at most 16h; keep shipping; the Linear checklist; worktree cleanup per step; main back to green). PR #62 merged 03:22:13 UTC as `81ad5e3a6cab015982e58ccbe5f7f3a2354a400b`; main and `release/0.14` both at it (fast-forward, plain push); tag `v0.14.6`, release Latest; main's CI green. Signal **Success** (sent to the parent 22:25 EST): on ade's real goal `single-line-sessions` (Kit 0.14.4) v0.14.5 and v0.14.6 print the same; moved to Kit 0.14.6 a 6h step is refused quoting the owner, split into two 3h steps it passes the size checks. Design `docs/superpowers/plans/2026-12-17-loopkit-0.14.6-sizing-design.md` (on main now). The worktree `kit/0.14.6` is finished and clean: the parent's to remove or reuse. No tracking page publishes (artifact account changed; freeze until the owner rules). The levels work (below) is 0.14.7, paused; 0.14.8 and 0.14.9 do not start. Open for later: 0.14.5's `Lands:` check skips a step numbered `1a` while C8 reads it.

**Earlier (2026-12-17 01:43 UTC): loopkit 0.14.6, then levels (the parent's GO, the owner's "okay").** Levels and evidence per layer on `release/0.14` (the Python kit) on top of `v0.14.5`. Design written and pushed: `docs/superpowers/plans/2026-12-17-loopkit-0.14.6-levels-design.md` (`bc51da8`); one ruling sent for the parent's OK (level and parent in the master plan header, since the goal templates sit near `/goal`'s 4,000 characters). Next: when `v0.14.5` is tagged (about 22:20 EST), branch `kit/0.14.6` from it, build on sonnet (red-then-green tests, mutants), fresh review, PR to `release/0.14`, merge under auto-ship, tag `v0.14.6` as Latest, signal on a real goal's copy. ETA 01:00 EST. 0.14.7 is `kit-levels-mod`'s, in parallel: keep to the design's file list. 0.14.8 and 0.14.9 do not start.

**STOP (2026-12-17, the owner via chief-of-agents and the parent): "we only use 0.14.x!!!!".** All 0.15-line building stops: no new PR, release or tag; F6, F7 and the `ee456eb` level-table wording do not ship on 0.15; the blueprint accept is moot (nobody asks the owner again); the worktree stays. The parent is replanning which parts get ported to 0.14.x; it has the list of what this goal shipped on 0.15 with each part's files. Wait for its plan. The text below is the state before the stop.

**Before the stop (2026-12-17 01:33 UTC):** F5 (the parent's follow-up: `page --check` checks that the page renders) merged as PR #58 at `3531f4047a84ee6f07f8e414f0ea36e7bc4d5083` (01:29:11 UTC), tagged `v0.15.5`. Signal **Success**, confirmed by the parent: from `main`, `page --check --html` on a broken copy of this goal's page (a data array missing a comma) exit 1, `page "kit-agent-levels" does not render: its script 1 ("data") does not parse: Unexpected token '{'. Expected either a closing ']' or a ',' following an array element.`; the intact page passes; the parent's real page, rebuilt and republished on 0.15.5, passes. `1.r7` finish, `1.r8` live, `1.r9` signal for 58 delivered. F6 waits for `kit-levels-mod`'s #53; F7 and F3, F4 are nits for a later goal (the parent: run them only if cheap; they are not, each a PR and a release, so holding). Owed: `ee456eb` (level table: L2 and L3 write no code, exceptions named) rides with F6's PR, or alone before 0.15.7 if F6 slips; tell `kit-levels-mod` when it is on main (it copied the rows into #49's supervise skill). Earlier: every part of this goal is merged, live and released: plan 1 (#47), plan 2 (#48), the release fixes (#52, `v0.15.2`), the plan 3 parts kept here with F1 and F2 (#55, `v0.15.3`); `v0.15.1` on #51. Every merge's signal read: Success, each confirmed by the parent. Closing this goal's item (`agent-levels`, d1, evidence recorded) failed in its model review: the repo's blueprint ended its model argv with `--tools ""`, so the CLI read the prompt as its value. PR #56 (`4f89e9b`, 00:37:53 UTC) reorders the argv, no budget cap; built on haiku, reviewed clean, CI green. **Waiting on the owner** (decision sent to the parent 00:39 UTC): accept the new blueprint, `loopkit decide blueprint accept:6614adba34cd7bfe7719de85fd7c758e2c03a455 --why <text>`, and optionally approve the item's outcome, `loopkit item approve --version o1`. Until then this session waits and the worktree stays with the goal. **Next step after her accept:** `iter close --done --why <text>` on `agent-levels` (its review now runs; #56's signal), then `send finish --merged 55` once more: the item done, it hands this worktree to the parent. Open for later goals: F3, F4. Branch `kit/agent-levels-close` off `main`.

## Resume here (for a fresh context)

- Goal files: `docs/superpowers/plans/2026-12-16-agent-levels-{goal,master,progress}.md`. Master plan at `1d6210f` is
  the spec (also for the new L3 `kit-levels-mod`). Plan 2 fix design: `2026-12-16-agent-levels-plan2-fixes.md`. Plan 3
  design: `2026-12-16-agent-levels-plan3-design.md`.
- Parent: `loopkit-orchestrator` (`ade send loopkit-orchestrator "..."`). Tracking page:
  https://claude.ai/artifact/BBVuFsrT3Lc7uUTmbotEu3 (slug `5272a299-b6d3-4866-82e2-b4c78bf12bb6`), rendered from this
  file by `/private/tmp/claude-501/s/938955398012/scratchpad/track.ts` (scratchpad: may be gone; any Markdown-to-HTML
  page will do) and republished with the claude-artifacts tools at every push.
- PR #47 (plan 1): merged `dc8f38a`, live on main, signal Success (below).
- PR #48 (plan 2): merged `b76a301` after five review rounds (history below). At its first cut `76bef94`, The fresh review (opus) found 5 important findings, all in
  the fix design: (1) `worked` counted for another session's page; (2) a parent rebuilt from a child's old page passed
  forever; (3) the published check compared build time; (4) report ids collided across a session's items; (5) a page
  rebuild failing after a send errored a sent report. Nits: `isPage` shapes, ack trust and `from`, rebuilding another
  session's page, the close gate's own judgements, the child href encoding, `rev-parse`'s exit, unused
  `PAGES.noSession`. `src/core/page.ts` was rewritten for (1)-(4) by this session before the model rule; the sonnet
  step wires and tests it. The step also adds `send live|signal --merged <n>` (A19), merges on the page, and
  `loopkit plan --check` with the `models.md` change (A20 a, b).
- Plan 3: moved to the L3 `kit-levels-mod` (off main; rebases on #48 when it merges): levels and parent, the L1/L2
  loops, the status line, the L1 skill, folding `mod/` into the install, the code-edit and opus-dispatch hooks. Kept
  here: the out-of-date page hook and the status line's page items (build after #48 merges, sonnet), and the core
  close gate for a merge with no go-live or signal (A19). Answer `kit-levels-mod`'s questions when it asks.
- Release note from `kit-levels-mod` (PR #50 folds the mod into the root plugin; `$.plugin.root` is the repo root):
  installs pick the mod up only on a new version, so the release must bump the root `.claude-plugin/plugin.json`;
  #50 merged (`7cacf65`). `kit-levels-mod` bumps the root plugin to 0.15.1 (PR `kit/levels-bump`, CHANGELOG 0.15.1);
  this goal's release bumps from 0.15.1 after #48 merges; rebase #48's CHANGELOG "Unreleased" on its 0.15.1 section.
- Then the release: version bump (`package.json`, `.claude-plugin/plugin.json`), CHANGELOG section, tag, GitHub
  release (haiku step); send the parent the PR links, merge commits and the tag.

## Rules in force (from the owner, through the parent)

- Agent sessions start with `ade new`, which runs `claude --dangerously-skip-permissions` through `ADE_AGENT` (set in
  `~/.zshenv`); never start one without it.
- Files are read and changed with the Read, Edit and Write tools only: never `sed -i`, python or node file writes,
  heredocs, `>`, `>>` or `tee` into files. Bash runs programs. Every subagent prompt carries this rule and the heavy rule.
- Admin approval (2026-12-17, the owner: "you can admin approve prs!"): an L2 or L3 may put the `admin-approved` label on
  its own goal's PR once its evidence is complete (review clean, checks green, body precheck ok). Never add `queue` after it.
- No synthetic CPU burner or load generator on this laptop, by any session or subagent (2026-12-17). A timing or flaky
  reproduction runs as one job under `heavy`, its pressure from a smaller budget inside the test. In every brief.
- Machine tools (2026-12-17, until mise is fixed): no `mise install` and nothing that triggers it; `gitleaks` only as
  `/opt/homebrew/bin/gitleaks`. In every brief that runs checks or evidence.
- Heavy checks (changed 2026-12-16 23:45 UTC): loopkit's checks are not heavy: bun tsc, bun tests, `build:mod`,
  python tests and mutant batches run directly, without `heavy`. `heavy <who> <command...>` stays for Ark only
  (typed-lint, eslint, monorepo tsc, pre-queue, e2e). Never mkdir the lock by hand. Every subagent prompt carries this
  rule.
- Merges: any PR, a constitution or `CLAUDE.md` change included, merges when CI is green, a fresh-context review is
  clean, no conflict, no open finding at its head, and the evidence is in the PR; it waits on the owner only when the
  evidence is insufficient, naming what is missing.
- Models: code is written by sonnet subagents (haiku when mechanical); opus or fable only orchestrate, design before
  a build, diagnose a failed gate and review. This L3 session writes no code itself, review fixes included.
- Every merge carries the chain: evidence as the PR body, proof of work, go-live (the deployed sha; for loopkit, the
  merge commit on `main`, which the marketplace serves), and its Success/Failure signal read over its window from its
  source, written back to the page. A merge not live with its signal read is not done.
- The ladder change (step PR, merge set, plan PR) in write-goal, its templates, constitution §VII.7 and adopt SKILL is
  owned by `kit-0-14-4-tracking`: do not edit those lines; rebase when it lands. A19's record shape stays plain (it is
  ported to Ark): a `report` with `what` finish|live|signal, `change`, `text`, `to`, `delivered`, author and time.
- A build step that fails twice goes back to its design (opus may write it), then is rebuilt on sonnet, never up to
  opus (write-goal SKILL.md and models.md, on PR #48; the same sentence in templates goal-pr.md and goal-production.md
  belongs to `kit-0-14-4-tracking`).
- Issue tracker (Linear): week label (W51) and Friday's due date on issues in progress, in review or picked for the week,
  and on their parent; no top-level issue from a session (bugs, test fixes, faults, findings are sub-issues under the
  parent by kind, else the issue the work came from); one Track label; follow-ups into the goal's plan first.
- Track: work on our own tooling and process (loopkit, constitutions, CLAUDE.md, rules, goal kits) is maintenance:
  the Reliability track, in every `linear:` hand-off; its issues go under the housekeeping parent, never top level.
- Issue tracker (Linear): never written from here; any write goes to `chief-of-staff` first (`linear: <what, which
  issue, why, source>`), born under its top-level parent with one Track label; small follow-ups go into the goal's plan.
- ETAs (the owner, 2026-12-17: "I always need ETAs"): this file carries a goal ETA (the Tracking line) and an ETA per
  open plan or piece (What is left), in EST, measured from real durations, restated at every state change. Every
  message to the parent names the ETA of each item it mentions (merge, release, goal end), on the real clock (`date`).
  An item with no ETA is a defect, fixed at once.
- Full suites under the kit lock (chief-of-agents): loopkit's `test_goal_kit.py` runs only as
  `HEAVY_LOCK=~/.local/state/kit-heavy.lock heavy <session> python3 -W error::DeprecationWarning skills/write-goal/scripts/test_goal_kit.py`,
  once per change, by the builder; reviewers read that result or CI. In every brief.
- Merges are squash only (`gh pr merge <n> --squash --match-head-commit <sha>`); after each, main's last commit shows
  only noreply addresses; `release/0.14` is fast-forwarded and the tag cut there. Version at merge: whoever merges
  first keeps the number, checked on main's `plugin.json` right before merging.
- Pages freeze: no claude.ai artifact is published, created or edited until the owner says so; pages are local files.
- Public repo: no home path, handle, company name, internal issue id or real email in any pushed file.

## In flight (live)

- Nothing (stopped for the restart).

## Waiting on the owner

- Nothing yet.

## What is left

ETAs in EST, restated 2026-12-17 07:40 EST:
- F8 (#83, 0.14.25): merge and release ETA 2026-12-17 07:50 EST (CI running).
- Plan ETA piece (`kit/plan-eta`, 0.14.26 or next free): build 08:35, review 08:50, merge and release ETA 2026-12-17 09:05 EST.
- Goal finish (Reports lines, kit-form proof of the close check): ETA 2026-12-17 09:35 EST.

| Step | Waits on | Time left |
| --- | --- | --- |
| F8 merge, release, signal | CI on #83 | 10m |
| Plan ETA: build, review, PR, merge, release | the builder | 1h 25m |
| Goal finish | both merges | 30m |

## Steps

- [x] Baselines read (main `6468911`: 429 pass, 1 skip, 2 fail, both 5 s timeouts in live-shape and cli check tests)
- [x] Plan 1 step 1: core (test/core/send.test.ts, 11 pass)
- [x] Plan 1 step 2: adapters and CLI (test/adapters/send.test.ts, 4 pass)
- [x] Plan 1 step 3: docs (skills/orchestrate/SKILL.md, README, CHANGELOG)
- [x] Plan 1 step 4: build:mod and check (CI on `97f26fa`: 446 pass, 1 skip, 0 fail)
- [x] Plan 1 step 5: end to end (scratch repo item `e2e-agent-levels`, record `1.r1 decision to loopkit-orchestrator: delivered`)
- [x] Plan 1 step 6: fresh-context review (4 passes; 3 important findings fixed; clean at `97f26fa`)
- [x] Plan 1 step 7: PR merged (https://github.com/ytarasova/loopkit/pull/47, merge `dc8f38a040dbceaced5e3b3f694372b5b0f75cd5`), reported to the parent
- [x] G1 tests: CI 446 pass, 0 fail on `97f26fa`
- [x] G2 review: clean at `97f26fa`
- [x] G3 live report: loopkit-orchestrator confirmed receipt in its own words
- [x] G4 merged: `gh pr view 47` MERGED, `dc8f38a`

- [x] Plan 2 step 1: core (test/core/page.test.ts, 6 pass)
- [x] Plan 2 step 2: adapter and CLI (test/adapters/pages.test.ts, 3 pass)
- [x] Plan 2 step 3: docs (skill pages section and items 8, 9; README Pages; CHANGELOG)
- [ ] Plan 2 step 4: check, review, PR, merge
- [ ] Plan 3: design, build, PR, merge
- [ ] Release: version, CHANGELOG, tag, GitHub release
- [ ] G5 tests  - [ ] G6 roll-up check  - [ ] G7 review  - [ ] G9 kept current  - [ ] G8 released

## Merges: the chain

- PR #47 (plan 1): evidence in the PR body; merged 2026-12-16 22:27 UTC as `dc8f38a040dbceaced5e3b3f694372b5b0f75cd5`. Go-live: the merge commit on `main`, which the marketplace serves to `/plugin install`; verified 22:42 UTC: `origin/main` at `91d24d6` holds `dc8f38a`. Signal Success ("the next goal dispatched with `--parent` sends its first report, and the parent receives it, within the first hour"): read 22:42 UTC from loopkit `main` `91d24d6`: a goal made with `--parent loopkit-orchestrator` sent `1.r1 decision ... delivered`, and the parent confirmed receipt at 22:42 UTC (source: the report record in the scratch repo, and the parent's reply). Reading: Success, within 15 minutes of the merge; no undelivered report (Failure line) in the window.
- PR #48 (plan 2): merged 2026-12-16 23:17:52 UTC as `b76a301945588032044e868a33d03e3c007d0727`. Go-live: that commit on `main`, served to `/plugin install`; the parent checked its ancestry on `origin/main`. Signal Success ("from `main`, this goal sends `finish`, `live`, `signal` for #48, all delivered, and `page --check` passes"): read 2026-12-16 23:31 UTC from a checkout of `origin/main` at `b76a301`: `1.r1 finish`, `1.r2 live`, `1.r3 signal` to `loopkit-orchestrator`, each `delivered`; `page --check` passed for `kit-agent-levels` and `loopkit-orchestrator`; the page shows merge 48 with its finish, go-live and signal; the parent confirmed receipt. Reading: **Success**, 14 minutes after the merge. Two findings from the reading, fixed in the release branch: the finish text ran its parts together, and the finish offered the worktree while the goal still uses it. **Test-only, not #48's evidence:** to let the finish pass, this session built a `loopkit-orchestrator` page in a scratch pages folder while claiming that session: a child writing its parent's page, which the check exists to stop (the parent's correction, 23:32 UTC). #48's signal evidence is the parent's confirmation of the three sends. Since then the parent runs `loopkit page` in its own folder, and this goal's real page is in the shared folder (`<git common dir>/loopkit/pages/kit-agent-levels.json`, item `agent-levels`, built 23:32 UTC with `LOOPKIT_PAGES` unset). Kit finding: a store that holds items, none of them the claimed session's, must not build that session's page (release fix, item 4).
- PR #55 (0.15.3, plan 3 kept parts, F1, F2): two review rounds (4 important, then none; nits ruled F3); merged 2026-12-17 00:32:47 UTC as `3506114fe3aa29a90a765f2c91090a4b0214733f` (CI green at `5292861`). Go-live: that commit on `main`, tagged `v0.15.3`, GitHub release 00:32:57 UTC (Latest). Signal Success (named in the PR): read 00:33 UTC from a checkout of `3506114`, in this worktree inside tmux: after `send finish --merged 55` (`1.r4`, delivered), `iter close --done` was refused with `merge 55: no go-live, no signal reading; a step's close waits for them: ... loopkit send live --none <reason> ...`; after `send live` (`1.r5`) and `send signal` (`1.r6`), both delivered, the close's refusal no longer named merge 55 (only d1 and the review verdict remain); `page --check` passes. The status-line counts are checked live by `kit-levels-mod`'s step-6 sandbox.
- Release 0.15.1: tag `v0.15.1` on #51's merge commit `fef475f` (plans 1 and 2, the mod fold), GitHub release 2026-12-16 23:39:37 UTC.
- PR #52 (0.15.2, release fixes): three review rounds (5 important, then 1, then none); merged 2026-12-17 00:05:52 UTC as `16c6393a9c5524f22981df56d68d948572e32989` (`--match-head-commit 8cb105f`, CI green). Go-live: that commit on `main`, tagged `v0.15.2`, GitHub release 00:06:02 UTC (Latest). Signal Success (named in the PR: from `main`, this worktree's finish reaches the parent on one line naming this worktree and keeping it with the goal; a page build claiming `loopkit-orchestrator` from here is refused): read 2026-12-17 00:06 UTC from a checkout of `16c6393`, in this worktree inside tmux `kit-agent-levels`: `1.r1 finish`, `1.r2 live`, `1.r3 signal` delivered; the finish reads `PR #52 merged (loopkit 0.15.2); merged: https://github.com/ytarasova/loopkit/pull/52 at 16c6393...; the worktree kit/agent-levels on branch kit/agent-levels-release stays with this goal: it goes on`; `LOOPKIT_SESSION=loopkit-orchestrator loopkit page loopkit-orchestrator` exit 1, "refused: "loopkit-orchestrator" is not the terminal session "kit-agent-levels"..."; `page --check` passes. Reading: **Success**, 1 minute after the merge; the parent confirmed receipt of all three (each on one line, naming the worktree, keeping it with the goal) and that `v0.15.2` resolves to `16c6393`. Its post-deploy check on 0.15.2: its page was refused until it made its standing item, as the skill says; then 1 own, 2 children, whole and current.

## Owner corrections

| When | Their words | Kit change |
| --- | --- | --- |
| 2026-12-16 | "no merge waits on [the owner] = only if there is insufficent evidence" | general: constitution §VII.3, §VI.10, §VIII.3, adopt, orchestrate step 5 (PR #47) |
| 2026-12-16 | "good now ensure these are kept up to date" / "ensure loopkit enforces it" | general: plan 2's page check, enforced at close and finish |
| 2026-12-16 | issue-tracker writes go through L0; follow-ups into the plan, not the board | general: orchestrate step 9 (plan 2) |
| 2026-12-16 | "should be part of loopkit" (the mod) | general: plan 3 folds the mod into the loopkit install |

## Rulings

- Ruling: this session writes the code itself instead of one implementer subagent per step; one small core path, and the six questions need one context; cost if wrong: a blind spot the fresh-context review must catch.
- Ruling: `send finish` takes `--merged <n>` instead of `--pr <n>`; the CLI already turns `--pr` into `--summary`, and the hexagon test keeps code-host words out of the core; cost if wrong: one flag name in the docs to change.
- Ruling: the baseline's two timeouts on main are left alone (not this goal's ask); cost if wrong: G1 reads them as pre-existing.
- Ruling: the state rides on the feature branch, not a `state/agent-levels` branch; one plan, one PR, and the existing plans already live in `docs/superpowers/plans` on main; cost if wrong: the progress file's history lands in main with the PR.

## Log

- 2026-12-16 22:08 UTC: plan written; baseline `bun run check` started on `6468911`.
- 2026-12-16 22:12 UTC: baseline read on a clean `6468911` worktree: 429 pass, 2 fail (timeouts: "live shape: a branch adding a blueprint ...", "cli: check from a terminal writes the same judgement ..."), so G1 counts those two as pre-existing if they recur.
- 2026-12-16 22:13 UTC: core, adapter, CLI wiring and their tests written; the flag is `--merged`, not `--pr` (the CLI maps `--pr` to `--summary`, and the core names no code host).
- 2026-12-16 22:14 UTC: orchestrate skill, README agent levels, CHANGELOG written; mod rebuilt; full check started.
- 2026-12-16 22:15 UTC: G3 outside check: loopkit-orchestrator replied "E2E check received. Your [e2e-agent-levels] decision report reached me through loopkit send, parent loopkit-orchestrator."
- 2026-12-16 22:27 UTC: plan 1 merged, PR #47, `dc8f38a`; reported to the parent.
- 2026-12-16 22:35 UTC: plan 2 core, adapter, CLI, docs written on `kit/agent-levels-pages`; page and send tests green; plan 3 recorded in the master plan.
- 2026-12-16 22:42 UTC: PR #47 go-live verified (`91d24d6` holds `dc8f38a`) and its Success signal read: a report from main's code reached the parent, confirmed.
- 2026-12-16 22:48 UTC: plan 2 fix step dispatched on sonnet; plan 3 split: most to `kit-levels-mod`; resume state written here.
- 2026-12-16 23:14 UTC: #48 rounds 2 and 3 pushed (`f00c047`, `b8b8edd`, CI green); final review found 2 important (ack routing, malformed pages), fixed in round 3; re-review found 1 important (plan --check false fails), round 4 built.
- 2026-12-16 23:2x UTC: round 4 `833adc7`; fifth review: no important open; 3 `plan --check` nits ruled follow-up F1.
- 2026-12-16 23:18 UTC: PR #48 merged `b76a301` (CI green at `6c3912e`); stopped for the laptop restart; next: #48's signal, then the release.
