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

## Round 2 (the fresh re-review at 50666d2)

Two important findings and six nits, each confirmed by a script against the code. Build all of them, tests first: write
each test, run it against the current code to see it fail, then fix.

1. **Child roll-up (important), `pageCheck` in `src/core/page.ts`.** The child-moved rule waits for the child page's
   as-of to be older than the lag, so a child that rebuilds every 10 minutes is never caught. Rule instead: fail when a
   listed child's page has a `last` newer than the `last` the parent lists for it, and that child event (`p.last.at`)
   is older than the lag. Test: parent built at T from the child's page; the child records an event at T+1 min and
   rebuilds its page every 10 minutes; the parent check passes at T+20 min and fails at T+35 min.
2. **`plan --check` false passes (important), `src/core/plan.ts`.** Exempt a step only by its leading words: the
   step's title (its text up to the first `:` or `.`) whose first word, after optional `fresh-context`, `whole-branch`,
   `final`, `UX`, `security`, is one of design, review, diagnose, diagnosis, orchestrate (case ignored). Match the model
   after stripping `**` and backticks, case ignored: `opus`, `fable`, `claude-opus-*`, `claude-fable-*`, `Opus 5.5`.
   Steps are numbered lines (`1.`) and `- ` bullets under a heading whose text is Steps (`**Steps**`, `### Steps`,
   `## Steps`), until the next heading. Tests (each fails today unless noted): "Implement the review module per the
   design doc. Model: opus." fails; `Model: **opus**`, `` Model: `opus` ``, `Model: claude-opus-5-5`, a `- ` bullet,
   and a `### Steps` heading each fail; "Fresh-context review of the branch. Model: opus." and "Design the hook API.
   Model: opus." pass; this repo's master plan still passes.
3. **Nits.** (a) `around` in `page.ts`: drop a page's sent entries whose id does not start with `${p.session}/`, so a
   page cannot forge another session's report or ack; test it. (b) `send live|signal` in `outcome.ts`: the finish of
   the same change must be `delivered`; test it. (c) `isPage` in `src/adapters/pages.ts`: `url`, `published` must be
   strings when present, `last` an object with string `kind`, `at`, `ref`; test a non-string `url`. (d) `words.ts`
   `needsAnswers`: say `<page>/<item>/<path>`. (e) `writePage`: refuse a rebuild of another session's page when
   `ports.session` is set and differs from the session (words in `PAGES`), keeping today's refusal too; test it.
   (f) `skills/write-goal/models.md` and `skills/orchestrate/SKILL.md`: say where `plan --check` runs: the L3 runs it
   before dispatching each build step, and the L2's sweep runs it on each goal's master plan.

Done when: tsc clean; `bun test test/core test/adapters/pages.test.ts test/adapters/send.test.ts` pass but for 5 s
timeouts also seen on main; `bun run build:mod` run; nothing committed.

## Round 3 (the fresh review at f00c047)

Tests first, each seen failing before the fix.

1. **Ack delivered to the wrong session (important), `send ack` in `src/core/modules/outcome.ts`.** The recipient of an
   ack is the session named by the answered id's `<page>/` prefix; the ack is refused unless the page of that session
   holds a sent report with that id and `to` equal to this session. Never look the report up on other pages. Test: a
   page `goal-b` carrying a copy of `orch/l2/1.r1` with `to: goal-a`; goal-a's `send ack --answers orch/l2/1.r1`
   goes to `orch`, and only when orch's page holds it.
2. **A malformed page breaks its parent (important), `isPage` in `src/adapters/pages.ts`.** Check every field the
   HTML or the checks read: each merge `{ change: string; merged?, live?, signal?: string }`; a child's `url`
   (string) and `last` (as a page's `last`); a report's `answers` and `change` (strings) and `acked` (boolean). Every
   time (`asOf`, `published`, `last.at`, a report's `at`, a child's `asOf`) must parse as a date. Also make `esc` turn
   any value into a string first, so no page can throw in the HTML. Tests: `merges: [{ change: 7 }]`, a child `url: 1`,
   `last.at: "garbage"` are each left out; the parent still builds.
3. **Nits.** (a) `src/core/plan.ts`: only a line that is a heading (`#`) or wholly bold (`**...**` alone) ends Steps;
   a step whose title holds fix, build, implement or port is a build step even when it begins with review or design;
   tests: `**Model:** opus` on the next line fails, "Review fixes: build the adapter. Model: opus" fails.
   (b) `skills/write-goal/templates/master.md`: the line saying `Model: haiku, sonnet or opus` becomes `Model: haiku or
   sonnet` for build steps (opus designs and reviews), as models.md says; change no other line there.
   (c) `send`: refuse `--merged` on blocker, decision, correction, feedback and ack, and `--answers` on any kind but
   ack (words in `SEND`); test both. (d) `LOOPKIT_PAGE_LAG=""` is an error like any non-number; test it.

Done when: tsc clean; `bun test test/core test/adapters/pages.test.ts test/adapters/send.test.ts` pass but for 5 s
timeouts; `bun run build:mod` run; nothing committed.

## Round 4 (the re-review at b8b8edd): `src/core/plan.ts` only

1. **False fails (important).** A build word anywhere in the head makes a design, review or diagnosis step a build
   step, so "Diagnose the failing build", "Design the build pipeline", "Review the fix", "Design the port for pages"
   (each `Model: opus`) fail. Rule instead: a step whose head starts (after the optional prefixes) with design,
   review, diagnose/diagnosis or orchestrate is exempt, unless the head also carries a second, build verb: the exempt
   word followed directly by `fixes`, `and` or `then` (`Review fixes: ...`, `Design and build ...`), or `fix`,
   `build`, `implement`, `port` (any inflection) right after `,`, `;`, `and`, `then` or `, then`. Tests: the four
   phrasings above pass; "Review fixes: build the adapter", "Design and build the adapter", "Review, then fix the
   findings" (each `Model: opus`) fail; every existing plan test still passes, and so does this repo's master plan.
2. **Bold lines (nit).** Inside Steps, a wholly bold line holding `Model:` belongs to the step above it (its model is
   read); only a `#` heading or a wholly bold line without `:` ends Steps. Tests: `1. Build X.` then `**Model: opus**`
   fails; `1. Build X. Model: sonnet.` then `**Note**` then `2. Build Y. Model: opus.` still fails on step 2 only if
   it is under Steps: write the test to pin whichever the rule gives (a `**Note**` line ends Steps), and name it.

Done when: tsc clean; `bun test test/core/plan.test.ts test/core/hexagon.test.ts` pass; `bun run build:mod` run;
nothing committed.
