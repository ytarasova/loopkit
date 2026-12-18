# {{TITLE}}: progress

Tracking: {{FILL: the tracking page's link (claude-artifacts, private to its owner), published before the first push}} ETA: {{FILL: the run's finish from measured durations, in the owner's local time and its zone as date +%Z prints it: YYYY-MM-DD HH:MM EST}}

Where the run is. The master plan holds the facts, this file holds the state, and the goal text carries neither. Updated at
every state change, then committed and pushed, and the tracking page above republished from it (write-goal, The tracking page).

**Now ({{NOW}} UTC):** the master plan, this file and the goal are written; no step has started.

Times in this file come from the clock, never typed: `python3 <write-goal>/scripts/progress.py {{SLUG}} now "<text>"` rewrites
this line, `log "<text>"` adds a Log line, `approve "<their words>"` records the owner's words on the master plan when they give them (the run does not wait for them), and
`view` stamps the live view's update (when the repo has one), and `watch` stamps each watch pass. `dispatch <plan>.<step> [--runner <name>] [--model <id>]` stamps the Log
when a step is dispatched, and `report finish <n> --step <plan>.<step> "<text>"` then ends the finish line with the step's `level R<n>, target <t>m, actual <a>m` (and its runner and model when stamped).

## Waiting on {{OWNER}}

Human steps hit and open questions, most blocking first. One line each: what it is and where it came from, in one
sentence; the run's recommendation; what happens until {{OWNER}} answers. A step the run refuses or cannot take is a
command {{OWNER}} can run, never handed to another session. Before adding a line, read {{OWNER}}'s answers in the
session, mail and Slack: one already answered is acted on, never asked twice.

- Nothing yet.

## In flight

Written before it starts, removed when it lands: each dispatched implementer and each step unsafe to run twice (a deploy, a
migration). One line each: what, branch, worktree, command, its model, and the time left ("40m").

- Nothing.

## What is left

Every step still to come, in order, including the ones after the last task (reviews, lanes, PRs, the report). Each with the
time left, read again at every state change. Each open plan has its own ETA line (one per plan) above the table, from measured durations in the owner's
local time and its zone as date +%Z prints it, restated at every state change; a finished plan needs none.

- Plan 1 ETA: {{FILL: the plan's finish from measured durations, in the owner's local time and its zone as date +%Z prints it: YYYY-MM-DD HH:MM EST}}

| Step | Waits on | Time left |
| --- | --- | --- |
| {{FILL: the first step}} | nothing | {{FILL: e.g. 2h 30m}} |

## Steps

A step is ticked only with its evidence file, `{{PLANS_DIR}}/{{DATE}}-{{SLUG}}-evidence/<plan>.<step>.md`, named on its line in
parentheses and passing `check-pr.py`, with the landing it used (`landed: main`, `landed: set <name>` or `landed: plan PR`): `- [x] Plan 1 step 1: what, landed: main ({{PLANS_DIR}}/{{DATE}}-{{SLUG}}-evidence/1.1.md)`. A step closes only with its evidence file's `Live: <sha>` (what it was deployed as; a kit's merge commit on main) and `Signal reading: <number over its window>` (`check-pr.py --closed`); a step waiting on its signal stays open and holds no other step. A landing other than the plan's `Lands:` has a `Ruling: Plan N step M ...` line below, and only ever moves down the ladder. Once every
box is ticked, `{{PLANS_DIR}}/{{DATE}}-{{SLUG}}-evidence/goal.md` gathers every use case's proof, carried forward where its code is unchanged and taken again where it changed, with the goal's release notes and user guide.

- [x] Baselines read (when: the Log)
- [ ] Plan 1 step 1: {{FILL: what}}
- [ ] G1 {{FILL: name}}

## Owner corrections

Every correction {{OWNER}} gives during the run, in their words, and the kit change that encodes it so it is never given
twice (constitution {{CLAUSE:owner_correction}}): a commit or PR off main, never on a plan branch, shipped the turn it is given. One any repo
would hit reads "general: <commit or PR>", for a kit session to carry to loopkit.

| When | Their words | Kit change |
| --- | --- | --- |

## Reports

Every report this session sends its parent, one line each, newest last, written only by
`python3 <write-goal>/scripts/progress.py {{SLUG}} report <kind> [<n>] "<text>"`: kind is `blocker`, `decision`, `finish`,
`live` or `signal`; `finish`, `live` and `signal` name the merge number `<n>`, and `live` and `signal` take
`--none "<reason>"` in place of the text when nothing deploys or no signal exists. The line is stamped from the clock;
sending the report to the parent is SendMessage, a separate step.

## Rulings

Decisions the run made alone: `Ruling: <what>; <why>; <cost if wrong>`.

- None yet.

## Log

Newest last, one line per state change, each with its UTC time.

- {{NOW}} UTC: plan written; {{FILL: the baselines in one line}}.
