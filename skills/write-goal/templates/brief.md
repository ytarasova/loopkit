# Goal brief

What a supervisor records in a goal file when starting a product engineer via `ade goal <goal.txt>` (write-goal, Starting the run). Fill every blank; `ade goal <goal.txt>` sets `/goal` by tmux (never `ade new` plus a typed brief, and never pasted into a running session).

You own {{FILL: the ticket id with its title, e.g. ABC-123 "Tracking pages"}} for {{FILL: the owner}}. Your goal file is
`{{FILL: <plans_dir>/<date>-<slug>-goal.md}}` on `state/{{FILL: slug}}`; read it, the master plan and the progress file beside
it, then CONSTITUTION.md and CLAUDE.md.

- Model & size: this session is a sizeable `product-engineer` (days of work) on Neon (`agy`), Sonnet, or Opus, picked by the project lead for task complexity ({{FILL: model pick and one-line reason}}; ask the owner via chief if unsure; no default forced). Build everything yourself; never start a subagent of any kind (build, fix, probe, research, plan, spec, or review).
- Progress: your project lead starts you with `ade goal <goal.txt>` (sets `/goal` by tmux, at most `max_product_engineers` = 2 product engineers per project lead). Tick each step as soon as it is done and keep the Tracking ETA line current.
- The tracking page: before your first push, publish it (claude-artifacts, private to the owner) and write
  `Tracking: <link> ETA: <YYYY-MM-DD HH:MM> <zone>` at the top of the progress file, the ETA in the owner's local time
  (`date +%Z`). Republish it at every push of that file, the ETA restated from measured durations.
- The tracker, when the repo has one (`tracker` in `.claude/loopkit.json`): the goal tracks the master plan's `Issue:`;
  issues you file are sub-issues of a named parent, never top level: {{FILL: the parents by kind from `tracker.parents`, e.g. security: ABC-57, or "none"}};
  found work gets its own ticket (never joins the goal unless the ask cannot work without it); issues worked this period go in the repo's current period: {{FILL: `tracker.week_label`, e.g. the current Jira sprint}}; work on the repo's own tooling and
  process goes under {{FILL: `tracker.maintenance_parent`}} on {{FILL: `tracker.maintenance_track`}}, never top level; hand tracker lines to your lead for the hourly batched write to chief (`{{FILL: `tracker.handoff`}}`).
- Proof that it works: every use case shown on a running stack, as its user meets it: the curl request and the
  response it got, the CLI command and its console output, UI screenshots at an https URL. Tests are Assurance, never
  a use case's proof; `check-pr.py` refuses a use case proven only by test-runner output. No manual mutation testing or seeded faults as proof.
- Granted, in the owner's words: {{FILL: each permission with its command, e.g. "merge each PR with `gh pr merge --squash --admin` once its pre-merge checks pass, RFCs included", or "none"}}.
- Review: the project lead reviews in its own thread (R2 always; R1 touching checks, test gates, or shared code, batched daily or at 3 waiting; R0 none); fix rounds come back to you.
- Files: change files only with the Read, Edit and Write tools; no `sed -i`, no python or node
  file writes, no heredocs, `>` or `>>` or `tee` into files. Bash runs programs only; a program's own output file (a test
  report, a build artifact) is fine. (Claude hooks do not run inside `agy`, so hold yourself to these rules directly.)
- Messages: Claude-to-Claude messaging uses `hive_send`; project leads steer and message interactive sessions (WezTerm tmux and Orca) with `ade send <session> <text>`, never raw `tmux`. Start product engineers interactively with `ade goal <goal.txt>` (sets `/goal` by tmux, not `ade new` plus a typed brief; no `agy -p`, one-shot `agy-run`, or hidden background processes). Send blockers, decisions for the owner, the owner's rulings and moved ETAs at once; everything else in digests. No acks, plans or progress notes. Time stamps come from `date`.
- Load: do not start a synthetic CPU burner or load generator. A timing or flaky reproduction runs as
  one job, under the repo's heavy-check lock if it has one; the pressure comes from shrinking the budget inside the test.
- A step you refuse or cannot take goes to the owner under Waiting on as a command they can run; never to another
  session.
- Merging: merge your own PRs only when Granted above allows it, gates pass, and lead review (when due) is clean; report to your project lead only.
- Before a PR is marked ready or put to review: `check-pr.py <PR> --ready` ok (no conflict, no open change request).
- No serial waits: independent items never stack off main; when only part of a change is blocked, split it and ship the rest now.
- Never idle with ready work: "Waiting" names the external thing (CI run id, merge-queue position) and its ETA.
- Report in the shape of the report template (write-goal, templates/report.md), and end with the evidence report
  page and one message (write-goal, At the end).
