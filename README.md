# loopkit

How to run multi-day, unattended Claude Code sessions in a repo: work items
you approve, judged to done (a CLI and a Claude Code mod, below), and a
constitution, an intent interview and `/goal` files. The skills are generic;
`adopt` fits them to each repo. In 0.15 the skills are unavailable: they name
scripts this release removed, until their rewrite (see the note under the table).

| Skill | Does |
| --- | --- |
| `loopkit:adopt` | Reads the repo, asks what it cannot read, writes `CONSTITUTION.md`, the repo's loopkit settings file, `.claude/loopkit/goal.md` (and `goal-production.md` where a goal may ship) and `.claude/loopkit/lessons.md`. |
| `loopkit:intent` | Interviews you about a problem and writes the intent: problem, outcome, constraints, proof, open questions. |
| `loopkit:write-goal` | Turns an intent or spec into three files (goal, master plan, progress) and checks them before you run `/goal`. |
| `loopkit:analysis-synthesis` | Takes any big piece of work apart into pieces that each verify alone, and puts it back together verifying every join, with a lead per subtree when one context is not enough. |
| `loopkit:optimize` | Sets up a score over many of a system's users' tasks and the loop that raises it, with evo doing the search: cases, a scorer, gates against a false gain, and one PR per run. |
| `loopkit:orchestrate` | The project orchestrator's role (L2, below): dispatch goals with their parent, watch them, take their reports, clean up after each merge. Available in 0.15: it names no removed script (its goals are written by hand while `write-goal`'s scripts are unavailable). |

> **Unavailable for now:** the first five skills name scripts that are removed: `write-goal` and `adopt` lose the goal scaffold, goal check, PR check, progress stamp and stack lander; `intent` loses the goal scaffold; `analysis-synthesis` and `optimize` lose the PR check. They are not available until loopkit's TypeScript replaces them (iteration 2). The prose still reads; the commands are gone.

## Install

Needs the `superpowers` plugin (`subagent-driven-development`, `writing-plans`)
and Bun. Repos with a UI also use `frontend-design`, `playwright` and
`chrome-devtools-mcp` (its `a11y-debugging`) for the UX review.

```
/plugin marketplace add ytarasova/loopkit
/plugin install loopkit@loopkit
```

`/plugin install loopkit@loopkit` installs the skills and the Claude Code mod. `/loopkit` acts as you, the person,
only when you press Enter on it yourself. A link you click in the transcript counts as your own Enter too, so clicking a
model-written `/loopkit item approve ...` approves as you: read the command before you click it.

At each turn end the mod runs the checks whose files changed. A check already judged on the same working state and
config is not run again. One with no verdict (its tool missing, or it timed out) runs again at every turn end until it is
fixed.

## Using loopkit 0.15

0.15 is loopkit's first TypeScript release: a work item with an outcome you approve, done-when lines, iterations,
evidence and judgements, kept as records in git, and the checks and reviews that say when a line is delivered.

**Install.** In a clone of this repo, `bun install`, then run `bun src/cli.ts <command>` (or link it as `loopkit`:
`bun link`). In Claude Code, `/plugin install loopkit@loopkit` adds the skills and the mod. Set `LOOPKIT_NAME` to the name
your records should carry (never an email), or log in with `gh auth login` and your GitHub login is used. A name is letters
of any script, digits, spaces and `- ' . _`, at most 64 characters; loopkit refuses to record under any other, and reads
a record whose author's name is otherwise as unreadable.

**The commands.** `loopkit` with no command prints them all.

| Command | Does |
| --- | --- |
| `item new --ask <text> --done <text>... [--parent <session>]` | Starts a work item: the ask and its done-when lines. You approve it with `item approve --version o1` (the version you read), from your own terminal. `--parent` names the session it reports to (Agent levels, below). |
| `item change --needs person <line> --why <text>` | Only your review delivers that line (`review --person --delivered <line>`); a model's "delivered" leaves it waiting on you, under Needs you, and it adds nothing to the ETA. `--needs any <line>` clears it, with a recorded decision about the line. |
| `iter start <title>` / `iter close --done --why <text>` | Opens a part of the work; closing it runs its checks and a model review first, and refuses while either is not clean. |
| `evidence add <address>` | Records what the work is: `commit:<rev>`, a file, a link, or `tree:` for the whole working state. |
| `check`, `review --model`, `review --person` | The blueprint's checks, the model's review, your own review (which outranks the model's on what you looked at). |
| `run <module>` | Asks for one module of the blueprint by its name, the same way a trigger runs it. |
| `fire <trigger> [--paths a,b] [--steps n]` | Reports what happened, as a host does (`turn-end`, `change`, `steps`, or any name a module lists), and prints `{ judged, deliver }` as JSON: each module's judgement and what goes to whom. How a CI job, a cron line or another agent's hooks join. |
| `brief`, `trace`, `report [--summary \| --json \| --html]` | What a fresh agent needs to continue; each line down to its evidence; the whole picture, for a PR body or as a page. |
| `show <path>` | Opens one thing: what it is, the path up to its parent, and its parts, each by its path. |
| `decide`, `focus`, `doctor` | Records a decision; moves the focus; shows the health of each connector, each kind of module and each module of the blueprint. |
| `send blocker\|decision\|finish\|live\|signal <text> [--to <session>] [--merged <n>]` | Reports to the work item's parent through the host's transport, and records it, delivered or not (Agent levels, below). A merge's chain: `finish`, then `live` and `signal` with the same `--merged`. |
| `send correction\|feedback\|ack <text> [--to <session>] [--answers <page>/<item>/<path>]`, `plan --check <master plan>`, `page [<session>] [--check] [--published <url>]` | Reviews and feedback between levels, a master plan checked against the model rule (opus designs and reviews, sonnet builds), and each session's page, rolled up from its children and checked whole and current (Pages, below). |
| `heavy <who> <command...>`, `heavy status` | Runs a heavy check in one of the machine's slots, waiting while all are held, and exits with the command's code. `status` shows each slot and who holds it. |

**Heavy checks.** `loopkit heavy <who> <command...>` keeps heavy checks (a type check, a test tier, a pre-queue) from
piling up on one machine. A slot is a folder taken with an atomic `mkdir`: `$HEAVY_LOCK` (default
`~/.local/state/ark-heavy.lock`) is slot 1, `$HEAVY_LOCK.2` slot 2, and so on. Name `<who>` after the worktree or the
session, without spaces. It is first come, first served: a waiter leaves a ticket file (`<epoch seconds>-<pid>`) in
`$HEAVY_LOCK.queue`, and only as many of the oldest live tickets as there are free slots may take one, so a newcomer
never passes a long waiter. A waiter says its place once, then looks again every 10 seconds
(`LOOPKIT_HEAVY_WAIT_MS` changes that). A ticket whose process is gone is removed. A slot whose owner process is gone,
or that has no owner and is over an hour old, is taken over. The slot is released when the command ends, however it ends, and a signal sent to `loopkit heavy`
reaches the command. The slot count is `LOOPKIT_HEAVY_SLOTS` (or `HEAVY_SLOTS`) on the machine, else the repo's, in
the blueprint in use (the accepted one, else the base's, else the working file), else 2. The count is a whole number
from 1 to 999; any other value is ignored:

```json
{ "heavy": { "slots": 2, "checks": [{ "name": "pre-queue", "run": "make pre-queue" }] } }
```

`checks` names the commands the mod's guard will later ask to run under `loopkit heavy`. It shares its slot folders and
its queue with the shell script `~/.local/bin/heavy` while repos move over, so the two tools wait fairly for each other.
The current script also counts `HEAVY_SLOTS` slots (default 2: `ark-heavy.lock` and `ark-heavy.lock.2`), so both draw
on the same slots. An older one-slot copy of the script knows only slot 1, and has no queue: its users and
`loopkit heavy` on slot 2 can run at once, which is the intended 2-slot capacity. `loopkit heavy status` prints each
slot as `slot N: <owner>` or `free`, then one `queue: <ticket>` line per waiter, oldest first.

**The blueprint.** `.loopkit/blueprint.json` is the project's blueprint: the modules it activates, their evidence, their judgements and their triggers. Its `modules` list holds them, the required verification (an older blueprint may use the list's old names, `verification` or the earliest, which still read). Each module has its own name (`engine-tests`, `review`) and a kind, in `uses`:
`check` runs a program, `review` asks the model, `person-review` takes yours. It says when: `when` (path patterns), `on` (triggers:
`close`, fired by loopkit itself; `turn-end`, `change` (with `debounceMs`), `steps` (with `every`) and `commit`, fired
by a host such as the mod; any other name a host fires with `loopkit fire`; any module can be asked for with `run`),
`mode`, and the module's settings in `with`:

```json
{ "modules": [
    { "name": "unit", "uses": "check", "when": ["src/**"], "on": ["turn-end", "close"],
      "with": { "tool": "bun-test", "run": ["bun", "test"], "timeoutMs": 300000 } },
    { "name": "review", "uses": "review", "on": ["close"] } ] }
```

A project that still has `.loopkit/config.json` keeps working: it is read as before when `.loopkit/blueprint.json` does not exist, and `doctor` suggests `git mv .loopkit/config.json .loopkit/blueprint.json`. When both exist, `blueprint.json` is used, and doctor says so. A blueprint that was accepted keeps its hash through the rename, because the hash names the content. Decisions recorded under the old subject still read as decisions about the blueprint, and `loopkit decide` takes the old word as an alias.

The older `checks` list still reads: each entry is a module of kind `check` on `turn-end` and `close`. With no module named
`review`, one is implied on `close`. The done-when review is that module's alone: the join of an iteration's parts,
`review --model` and `review --person` answer it, and another module using `review` with no `with.angle` is refused. A module whose `when`
matches no changed path is not run and its earlier judgement no longer counts. A module that already judged what it
would see now is not run again: `review --model` on unchanged evidence and lines gives the judgement already there.
A module that is not well formed is refused alone: it gives no verdict, naming why, and the other modules still run. Check tools: `bun-test`, `exit-code` (clean on exit 0) and `result-json` (the
program prints `{ "status": "clean" | "findings" | "unchecked" (no verdict), "findings": [...] }`).

A module runs at most once at a time on an iteration (one worker works an iteration, in one working folder; two folders
on one iteration are not supported), within one loopkit process; triggers that arrive while it runs fold into one
more run after it, and a `change` waits until the changes stop for its `debounceMs`. `"styles": ["tdd"]` opts into a style: `tdd`
adds `{ "on": "change", "debounceMs": 2000 }` to every module of kind `check`, so the tests run as you edit. A trigger whose
settings are not usable (`every` on `steps` not a count of 1 or more, a `debounceMs` that is not a number of 0 or more)
refuses its module alone. `doctor` lists the hosts in use here (the CLI, and each host that said so in this repo, as the
mod does at a session's start), shows each module's triggers, and marks one none of them fires. A style that finds nothing
to apply to (tdd on a blueprint with no modules of kind `check`) applies nothing; doctor says so: `style tdd: no modules of kind check`.
doctor lists the kinds of module under `kinds:` (`  review: no verdict: no model is set`), and each module of the
blueprint by its name and kind: `module engine-tests (kind check), on turn-end, close, change, blocks done: ok`.

**The blueprint a change cannot bend.** The blueprint that judges your work is the last one a person accepted by its hash,
`loopkit decide blueprint accept:<hash> --why <text>`, in any work item of this repo. That acceptance is a record, which
your change does not edit. Editing `.loopkit/blueprint.json`, to drop a failing module or to point the review at another
model, changes nothing that counts: the accepted blueprint goes on judging, and Needs you shows one item, `the working blueprint differs
from the blueprint in use; a person accepts it with loopkit decide blueprint accept:3f2a… --why <text>; until then its
modules give feedback and count for nothing (drops engine-tests)`. Only a person's decision
naming that hash makes it the blueprint (an agent's decision does not); a later edit is a new hash and asks again. A new
work item is judged by the same accepted blueprint. Until a blueprint was ever accepted, the one in use is the blueprint at your
work's base: the merge-base with the default branch (`origin/HEAD`; with none, `init.defaultBranch`, else `main`, else
`master`, never the branch your work is on). With no base either, no blueprint is in use: the change's
own file never judges the change, so the working blueprint gives feedback only (below) and counts for nothing, and a close
is refused until a person accepts it. A default CI checkout of a pull request has no base. `doctor` says which on its
`blueprint in use:` line. The model the review asks is the blueprint in use's too, never a working file's. An accepted blueprint is kept under
`refs/loopkit-local/blueprint/<hash>` (never pushed) from the moment you accept it (a hash no blueprint here has is refused);
one that cannot be read any more is passed over, and Needs you says so and what judges instead. doctor and the Needs
you item say where the blueprint in use was accepted (`accepted in <item> as <path>`).

**Feedback before acceptance.** Checks give feedback; they land nothing and lock nothing. So while the working blueprint
is not the accepted one (nothing accepted yet, or an edit not accepted yet), its own modules run too, beside the blueprint
in use, in observe, on the same triggers. What they find reaches the worker as any finding does, named
`not yet accepted` (`engine-tests (not yet accepted): not clean: …`), and is recorded. It counts for nothing: no line is
delivered by it, no close passes or fails on it. The brief lists it under "Feedback, not yet accepted", the report under
Verification (`not yet accepted: 1.19: engine-tests: verified`), and the status line marks its verification
(`verified 2m ago, not yet accepted`) when no accepted check has judged there. A close refused while the working blueprint
waits says so, with the command that accepts it. A module the working blueprint shares with the one in use, unchanged, runs
once, as the one in use's. A repo with no accepted blueprint still has its tests run and reported. `loopkit check` and
`loopkit run` name such a judgement `engine-tests (not yet accepted, counts for nothing)`, beside the module of the same
name that counts, and their exit code says only what counts.

**What runs before acceptance, and where.** The working blueprint is a file any change can edit, so a change cannot use
it to choose what loopkit runs. A model is always the accepted blueprint's: the working blueprint's model review asks the
model the accepted blueprint names, with its settings, never the model or settings the working file names, so a change
cannot give the model tools or a budget no person granted. With no blueprint ever accepted, that review gives no verdict:
`no blueprint accepted yet, so no model is set`. A module that runs a program (kind `check`) runs it only where a person
drives loopkit: the Claude Code mod in a session that draws somewhere (a terminal, Desktop), or `loopkit` at your
terminal, each with no CI marker set (`CI`, `GITHUB_ACTIONS` and the like). Under `loopkit tick`, in CI, in a headless
`claude -p` run, from an agent's shell (with a terminal or not), or through any call with no terminal, it is listed and
not run: ``module lint (not yet accepted) would run `npm run lint`; accept the blueprint to
run it``. A module whose program and settings are those of a module of the accepted blueprint runs everywhere: that program
was accepted. In your own interactive session, a program an agent wrote into the working blueprint may run as feedback:
the agent there already has a shell and could run the same command itself, so holding it would protect nothing, and
loopkit does not promise protection against an agent set out to cheat.

What it costs: the feedback runs as often as the modules it feeds back on. Before you accept, a working blueprint's own
model review (one the accepted blueprint does not have) runs too, with the accepted blueprint's model, at each close and
each `review --model` on evidence that moved: on loopkit's own blueprint, up to $1 a run. Each run's cost is recorded and
counted in the cost number.

**Important, nit, pre-existing.** Each finding has a weight. Only important ones block: they make a judgement count
as findings for the status, the close, rework and `check`'s exit code. A nit, or a finding that was already there
before your work, is shown under its word (`pre-existing: (fail) parses dates`) and blocks nothing. When a module of kind `check`
fails, loopkit runs the same module once on the base tree, in a folder of its own; a failure the base has too is
pre-existing: the same failure, by its text. That base run is recorded and not repeated for the same base and blueprint,
even when it could not judge. An `exit-code` module names no failure (its findings are the code and the last lines), so
its findings are always important and it gets no base run. The model review gives each
finding its weight; a finding recorded before 0.15 reads as important.

**Decided by agents.** An agent's decision counts once it is recorded, with its author shown: keeping unasked work,
rewording a line with its decision, taking back a cost charged twice. None of these waits on you. Each is listed under
"Decided by agents", newest first, with what was decided, why, by which agent, when, and what
`loopkit decide <its path> overturn --why <text>` does to it. Each entry says it, and never more than it does:
"overturning it charges $3.00 again" for a withdrawn cost; "overturning it puts 2 pieces of unasked work back under Off course" for
kept unasked work; for anything else, "overturning it only notes that you disagree; nothing is undone", with what you do instead
where there is one (for a line: change it back with `loopkit item change`). `loopkit decide <its path> confirm --why
<text>` agrees with it and changes nothing. Either way it leaves the list and stays under Decisions. Only your decision
about that decision answers it; your other records do not.

Unasked work a review finds is listed under Off course, with the review's path (`unasked (review 1.4.j2): …`), and asks
you nothing. An agent keeps it with a decision about that review, `loopkit decide 1.4.j2 keep --why <text>`: the work
leaves Off course and the decision is listed under Decided by agents. No other decision hides it, a reword or a deferral
about the same iteration included.

**What needs you.** Needs you holds only what a person alone can do: approve the outcome, deliver a line that needs a
person, accept an edit to the blueprint, and answer a decision that cannot be undone. A decision about `blueprint`,
`store`, `identity` or `approval` by an agent stays there, even after its iteration closes, until you record a decision
about the same subject (to accept a blueprint an agent accepted, `loopkit decide blueprint accept:<hash>`). Records
loopkit cannot read, and a turn charged over the cost limit, are listed there too. The status line's count is this
list's length, on every surface.

**Who hears what.** After each run loopkit compares a module's judgement with its previous one and says who to tell:
findings that changed go to the worker (whoever works that iteration, in that folder); a module clean again goes to the
worker and to the orchestrator (whoever works the iteration above, when that is someone else); the same findings again
go to nobody. The orchestrator's line names whose work it is (`1.15 Task 16b: engine-tests clean again`) and is worked
out when it is carried, from the records then: several red-then-clean cycles are one line, and a module that has failed
again since gives none. Check failures never go to you. A host keeps no record of what it sent: the previous judgement is the
memory. A line waits in the mod, in the session's state (a reload keeps it), only until the agent's next tool call
(or the session's turn end); one the agent's end drops is not sent again, and its findings still show in the brief
and the report.

**Paths.** Everything in a work item is named by its path: where it sits, and how to open it. `1` is the root
iteration, `1.12` its 12th part, `1.12.e20` the 20th evidence on that part, `1.12.j3` its 3rd judgement, `1.12.c1` its
close, `1.12.e20.k1` the first decision about that evidence, `1.u12` the 12th usage record, `o1` the outcome's first
version and `d7` a done-when line. Numbers count in the order things were recorded, so a path never changes. Every
prefix of a path opens too: `loopkit show 1.12`, `loopkit decide 1.12.e20.k1 confirm --why <text>`,
`loopkit item approve --version o1`, `iter start <title> --parent 1.12`. Every output, the report page and the
status line speak in paths; in the page and at a terminal that draws links, each segment of a path links to that
part. The records keep their own stored ids, which every command still takes.

**The mod.** At a session's start it writes the brief into the system prompt and says it is a host in use here. It is
a host: after each tool call of any agent, the session's own or a subagent's, it reports, without holding the call,
`change` for a file the call wrote and `commit` for a `git commit` it ran, each in the git working folder of what it
wrote (a write outside every git folder is logged in `mod.log`, judged nowhere), and `steps` where the agent works: a
subagent, the folder it last wrote in; the session, its own. At the session's turn end it reports `turn-end`. The
session's own calls and turn end leave a folder to a live agent that wrote there; an agent that only reads is no
worker: it fires nothing and holds no folder. What loopkit delivers to a worker rides on that agent's next tool result; the
orchestrator's line reaches the session at its turn end, read at its next request, and starts no turn of its own. It
draws the status line: progress, time left (`ETA ~40m`: only the work an agent can do now, in active time; hidden
when unknown or when what is left waits on you), whether the focused work is verified, and how many things need you. Each
part links into the report page, served on 127.0.0.1 behind a per-server token; with no server answering, it draws no
link. `/loopkit <command>` runs any command; it acts as you only when you press Enter on it yourself.

**Agent levels.** Agents run in four levels, each reporting to the one above it: L0, the chief of staff (people and
admin), the only level that reports to the owner directly; L1, the chief of agents (supervises every L2; reports to
L0); L2, the project orchestrator (one per repo: dispatches goals, writes no feature code; the `orchestrate` skill);
L3, a goal session (one loopkit goal, in its own worktree; in a repo with no L2, its parent is the L1). A goal's
parent is the session it reports to: `item new --parent <session>` records it, and `decide parent <session> --why
<text>` moves it, as a decision with its author and time; one an agent made shows under Decided by agents, and a
person moves it back with their own `decide parent`. A session name follows `LOOPKIT_NAME`'s rule; any other is
refused before it reaches a command. `loopkit send blocker|decision|finish <text>` reports to the parent and no one
else (`--to` naming another session is refused), and is recorded as a `report` (path `1.r<n>`): to whom, what kind,
when, by whom, delivered or not. A report is only ever a report: it never approves an outcome or records a review. A
text shaped like an email or a credential, or holding a control character, is refused before anything is sent. The
transport is a host setting: the CLI reads `LOOPKIT_SEND`, a JSON list of words such as `["ade","send"]`, and runs it
with the parent and the text as two more argv words, never through a shell, for at most 30 seconds. With none set, or
a non-zero exit, `send` exits 1 and the record says undelivered, with why. `send finish --merged <n>` first asks GitHub
(`gh pr view <n> --json state,mergeCommit,url,headRefName`); unless the pull request is merged it is refused and sends
nothing, and so is one from another branch than the worktree's own. Merged, it sends the link and the merge commit. A finish, a go-live and a signal each end with the worktree path
and branch where the goal works, handed to the parent (`is yours to remove`) only when the work item is done, else
`stays with this goal: it goes on`; the goal session never removes its own worktree. `brief` and `report` show the parent and the last report.

**Pages, one per session.** `loopkit page [<session>]` builds a session's page (default `LOOPKIT_SESSION`, else the
focused item's session) into the pages folder (`LOOPKIT_PAGES`, else `<git common dir>/loopkit/pages`): `<session>.json`
for a parent to read and `<session>.html` for a person. It holds the session's own work items (`item new --session
<name>`, or `decide session`), each with done/total, status, ETA and its latest evidence links; every child page (a
page in the folder whose parent is this session), read from the child, never copied; and the reports it sent and
received, each marked acknowledged once answered. `loopkit send correction <text> --to <child>` goes down to a child
alone, `send feedback <text> --to <session>` any direction, and `send ack <text> --answers <page>/<item>/<path>` back to the
sender of what it answers. Every page carries its as-of time and the last event it reflects. `loopkit page --check
[<session>]` exits 1 when a child page is missing from its parent, a listed child has no page, or the page is behind
what it reflects (its records and work, a child's last event, a report sent to it, its published copy) by more than
the lag (`LOOPKIT_PAGE_LAG` minutes, default 30), or does not render: `--check` also reads the page's HTML (`<session>.html`,
or `--html <file>`, a saved copy) and fails on an inline script that does not parse (compiled, never run; JSON blocks
parsed; module scripts parsed by the CLI's own parser, and only noted as "not checked" in the mod, whose sandbox has
none: the ceiling) and on a missing section. loopkit's own pages mark their sections `data-loopkit="header"`, `"own"` and
`"children"`; a page another tool made, with no such marks, is checked for its scripts alone (the output says so), and a
port that wants the full check writes the same marks. A work item with a parent cannot close a step while its page fails
the check, and its finish is refused while its own or its parent's page fails it. The pages folder is local, never
pushed.

*The chain per merge.* After `send finish <text> --merged <change>`, the same change gets `send live <text> --merged
<change>` (where it went live, such as the deployed sha) and `send signal <text> --merged <change>` (the signal read over
its window, from its source). Both go to the parent alone, are refused before a finish of the same change, and each page
shows each merge with its finish, go-live and signal, or "not live yet" / "no signal read yet". A merge that never goes
live, or has no signal to read, says so with a reason: `send live --none <reason> --merged <change>` and `send signal
--none <reason> --merged <change>` (a reason is needed; the page shows `not live: <reason>` / `no signal: <reason>`).
The order for a step: merge, `send finish`, `send live`, `send signal` (each says the worktree stays), then close the
step. `iter close` as done is refused while a finish sent since that step was opened has no go-live (or `--none`) and no
signal (or `--none`); an earlier step's finish never blocks a later one. `iter close --not-used` and `send` itself are
not gated. When the close was the last step (the item is done), send `send finish --merged <change>` once more: it hands
the worktree off (`is yours to remove`) and counts in the parent's "finished not cleaned". Page checks (at a close as
done and at a finish) apply only to a work item with a parent in a repo whose pages folder holds a page; a root item and a
repo without pages close and finish normally.

*Trust.* Pages are cooperative, not authenticated. A page speaks only for its own session, but any process that can write
the pages folder or claim a session (`--session`, `LOOPKIT_SESSION`) can write one. The check catches pages that are
missing or behind, not forged ones. A session's name is its ade (tmux) session's name. Inside tmux, loopkit asks for the
terminal session's name (`tmux display-message -t $TMUX_PANE -p '#S'`, only when it needs it) and refuses a page,
`item new --session` or `decide session` for any other name, whatever the store holds (a repo's worktrees share one
store). `item new` with no session given takes the terminal's name. An item named for another session is refused its
page with the fix: `loopkit decide session <terminal name>`. Known ceiling: outside tmux (or with `TMUX_PANE` unset)
the terminal's name is unknown, so any session can still be claimed there.

*The model rule.* `loopkit plan --check <master plan file>` exits 1, naming each build step (a numbered step under
`**Steps**`) whose `Model:` is opus or fable, unless the step is a design, review, diagnosis or orchestration. Opus and
fable orchestrate, design before a build, diagnose a failed gate and review; sonnet (haiku for mechanical work) builds.

**What a push publishes.** The records live under `refs/loopkit/items/<item>`, outside your branches. A push of
`refs/loopkit/*` carries the records only: addresses and hashes, the names of who acted (your `LOOPKIT_NAME` or GitHub
login, never an email), Claude session ids, and model costs. The content evidence names (a file's blob, the whole
working state, untracked files included) is kept under `refs/loopkit-local/*`, which loopkit never pushes and you
should not either. A repo that recorded with 0.15 before this layout holds that content in its item refs' history:
`moveSnapshots` in `src/adapters/store-git-refs.ts` rebuilds them with every record kept and the old ref saved under
`refs/loopkit-local/backup/`. Git AI notes (`refs/notes/ai`) are separate: they name authors by name and email, and
are pushed only if you choose to push them.

**What the gate is.** The person/agent split is a convention, not a security boundary. A shell with `CLAUDECODE` set,
`LOOPKIT_ACTOR=agent` or no terminal is an agent; a terminal without them is the person. Another agent CLI that runs
in a terminal without `CLAUDECODE` reads as a person. The records are only appended, but anyone who can write the
repo's refs can write them.

**Agent levels in the mod.** A session declares its level with `LOOPKIT_LEVEL` (L0 to L3), `LOOPKIT_SESSION` and
`LOOPKIT_PARENT` (the environment wins, and `/loopkit level` then changes nothing), or with
`/loopkit level L2 --session <name> [--parent <name>]`, which the mod keeps for the working folder, so a second session
opened in the same folder shares it (one session per worktree is the expected setup). `/loopkit level` shows the level
and where it came from, `/loopkit level off` clears it; names follow the `LOOPKIT_NAME` rule. An L2 session submits a
prompt asking for the `loopkit:orchestrate` sweep at minutes 3, 13, 23, 33, 43 and 53, an L1 session one asking for the
`loopkit:supervise` roll call at 7, 17, ..., 57; L0 and L3 have no loop. The text does not begin with a slash, which the
host refuses in a submitted prompt. A one-minute clock in the mod fires each slot once (a tick up to two minutes late
still fires it), and not while the last fire has not run: a main-loop turn that began after the submit, or an hour,
ends the wait. A fire the host or a hook refuses frees its slot at once; one the owner removes from the queue (an Esc)
is not seen, and its wait ends after the hour. There is no session cron: a restart runs the session's start, which
starts the clock again. Each level, fire, skip and refusal is one JSON line in `<git common dir>/loopkit/levels.log`
(else `~/.loopkit/levels.log`, the last 2000 lines kept), never prompt text.

**Not in 0.15.** Sync of records between machines beyond a push, comments as input, posting to CI, a check that
delivers a line by itself, styles a repo adds under `.loopkit/styles/`, and a style's guidance in the brief. The five skills above still
name the removed Python scripts and wait for the toolkit rewrite (iteration 2). The mod's own tests run with
`bun run test:mod`, not in CI.

## Git AI integration

loopkit reads [Git AI](https://github.com/git-ai-project/git-ai) notes to say who wrote each commit added as evidence
(`loopkit evidence add commit:<rev>`): an agent or a human.

Install the pinned release, then restart every agent session so the new hook loads:

```
curl -fsSL https://raw.githubusercontent.com/git-ai-project/git-ai/v1.7.7/install.sh -o install.sh
# read install.sh first
GIT_AI_RELEASE_TAG=v1.7.7 bash install.sh
```

- **What loopkit reads:** the commit's note under `refs/notes/ai`. A note with agent sessions marks an agent's commit,
  and a note with only humans marks a hand-written one. A human-only note counts as human only when a person, and no
  agent, made the loopkit records of that iteration; otherwise it is a conflict. A commit with no note, or with a note
  loopkit cannot read, is `unchecked`.
- **What loopkit stores:** the agent session ids, with each session's tool and model, the `<file> <session>::<turn>
  <ranges>` lines, and how many humans the note names.
- **What loopkit never stores:** names, emails, human ids, `human_author` or the raw note.
- **`loopkit doctor`** lists each connector (store, git, Git AI, the process runner) with its health, and the modules
  that use it. It shows whether Git AI is installed at 1.7.7, whether it is hooked into Claude Code and whether this repo
  has notes. Its last line counts the focused work item's commit evidence as agent, human, conflict or none. It always
  exits 0.

## The model reviewer

`loopkit review --model`, and every `loopkit iter close --done`, asks a model to judge the iteration's evidence against
the ask and the done-when lines. The model is an agent CLI run non-interactively, named by `model.argv` in
`.loopkit/blueprint.json`; the prompt is added as the last argument, or sent on stdin when it is over 100 KB. With no
`model.argv`, every model review gives no verdict.

The evidence shares one budget of 120,000 characters. Every piece is sent with at least its header and the files it
changes (a commit's `--stat`), then each gets an equal share of the rest, a short one whole, before any gets more. A
piece that did not fit says where it was cut, and the prompt names the cut pieces, so the model judges what it saw
rather than counting what was cut as missing.

- **Claude Code**, with no tools and a spending cap per review:

  ```json
  { "model": { "argv": ["claude", "-p", "--output-format", "json", "--no-session-persistence", "--tools", "", "--max-budget-usd", "1"] } }
  ```

  Keep `--tools ""` before another flag: it takes several values, and the prompt after it would be read as one.
- **Codex**, in a read-only sandbox, so the reviewer cannot change the working folder:

  ```json
  { "model": { "argv": ["codex", "exec", "--json", "--ephemeral", "--skip-git-repo-check", "-s", "read-only"] } }
  ```

  Codex reports tokens, not dollars, so its reviews carry no cost.

## The report

`loopkit report` shows a work item for its owner: whether it is done, what needs the owner, each done-when line and
the judgements that decide it, the iteration graph, the verification from the outcome down to each piece of evidence,
the evidence with who wrote it, the decisions, what went off course, and four numbers.

- `loopkit report`: the same as Markdown, in the terminal. `--summary` (`--pr` at the terminal): the first sections and
  the numbers, short enough for a PR body. `--json`: the view the page is drawn from.
- `loopkit report --html [<path>]` writes one page, by default `.loopkit/report.html` (git-ignored). Open it in a
  browser: it needs no network and loads nothing. The first screen answers "is it done, and what is left": the
  status, the time left (`ETA ~1h50m`, the status line's), every done-when line with its words, its state and the
  judge that decided it, and Needs you. Needs you is one plain line per item ("Approve outcome version 5"), a Copy
  button for the one command that answers it where one does (a record that cannot be read, a turn over the cost
  limit or a lost blueprint has none: its why explains it, and a lost blueprint's names the command), and the why when you open the item. Decided by agents lists what an
  agent decided, who and when, and a Copy button for the command that overturns it, with what that undoes. Below:
  where work is, the Timeline (where the time went, iterations on a time axis, with the cost), and Records in tabs (open findings,
  verification, evidence, decisions, off course, cost), each showing its first entries and "Show all". Select any line,
  entry or path to open its trace in a side panel: the judgements, the evidence, the commits. `#<path>` in the address
  opens that record, `#needs-you` or `#verification` that section. A long hash is shortened in the middle; hover it
  for the whole, and Copy copies the whole. It follows the system's light or dark setting (the switch at the top
  cycles auto, light and dark), fits a phone in one column, and prints with every card open.
- Text an agent or a person wrote (a title, a done-when line, a decision and its why, a name, a finding, an evidence
  address or note, the ask) is shown as theirs, never as loopkit's own words: dim and in quotes at the terminal (the status line's
  second line, the focused title alone, stays dim plain text), in a code span in the Markdown report, the brief and the summary (so nothing in it becomes a link,
  an image or markup in a PR body), and in quotes inside a sentence on the page. Control, bidi and other invisible
  characters are taken out of it everywhere, output piped to a program included (`--json` holds plain, cleaned strings,
  record text in a sentence in quotes).
  A command to run or copy never holds it.
- "Out of date" means what a judgement judged moved since, and it always says why: "out of date: the work changed
  since it was reviewed", "new work was added since it was reviewed", "evidence it reviewed is gone".
- The numbers say what they count: Time is the time itself, from the first record to done (or now). Cost is the
  number alone, to the cent: the model cost of the turns and reviews that count; a charge taken back is left out,
  and is listed under Decided by agents, never beside the number. Rework says how many rounds of findings were sent
  back and how many approaches were dropped (iterations closed not used).
- The Timeline shows where the time went, as blocks along the time axis and a total for each: working (records
  arriving with no gap over 30 minutes), blocked (in a longer gap: a refused close, a judge with no verdict, a blueprint
  not accepted, until resolved), waiting on you (in a longer gap and not blocked: a Needs you item until a person
  answers it) and idle (any other gap over 30 minutes). Each span goes to the first of these that holds, so work done
  while an approval is open counts as working: "working 15h20m · waiting on you 2h10m · blocked 40m · idle 10h". The md
  report says the same under Numbers.

### The page's tests

`bun test` draws the page in headless Chrome (skipped where Chrome is not installed) at 360, 390, 768, 1024, 1440 and
1920 wide, light and dark. It checks that nothing runs past the right edge, that a phone shows one column, and that
the first screen at 1440x900 holds the status, every done-when line, the time left and Needs you. It runs on fixtures
whose records the test writes itself, a worst case among them (15 long lines, five out of date, nine Needs you items),
so every run gives the same answer. The same check on your own work item is a manual look:
`LOOPKIT_LIVE_VISUAL=1 bun test test/adapters/report-page.test.ts`. It is left out of the suite because live records
change while an agent works, so a run can read them half written and fail for no fault in the page.

## The loop

1. `/loopkit:adopt` once per repo.
2. `/loopkit:intent <a sentence>`: the interview, then the intent file. It is
   the one session you give the work: it walks the data, asks the choices
   about people and their data, and records your grants (open PRs, merge, or
   ship in phases).
3. A spec or plan, when the design is open.
4. `/loopkit:write-goal`: baselines measured, master plan and progress file
   written, no blank left (the goal check, unavailable until iteration 2, printed `ok`).
5. `/goal <contents of the goal file>`. The run orchestrates on
   `orchestrator`, fans out up to `max_parallel` `implementer` subagents in
   their own worktrees, has each change reviewed by a `reviewer` subagent that
   did not write it, ships each plan as a PR stacked on the plan it needs,
   sends work back to the level that caused a failure,
   records each dispatch before it starts, and writes every state change to the progress file, so it can
   resume after compaction or a restart.
6. The run ends when the gates hold (merged or shipped, when granted), or
   when it hits a step only you can take: then it records it under "Waiting
   on", pushes and stops. Read
   "Waiting on" and "Rulings" in the progress file. No part is done without
   its complete evidence in its PR: tests and their output; screenshots
   (UI), curl request and response (service) or the command's run (CLI);
   success and failure signals for the rollout; simplify, self-review and
   the constitution cross-checked. Once the PR check exists again, it checks this for each PR.

Lessons from the owner's corrections across runs are built in: asks tracked
from the intent to the final message, choices about people and their data
asked at intake, times
stamped from the clock (the progress stamp), a time left on every open item, a
fuller UX walk, and an ending that cleans up and says what shipped.

Security is part of every changeset's proof: `security` is in the default
`assurance` (a secret scan, a dependency audit, static analysis), the Review
needs a `Security review:` line, and the PR check fails a body or evidence
file carrying anything shaped like a credential. The loop closes after the PRs too: a stack lander (not yet available) lands a stack in order
(retarget first, merge up, stop before a fix is lost), each Signal line
carries a threshold and a window to watch after the deploy, evidence is
written once and gathered rather than rebuilt, and every owner correction ends
as a kit change, or a lesson in the repo, shipped off main.

Work with no finished state, only a score to raise across many user tasks, takes `/loopkit:optimize` in place of
step 3: it discovers what the system offers and lacks, writes the cases, the scorer and the gates, measures the baseline, and hands the search to evo
(github.com/evo-hq/evo, installed only on the owner's word). Unattended, it runs as a goal through steps 4 to 6.
Each run ends as one PR with its evidence, or with a report that nothing valid was found. The parts that must be exact: `skills/optimize/contract.md`.

Rolling a loopkit change out to repos that adopted it: `skills/adopt/rollout.md`.

Models: the intent says which orchestrator the work needs ("This is best
handled by Fable 5.2, because ..." or Opus 5.5), and the master plan names a
model per step (haiku, sonnet or opus), from `write-goal/models.md`.

What changed in each version, and how to upgrade: [`CHANGELOG.md`](CHANGELOG.md).

## Customizing

- Per repo: edit the repo's loopkit settings file (models, reviewer, subagent count, runner,
  rules the checker must see in every goal) or `.claude/loopkit/goal.md`.
- `.claude/loopkit/master.md` or `progress.md` in a repo replace this kit's
  templates for that repo.
- For everyone: edit the templates in `skills/write-goal/templates/` and the
  core clauses in `skills/adopt/CONSTITUTION.md`.
- The kit stays generic: no domain or product concepts (one domain's nouns, a
  particular stack). What is specific to one system lives in that
  system's repo, in its adoption.

From this repo, `bun run check` typechecks and tests the package; CI runs it on every PR and push to main, and gitleaks over each PR's commits and each push to main.

The intent skill credits Matt Pocock's `grilling` and Switch Dimension's
`molten-validate`, both MIT.
