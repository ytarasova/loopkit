# Which model runs what

One project lead model for the whole goal, and a model per step, each chosen for the work and written down with its reason. Say the
choice to the owner when it is made: "This is best handled by Fable 5.2, because ...", at the end of the intent and again at
the top of the master plan. The owner overrules it in one word; nobody has to ask.

Prices are per million tokens, input and output, from the Claude API docs: Fable 5.2 $8 / $40, Opus 5.5 $4 / $20, Sonnet 5.5
$2 / $10. Read current prices and model names from the docs before quoting them; do not quote these from memory.

## The project lead: Opus 5.5 or Fable 5.2

The plan's `Lead:` (or legacy `Orchestrator:`) is the model for the goal's design decisions. The sessions themselves are started explicitly: `chief` (`L0`) on Opus, `project lead` (`lead` / `L2`) on Sonnet, and one `product engineer` (`product-engineer`) per goal set with `/goal` via `ade goal <goal.txt>` on Neon (`agy`), Sonnet, or Opus chosen by complexity (no subagents).

Opus 5.5 is the default: long-running agentic coding and knowledge work. Fable 5.2 is the most capable model, for demanding
reasoning and long-horizon agentic work, at twice Opus's price. The docs' own advice: start on Opus, move to Fable when Opus at
higher effort still falls short.

Recommend **Fable 5.2** when any of these holds, and name which:

- the run is long-horizon: several plans, or more than a day unattended, with rulings that build on each other;
- the design is open across modules, and a wrong ruling costs more than the run (a data model, an API contract, a migration);
- the goal deploys to production, moves data, or touches auth or security, so a wrong call is hard to take back;
- an Opus run on this work already stalled, missed its gates, or made rulings the owner reversed.

Otherwise recommend **Opus 5.5**: the plans are clear, the steps are well specified, and the gates are mechanical.
An L3 goal session may run on **Sonnet 5.5** (`new-goal.py --lead-model "Sonnet 5.5"`): it plans and reports.

## A model per step

The master plan writes `Model: <haiku | sonnet | opus>` on every step, with its reason in a few words. There is one product engineer per goal (started via `ade goal <goal.txt>`), building everything itself with no subagents; the project lead reviews in its own thread. Code-building steps run on Neon (`agy`), Sonnet, or Opus as picked by the project lead; Opus or Fable handles intake, goal drafting, design decisions, and R2 review (with project lead review in its own thread); the project lead session writes no code itself. `check-goal.py` fails a step on opus or
fable (from kit 0.14.5) unless its title starts with design, review, diagnose, orchestrate or lead (after fresh-context, whole-*,
final, ux or security) and the whole step before its `Model:` names no second build verb; a design word later in the line does not exempt it.

| Model | For | Not for |
| --- | --- | --- |
| haiku | Mechanical work with an output a script can check: a rename across files, a grep sweep, an inventory, collecting command output, rendering CLI pictures, running the checkers | Anything that decides, designs or reviews |
| sonnet | Every build: a function and its tests, a screen from a design, a fix, a port, a cross-module change once its design is written, docs, an evidence walkthrough, most correctness reviews | Open design, a failure nobody understands yet |
| opus | Intake, goal drafting, design written before a build (concurrency, data integrity, a migration, a cross-module change), a failed gate's diagnosis, an R2 review (or gemini-4-neon-xhigh; security and high-risk path reviews included) | Writing the code: a build is never on opus |

Fable is for design decisions. A step that needs it is a step the plan has not split or specified yet; split it, or write
the design down first.

A step's `Model:` line may also name one of exactly five gemini models, as a whole token (`check-goal.py` refuses any other
gemini name or level, and `gemini-cli`):

| Gemini model | Role |
| --- | --- |
| `gemini-pro-orchestrator-neon` | the project lead |
| `gemini-4-neon-high`, `gemini-4-hydrogen-high` | builds, for simple tasks |
| `gemini-4-neon-xhigh` | reviews, R2 included |
| `gemini-4-hydrogen-low` | probes |

## Reviewers and escalation

- A reviewer runs on at least the implementer's model, and on opus, fable or gemini-4-neon-xhigh for R2, a high-risk path (auth, data, money,
  migrations, concurrency) included.
- A build step whose review fails twice, or whose gate still fails after one fix, goes back to its design (written on opus),
  then is rebuilt on sonnet, never up to opus, recorded as a `Ruling:` with its cost. A haiku step that fails moves to sonnet.
- A step the plan put on a larger model than it needed is a finding in the plan's review; the next plan sizes it down.
