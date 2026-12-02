# loopkit iteration 1: design

2026-12-01. Supersedes `2026-11-30-first-slice-design.md`.

> loopkit runs agents over long time horizons on complex engineering tasks that deliver the expected outcomes with a high probability of success, and verifiable, fully traceable results, with minimal human involvement.

## What iteration 1 is

The thinnest loopkit the owner can use on loopkit's own repo, end to end, in days, and the one the rest of its own build runs on: the work item is created as soon as the commands exist, and every later task is an iteration of it. It builds what the purpose needs first: an expected outcome, iterations linked into a graph, verification by a mix of judgements composed bottom up and walked top down, a resume brief, and a live report. It is built as one TypeScript library that the Claude Code mod runs directly and the CLI is a build of.

Not in it: tamper protection, a hash chain, sync between machines, the orchestrator's plan record, edit-time checks, comments on the report, CI, MCP, risk tiers, stages, provers, pytest or any second check tool, a module contract beyond a floor row.

## The five things, as built here

1. **Work item.** An ask and done-when lines, approved once by the owner. Lines can be added, reworded or removed later; every change is a record with a reason. A removal or a reword needs a recorded decision, because loopkit cannot tell a tightening from a weakening, and a reworded line loses any "delivered" it earned under the old text. Starting a work item opens its root iteration: the work item is the root of the graph.
2. **Iteration.** One small, full piece of work by an agent or a person. It names its parents (what it is part of or builds on) and, when it is an alternative, the iteration it is an alternative to. It is closed as `done` or `not-used`, with a reason. A `not-used` iteration stays in the trace and counts for nothing.
3. **Verification.** Evidence (any artifact at a version, named by content hash) plus judgements. Three judges in iteration 1: a deterministic check (bun test), a structured model review, a recorded person's review. All write one record shape. A check judges the whole working state, so a source edit after a clean run makes it stale. Closing an iteration as done runs the checks and the model review first and refuses on anything but clean, so the model review runs whenever an iteration finishes. Verification composes bottom up; an iteration with used children needs its own judgement after they close (the join), and the root is one, so the work item as a whole is always judged again. Done is derived per done-when line: the latest judgement on a line decides, and a person's outranks a model's. A passing check gates its iteration; it does not deliver a line (decided). `loopkit trace` walks it top down.
4. **Modules.** Iteration 1 has the floor only, and a module is a floor row: `name`, `tool`, `run`, `when`, listed in `.loopkit/config.json`. A check runs only when a changed path matches `when`. Each check judgement records the floor's hash; a floor changed with no recorded decision shows under "Needs you".
5. **Records, brief, report.** Records are JSON lines in `refs/loopkit/items/<item>`, linked by id, only ever added. Each worktree keeps its own focus; the records are shared. In iteration 1 the records stay in the local clone unless the owner says to push them with the PR (open question). `loopkit brief` rebuilds the state for a fresh agent. `loopkit report` shows outcome status first, as terminal Markdown, one self-contained page, or a PR summary, with four numbers: outcomes delivered, rework, time, cost.

## Shape

Hexagonal. `src/core/` holds the concepts and has no input or output of its own. It reaches the world through five ports: `Store`, `Artifacts` (capture, hash and read any artifact; the floor config; write the report page), `Proc` (run a program), `Model`, and a clock. The core never names git: every git command is in an adapter, and one test checks it. Adapters in iteration 1:

| Side | Adapter |
|---|---|
| Driving | CLI (`src/cli.ts`); Claude Code mod (`mod/hooks/loopkit.ts`) |
| Driven | git refs store; git artifacts; the bun test reader; one model through the agent CLI; Git AI notes |

Every driven adapter works through `Proc` alone, so the same bundle runs under Bun (the CLI) and inside the mod (where `Proc` is the mod API's process call). The mod may import only files in its own folder, so the build writes the bundle to `mod/hooks/core.js`.

## Rules that keep results honest

- A judgement is recorded by loopkit from what a judge returned. An agent's own statement that work is good is not a judgement.
- A judgement names the evidence it read, by hash. A check's evidence is the whole working state.
- If the artifact's hash changes while its iteration is open, the judgement is stale. An iteration closes on a version; later changes belong to the next iteration and to the join above it, so a file touched twice does not leave the first iteration stale for good.
- An agent is never recorded as a person. From a shell the actor is a person only at a terminal with no agent marker in the environment; in the mod, only when the owner typed the command.
- Missing, empty, timed-out or unparseable is `unchecked`, never `clean`.
- A judgement says if it was taken on uncommitted changes.
- Records are only ever added.

## Provenance

Git AI is installed on the machine in this iteration so notes accrue from the first commit. When a commit is captured as evidence, the record links the Git AI note for that commit, or says `unchecked` when there is none. The why (ask, done-when lines, decisions) is already in loopkit's records, linked to the same iteration. Per-line tables come later.

The owner's ask and decisions are recorded in full. Raw session transcripts stay on the machine.

## The human's part

Approve the outcome once, from their own terminal or their own typed `/loopkit` command. Review where they choose (`loopkit review --person`); their review outranks a model's on the version they looked at. Everything else continues; findings go back to the agent at turn end. Identical findings are sent once, and again only after a check run that found none; the same failure three runs in a row also shows under "Off course" in the report.

## How we know it works

Planted cases, each a named test (see the plan):

| # | Case | Expected |
|---|---|---|
| P1 | A failing test at turn end | Findings go back to the agent; fixed, the iteration is clean |
| P2 | A run that collects zero tests | Unchecked, never clean |
| P3 | A done-when line nobody judged | Not yet; the work item is not done |
| P4 | An artifact edited after a clean judgement | Stale |
| P5 | A judgement taken with uncommitted changes | The record says so |
| P6 | The session ends; a new process with no memory asks for the brief | The ask, each line's status, open findings, decisions and what was closed are all there |
| P7 | Two alternative iterations; one chosen | The decision and its reason are recorded; the other is closed not-used, stays in the trace, does not block done |
| P8 | A non-code work item (a spec document) | Done through a model review and a person's review; no commit, no test |
| P9 | Done-when coverage | A model review marks a line contradicted and names work no line asked for; both show under "Off course" |
| P10 | A join: two children clean, the combined result fails | The parent is not clean; the work item is not done |
| P11 | A done-when line removed with no decision | Refused; with a decision, recorded and shown in the report |
| P12 | `loopkit trace` | Walks outcome, line, iteration, judgement, evidence, commit, Git AI note |
| P13 | The same check from a plain terminal, mod off | The same judgement |
| P14 | A commit with no Git AI note | Provenance unchecked, never "a person" |
| P15 | An agent's own shell runs `item approve` | Refused; the actor is an agent |
| P16 | A source file edited after a clean check | That check is stale |
| P17 | Every part closed clean, the work item itself not judged again | Not done until its own join is judged |
| P18 | A line reworded, or a floor row removed | The reword needs a decision and the line loses its earlier "delivered"; the floor change shows under "Needs you" |
| P19 | Two worktrees | Each keeps its own focus; both see the same records |

Live, on loopkit's own repo: iteration 1 is itself a loopkit work item, created and approved at the end of Task 3. Tasks 4 to 12 each run as an iteration of it, each new session from Task 9 starts from `loopkit brief`, the mod is used from Task 11, and the last PR carries the report those records produce.

## Open questions for the owner

1. Push `refs/loopkit/*` to the remote with the PR in iteration 1? Decided: yes.
2. Rename the design doc? Decided: yes, "loopkit: design".
3. Can a passing deterministic check alone deliver a done-when line? Until answered (decided): no; a check gates its iteration, and a model or a person judgement delivers the line.

## Open, with the fallback already chosen

- If the mod cannot run the bundled library (the spike in Task 0), the mod calls the CLI instead. Same library, same records.
- If a hook cannot wait for a test run, the mod starts `loopkit turn-end` detached and picks the result up at the next event.
- If git cannot keep a focus per worktree, there is one focus per repo and a command refuses without `--iter` when more than one iteration is open.
- If the mod cannot tell the owner's typed command from the agent's, `/loopkit` is recorded as the agent and the owner approves from a plain terminal.
