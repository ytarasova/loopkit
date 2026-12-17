# Agent levels: master plan

The facts. State lives in `2026-12-16-agent-levels-progress.md`; this file does not change because a step ran.

## Asks

| # | The owner's words | Use cases |
| --- | --- | --- |
| A1 | "A goal records its parent: the session it reports to. Set at creation; changing it is a recorded decision." | UC1, UC2 |
| A2 | "A goal reports blockers, decisions for the owner, and its finish to that parent. The transport is a host setting (here `ade send <session> <text>`), not a hard dependency of loopkit core. Spawn with argv, never a shell string. A failed send is visible (non-zero exit, record says undelivered), never silent." | UC3, UC4 |
| A3 | "The finish step closes the goal: report the merge (PR link, merge commit, verified with `gh pr view <n> --json state,mergeCommit`), then hand the worktree to the parent for cleanup. The L3 never removes its own worktree." | UC5, UC6 |
| A4 | "loopkit carries the L2 orchestrator role ... Generalize it for the public repo ... Ship it as a skill or doc next to write-goal, and document the four levels in README. It must not name removed 0.14 scripts." | UC9 |
| A5 | Observability: "every report and handoff is a record in git (to whom, what kind, when, delivered or not); `loopkit report`/`brief` show the parent and the last report." | UC7 |
| A6 | Data security: "reports carry no secrets or emails; the parent name is validated with the same charset rule as LOOPKIT_NAME before it reaches any command." | UC8, UC1 |
| A7 | Access control: "a report to a session other than the recorded parent is refused (test it); the report path can never record a person review or approve an item (test that too)." | UC10, UC11 |
| A8 | Audit: "records carry author and time, like other loopkit records." | UC3, UC7 |
| A9 | Check after deploy: "after merge, I install the new main and the next goal I dispatch uses the parent; its first report reaching me through loopkit is the check." | UC12 |
| A10 | "Keep it small: the fewest new commands and fields that do the job." | all |
| A11 | The owner (via the parent, 2026-12-16 22:20 UTC): "I need progress tracking and evidence to be organized in similar hierarchical structure! each layer can review and course correct the level below; feedback can flow in any direction!" Every level has a tracking page; a parent page lists each child page with status, ETA and latest evidence links, rolled up, never copied by hand. | UC13, UC14 |
| A12 | "Evidence stays where it is made (the L3 page); parents link to it." | UC14 |
| A13 | "Each page carries the reviews and course corrections its level made to the level below: what, why, child acknowledged or not." | UC15 |
| A14 | "Feedback in any direction (up, down, sideways) is recorded on both pages it touches." | UC16 |
| A15 | "A check fails on a child page missing from its parent, or a parent link that goes nowhere." Done: "a parent page built from two sample goals passes the check, and fails with one removed." | UC17 |
| A17 | The owner (via the parent, 2026-12-16): "good now ensure these are kept up to date" and "ensure loopkit enforces it": every page carries an as-of time and the last event it reflects; a check fails when a child's last event is newer than the page's as-of by more than a lag (default 30 min), for a goal page behind its own commits or PRs and a parent page behind a child page; the goal loop runs it at every step and at finish, a stale page blocks the step, a finish cannot close a goal whose own or parent page is stale; `send` puts the message on both pages. Done: a sample hierarchy (L1 > L2 > two L3s) passes fresh and fails at each level when one page is made stale. The L2 skill says the same. | UC19, UC20, UC21 |
| A18 | The owner (via the parent): "yes, build a claude mod for this", and "should be part of loopkit": loopkit's mod runs the levels: a session declares its level and parent; the mod schedules the L1 roll call and the L2 sweep every 10 min, off :00 and :30, surviving restarts with no session cron; the status line shows stale pages, decisions waiting on the owner and finished worktrees not cleaned up; hooks refuse `send finish` and `iter close` on a stale page, and an issue-tracker write without the L0 hand-off, quoting the rule; the L1 and L2 roles ship as skills; the mod ships inside loopkit, one install, an existing loopkit-mod install kept working or its move described. Done: a sandbox with one L1, one L2 and one L3 shows, after a restart, each loop firing, the status line flagging a stale page, and the hooks refusing; a fresh-context review is clean. The mod logs each fire and refusal; hooks read only loopkit state and pages; the tracker hook blocks and never writes. | UC22-UC26 (plan 3) |
| A19 | The owner, 2026-12-16: "okay, each merge follows loopkit? evidence, proof of work, go live, signal verification etc?": every merge carries the chain (the evidence as the PR body, proof of work, go-live with the deployed sha, its Success/Failure signal read over its window from its source, written back to the page); a merge not live with its signal read is not done. Plan 2: the page shows each merged PR's evidence, deployed sha and signal reading. Plan 3: the mod refuses to close a step whose merge has no go-live and signal reading. For loopkit: go-live of a merge to main is the merge commit on `main`, which the marketplace serves to `/plugin install`. | UC22 |
| A20 | The owner, 2026-12-16: "can we make sure we don't use opus models for actual buildin" and "that should be part of loopkit": a step that writes or changes code runs on sonnet (haiku when mechanical); opus or fable orchestrate, design before a build, diagnose a failed gate and review; an L3 (and L2) session writes no code itself, review fixes included. (a) `models.md`: opus is not a build model. (b) A check that reads the master plan refuses a build step labelled opus or fable: `loopkit plan --check <master plan>`, in the CLI until the goal check returns; tested with an opus build step failing. (c) Plan 3: the mod logs each subagent's model into the step's evidence; a PreToolUse hook refuses Edit, Write and NotebookEdit on code files in an L2 or L3 session's own thread (subagents, plan, progress, evidence and page files allowed), and an Agent dispatch for a build step on opus or fable, quoting the owner's words; a sandbox test shows both refusals and an allowed sonnet subagent edit. | UC23, UC24 |
| A16 | The owner, 2026-12-16: "please dispatch, implement and deploy across": plan 2 builds now; plans 1 and 2 ship under auto-ship; then a loopkit release (version, CHANGELOG, tag, GitHub release). | UC18 |

## Models

Rule from the owner, 2026-12-16: a step that writes or changes code runs on sonnet, or haiku when mechanical; opus
(or Fable) orchestrates, writes the design before a build, diagnoses a failed gate and reviews. Every build step from
plan 2's review fixes on is sonnet or haiku.

Orchestrator: Opus 5.5, this session: one plan, one core path, and the owner's six questions need one context holding
all of them. Steps: written in this session (Model: opus, the same context that read the code). Review: a fresh-context
subagent on opus, at least the implementer's model, since the change is an authorization path (`models.md`: auth).

## Use cases

| UC | Who does what, and what they end up with | Surface |
| --- | --- | --- |
| UC1 | An L2 starts a goal with `loopkit item new --ask .. --done .. --parent <session>`; the item records the parent. A parent name outside the LOOPKIT_NAME rule is refused. | cli |
| UC2 | Someone changes the parent with `loopkit decide parent <session> --why <text>`; the decision is recorded with its author and time, and later reports go to the new parent. | cli |
| UC3 | An L3 runs `loopkit send blocker|decision <text>`; the host's transport delivers it to the parent; a `report` record says to whom, what kind, when, by whom, delivered. | cli |
| UC4 | The transport fails or is not set: `loopkit send` exits 1 and the record says undelivered, with why. | cli |
| UC5 | An L3 runs `loopkit send finish <text> --pr <n>`: loopkit reads the PR from the code host; merged, it sends the PR link, the merge commit and the branch whose worktree the parent removes. | cli |
| UC6 | `send finish` on a PR that is not merged is refused and sends nothing. | cli |
| UC7 | `loopkit brief` and `loopkit report` show the parent and the last report (kind, to whom, when, delivered or why not). | cli |
| UC8 | A report text shaped like an email or a credential is refused before anything is sent. | cli |
| UC9 | A new L2 session reads the orchestrator skill and the README's four levels and knows its job without private paths, ticket ids or removed scripts. | doc |
| UC10 | `loopkit send ... --to <other session>` naming anyone but the recorded parent is refused and sends nothing. | cli |
| UC11 | No text sent through `loopkit send`, by an agent or a person, approves the outcome or records a person review. | cli |
| UC12 | After merge, the owner's next dispatched goal is created with `--parent`, and its first report reaches the owner's session. | cli (after deploy) |
| UC13 | A goal session runs `loopkit page`: its page (HTML and JSON) is written to the pages folder, named by its session. | cli |
| UC14 | An L2 runs `loopkit page` for its session: the page lists every child page whose parent is that session, each with status, ETA and the child's latest evidence links, read from the child's page file. | cli |
| UC15 | An L2 records `loopkit send correction|feedback <text> --to <child>`; the child's page and the L2's page both show it, what and why, and whether the child acknowledged it (`loopkit send ack <text> --answers <session>/<path>`). | cli |
| UC16 | Any session sends `loopkit send feedback <text> --to <session>` up, down or sideways; both sessions' pages show it. | cli |
| UC17 | `loopkit page` exits 1, naming it, when a page in the folder names this session as parent and is missing from this page, or a child link on it points at no page; a parent built from two sample goals passes, and fails with one removed. | cli |
| UC19 | Every page shows its as-of time and the last event it reflects (kind, when, where). | cli |
| UC20 | `loopkit page --check` fails, naming the page and the event, when a goal page is older than its own newest record or commit by more than the lag, or a parent page is older than a child page's last event, or than a report addressed to it, by more than the lag. A sample L1 > L2 > two L3s passes fresh and fails at each level made stale. | cli |
| UC21 | `iter close` refuses while the work item's own page is stale, and `send finish` refuses while its own page or its parent's page is stale, saying which and how to refresh it. | cli |
| UC22 | A goal reports each merge's chain: `send finish --merged <n>`, then `send live <sha> --merged <n>` once it is live, then `send signal <reading> --merged <n>` after the window; its page shows each merge with its go-live and signal, or "not live yet" / "no signal read yet". | cli |
| UC23 | `loopkit plan --check <master plan>` exits 1 naming each build step labelled `Model: opus` or fable; a design, review or diagnosis step on opus passes. | cli |
| UC24 | In an L2 or L3 session with the mod, an Edit or Write of a code file on the main thread is refused, a sonnet subagent's is allowed, and an Agent dispatch of a build step on opus is refused, quoting the owner's words. | mod (plan 3) |
| UC18 | The owner installs the released loopkit and every level's page rolls up. | release (after deploy) |

## Order

| Plan | Delivers | Deletes | Touches |
| --- | --- | --- | --- |
| 1 | The parent, `loopkit send`, the `report` record, brief/report lines, the transport and code-host adapters, the orchestrator skill, the README's four levels | nothing | `src/core/{records,paths,derive,brief,report,screen,words,commands,ports,index}.ts`, `src/core/modules/outcome.ts`, `src/adapters/send.ts` (new), `src/cli.ts`, `skills/orchestrate/SKILL.md` (new), README, CHANGELOG, `mod/hooks` (rebuilt) |
| 2 | Hierarchical pages: `loopkit page`, the roll-up and its check, review/correction/feedback/ack reports, then the release | nothing | `src/core/{records,commands,words,index}.ts`, `src/core/page.ts` (new), `src/adapters/pages.ts` (new), `src/cli.ts`, the skill, README, CHANGELOG, `package.json`/plugin version |

| 3 | The levels mod: level and parent declared, the scheduled loops, the status line, the refusing hooks, the L1 role skill, the mod folded into the loopkit install; ships in the same release | nothing | `mod/`, `.claude-plugin/`, `skills/` (L1 role), README, CHANGELOG |

Plan 2 is its own PR off main after plan 1 merges (one goal, two PRs, as the parent and L1 agreed): it shares plan 1's
records and its asks came into this goal; a separate goal would repeat plan 1's context for no gain.

## Decisions, answered

| Decision | Answer |
| --- | --- |
| What is a "goal" in 0.15 code? | A work item (`item new`). The /goal files of write-goal point at it. |
| Where the parent lives | `parent` on the outcome record set by `item new --parent`; a later `decide parent <name>` overrides it. The latest such decision with a valid name wins. No new command. |
| Who may change the parent | Anyone whose decision is recorded; an agent's shows under "Decided by agents" for the owner to see. Not a standing subject (an L2 may reassign). |
| How reports are kept | One new record kind, `report`: `to`, `what` (blocker, decision, finish), `text`, `delivered`, and `why` when not. It sits under the root like usage (`1.r<n>`). |
| The command | One: `loopkit send <blocker|decision|finish> <text> [--to <session>] [--pr <n>]`. `report` is taken by the report view. |
| The transport | A host setting: the CLI reads `LOOPKIT_SEND`, a JSON list of words (`["ade","send"]`); loopkit appends the parent and the text as two more argv words. Unset: the send is recorded undelivered, exit 1. The core holds a port, never a program's name. |
| The finish's merge check | A code-host port; the CLI's adapter runs `gh pr view <n> --json state,mergeCommit,url,headRefName`. Not MERGED: refused, nothing sent, nothing recorded. |
| "Hand the worktree to the parent" | The finish text names the branch whose worktree the parent removes; never a local path (records are pushed). |
| What a report may carry | Refused when it holds an email shape or a credential shape (tokens, keys, `password=`), or a control character; at most 2000 characters. |
| Where the L2 role ships | `skills/orchestrate/SKILL.md`, a sibling of write-goal, listed in the README with the four levels. |
| The tracking page | A private claude.ai artifact, republished with the progress file; its link heads the progress file. |

## Plan 1: agent levels

**Measured facts** (2026-12-16 22:10 UTC, this worktree at `6468911`): `bun run check` baseline read in the progress Log.
`ade send <missing session> <text>` exits 1 with `ade: no session named ...` (read 2026-12-16 22:05 UTC).

**Steps**

1. Core: the parent and the `report` record (records, paths, schema), `newItem` with a parent, `decide parent` checked,
   `send` in the outcome module with its refusals, the state's `parent` and `reported`, brief and report lines, and the
   command. Tests first. Proves UC1-UC8, UC10, UC11. Built on: opus (before the 2026-12-16 model rule).
2. Adapters and CLI: `src/adapters/send.ts` (`LOOPKIT_SEND` argv transport, `gh` merge check), wired in `src/cli.ts`.
   Tests: argv spawned as given (no shell), a failing program is undelivered with its exit. Proves UC3-UC6. Built on: opus (before the 2026-12-16 model rule).
3. Docs: `skills/orchestrate/SKILL.md`, README four levels and `send`, CHANGELOG. Proves UC9. Built on: opus (before the 2026-12-16 model rule).
4. `bun run build:mod`, `bun run check`. Built on: opus (before the 2026-12-16 model rule).
5. End to end: a scratch repo, `item new --parent loopkit-orchestrator`, `LOOPKIT_SEND='["ade","send"]' loopkit send
   decision ...`; the record says delivered. Proves UC3, UC7 live. Built on: opus (before the 2026-12-16 model rule).
6. Fresh-context review of the whole diff; fixes back to step 1-3. Model: opus.
7. PR, CI green, merge, `gh pr view --json state,mergeCommit`, `loopkit send finish`. Proves UC5 live.

**Gates**

- **G1 tests.** `bun run check` exits 0 on the PR head. Baseline: green on `6468911` (Log). Source: the command.
- **G2 review.** The fresh-context review leaves no open finding. Baseline: none run. Source: the review's text in the PR.
- **G3 live report.** `loopkit-orchestrator` receives the scratch repo's report; its record says delivered. Baseline: no
  report path exists. Source: the record (`loopkit report`) and the parent's reply.
- **G4 merged.** `gh pr view <n> --json state,mergeCommit` says MERGED with a commit. Source: the command.

**Failures**: a send that hangs is killed at 30 s and recorded undelivered. **Coverage**: every UC above has a test
except UC9 (a doc) and UC12 (after deploy, the owner's check). **Rollback**: revert the merge commit; records of kind
`report` then read as unreadable (counted under Needs you), nothing else breaks. **Human steps**: none expected.

## Plan 2: hierarchical pages

**Design** (written before building; sent to the parent for the record).

*Where each page lives.* A page belongs to a session, not to a work item: an L2 or L1 may have no item of its own. It is
two files in the pages folder, `<session>.json` (the data a parent reads) and `<session>.html` (the page a person
reads, drawn by the existing page renderer plus a Children and a Feedback section). The folder is a host setting,
`LOOPKIT_PAGES`; unset, it is `<git common dir>/loopkit/pages`, which every worktree of a repo shares, so an L2 and its
L3s need no setting. An L1 over several repos sets one shared folder for all its sessions. The folder is local and never
pushed (it holds record text). Publishing a page as a claude.ai artifact stays a host step: the session uploads the
HTML and records the link with `loopkit decide page <url> --why <text>`; the JSON then carries that link, so a parent
links to the artifact where there is one and to the file otherwise. No new record kind for pages.

*How a parent finds its children.* By the parent field plan 1 added. Each page JSON says its session and its parent
(the parent of the work items it shows). A session's page lists as children every page in the folder whose parent is
that session. A work item's session is one new optional field on the outcome, `session` (a NAME), set by
`item new --session` or the `LOOPKIT_SESSION` host setting; a session's own items are the items in the store whose
session is it.

*How roll-up runs.* One new command, `loopkit page [<session>]` (default `LOOPKIT_SESSION`): it reads this repo's
store for the session's own items, reads the folder for child pages and for feedback addressed to it, writes its two
files, then runs the check. Nothing is copied by hand: a parent's numbers are read from its children's JSON at each
run. It runs at every progress push of an L3 (beside republishing its tracking page) and on the L2's and L1's
10-minute watch. A child's JSON carries per item: the ask, done/total, status, ETA (the status line's), the page link,
and its latest evidence (the newest links and commits, at most five), so evidence stays where it was made and the
parent only links to it.

*Reviews, corrections, feedback.* No new record kind: plan 1's `report` gains three kinds and one optional field;
each is only ever a report, never a judgement (a person's review stays `review --person`). `correction` goes down (a
review with nothing to change is `feedback` down): `--to` must name a child (a page in the folder whose parent is the sender, or an
item in the store whose parent is the sender). `feedback` goes any direction: `--to` any session. `ack` answers one
of them: `--answers <session>/<path>`, sent to that session. `answers` is the one new field (`<session>/<path>`). The
plan 1 kinds, blocker, decision and finish, still go to the parent alone. Each report lives in the sender's item and
shows on the sender's page as sent; the receiver's page shows it as received, read from the sender's JSON in the
folder; an ack found for it marks it acknowledged on both. A session with no item of its own (an L2) records its
reviews in a standing work item it makes once, `item new --ask "orchestrate <repo>" --session <name> --parent <L1>`.

*The check.* `loopkit page` exits 1, naming each failure, when a page in the folder names this session as parent and
is not among this page's children (a child page missing from its parent), or a child this page lists has no page file
(a parent link that goes nowhere). It also runs alone, for CI or a watch, as `loopkit page --check [<session>]`.
Proof: a test builds a parent from two sample goal pages (passes), removes one child's file (fails: link goes nowhere),
and adds a third page naming the parent after the parent's build (fails: missing child).

*What ark main and ade-orchestrator need to adopt it.* Install the released loopkit; set `LOOPKIT_SESSION` to the
session's name in each session's environment (L3s too, with `LOOPKIT_SEND='["ade","send"]'`); make the L2's standing
item once; dispatch L3s with `item new --session <l3> --parent <l2>`; run `loopkit page` on the watch and at each L3
push; publish the HTML as the tracking page and record its link with `decide page`. The L1 sets `LOOPKIT_PAGES` to one
folder shared by every repo's sessions.

*Kept current, enforced.* Each page JSON carries `asOf` (when it was built) and `last`: the newest event it reflects,
`{ kind, at, ref }`, where kind is one of merge, status, eta, evidence, correction, feedback (and the plan 1 report
kinds): from its own items' records, its branch's head commit time (the adapter reads it), and every child page's own
`last` and every report addressed to it. The check, run by `loopkit page --check` and inside every `loopkit page`,
fails on a stale page: a goal page whose own newest record or head commit is newer than its `asOf` by more than the lag,
and a parent page whose child page's `last`, or a report addressed to it, is newer than its `asOf` by more than the
lag. The lag is `LOOPKIT_PAGE_LAG` minutes, default 30. Only a session rebuilds its own page: a finish blocked by its
parent's stale page sends a blocker and waits for the parent's sweep. The goal loop runs it where loopkit already gates: `iter close`
(the end of every step) refuses while the item's own page is stale, beside its checks and review; `send finish`
refuses while the goal's own page or its parent's page is stale. A refusal names the page, its as-of, the newer event
and the command that refreshes it (`loopkit page`). `send` rebuilds the sender's page right after recording, so a
message is on the sender's page at once and makes the receiver's page stale until it rebuilds: feedback cannot skip a
page. A claude.ai artifact cannot be read by loopkit, so its freshness is recorded, not read: `loopkit page --published
<url>` after each upload records a decision about `page` with the link, and the check also fails when the page file is
newer than its last recorded publish by more than the lag. That is the gap: loopkit trusts the record of an upload.

*Fewest new things.* One command (`page`), one outcome field (`session`), one report field (`answers`), three
report kinds, two host settings (`LOOPKIT_PAGES`, `LOOPKIT_SESSION`). No new record kind.

**Steps**

1. Core: `session` on the outcome, report kinds and `answers`, the send rules per kind, the page data from records
   plus child pages, the check. Tests first. Proves UC13-UC17. Built on: opus (before the 2026-12-16 model rule).
2. Adapter and CLI: the pages folder (read and write, names from NAME), `loopkit page [--check]`, the HTML's Children
   and Feedback sections. Built on: opus (before the 2026-12-16 model rule).
3. Docs: the skill (each level's page, adopting it), README, CHANGELOG. Built on: opus (before the 2026-12-16 model rule).
3a. Review fixes and the per-merge chain (live and signal reports, merges on the page), from the written spec
   `2026-12-16-agent-levels-plan2-fixes.md`. Model: sonnet (the owner's rule: build on sonnet, opus designs and reviews).
4. `bun run build:mod`, `bun run check`; fresh-context review; PR; merge on auto-ship.
5. Release: version bump (package.json, plugin.json), CHANGELOG section, tag, GitHub release. Proves UC18. Model: haiku
   (mechanical).

**Gates**

- **G5 tests.** `bun run check` exits 0 on the PR head (the two timeouts read on main excepted when they recur alone).
- **G6 roll-up check.** The two-sample-goals test passes, and fails with one removed. Source: `test/core/page.test.ts`.
- **G7 review.** The fresh-context review leaves no open finding.
- **G9 kept current.** The sample hierarchy (L1 > L2 > two L3s) passes fresh and fails at each level made stale; `iter
  close` and `send finish` refuse on a stale page. Source: `test/core/page.test.ts`.
- **G8 released.** `gh release view <tag>` shows the release; `gh pr view` says both PRs MERGED.

**Rollback**: revert the merge; pages are local files, nothing pushed. **Human steps**: none; a merge waits only on
insufficient evidence.

## Plan 3: the levels mod

Its design is written here before it is built, after plan 2 merges, and sent to the parent: the mod's hooks and
schedule from the mods doc and the existing `mod/`, how a session declares its level, how the loop survives a restart,
the status line's three counts, the refusing hooks, the L1 role skill, and how the mod folds into the one loopkit
install. It ships in the same release as plans 1 and 2. Design: opus (this session). Build steps: Model: sonnet, one
per part (fold the mod into the install; level and schedule; status line; hooks; L1 role skill); the sandbox check:
sonnet; review: opus, fresh context.

**Plan 3 additions (design inputs, 2026-12-16).** The PreToolUse hook is the mod's `tool.call` hook: its input carries
`agentId` inside a subagent's or teammate's loop and none on the main loop (the mods API's `AgentLoop`), so the main
thread is told from a subagent exactly; no proxy check is needed. Refused on the main thread of an L2 or L3 session:
`Edit`, `Write`, `NotebookEdit` on a path outside the allowed set (the goal's plan, progress and evidence files under the
plans folder, and page files). Refused anywhere: an `Agent` call whose prompt is a build step and whose `model` is opus
or fable (or omitted while the session itself runs on opus). The mod logs every fire and refusal, and each subagent's
model at its `turn.complete`, into the step's evidence. Refusals quote the owner's words. A step's close is refused while
a merge it reported has no go-live or signal reading.

## Follow-ups

- F1 (`plan --check`, from the fifth review of PR #48, nits): read build verbs in the whole step text before `Model:`,
  not only its title; require a build verb after `and`/`then`; end Steps on any bold line that is not a model line.
  Ruling 2026-12-16 (this session): not blocking; the check is a guard on step labels, and each nit needs a deliberate
  phrasing. Build on sonnet with plan 3's remaining items.
- F2 (the host check, from the third review of PR #52, nits): the refusal suggests `loopkit decide session <terminal>`
  even when the refused session is not the focused item's (a claimed `LOOPKIT_SESSION`), where following it would move
  the focused item; give the hint only when the refused session is the focused item's. And CHANGELOG: since 0.15.2,
  items made with no `--session` in one tmux session share that session's page. Ruling 2026-12-17 (this session): not
  blocking, no claim it opens; build on sonnet with plan 3's remaining items. F1 and F2: built in PR #55 (0.15.3).
- F3 (the page hook, from the second review of PR #55, nits): the hook misses `loopkit --iter 1.2 iter close`,
  `loopkit --why x iter close` (flags before the command), `bunx loopkit ...`, `env ...`/`timeout ...` in front and
  `bash -c '...'`: skip the values of flags that take one, accept `bunx loopkit`. The cached pages port runs through
  the latest call's `$`. Ruling 2026-12-17 (this session): not blocking; each is a miss, never a false refusal, and the
  core refuses at the command. Open for a later goal.
- F4 (the README's Claude Code model example, from the review of PR #56, nit): it still shows `--max-budget-usd 1`
  as "a spending cap per review", while a one-line review costs about $1 to $1.35 (cache creation), so that cap would
  stop reviews. Ruling 2026-12-17 (the parent): in the plan, not now: the example is generic advice for other repos,
  and this repo's own blueprint already follows the owner's "drop the limits!". Open for a later goal.
- F5 (`page --check` checks that the page renders): PR #58, 0.15.5, in this goal.
- F6 (the status line's level, from `kit-levels-mod`'s #53 review): `mod/hooks/host.ts` reads the level only from
  `LOOPKIT_LEVEL`, so a session that set `/loopkit level L3` (kept per working folder by #53's `levels.ts`) still
  draws the decisions and finished counts. After #53 merges: read the level with `levelOf` from `mod/hooks/levels.ts`
  (it accepts L0-L3 in any case and a bare digit); test that a stored L3 draws neither count. Sonnet, its own small PR,
  after #58.
- F7 (the render check, from the second review of PR #58, nits): a classic script with a top-level `return` or
  `new.target` passes (compiled as a function body; no cheap fix: `node:vm` accepts it too), a known ceiling to state in
  a comment and the README; `type="text/javascript; charset=utf-8"` is checked though browsers do not run a type with
  parameters; README and CHANGELOG do not name the empty-HTML failure or the "not checked" notes for other types and
  import maps; the mod's gate reads and checks a page's HTML twice when it allows. Ruling 2026-12-17 (this session):
  not blocking; open for a later goal, with F3 and F4.
- F8 (0.14 line, found in 0.14.6's signal): 0.14.5's `Lands:` check (C2) skips a step numbered `1a`, while C8 and 0.14.6's
  estimate check read it through `plan_steps()`; a `1a.` step with no `Lands:` passes C2. Fix: read C2's steps with
  `plan_steps()` too, test first with a `1a.` step. The parent: a follow-up in the plan, 2026-12-17.
