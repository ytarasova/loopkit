# Plan 2, step 3a: review fixes, the per-merge chain, the model rule

The design for a sonnet build. Repo: this worktree, branch `kit/agent-levels-pages` (PR #48). Read
`docs/superpowers/plans/2026-12-16-agent-levels-master.md` ("Plan 2") and the code named below first. Bun + TypeScript;
`bunx tsc --noEmit`, `bun test <files>`; the whole suite is `bun run check` (slow live tests may time out at 5 s on a
loaded machine; CI is the judge). After code changes run `bun run build:mod`. Words a person reads live in
`src/core/words.ts` and never say "stale" (the words guard): say "out of date". The core (`src/core/**`) names no git,
commit, branch, pull request, PR, gh or github (hexagon test). Adapters use no `Bun.`/`process.` and reach files only
through the `Proc` port (argv; `sh -c '...' sh "$1"` with arguments, never interpolated).

Already done (do not redo): `src/core/page.ts` is rewritten: report ids are `<page>/<item>/<path>`; `eventsOf` lists
every event a page reflects; `pageCheck(session, page, folder, events, now, lagMs)` fails on an event newer than the
page's as-of and older than the lag, on a child page that moved past what the parent lists for longer than the lag, and
on a published copy trailing its last event for longer than the lag; a page speaks only for its own session (`from` is
the holding page's session); an ack counts only when the receiver of what it answers sent it; `PageItem.merges` holds
each merge's finish, go-live and signal. `src/core/records.ts` has the kinds `live` and `signal`, `UP`, `CHAIN`,
`CHANGE`, the `change` field on a report, and the new `REPORT_REF`.

## 1. Wire the new page.ts (src/core/modules/pages.ts)

- `freshPage(ports, session, here)`: `worked` (the pages port's `worked()`) is passed only when `here` is true. `here`
  is true when `session === (ports.session ?? <the focused item's session, if any>)`. A goal's work time must never be
  counted for another session's page (the review's finding: the L2's commits made a goal look out of date).
- `checkPage(ports, session)`: computes `here` as above, builds `events = eventsOf(session, own, folder, here ? worked :
  undefined)`, and calls `pageCheck(session, kept, folder, events, ports.now(), lagMs)`.
- `writePage`: refuses (throws, words in `PAGES`) to build a session's page when this store holds none of that
  session's items and the kept page lists some items ("only a session rebuilds its own page; this store holds none of
  <session>'s work items").

## 2. send (src/core/modules/outcome.ts)

- `finish`, `live` and `signal` go to the parent alone (they are in `UP`) and each needs `--merged <change>` (a
  `CHANGE`: a number or an https link), stored as the report's `change`. `finish` still asks the code host
  (`ports.merged`) as now; `live` and `signal` do not. Refuse a `live` or `signal` whose change has no earlier
  `finish` in this item ("a go-live or a signal reading follows the finish of the same merge").
- `ack`: the refusal for a `--to` that is not the answered report's sender gets its own words (not `SEND.notParent`).
  Look up the answered report by the new id format.
- The page rebuild after a send: wrap it; on failure the send still returns the record (it was sent and recorded), and
  the command's output adds one line `page not rebuilt: <why>`. `Loopkit.send` returns `Report & { unpaged?: string }`;
  `commands.ts` prints it; the exit code still follows `delivered`.
- Delete the unused `PAGES.noSession`.

## 3. Adapter (src/adapters/pages.ts)

- `isPage`: check each entry's shape: items `{ item, ask, status: string; delivered, total: number; evidence: string[];
  merges: array }`, children `{ session (NAME), asOf: string; items: array }`, sent and received `{ id, from, to, what,
  text, at: string; delivered: boolean }`. A page that fails is left out.
- The child link `href`: `encodeURIComponent(fileOf(session))`.
- `where()`: if `git rev-parse` exits non-zero and `LOOPKIT_PAGES` is unset, throw "no pages folder: not in a git
  repository; set LOOPKIT_PAGES".
- `pageHtml`: each own item and each child item gets its merges: change, the finish text (link, merge commit), go-live,
  signal, with "not live yet" / "no signal read yet" where absent.

## 4. The model rule (the owner, 2026-12-16: "can we make sure we don't use opus models for actual buildin")

- `skills/write-goal/models.md`: opus is not a build model. Remove "a change across modules, concurrency, data
  integrity, a migration" (or the equivalent list) from opus's build work: those get a design step on opus, then a
  sonnet build. Sonnet builds; haiku does mechanical build steps; opus or fable orchestrate, design before a build,
  diagnose a failed gate, and review.
- A check that reads a master plan: `loopkit plan --check <master plan file>` (one new command; the core takes the
  text from the CLI, which reads the file). It fails, exit 1, naming each line, on a step whose `Model:` names opus or
  fable while the step is a build step: a numbered step under a `**Steps**` heading whose text does not say design,
  review, diagnose or orchestrate. Pure function in `src/core/plan.ts` (`planCheck(text): string[]`), words in
  `words.ts`. It lives in loopkit's CLI until the goal check returns; `write-goal` and the README name it.
- Our own master plan must pass it: relabel the steps built before the rule as `Built on: opus (before the 2026-12-16
  model rule)` instead of `Model: opus`.

## 5. Tests (update and add)

- `test/core/page.test.ts`: events are now out of date only once older than the lag: add the event, then
  `advance(LAG + 60_000)`, then check. Report ids are `<page>/<item>/<path>` (for example `orch/l2/1.r1`). Add: an L2
  check from another session does not count the goal's work time (give the fake pages port a `worked` that returns a
  time and set `ports.session`); a parent rebuilt from a child's old page fails once the child moved and the lag
  passed; a published copy fails only when its last event is newer than the publish and older than the lag; an ack
  from a session that did not receive the report marks nothing; a forged `from` in a page's sent list is read as the
  page's session; two items of one session have distinct report ids; `live` and `signal` show on the page under their
  merge, refused without `--merged` or before a finish of the same change; a failing page write after a send still
  records and prints `page not rebuilt`.
- `test/adapters/pages.test.ts`: a page with a malformed entry is left out; the child href is double-encoded; merges
  render.
- `test/core/plan.test.ts`: a master plan with a build step `Model: opus` fails, naming the step; one with `Model:
  sonnet`, and a design or review step on opus, pass; this repo's own master plan passes.

## 6. Docs

- README "Pages": the trust: pages are cooperative, not authenticated: a page speaks only for its session, but any
  process that can write the folder or claim a session (`--session`, `LOOPKIT_SESSION`) can write one; the check
  catches pages that are missing or behind, not forged ones. The per-merge chain: `send live|signal <text> --merged
  <change>` after a `send finish`, and each page shows each merge with its go-live and signal. `plan --check`.
- `skills/orchestrate/SKILL.md`: the chain per merge (finish, go-live, signal over its window from its source), and
  for loopkit itself: go-live is the merge commit on `main`, which the marketplace serves to `/plugin install`.
- CHANGELOG: the same, briefly.

Done when: `bunx tsc --noEmit` is clean; `bun test test/core test/adapters/pages.test.ts test/adapters/send.test.ts
test/cli` pass (a 5 s timeout on a live-shape or cli terminal test that also fails on main is not yours); `bun run
build:mod` was run; nothing is committed (the orchestrator commits). Report: what changed per section, the test
output, and anything in this design you found wrong.
