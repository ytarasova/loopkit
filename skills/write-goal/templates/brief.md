# Goal brief

What a supervisor sends to start a goal session (write-goal, Starting the run). Start the session with the pointer
goal as its first argument, never typed into a running session, read for "Goal set", then send the rest as its next
message, every blank filled:

```
/goal Follow {{FILL: <plans_dir>/<date>-<slug>-goal.md}} on state/{{FILL: slug}}. Done means: {{FILL: the goal file's Done means line}}
```

You own {{FILL: the ticket id with its title, e.g. PTL-191 "Tracking pages"}} for {{FILL: the owner}}. Your goal file is
`{{FILL: <plans_dir>/<date>-<slug>-goal.md}}` on `state/{{FILL: slug}}`; read it, the master plan and the progress file beside
it, then CONSTITUTION.md and CLAUDE.md.

- The tracking page: before your first push, publish it (claude-artifacts, private to the owner) and write
  `Tracking: <link> ETA: <YYYY-MM-DD HH:MM> <zone>` at the top of the progress file, the ETA in the owner's local time
  (`date +%Z`). Republish it at every push of that file, the ETA restated from measured durations.
- Proof that it works: every use case shown on a running stack, as its user meets it: the curl request and the
  response it got, the CLI command and its console output, UI screenshots at an https URL. Tests are Assurance, never
  a use case's proof, except a line a document, a setting or the tests themselves show (a guide section, a flaky test
  fixed, a claim that something is unchanged); the model review holds any line only a run can show not-yet when
  test-runner output alone shows it.
- Granted, in the owner's words: {{FILL: each permission with its command, e.g. "merge each PR with `gh pr merge --squash --admin` once its pre-merge checks pass, RFCs included", or "none beyond §VII.3: each PR merges on its evidence"}}.
- A step you refuse or cannot take goes to the owner under Waiting on as a command they can run; never to another
  session.
- Before a PR is marked ready or put to review: it does not conflict and no change request is open at its head (`gh pr view <PR> --json mergeable,reviewDecision`).
- Report in the shape of the report template (write-goal, templates/report.md), and end with the evidence report
  page and one message (write-goal, At the end).
