# Which model runs what

One orchestrator for the whole goal, and a model per step, each chosen for the work and written down with its reason. Say the
choice to the owner when it is made: "This is best handled by Fable 5.2, because ...", at the end of the intent and again at
the top of the master plan. The owner overrules it in one word; nobody has to ask.

Prices are per million tokens, input and output, from the Claude API docs: Fable 5.2 $8 / $40, Opus 5.5 $4 / $20, Sonnet 5.5
$2 / $10. Read current prices and model names from the docs before quoting them; do not quote these from memory.

## The orchestrator: Opus 5.5 or Fable 5.2

Opus 5.5 is the default: long-running agentic coding and knowledge work. Fable 5.2 is the most capable model, for demanding
reasoning and long-horizon agentic work, at twice Opus's price. The docs' own advice: start on Opus, move to Fable when Opus at
higher effort still falls short.

Recommend **Fable 5.2** when any of these holds, and name which:

- the run is long-horizon: several plans, or more than a day unattended, with rulings that build on each other;
- the design is open across modules, and a wrong ruling costs more than the run (a data model, an API contract, a migration);
- the goal deploys to production, moves data, or touches auth or security, so a wrong call is hard to take back;
- an Opus run on this work already stalled, missed its gates, or made rulings the owner reversed.

Otherwise recommend **Opus 5.5**: the plans are clear, the steps are well specified, and the gates are mechanical.

## A model per step

The master plan writes `Model: <haiku | sonnet | opus | agy>` on every step, with its reason in a few words. The orchestrator
starts each step on that model. Build steps (implement, fix, port, write tests) run on the repo's builder (`builder` in
`.claude/loopkit.json`: a sonnet subagent by default, haiku when the step is mechanical, or agy; see [`subagents.md`](subagents.md#an-agy-builder)). Opus or fable is for orchestration, the design written before a build, the diagnosis of a failed gate,
and reviews; the orchestrator session writes no code itself, review fixes included. `check-goal.py` fails a step on opus or
fable (from kit 0.14.5) unless its title starts with design, review, diagnose or orchestrate (after fresh-context, whole-*,
final, ux or security) and the whole step before its `Model:` names no second build verb; a design word later in the line does not exempt it.

| Model | For | Not for |
| --- | --- | --- |
| haiku | Mechanical work with an output a script can check: a rename across files, a grep sweep, an inventory, collecting command output, rendering CLI pictures, running the checkers | Anything that decides, designs or reviews |
| sonnet | Builds when `builder` is `"sonnet"` (the default, or as fallback): a function and its tests, a screen from a design, a fix, a port, a cross-module change once its design is written, docs, an evidence walkthrough, most correctness reviews | Open design, a failure nobody understands yet |
| agy | Build steps (implement, fix, port, write tests) when `builder` in `.claude/loopkit.json` is `"agy"` ([`subagents.md`](subagents.md#an-agy-builder)) | Design, review, diagnosis, orchestration; any step when `builder` is `"sonnet"` |
| opus | Design written before a build (concurrency, data integrity, a migration, a cross-module change), a failed gate's diagnosis, a whole-branch review, the UX review, the security review, a review of a high-risk path | Writing the code: a build is never on opus |

Fable is for the orchestrator. A step that needs it is a step the plan has not split or specified yet; split it, or write
the design down first.

## Reviewers and escalation

- A reviewer runs on at least the implementer's model, and on opus for a high-risk path (auth, data, money, migrations,
  concurrency) and for the UX review.
- A build step whose review fails twice, or whose gate still fails after one fix, goes back to its design (written on opus),
  then is rebuilt by the repo's builder (`builder` in `.claude/loopkit.json`: a sonnet subagent by default, haiku when the step is mechanical, or agy), never up to opus, recorded as a `Ruling:` with its cost. A haiku step that fails moves to the repo's builder.
- A step the plan put on a larger model than it needed is a finding in the plan's review; the next plan sizes it down.
