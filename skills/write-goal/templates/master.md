# {{TITLE}}: master plan

Written {{NOW}} UTC. Kit: {{KIT}}. Ends at: {{ENDS_AT}}. Spec: {{FILL: the spec, the decision doc, or the owner's words}}.
Level: {{LEVEL}}. Parent: {{PARENT}}.
State lives in [{{DATE}}-{{SLUG}}-progress.md]({{DATE}}-{{SLUG}}-progress.md); the goal text is
[{{DATE}}-{{SLUG}}-goal.md]({{DATE}}-{{SLUG}}-goal.md). Baselines below were read at the time above. A fact not read from its
source is marked `(unconfirmed)`, and a step reads it before anything depends on it.

Issue: {{FILL: the parent issue this goal tracks, as ABC-12: <title> (#42: <title> for GitHub Issues)}}

## Asks

Everything the owner asked for, in their words, numbered, each mapped to the use cases that prove it. An ask stated in chat goes
here the same turn. An ask is built and proven, or dropped by the owner by name and date; never parked.

| Ask | The owner's words | Proven by |
| --- | --- | --- |
| A1 | {{FILL: the ask, quoted}} | UC1 |

## Use cases

What a person or system can do when the goal is done, failure cases included. They are the spine of the evidence: every step
names the use cases it proves, and every changeset's evidence is told by them.

| UC | Who does what, and what they end up with | Surface (ui, service, cli) |
| --- | --- | --- |
| UC1 | {{FILL: who does what, and what they end up with}} | {{FILL: ui, service or cli}} |

## Models

Orchestrator: {{FILL: Opus 5.5 or Fable 5.2}}, because {{FILL: the reason, from write-goal's models.md}}. Each step below names its
subagent's model (haiku, sonnet, opus or fable) and why; a step that writes code is on sonnet, or haiku when mechanical, and
opus or fable only for R2 and design. Reviewers run on at least the model of what they review.

## Order

| # | Plan | Delivers | Deletes | Touches |
| --- | --- | --- | --- | --- |
| 1 | {{FILL: name; a long plan may live in its own file, linked from its Plan N section}} | {{FILL: what ships}} | {{FILL: what goes, or "nothing"}} | {{FILL: apps, packages or services}} |

Each step lands as the smallest unit main can hold (the delivery ladder), and says so in its `Lands:` line: its own PR to main (landing 1, `Lands: main`, the default); else a merge set landed together (landing 2, `Lands: set <name>: <reason>`); else one plan PR (landing 3, `Lands: plan PR: <reason>`). Each step is a piece of 1h or less, at most 4h, each plan at most 16h, each shipped as it finishes (write-goal, Size). `Lands:` says what unit the step joins; beside it, `PR: own` says the step's PR is cut off main, or `After: Plan N step M` says it needs that step first (a step that says `Lands: set` or `Lands: plan PR` and builds on the step before it writes `After:`, not `PR: own`; a step may name its `Branch: <name>`; a branch holding another open step's unmerged commits needs the `After:`). A set or a plan PR is stacked on the plan it needs; plans that need nothing from each other share a base and run side by side. {{FILL: which plan each one needs, or "Each needs the one before."}}

## Decisions, answered

An unanswered decision stops the run. An answer longer than a row is a decision doc, linked here.

| Decision | Answer the run uses |
| --- | --- |
| {{FILL: decision, including each choice found by walking each use case's data through change, sharing, removal and failure}} | {{FILL: answer, and whose it is}} |

## Plan 1: {{FILL: name}}

**Measured facts (each with its source and when it was read, from `date -u`)**

- {{FILL: what runs now and the rollback target (release, revision or commit), when the goal deploys}}
- {{FILL: every number a gate compares against, with its source and window}}

**Steps**

1. {{FILL: step, with the exact command}} Proves UC1. Model: {{FILL: haiku, sonnet, opus or fable (opus or fable only for R2 and design; sonnet builds, haiku for mechanical work), and why}}. Estimate: {{FILL: 1h or less, at most 4h}}. Risk: {{FILL: R0, R1 or R2}} because {{FILL: the reason}}. PR: own. Lands: main.

**Gates**

- **G1 {{FILL: name}}.** {{FILL: threshold}} within {{FILL: window, e.g. "10 min of the deploy completing" or "the last code commit"}}. Baseline: {{FILL: the number, and when it was read}}. Source: {{FILL: the command, dashboard, log or API that reads it}}.

**Failures.** {{FILL: what each likely red means and what the run does about it}}

**Coverage.** {{FILL: the tests that pin the change, or why existing suites cover it}}

**Rollback.** {{FILL: the exact command and target, migrations, data written, any one-way door; or "Revert the PR" when nothing deploys}}

**Human steps.** {{FILL: each one and what it unblocks, or "None expected."}}
