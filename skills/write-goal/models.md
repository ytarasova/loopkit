# Which model runs what

One orchestrator for the whole goal, and a model per step, each chosen for the work and written down with its reason. Say the
choice to the owner when it is made: "This is best handled by Opus 5.5, because ...", at the end of the intent and again at
the top of the master plan. The owner overrules it in one word; nobody has to ask.

The owner allows opus, sonnet and haiku only: no other model runs the orchestrator or any step (the dispatch guard refuses it).

Prices are per million tokens, input and output, from the Claude API docs: Opus 5.5 $4 / $20, Sonnet 5.5
$2 / $10. Read current prices and model names from the docs before quoting them; do not quote these from memory.

## The orchestrator: Opus 5.5

Opus 5.5 is the orchestrator: long-running agentic coding and knowledge work. When the work is long-horizon, open across
modules, deploys to production, or an Opus run on it already stalled, say so in the intent and split the goal into plans
the orchestrator can hold, or write the design down first; do not reach for another model.

## A model per step

The master plan writes `Model: <haiku | sonnet | opus>` on every step, with its reason in a few words. The orchestrator
dispatches each subagent on that model. Code-writing subagents (implement, fix, port, write tests) run on sonnet, or haiku
for mechanical work. Opus is for orchestration, the design written before a build, the diagnosis of a failed gate,
and reviews; the orchestrator session writes no code itself, review fixes included. `check-goal.py` fails a step on opus
(from kit 0.14.5) unless its title starts with design, review, diagnose or orchestrate (after fresh-context, whole-*,
final, ux or security) and the whole step before its `Model:` names no second build verb; a design word later in the line does not exempt it.

| Model | For | Not for |
| --- | --- | --- |
| haiku | Mechanical work with an output a script can check: a rename across files, a grep sweep, an inventory, collecting command output, rendering CLI pictures, running the checkers | Anything that decides, designs or reviews |
| sonnet | Every build: a function and its tests, a screen from a design, a fix, a port, a cross-module change once its design is written, docs, an evidence walkthrough, most correctness reviews | Open design, a failure nobody understands yet |
| opus | Design written before a build (concurrency, data integrity, a migration, a cross-module change), a failed gate's diagnosis, a whole-branch review, the UX review, the security review, a review of a high-risk path | Writing the code: a build is never on opus |

A step that seems to need more than opus is a step the plan has not split or specified yet; split it, or write the design
down first.

## Reviewers and escalation

- A reviewer runs on at least the implementer's model, and on opus for a high-risk path (auth, data, money, migrations,
  concurrency) and for the UX review.
- A build step whose review fails twice, or whose gate still fails after one fix, goes back to its design (written on opus),
  then is rebuilt on sonnet, never up to opus, recorded as a `Ruling:` with its cost. A haiku step that fails moves to sonnet.
- A step the plan put on a larger model than it needed is a finding in the plan's review; the next plan sizes it down.
