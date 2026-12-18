# Goal brief

What a supervisor sends to start a goal session (write-goal, Starting the run). Fill every blank, then send it as the
session's first argument, never typed into a running session. The line that starts the goal is
`/goal <the goal text>` as that first argument, or a short pointer goal naming the goal file and carrying its `Done means:` line.

You own {{FILL: the ticket id with its title, e.g. ABC-123 "Tracking pages"}} for {{FILL: the owner}}. Your goal file is
`{{FILL: <plans_dir>/<date>-<slug>-goal.md}}` on `state/{{FILL: slug}}`; read it, the master plan and the progress file beside
it, then CONSTITUTION.md and CLAUDE.md.

- Model: this session is an L3 on Sonnet, started with `--model sonnet`, never the default model. Opus is only for design
  decisions, by subagent.
- Progress: your L2 (or L1 where the repo has none) starts you with `ade new --progress <your progress file>` (needs an
  ade version that has the flag). Tick each step as soon as it is done and keep the Tracking ETA line current.
- The tracking page: before your first push, publish it (claude-artifacts, private to the owner) and write
  `Tracking: <link> ETA: <YYYY-MM-DD HH:MM> <zone>` at the top of the progress file, the ETA in the owner's local time
  (`date +%Z`). Republish it at every push of that file, the ETA restated from measured durations.
- The tracker, when the repo has one (`tracker` in `.claude/loopkit.json`): the goal tracks the master plan's `Issue:`;
  issues you file are sub-issues of a named parent, never top level: {{FILL: the parents by kind from `tracker.parents`, e.g. security: ABC-57, or "none"}};
  found work gets its own ticket (never joins the goal unless the ask cannot work without it); issues worked this period go in the repo's current period: {{FILL: `tracker.week_label`, e.g. the current Jira sprint}}; work on the repo's own tooling and
  process goes under {{FILL: `tracker.maintenance_parent`}} on {{FILL: `tracker.maintenance_track`}}, never top level, and so do dev-loop, local-test-versus-CI and delivery-wait issues (each may carry a related link to the goal that owns the theme, never sit under it); a tracker write goes to the chief of staff with SendMessage, straight or through your L2; {{FILL: `tracker.handoff`}} is how the chief of staff makes it.
- Proof that it works: every use case shown on a running stack, as its user meets it: the curl request and the
  response it got, the CLI command and its console output, UI screenshots at an https URL. Tests are Assurance, never
  a use case's proof; `check-pr.py` refuses a use case proven only by test-runner output.
- Granted, in the owner's words: {{FILL: each permission with its command, e.g. "merge each PR with `gh pr merge --squash --admin` once its pre-merge checks pass, RFCs included", or "none"}}.
- Subagents: Opus only for intake, goal drafting and design (R2 review: opus, fable or gemini-4-neon-xhigh); your own thread stays Claude, and never fork to
  build. Workers (build, non-R2 review, probe) run on `agy` through `/loopkit:agy` (not the `Agent` tool), with a fallback to Claude Code Sonnet on 429, in a repo whose `.claude/loopkit.json` `subagents` setting is `"agy"`; otherwise Claude Code Sonnet (the public default is `"claude"`; Haiku when mechanical). In an `"agy"` repo, `agy` runs at the level for their role: `build` (default
  `gemini-pro-orchestrator-neon`, or the repo's `subagent_models.build` setting selected with `--risk R0|R1|R2`; `agy`
  routes Neon for planning and review and Hydrogen for edits and tests), `review` (`gemini-4-neon-xhigh`, every review
  but R2's, the UX review included), and `probe` (`gemini-4-hydrogen-low`, read-only lookups and counts). Every `agy`
  call passes `--model`, never `agy`'s default model. Always start `agy` through `agy-run`, never a direct `agy` call.
- Workers: each stops every background server it started, by pid, before its final report. You start long-lived stacks
  and port-forwards yourself, detached, never inside a subagent. At each sweep stop a worker with no tool call for 10
  minutes and read its result from its files (`agy-run` has only a wall-clock timeout, `--timeout`, default 1800s, and no idle watchdog).
- Files: you and every subagent you start change files only with the Read, Edit and Write tools; no `sed -i`, no python or node
  file writes, no heredocs, `>` or `>>` or `tee` into files. Bash runs programs only; a program's own output file (a test
  report, a build artifact) is fine. Put this rule in every subagent prompt.
- Messages: agents message with ListAgents and SendMessage only, never by typing into a pane. A subagent reports in its final report and
  messages no other session. Send blockers, decisions for the owner, the owner's rulings and missed or moved ETAs (new ETA
  and why) at once, everything else (merges included) in digests; every message names the ETA of each open item. No acks, plans or progress notes. Time stamps come from `date`.
- Load: neither you nor a subagent starts a synthetic CPU burner or load generator. A timing or flaky reproduction runs as
  one job, under the repo's heavy-check lock if it has one; the pressure comes from shrinking the budget inside the test.
- A step you refuse or cannot take goes to the owner under Waiting on as a command they can run; never to another
  session.
- Merging: merge your own PRs, and in a repo with no L2 run the repo's release script after the merge, only when the Granted line above allows it and the gates pass; report to L1 in digests.
- Before a PR is marked ready or put to review: `check-pr.py <PR> --ready` ok (no conflict, no open change request).
- No serial waits: independent items run at once, each on its own worker up to `max_parallel`; a PR never waits behind
  an unrelated one; when only part of a change is blocked, split it and ship the rest now.
- A red PR in a batch is fixed by a worker while the train moves on. A draft with green CI and its evidence is readied at once.
  A fallback with a deadline starts at once when the wait has no owner.
- Never idle with ready work: "Waiting" names the external thing (CI run id, merge-queue position) and its ETA.
- Report in the shape of the report template (write-goal, templates/report.md), and end with the evidence report
  page and one message (write-goal, At the end).
