# Agent levels: master plan

The facts. State lives in `2026-12-16-agent-levels-progress.md`; this file does not change because a step ran.

## Asks

| # | The owner's words | Use cases |
| --- | --- | --- |
| A1 | "A goal records its parent: the session it reports to. Set at creation; changing it is a recorded decision." | UC1, UC2 |
| A2 | "A goal reports blockers, decisions for the owner, and its finish to that parent. The transport is a host setting (here `ade send <session> <text>`), not a hard dependency of loopkit core. Spawn with argv, never a shell string. A failed send is visible (non-zero exit, record says undelivered), never silent." | UC3, UC4 |
| A3 | "The finish step closes the goal: report the merge (PR link, merge commit, verified with `gh pr view <n> --json state,mergeCommit`), then hand the worktree to the parent for cleanup. The L3 never removes its own worktree." | UC5, UC6 |
| A4 | "loopkit carries the L2 orchestrator role ... Generalize it for the public repo ... Ship it as a skill or doc next to write-goal, and document the four levels in README. It must not name removed 0.14 scripts." | UC9 |
| A5 | Observability: "every report and handoff is a record in git (to whom, what kind, when, delivered or not); `loopkit report`/`brief` show the parent and the last report." | UC7 |
| A6 | Data security: "reports carry no secrets or emails; the parent name is validated with the same charset rule as LOOPKIT_NAME before it reaches any command." | UC8, UC1 |
| A7 | Access control: "a report to a session other than the recorded parent is refused (test it); the report path can never record a person review or approve an item (test that too)." | UC10, UC11 |
| A8 | Audit: "records carry author and time, like other loopkit records." | UC3, UC7 |
| A9 | Check after deploy: "after merge, I install the new main and the next goal I dispatch uses the parent; its first report reaching me through loopkit is the check." | UC12 |
| A10 | "Keep it small: the fewest new commands and fields that do the job." | all |

## Models

Orchestrator: Opus 5.5, this session: one plan, one core path, and the owner's six questions need one context holding
all of them. Steps: written in this session (Model: opus, the same context that read the code). Review: a fresh-context
subagent on opus, at least the implementer's model, since the change is an authorization path (`models.md`: auth).

## Use cases

| UC | Who does what, and what they end up with | Surface |
| --- | --- | --- |
| UC1 | An L2 starts a goal with `loopkit item new --ask .. --done .. --parent <session>`; the item records the parent. A parent name outside the LOOPKIT_NAME rule is refused. | cli |
| UC2 | Someone changes the parent with `loopkit decide parent <session> --why <text>`; the decision is recorded with its author and time, and later reports go to the new parent. | cli |
| UC3 | An L3 runs `loopkit send blocker|decision <text>`; the host's transport delivers it to the parent; a `report` record says to whom, what kind, when, by whom, delivered. | cli |
| UC4 | The transport fails or is not set: `loopkit send` exits 1 and the record says undelivered, with why. | cli |
| UC5 | An L3 runs `loopkit send finish <text> --pr <n>`: loopkit reads the PR from the code host; merged, it sends the PR link, the merge commit and the branch whose worktree the parent removes. | cli |
| UC6 | `send finish` on a PR that is not merged is refused and sends nothing. | cli |
| UC7 | `loopkit brief` and `loopkit report` show the parent and the last report (kind, to whom, when, delivered or why not). | cli |
| UC8 | A report text shaped like an email or a credential is refused before anything is sent. | cli |
| UC9 | A new L2 session reads the orchestrator skill and the README's four levels and knows its job without private paths, ticket ids or removed scripts. | doc |
| UC10 | `loopkit send ... --to <other session>` naming anyone but the recorded parent is refused and sends nothing. | cli |
| UC11 | No text sent through `loopkit send`, by an agent or a person, approves the outcome or records a person review. | cli |
| UC12 | After merge, the owner's next dispatched goal is created with `--parent`, and its first report reaches the owner's session. | cli (after deploy) |

## Order

| Plan | Delivers | Deletes | Touches |
| --- | --- | --- | --- |
| 1 | The parent, `loopkit send`, the `report` record, brief/report lines, the transport and code-host adapters, the orchestrator skill, the README's four levels | nothing | `src/core/{records,paths,derive,brief,report,screen,words,commands,ports,index}.ts`, `src/core/modules/outcome.ts`, `src/adapters/send.ts` (new), `src/cli.ts`, `skills/orchestrate/SKILL.md` (new), README, CHANGELOG, `mod/hooks` (rebuilt) |

## Decisions, answered

| Decision | Answer |
| --- | --- |
| What is a "goal" in 0.15 code? | A work item (`item new`). The /goal files of write-goal point at it. |
| Where the parent lives | `parent` on the outcome record set by `item new --parent`; a later `decide parent <name>` overrides it. The latest such decision with a valid name wins. No new command. |
| Who may change the parent | Anyone whose decision is recorded; an agent's shows under "Decided by agents" for the owner to see. Not a standing subject (an L2 may reassign). |
| How reports are kept | One new record kind, `report`: `to`, `what` (blocker, decision, finish), `text`, `delivered`, and `why` when not. It sits under the root like usage (`1.r<n>`). |
| The command | One: `loopkit send <blocker|decision|finish> <text> [--to <session>] [--pr <n>]`. `report` is taken by the report view. |
| The transport | A host setting: the CLI reads `LOOPKIT_SEND`, a JSON list of words (`["ade","send"]`); loopkit appends the parent and the text as two more argv words. Unset: the send is recorded undelivered, exit 1. The core holds a port, never a program's name. |
| The finish's merge check | A code-host port; the CLI's adapter runs `gh pr view <n> --json state,mergeCommit,url,headRefName`. Not MERGED: refused, nothing sent, nothing recorded. |
| "Hand the worktree to the parent" | The finish text names the branch whose worktree the parent removes; never a local path (records are pushed). |
| What a report may carry | Refused when it holds an email shape or a credential shape (tokens, keys, `password=`), or a control character; at most 2000 characters. |
| Where the L2 role ships | `skills/orchestrate/SKILL.md`, a sibling of write-goal, listed in the README with the four levels. |
| The tracking page | A private claude.ai artifact, republished with the progress file; its link heads the progress file. |

## Plan 1: agent levels

**Measured facts** (2026-12-16 22:10 UTC, this worktree at `6468911`): `bun run check` baseline read in the progress Log.
`ade send <missing session> <text>` exits 1 with `ade: no session named ...` (read 2026-12-16 22:05 UTC).

**Steps**

1. Core: the parent and the `report` record (records, paths, schema), `newItem` with a parent, `decide parent` checked,
   `send` in the outcome module with its refusals, the state's `parent` and `reported`, brief and report lines, and the
   command. Tests first. Proves UC1-UC8, UC10, UC11. Model: opus.
2. Adapters and CLI: `src/adapters/send.ts` (`LOOPKIT_SEND` argv transport, `gh` merge check), wired in `src/cli.ts`.
   Tests: argv spawned as given (no shell), a failing program is undelivered with its exit. Proves UC3-UC6. Model: opus.
3. Docs: `skills/orchestrate/SKILL.md`, README four levels and `send`, CHANGELOG. Proves UC9. Model: opus.
4. `bun run build:mod`, `bun run check`. Model: opus.
5. End to end: a scratch repo, `item new --parent loopkit-orchestrator`, `LOOPKIT_SEND='["ade","send"]' loopkit send
   decision ...`; the record says delivered. Proves UC3, UC7 live. Model: opus.
6. Fresh-context review of the whole diff; fixes back to step 1-3. Model: opus.
7. PR, CI green, merge, `gh pr view --json state,mergeCommit`, `loopkit send finish`. Proves UC5 live.

**Gates**

- **G1 tests.** `bun run check` exits 0 on the PR head. Baseline: green on `6468911` (Log). Source: the command.
- **G2 review.** The fresh-context review leaves no open finding. Baseline: none run. Source: the review's text in the PR.
- **G3 live report.** `loopkit-orchestrator` receives the scratch repo's report; its record says delivered. Baseline: no
  report path exists. Source: the record (`loopkit report`) and the parent's reply.
- **G4 merged.** `gh pr view <n> --json state,mergeCommit` says MERGED with a commit. Source: the command.

**Failures**: a send that hangs is killed at 30 s and recorded undelivered. **Coverage**: every UC above has a test
except UC9 (a doc) and UC12 (after deploy, the owner's check). **Rollback**: revert the merge commit; records of kind
`report` then read as unreadable (counted under Needs you), nothing else breaks. **Human steps**: none expected.
