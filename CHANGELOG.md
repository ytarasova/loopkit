# Changelog

## Unreleased

- The mod runs a session's level loop: `/loopkit level L2 --session <name> --parent <name>` (or `LOOPKIT_LEVEL`,
  `LOOPKIT_SESSION`, `LOOPKIT_PARENT`) makes an L2 submit a prompt asking for the `loopkit:orchestrate` sweep at minutes
  3, 13, ..., 53 and an L1 one asking for the `loopkit:supervise` roll call at 7, 17, ..., 57, once a slot and not while
  the last fire has not run (a main-loop turn that began after the submit, or an hour); a restart resumes it with no
  cron, and `levels.log` records each fire and skip.

## 0.15.5

- `loopkit page --check [<session>] [--html <file>]` also checks that the page renders: it reads `<session>.html` (or the
  named file) and fails on an inline script that does not parse (classic, JSON and module scripts, never run), on a
  missing `data-loopkit` section (`header`, `own`, `children`, now written by `loopkit page`) and on a missing HTML
  file; a page with no marks, and module scripts where no module parser is wired (the mod), are noted, not failed.

## 0.15.4

- `loopkit heavy <who> <command...>` runs a heavy check in one of the machine's slots (waiting while all are held,
  first come, first served in the shell script `heavy`'s queue, stale slots taken over, released however the command
  ends), and `loopkit heavy status` lists the slots and the queue. The slot count
  is `LOOPKIT_HEAVY_SLOTS`, else `HEAVY_SLOTS`, else the blueprint's `heavy.slots` (the accepted blueprint, else the
  base's, else the working file), else 2; the slot folders are those of the shell
  script `heavy`.

## 0.15.3

- A step's close waits for its merges' go-live and signal: `loopkit iter close --done` is refused while a delivered
  `send finish` for a change has no delivered `send live` and no delivered `send signal` for the same change; the
  refusal names each change and what it lacks, and the fix.
- The status line counts the pages: `N pages out of date`, `N decisions wait on the owner` and `N finished not
  cleaned`, each only when not zero, for a session that has a page. Decisions and finished are not shown for a session
  whose level is known to be L3 (`LOOPKIT_LEVEL`). The mod now wires the pages folder, `LOOPKIT_SESSION` and the
  terminal's name, as the CLI does.
- The mod refuses a `loopkit send finish` or `loopkit iter close` at the agent's Bash call while the session's page is
  out of date, with the failures and the fix (a classic PreToolUse hook, so Bash calls still move to the background);
  a check that cannot run allows the call and logs a line, the core gate still refuses at the command.
- `loopkit plan --check` reads build verbs in the whole step before `Model:`, not only its title; after `and` or `then`
  only a build verb counts (so "Review and approve the PR" passes); any bold line that is not a model line ends Steps.
- The refusal of a session that is not the terminal's suggests `loopkit decide session <terminal>` only when the
  refused session is the focused work item's; otherwise it says the session is claimed. Items made in one tmux session
  with no `--session` share that session's page.

## 0.15.2

- Agent levels, release fixes. `send finish`, `live` and `signal` join their parts on one line with `; ` and end
  with where the goal works (`the worktree <path> on branch <branch>`), handed to the parent to remove only when the
  work item is done, else it stays with the goal. A page is built only by its own session: inside tmux, loopkit asks
  the pane's session name (only when needed, 2 s timeout) and refuses a page, `item new --session` or `decide session`
  for any other name, whatever the shared store holds; `item new` with no session takes the terminal's name; an item
  named for another session is refused its page with the fix, `loopkit decide session <terminal name>`. Known
  ceiling: outside tmux the name is unknown, so any session can still be claimed; pages stay cooperative. The orchestrate skill
  says to start sessions with `ade new` and to put the file-tool rule, and `heavy` for Ark checks only, in every
  subagent prompt.

## 0.15.1

- The mod ships inside the loopkit plugin: `/plugin install loopkit@loopkit` gives the skills and the mod, and this
  version lets `/plugin update loopkit@loopkit` bring it to an installed loopkit. Then
  `/plugin uninstall loopkit-mod@loopkit`: it is now 0.2.0, a manifest only, and loads nothing. Folder and charset
  set under `loopkit-mod` must be set again under `loopkit`.
- Pages, one per session: `loopkit page` builds a session's page in a shared pages folder, rolled up from its child
  pages (status, ETA, latest evidence links, as-of and last event), with the corrections, feedback and acks it sent
  and received. `loopkit send correction|feedback|ack` carry reviews in any direction. `loopkit page --check` fails on
  a child missing from its parent, a link to no page, or a page behind what it reflects by more than the lag; a step's
  close and a finish are refused while the page fails it. New settings: `LOOPKIT_SESSION`, `LOOPKIT_PAGES`,
  `LOOPKIT_PAGE_LAG`.
- Per-merge chain: `loopkit send live|signal <text> --merged <change>` after a `send finish`, to the parent alone;
  refused without `--merged` or before a finish of the same change. Each page shows each merge with its finish,
  go-live and signal. A page speaks only for its own session; pages are cooperative, not authenticated. A send whose
  page rebuild fails still records, and prints `page not rebuilt: <why>`.
- The model rule: opus is not a build model. `skills/write-goal/models.md` gives opus design, diagnosis and review;
  `loopkit plan --check <master plan>` exits 1 on a build step labelled `Model: opus` or `fable`.
- Agent levels. A work item records its parent, the session it reports to: `loopkit item new --parent <session>`, moved
  by `loopkit decide parent <session> --why <text>`. `loopkit send blocker|decision|finish <text>` reports to the parent
  through the host's transport (`LOOPKIT_SEND`, a JSON argv list such as `["ade","send"]`) and records a `report`:
  to whom, what kind, when, by whom, delivered or not. A report to anyone else, an email- or credential-shaped text, and
  a finish whose pull request is not merged are refused. `brief` and `report` show the parent and the last report.
- The `orchestrate` skill: the project orchestrator's role (L2), and the four levels, also in the README.
- The constitution's §VII.3 default: any PR, user-facing or architectural, a constitution or `CLAUDE.md` change
  included, merges once CI is green, a fresh-context review is clean, it does not conflict, no finding is open at its
  head and its evidence is in the PR; a merge waits on the owner only when the evidence is insufficient, and whoever
  holds it names what is missing. `adopt` and its rollout say the same. A repo takes it when it ports this release.
- Upgrading: a repo that pushes records read by an older loopkit sees `report` records, and the new report kinds
  `correction`, `feedback`, `ack`, `live` and `signal`, as unreadable (counted under Needs you there); nothing else
  changes.

The owner's feedback on goals run on 0.14.3 (PTL-191 "loopkit 0.14.4: every goal publishes a tracking page with its
evidence"), as 0.14.4 carries it on the 0.14 line.

- The model review (`review`) marks each done-when line only the work running can show (`run` in its answer) and holds
  one not-yet when the evidence shows it by test-runner output alone and no piece shows a live run (as the checks
  adapter reads each piece, `ports.proof`): it adds an important finding naming the line, and its prompt asks for proof
  on a running stack (an HTTP request and its response, the command and its
  console output, screenshots). The owner: "did you actually asked for evidence?" and "it is only tests; I don't see
  anything that proves that it actually worked: screenshots, console output, etc".
- `write-goal`: every goal publishes a tracking page (claude-artifacts, private to its owner) before its first push and
  republishes it at every push of the progress file, its link and the run's ETA at the top of the progress file, the
  ETA in the owner's local time with its zone (`date +%Z`), never UTC; the run ends with one self-contained evidence
  report page. The owner: "how come there is not tracking artifact in either of these sessions?", "it should be
  there!", "a tracking page also include ETA!!!!", "ETA is in the local time!!!".
- `write-goal/templates/brief.md`, the brief a supervisor sends to start a goal session as its first argument (a long
  `/goal` typed into a running session never arms; read for "Goal set"), and `templates/report.md`, the shape of every
  report: two or three lines of summary, then Waiting on, Blocked, In flight and Idle holders, each decision with what
  it is and where it came from, a recommendation and what happens until the owner answers, never asked twice.
- `write-goal`: an owner's answer is relayed as their quoted words and the option they picked; text drawn dim in a
  prompt box is Claude Code's suggestion, never the owner's words; a PR goes to review only with no conflict and no
  open change request at its head; a refused step goes to the owner as a command, never to another session; a merge
  grant is written in the owner's words with its command; a ticket id carries its title; no em-dashes; no file grows
  forever (past 80 KB, history goes to a dated summary).

## 0.15.0

loopkit becomes a TypeScript package and a Claude Code mod. How to use it: README, "Using loopkit 0.15".

**Breaking.** Every Python script is removed (the goal scaffold, goal check, PR check, progress stamp, stack lander),
with their CI. The five skills still describe them; they wait for the toolkit rewrite in the next release. A repo that
calls those scripts keeps the 0.14 copy it has until then.

- A work item: an ask and done-when lines you approve from your own terminal, iterations (parts, alternatives, joins),
  evidence at a fixed version where it has one, and judgements by a check, a model or you. Records are only added,
  never edited, and live in git refs outside your branches (`refs/loopkit/items/*`); the focus is per worktree.
- Done is derived: a line is delivered by a review that says so on evidence that has not moved since; a check gates
  its iteration and never delivers a line; your review outranks the model's on what you looked at; an iteration
  closes done only when its checks and review are clean; the root only with every line delivered.
- `loopkit check` runs the blueprint's rows from `.loopkit/blueprint.json` on the whole working state; `review --model` asks
  an agent CLI to judge the evidence; `review --person` records yours. Anything unknown is unchecked, never clean.
- Needs you lists what only the owner can settle: the outcome not approved, the blueprint changed with no decision (it
  holds through later checks until you decide), a decision about a standing subject, and a turn charged over the cost
  bound. Unasked work a review found (the scope guard) is listed under Off course.
- `brief`, `trace` and `report` (Markdown, `--summary` for a PR body, `--json`, and `--html`: one page that loads
  nothing). The four numbers say what they count: time since the first record, cost recorded.
- Git AI provenance: who wrote each commit added as evidence, an agent or a person; only derived facts are stored.
- `loopkit doctor`: each connector and module's health, and each blueprint row with its module, triggers, mode and health.
- Checks and reviews are blueprint rows of modules (`check`, `review`, `person-review`). `.loopkit/blueprint.json` takes a
  `modules` list of rows, `{ name, uses, when, on, mode, with }`; the old `checks` list still reads, as `check` rows on
  turn end and close, and a `review` row on close is implied unless a row has that name (the done-when review is that
  row's alone; a second row doing it is refused). One
  runner fires every row by the same rules: an unknown module, an unmet need, a throw or a run past its time is
  unchecked; a row that already judged what it would see now stands (the model review too: asking again on unchanged
  evidence, lines and decisions gives the judgement already there); a module returns a result and only loopkit writes
  it. A malformed row is refused alone: one unchecked judgement naming it, which stands while it says the same, and
  the other rows run. `loopkit run <row>` asks for one row. Two more check tools: `exit-code` (any program's exit
  code) and `result-json` (a program that prints a result).
- Each row's latest judgement counts, so one row's run no longer hides another row's findings; a row whose `when`
  matches no changed path any more is history; your review outranks the model's of the same row and leaves other rows
  standing; only the `review` row judges a join; a row that judged the working state is stale only when that state
  moved, not when evidence is added. Your review is recorded under the row it answers, `review`; reviews recorded as
  "person review" read the same.
- Changed with the blueprint rows: a missing connector a row needs (a store, a process runner, the model) makes each row
  unchecked with `<row>: <kind>: …`, where it was one `blueprint` judgement ("cannot check: …"), and the model review's
  reason reads `review: model: …` (was "cannot review: model: …"); with no model connector the review says so before
  it says "nothing to review". `doctor` shows two more connectors, `tool exit-code` and `tool result-json` (always
  healthy: they read whatever program the row runs), and the `person-review` module.
- Paths: everything in a work item is named by where it sits (`1.12.e20.k1`: the first decision about the 20th
  evidence on the root's 12th part; `o1` an outcome version; `d7` a done-when line), and every prefix of a path opens.
  Every command that takes an id takes a path or a stored id; `loopkit show <path>` opens any of them with its parts;
  every output shows paths, and in the report page and a terminal that draws links each segment links to its part.
  Records keep their stored ids: paths are derived when read, so a recorded path never changes. An agent's decision
  under Needs you carries the command that answers it (`loopkit decide 1.12.e20.k1 confirm --why <text>`).
- Triggers and delivery. A row's `on` lists what starts it: `close` (loopkit's own), and `turn-end`, `change` (with
  `debounceMs`), `steps` (with `every`), `commit` or any name a host fires. `loopkit fire <trigger> [--paths a,b]
  [--steps n]` reports one and prints `{ judged, deliver }` as JSON. A row runs once at a time on an iteration (one
  worker, one folder, per iteration), within one process; triggers meanwhile fold into one more run after it; a
  trigger no row lists runs no row and adds no record: to know the blueprint in use it reads the blueprints (git keeps the
  working one's object), lists the work items (one `for-each-ref`), and reads the records only of items written since
  a firing last looked (a local cache under the git common dir). A trigger whose settings are not usable refuses its row alone. What goes to
  whom is worked out from the records: findings that changed go to the worker of that iteration; clean again (after
  findings), to the worker and the orchestrator; the same findings again, to nobody; check failures never to you. The
  orchestrator hears one line per worker's iteration and row when its line is carried, naming the iteration
  (`1.15 Task 16b: engine-tests clean again`), from the records then. `"styles": ["tdd"]` adds a debounced `change`
  trigger to every check row; a style's own rows are read and refused as the blueprint's are; a style with nothing to
  apply to applies nothing. `doctor` lists the hosts in use and idle styles, shows each row's triggers and marks one
  none of them fires.
- The blueprint a change cannot bend. **Changed:** the blueprint that judges a change is the last one a person accepted by
  hash (`loopkit decide blueprint accept:<hash> --why <text>`), in any work item of the repo; the one at the work's base
  (the merge-base with the default branch) only while none was ever accepted. The accepted blueprint lives in the records,
  which a change does not edit, so editing `.loopkit/blueprint.json` to drop or weaken a row changes nothing: the edit
  shows as one Needs you row with what it changes, its hash and the command that accepts it, and the accepted blueprint
  goes on judging (the model the review asks included). An agent's decision changes nothing. A new work item is judged
  by the same accepted blueprint. With no `origin/HEAD` the base is the merge-base with `init.defaultBranch`, `main` or
  `master` (never the branch the work is on); with none and nothing accepted, the working blueprint is used. `doctor`
  says which. An accepted blueprint is kept under `refs/loopkit-local/blueprint/<hash>` from the moment the accept is
  recorded (a hash no blueprint here has is refused); one that cannot be read is passed over, and Needs you says so and
  what judges instead. doctor and the Needs you row name where the blueprint in use was accepted (`accepted in <item> as
  <path>`). A work item whose records cannot be read is skipped, and doctor and `mod.log` name it. The old "blueprint
  changed" flag clears on a person's decision about the blueprint, or an acceptance in any work item, after the change.
- Severity. A finding is important, a nit or pre-existing; one recorded before reads as important. Only important
  findings count for status, the close, rework and `check`'s exit code; nits and pre-existing findings are shown under
  their word in the brief, the report and the trace. A check row with findings is run once on the base tree (in a
  folder of its own, with the working folder's installed dependencies); a finding the base run has too is
  pre-existing (the same failure, by its text; an `exit-code` row names none, so its findings stay important). That base
  run is recorded with the base tree as its evidence and is not run again for the same base and blueprint, even when it
  could not judge. The model review asks for a severity on each finding; "keeps failing" ignores nits and pre-existing.
- Standing decisions. A decision about `blueprint`, `store`, `identity` or `approval` by anyone but a person stays under
  Needs you, whatever its iteration's state, until a person's decision about the same subject follows it. An agent's
  decision is answered only by a person's decision about that decision (for a standing subject, about the subject), no
  longer by any later record of a person's.
- Decided by agents (promise 3, as the owner ruled). **Changed:** an agent's decision counts once recorded, its author
  shown, and no longer waits under Needs you: keeping unasked work, a line reworded with its decision, a cost taken back.
  Each is listed under a new section, "Decided by agents" (the brief, the report, the summary, the terminal and the
  page), newest first, with what, why, which agent, when and what `loopkit decide <path> overturn --why <text>` does,
  never more than it does: a withdrawn cost is charged again (overturning the withdrawal or the charge it corrected);
  unasked work kept is back under Off course; anything else, it records that you disagree and undoes nothing (for a
  line, change it back with `item change`). Unasked work is kept only by an agent's decision about the review that found
  it (Off course names that review's path); a person's confirm keeps it kept. A person's confirm or overturn takes it off
  the list; it stays under Decisions. `check` and `run` name feedback `(not yet accepted, counts for nothing)` beside the
  module that counts, and exit on what counts alone. Needs you now holds only the outcome's approval, a line
  that needs a person, an edit to the blueprint, a decision about a standing subject, unreadable records and a turn over
  the cost limit. Unasked work no longer asks the owner a question: it is under Off course. Edits to the blueprint still
  wait for a person: an agent's `decide blueprint accept:<hash>` stays under Needs you.
- Feedback before acceptance (§8.15). **Changed:** while the working blueprint is not the accepted one, its own modules
  run beside the blueprint in use, in observe: their findings reach the worker, named `not yet
  accepted`, and are recorded, and count for nothing toward a line, done or a close. The brief lists them under
  "Feedback, not yet accepted", the report under Verification, and the status line marks its verification
  (`verified 2m ago, not yet accepted`) when no accepted check judged there. A close refused while the working blueprint
  waits names the command that accepts it. A module both blueprints share unchanged runs once. A judgement taken in
  observe counts for nothing anywhere: not a module's status, a line, rework, the time left or the blueprint-changed
  flag. Before acceptance a working blueprint's own model review runs too: a real, recorded cost.
- Feedback no change can bend. **Security:** the working blueprint's modules never ask the model, or with the settings,
  the working file names: always the accepted blueprint's, and with none ever accepted, no verdict (`no blueprint
  accepted yet, so no model is set`). Nor does a caller that names no model fall back to the working file's. A module of
  the working blueprint that runs a program runs it only where a person drives loopkit (the mod in a session that draws
  somewhere, or a person's terminal, each with no CI marker set) or where the accepted blueprint runs the same program with
  the same settings; under `loopkit tick`, CI, a headless `claude -p` run, an agent's shell or a call with no terminal it
  is listed, ``module lint (not yet accepted) would run `npm run lint`; accept the blueprint to run it``, and counts for
  nothing. **Changed:** with no base known and nothing accepted (a default CI checkout of a pull request), no blueprint is
  in use: the working file was the blueprint in use, and now it gives feedback only, `not yet accepted`, counts for
  nothing, names no model, and a close is refused until a person accepts it (d14: never the change's own). doctor says
  `blueprint in use: none: no base is known and none was accepted; the working one (<hash>) gives feedback only, until a
  person accepts it`.
- Plain words. A reason an older loopkit stored with an internal name is shown in plain words
  (`model: agent-cli: no model configured` reads "no model is set"); the record is not rewritten. doctor's `lines
  written` line names the provenance source and says what conflicting and unknown mean. When several connectors of one
  kind are unhealthy, each reason names its connector (`model (cli): not installed`); doctor always does. The brief's
  screen marks a judgement with no verdict from a flag, not its text.
- **Changed:** doctor's output. Each entry of the blueprint is `module <name> (kind <kind>), on <triggers>, <mode>` (was
  `row <name>: <module>, …`, then `blueprint module <name>: …`); the kinds of module (`check`, `review`, …) are listed
  under `kinds:` and no longer as `module review` beside them; a mode reads `blocks done` or `reports only` (was
  `enforce`, `observe`); the authorship line is `lines written: …` (was `authorship …`). A style with nothing to apply
  to says `tdd: no modules of kind check`. A program that reads doctor's text needs these new forms.
- **Changed:** the model review shares its evidence budget. Every piece of evidence is sent with at least its header and
  the files it changes, and an equal share of its diff, before any piece gets more; the prompt names the pieces that were
  cut and tells the model that what was cut is not missing work. A large change can no longer crowd the others out.
- The mod: the brief in the system prompt; as a host, after each tool call of the session or a subagent it reports
  `change` (a file written) and `commit` (a `git commit` run) in the git working folder of what was written, `steps`
  where the agent works, and at the session's turn end `turn-end` (skipped when a live agent that wrote in that folder
  works it; an agent that only reads holds none). A write outside every git folder is logged in `mod.log`. A worker's findings ride on its own next tool result; the orchestrator's
  line reaches the session at its turn end and starts no turn. **Changed:** the mod no longer submits findings as a new
  turn, and keeps no record of what it sent. A two-row status line in loopkit's words with each part linked into the
  report page, served on 127.0.0.1 behind a Host check, a per-server token and a content security policy (no link when
  no server answers; it no longer falls back to a file:// link), and `/loopkit`.
- The status line says "verified" only from a check on the focused work's evidence as it is now; a check run in another
  working copy reads "not verified" for this one.
- Time left reads `ETA ~40m` and counts only work an agent can do now, in active time (a gap between records counts
  at most 30m): a line delivered before costs one judging run (with fewer than two model runs, the median active-time
  wait from evidence to a model's judgement; a person's review is not agent time), one never delivered or contradicted
  (it needs rework) the median gap between deliveries, and a line that waits on you nothing (`item change --needs
  person <line>`: only your review delivers it, and Needs you says so; `--needs any` clears it, with a decision; a need
  the line has already is refused, "nothing to change").
- A push of `refs/loopkit/*` carries records only: addresses and hashes. Evidence content (untracked files included)
  is kept under `refs/loopkit-local/*`, never pushed. Store commits carry a fixed `loopkit` identity whatever
  `GIT_AUTHOR_*` or `GIT_COMMITTER_*` say.
- Control characters in record text never reach a terminal: screens, plain text, errors and `/loopkit` output.

**Upgrade.** Item refs recorded before the local evidence ref held whole working-state snapshots in their history;
`moveSnapshots` in `src/adapters/store-git-refs.ts` rebuilds them, every record kept, the old ref saved under
`refs/loopkit-local/backup/`. Run it before the first push of `refs/loopkit/*`.

**Known.** The person/agent gate is a convention, not a security boundary (README). The mod's tests are not in CI.

The report page, from the work before this release:

- `loopkit report --html` writes a designed page in place of a list of sections: the outcome and a done-when strip
  first, "Needs you" beside them, the four numbers with a cost-over-time chart, each line expanding to the judgements
  that decide it and the evidence they judged, the iteration graph beside a timeline of each iteration, the
  verification walked top down, evidence with agent or human provenance, decisions with their author's kind, and off
  course grouped by iteration. Search, a status filter, keyboard use, light and dark, phone width and print. Still one
  file that loads nothing; recorded text is drawn as text, never as markup.
- `loopkit report --json` prints the view the page is drawn from.
- The report page is redesigned as the owner approved it: the status, the time left and every done-when line with its
  words, state and judge fit the first screen at 1440x900; Needs you is a compact list of one plain line each with a
  Copy button for the command that answers it and the why on demand (the core now gives each item as fields: kind,
  what, command, why, path); Decided by agents lists each decision with a Copy button for its overturn; what happened
  is a timeline with the cost; records are tabs that show their first rows and "Show all"; any path opens its trace in
  a side panel. No horizontal overflow from 360 to 1920 wide, light and dark, and the first screen holds 15 long lines
  with five out of date, checked by a test in the suite. Every sentence the page shows comes from the vocabulary in
  plain words ("Model cost recorded, not counting $1,302.32 taken back by an agent"; "Overturning it only notes that you disagree;
  nothing is undone").
- **Security:** a record whose id, or any reference to another record, is not of the shape loopkit writes is
  unreadable (listed under Needs you), so forged text never reaches a surface. Every `loopkit …` command on every
  surface is built from checked tokens by one builder; a value that fails gives no command and the item says its text
  is malformed. Text an agent wrote (a decision, a why) is shown quoted and marked as theirs, on its own line, never
  beside a command. Copy copies a hash only when it is a full object id.
- **Security, record text is data:** everything a record supplies (titles, done-when lines, decisions, the names of
  who acted, findings, evidence addresses and notes, the ask) is shown as theirs on every surface: dim and in quotes at
  the terminal (the status line's second line, the focused title alone, stays dim plain text), in a code span in the
  Markdown report, the brief and the summary, so no link,
  image or markup in a PR body comes from it, and in quotes inside a sentence on the page. Control, bidi and other
  invisible characters are taken out everywhere, output piped to a program included; `report --json` and the view hold plain,
  cleaned strings, record text in a sentence in quotes. Record text has its own type, so the type checker
  refuses it where a plain string is wanted; `String()`, `JSON.stringify` and `join` can still turn it into one, and
  a lint rule that refuses them is planned for the next iteration. A record whose author is not an agent, a person or loopkit, or whose name is not a name
  (letters, digits, spaces and `- ' . _`, at most 64), is unreadable; `decide` refuses a subject the reader would refuse,
  saying why, and a `LOOPKIT_NAME` of another shape is refused before anything is recorded.
  The reader checks every field of every kind against one schema: each value of a closed set (a status, a severity,
  what a judgement says of a line, who started a run), every time and every number, so a forged one makes its record
  unreadable rather than reaching a surface as loopkit's own word or stopping the report.
- **Changed:** the Markdown report and the brief show record text in code spans; `item show`, `iter list` and the
  other plain outputs show it in quotes; every line delivered to an agent or the person (worker, orchestrator, person) carries
  record text in plain ASCII double quotes, cleaned, its own quotes escaped: `1.22 "Task 10d: …": engine-tests clean again`.
- **Changed:** a blueprint module whose name has a space or a mark (`unit tests`) is refused, with the reason under
  `blueprint`: a module's name is letters, digits and `- . _`, at most 64.
- **Changed:** Time is the time alone. "What happened" is now the Timeline: blocks of working, waiting on you, blocked and idle along the time axis, with a total for each. Each span goes to the first that holds: working (no gap over 30 minutes), then blocked, then waiting on you, then idle, so work done while an approval is open counts as working. Cost
  shows the number alone ("Cost $439.02"), with no word on what was taken back.
- **Changed:** the time runs from the earliest record to the latest (or to now), whatever the order of the records
  file, and a record dated after now counts at now, so the time and the Timeline's totals are never negative and
  always add up. The Timeline is worked out in one pass, so a long-running item draws as fast as a short one.
- **Changed:** a record's numbers have bounds: a cost is from $0 to $10,000 per record, tokens and milliseconds are
  from 0, and tokens are whole. A record outside them is unreadable, so the total cost is always a number. A cost is
  taken back only by withdrawing its record; `noteUsage` refuses a negative cost, as it does any number out of range.
- **Changed:** "out of date" replaces "stale" in everything a person reads, always with its cause ("out of date: the
  work changed since it was reviewed"); stored statuses read as before. Rework reads in words ("88 rounds of findings
  sent back; 1 approach dropped") on the page, in the report and at the terminal. Decided by agents says what was
  decided first, then who and when, then the command that overturns it and what that undoes. Unasked work under Off
  course names the review that found it ("found by the model review") before its path.
- The old word for this ("floor") is gone from what people read (the optimize skill's held-out score floor is a different thing and unchanged): the project's file is the blueprint, `.loopkit/blueprint.json`, and the judgement modules it
  activates are the required verification (its list is `modules`). **Changed:** `loopkit decide blueprint
  accept:<hash> --why <text>`; the old subject and list name still read, and the CLI takes the old subject as input.
  A project with only `.loopkit/config.json` keeps working, and `doctor` suggests `git mv .loopkit/config.json
  .loopkit/blueprint.json`; with both, `blueprint.json` wins and doctor says so. An accepted hash names content, so it
  survives the rename. Records already written are never rewritten; they read as the same thing.

## 0.14.3

The minors 0.14.0's review left open:

- `owner-reader.md` is read before each dispatch, as `subagents.md` is (`SKILL.md`, While it runs).
- Work held on an ask moves from In flight to "What is left", naming the ask, so held work alone keeps no watch due.
- The watch reads each in-flight transcript's entries stamped after the last `Watched:` time, never a whole one.
- The progress template lists `watch` among the stamp verbs.
- `optimize` names the principle its checks are cases of.
- `optimize` never installs evo for the user or the project. `evo install claude-code` put evo's plugin, with hooks
  on every prompt, tool call and stop, into every session of the user. Now only the CLI is installed, and the run's
  session alone loads the plugin, from a git-ignored clone in its worktree (`claude --plugin-dir`). The owner: "make
  sure evo doesn't install global or project level hooks - only for agents that need it!"

## 0.14.2

- A goal finishes on the rules of the kit it started with, wherever the checker runs. `new-goal.py` writes
  `Kit: <version>` into each master plan; `check-goal.py` and `check-pr.py` (a step's file, through `--master` or the
  master plan beside its evidence folder) ask for the Owner read and the watch only when that line says 0.14 or later.
  A master plan with no `Kit:` line is a goal started before 0.14: `check-goal.py` warns that those two are not
  checked. Before, a goal started on 0.13 failed every finished step the moment it ran a 0.14 checker, for instance
  after merging main into a plan branch.

## 0.14.1

- `write-goal/owner-reader.md` said a missing watch counted its age from the run's first Log entry; since 0.14.0's
  review, the first dispatch stamps the watch and work in flight with no stamp fails at once. The text now says so.
  `SKILL.md` lists `watch` among the stamp verbs. Found while porting 0.14.0 into the repos that use the kit.

## 0.14.0

The run judges its work as the owner would, before the owner has to. One optimize run and its follow-on goal showed
why: every measure was met and not the goal behind it (a score up while flows stayed unusable, walks passing on data
fixed by hand), and about half the catches came from a reader outside the run, relayed by the owner.

- `write-goal` states its principle first: done means the work's user can do it in the product, unaided, and the owner
  would accept it.
- The owner's reader (`write-goal/owner-reader.md`): a fresh context carrying the intent, the Asks and every
  correction the owner gave, asked one question, what would the owner object to here. It reads the plan, each
  dispatch, each task (step 8 of the sequence), each PR and each message claiming done. An object goes back as work;
  an ask holds only the work that depends on it. `check-pr.py` fails a step's evidence file without its
  `Owner read, by a fresh <model> context:` line.
- The watch: a fresh pass at least every 30 minutes while work is in flight, over the progress diff and the tails of
  the running transcripts. `progress.py <slug> watch` stamps it, first with the first dispatch; while work is in flight, `check-goal.py`
  fails a watch over 45 minutes old, or none.
- The walker (`write-goal/agents/walker.md`): a browser and nothing else, so no walk fixes data by hand. Each flow
  reports `works unpatched` or `blocked at <step>`. The UX review gains where a click lands, hidden or off-screen
  controls, validation that does not say what to fix, and click counts.
- Main's tests are not changed to make a branch pass; a test failing on main, or a live fault found there, goes to the
  owner as its own PR off main.
- A correction reaches the run the turn it is given: every later dispatch carries the Owner corrections rows, and a
  live run takes its own owner's correction mid-run (`rollout.md`, rule 8). The lessons file is a setting, `lessons`,
  and `check-goal.py` treats it as a kit file, so a lesson left only on a run's branch fails.
- `optimize`: a usability check observes the running product, never its source, and usability steps and outcome
  checks weigh half each by default.
- Smaller: an "eta?" is answered with a time and what moved it; a process is stopped by its pid or folder, never by a
  pattern of its command.

Upgrading from 0.13: set `lessons` when the repo's lessons file is not `.claude/loopkit/lessons.md`; copy
`write-goal/agents/walker.md` to `.claude/agents/walker.md`, naming the repo's browser tools. A goal started on 0.13
keeps its kit (its step files have no Owner read line), so upgrade between goals.

## 0.13.5

Seven owner corrections from one optimize run and its follow-on goal, where the run answered each in the moment and
wrote down none:

- `write-goal`: a correction from the owner is a row of Owner corrections the turn it is given, and the retro reads
  every owner message of the run against the table. Each PR reaches the owner as its own message, with its link, when
  it opens and before any merge the run makes: a PR under the owner's own login notifies nobody. To the owner,
  "merged" means into main; a task combined into its plan branch is "in the plan branch".
- `write-goal/subagents.md`: which subagents are running is read from the harness's list and their shells, never from
  memory; none is left held open by a shell at the close.
- `intent`: each grant quotes the originator's words and when; a grant with no words was not given.
- `optimize`: when people use the result through screens, a case's checks read what a person can do there (reach it,
  pick each choice, open a row, save), and the landing reports usable `k` of `n` beside the score. A score had risen
  from 0.18 to 0.43 while two of six flows could be finished. A walkthrough shows the finished result first, then the
  steps that failed. A held-out case is spent once a later goal studies its build; the next check needs fresh cases.

## 0.13.4

- `progress.py` reports a `check-goal.py` that stopped before judging the goal (a usage error, a crash) as a failure,
  with its last line. 0.13.3 printed `check-goal: ok` for it.

## 0.13.3

- `progress.py` runs `check-goal.py` after every stamp and prints each failure, so a state change shows what lags: a
  live view not updated since the Now line, a progress file to archive, a ticked step with no evidence. The stamp
  stands either way; the run fixes a failure before its next step or puts it under Waiting on. A run that checked
  only when a task merged left its live view nine hours behind through a loop and a landing.

## 0.13.2

- `write-goal`'s subagent rules move to `subagents.md`, with what every prompt carries, and gain three lessons from an
  optimize run whose subagents stalled silently for 43 and 85 minutes. Every prompt now asks for small edits pushed
  after each item, a wait on a pid or a file and never on `pgrep -f` of the waiting command's own string, and a
  deadline on every run. The orchestrator reads each transcript as it runs. After 15 minutes with no tool call it stops
  the subagent, confirms it stopped, commits its tree as wip and dispatches the replacement. `SKILL.md` keeps a
  pointer and one Common mistakes row, and stays under 500 lines.

## 0.13.1

- `write-goal`'s retro tidies the repo's lessons after adding to them: two that say one thing merge; one is removed only
  after `git grep` shows what it names is gone; one another adopter also holds moves into loopkit. The lessons file
  only grew before.

## 0.13.0

- `optimize` no longer holds cases out by default. Intake decides it with the owner:
  - none: every case trains, and the landing PR waits for the owner even under a merge grant;
  - at the landing: held-out cases are scored in the baseline and on the cut-down winner only, and a winner below the
    score floor does not land;
  - every experiment: the held-out score floor is an evo gate, at held-out cases x `k` sessions an experiment.

  The master plan records the choice. A score floor near zero is reported to the owner before round one.

## 0.12.9

- `optimize` intake: a session loads evo only if it started after the install, so the run's session starts then, with
  `EVO_TELEMETRY=0`. A run whose session predated the install had to hand over to a new one mid-run.

## 0.12.8

- `optimize`'s walkthrough has two parts: the build, everything the solver made as its owner sees it in the system's
  own tools for making it, with the try's transcript; and the use, as before. Either alone leaves half unseen.
- Intake decides what a solver hears when it stops to ask though its task did not say it would: a standing reply in
  every case's replies, or the try ends there.
- The held-out gate prints its verdict only (`--verdict-only`): evo's agents read gate output, so held-out scores or
  transcripts printed there showed the loop the held-out cases.
- The scorer gives the solver an allowlisted environment with its model and effort pinned, and stops every solver it
  started when it is interrupted or its parent dies.
- `own_tests` on a baseline that already fails some checks compares failures, not counts, with the test and
  typecheck configs frozen.

## 0.12.7

- `optimize` closes the gaps it finds, not only scores them. After the baseline each gap goes in a gap ledger with
  its evidence, the checks it fails and its state. An experiment may build a whole missing capability, with its
  migration, tests and docs. The landing PR lists each gap closed, with its commit, and each gap still open, with what
  was tried; the open ones start the next run.

## 0.12.6

- `optimize` runs a task that waits on its user: a case's optional `replies.md` holds that user's answers, and the
  scorer sends them in one session with `--input-format stream-json`, the next one after each turn ends. A one-shot
  `claude -p` ended the try at the first question.

## 0.12.5

- `optimize`'s evidence text is generic: an outcome covers the main path, what the result must refuse and the edge
  cases the task implies, and each walkthrough carries the evidence `write-goal` asks of that kind of change, rather
  than the skill naming screens, roles or kinds of system. What a walkthrough covers in one system belongs in its
  repo, in the run's intake.

## 0.12.4

- `optimize` asks for complete evidence of what each case built. A case's outcome and checks cover the result in
  use: the main path, validation and the edge cases the task implies, not only that a thing was created. The baseline
  and the landing walk each case's result as its user would (a UI through `write-goal`'s UX review, with screenshots
  of every state), and the landing PR carries those walkthroughs before and after.
- The scorer takes `--keep`, which leaves each case's last try standing for that walkthrough.

## 0.12.3

- `optimize` takes a written intake: `/optimize <intake file>` starts at Discover and runs on as one goal, so the
  prompt names the run and nothing else. Intake now ends as that file.
- `contract.md` names the evo install for Claude Code (`evo install claude-code`), pins the CLI back to 0.8.0 after
  it, and checks it with `evo doctor`.

## 0.12.2

- `optimize` stays in the host's harness, on its own sign-in: evo's workers are the host's subagents, and the scorer
  runs each solver try as a headless `claude -p` limited to the system's public surface (`contract.md`, the scorer).
  No separate API key or SDK.

## 0.12.1

- `optimize` runs its own Discover step between intake and the suite: it reads the system's public surface, how a
  clean start is made, what can check a result and the gate suite, and maps each case's gaps before any score.
  adopt no longer reads these itself; it points to the step.

## 0.12.0

A loop for work that has no finished state, only a score to raise.

- A new skill, `optimize`: a system (a product, an API, an MCP server, a library, a prompt set, a pipeline) is scored
  on many of its users' tasks at once, and a loop changes the system until the score rises. evo
  (github.com/evo-hq/evo) runs the search; loopkit supplies the cases, the scorer contract, the gates and the landing.
- The score is built to be trusted: each case is tried `k` times and reports a lower bound, the suite and the scorer
  are frozen for a run, a third of the cases are held out and watched for leaks, a change that fits one case instead
  of improving the system is failed, and what only a reader can judge is reported beside the score, never in it.
- One run lands as one PR, the smallest diff that keeps the winner's score, with its body checked by `check-pr.py`.
- `skills/optimize/contract.md` holds the exact parts: a case's files, what the scorer must do, the gate commands,
  and the evo commands, cited from evo 0.8.0.
- A house rule for the kit itself: it stays generic (README, Customizing).

Upgrading from 0.11: nothing changes for a repo that does not optimize. One that will: copy `skills/optimize/` into
its copy of the kit, and follow adopt's "A repo that will optimize". Installing evo adds hooks to the host and sends
anonymous telemetry unless turned off, so it waits for the owner's word, per repo.

## 0.11.1

- Rollout: a port lands with the repo's own `land-stack.py`, which judges the PR with the repo's checker and
  settings; loopkit's copy judges a repo with no `.claude/loopkit.json` by loopkit's defaults.

## 0.11

The loop runs end to end on its own, with evidence kept as it is made.

- A new skill, `analysis-synthesis`: take any work apart into pieces that each
  verify alone, put it back together verifying every join, send work back to
  the level that caused a failure (each return changes something; a repeat
  goes one level up; at the top the piece is parked and the rest ships), and
  keep evidence as it is made.
- Intake is the one owner session: `intent` walks each outcome's data and
  asks the grants (open PRs, merge, or ship in phases) up front. The plan no
  longer waits for approval: a fresh context checks it against the intent and
  the owner gets a notice (`check-goal.py` drops the approval check). A
  people-or-data choice found late takes the option that changes least for
  people, as a ruling under Waiting on; a shipping run does not deploy that
  path until the owner has seen it (§VIII.4).
- `new-goal.py --ends-at production` ships a goal phase by phase where the
  intent grants it, from `.claude/loopkit/goal-production.md`; the master plan
  records `Ends at:` and `check-goal.py` judges the goal by it.
- Evidence is gathered, not rebuilt: `check-pr.py` accepts assurance from an
  earlier commit when only the goal's own files and `not_code` paths (a new
  setting, Markdown by default; narrow it where Markdown runs) changed since,
  renames counted on both names; the CI check fetches history to compare,
  and `goal.md` carries each use case's proof forward while its code is
  unchanged.
- One review per task, two on a risky path (§VI.3). A check that flips is
  filed and listed, never counted green; a warning is answered with a retake,
  a diff or a run (§VI.7). Plans stack on the plan they need.
- Corrections only one repo needs go in its `.claude/loopkit/lessons.md`
  (§VI.10); the run-shaped UX bullets and shell gotchas left the kit for it.
- A running goal finishes on the kit it started with (`adopt/rollout.md`).

Upgrading from 0.10: set `fetch-depth: 0` in the repo's `check-pr` workflow,
narrow `not_code` where Markdown runs, copy `goal-production.md` into `.claude/loopkit/` if the
repo may ship, create `.claude/loopkit/lessons.md` (move any repo-specific
lessons into it), and refill `.claude/loopkit/goal.md` from the new template.
A running goal needs nothing.

## Earlier

Upgrading from 0.9: every deliverable (a PR, a body file, a goal's
`evidence/goal.md`) carries `## Release notes`, a paragraph in its users'
words or "No user-visible change.", and `## User guide`, the guide it
updated, by repo path or https URL. A step's evidence file needs neither, so
an open goal's ticked steps still pass; its open PRs and its `goal.md` add the
two sections. Adopters add constitution §II.9 and the two sections to their
PR template.

Upgrading from 0.8: `mutation` joins the default `assurance` list. Every
changeset with logic shows "N of M killed" in its fenced output, with a
`Survivor: <mutant>, <why>` line per mutant that lived; a change with none
writes `mutation: not-applicable, <why>`. A repo on the default list: upgrade
between goals, or add a mutation result to the evidence file of every step
already ticked in an open goal, since `check-goal.py` re-checks them all. A
repo with its own list adds `mutation` to keep the check.

Upgrading from 0.7: optionally, with the owner's yes, copy
`.github/workflows/check-pr.yml` (set its `KIT` line) and
`.github/pull_request_template.md` into the repo (adopt, step 8).
`check-pr.py` no longer reads text inside HTML comments, and `land-stack.py`
judges the newest run of each check.

Upgrading from 0.6: Signal lines need a threshold and a window, the
Self-review line names its model, a PR's Assurance names the commit it ran
on, and progress files need "## Owner corrections".

Upgrading from 0.5: add
`security` to a repo's own `assurance` list and the line to its PR bodies.

Upgrading from 0.4: master plans need `## Asks`; progress files need a timed
Now line, "What is left", an `Approved by` line before any ticked step, and
In flight lines that end with a time left (one ending in a UTC time now
fails); goals need "§VIII.4", "progress.py" and "after a compaction".

Upgrading from 0.3: master plans need `## Models` and a `Model:` on every
step; the `implementer` and `reviewer` settings are gone.

Upgrading from 0.2: `check-goal.py` now fails a goal without `check-pr.py`, a
master plan without `## Use cases`, and a ticked step without its evidence
file. Add them to goals already written before running it again.
