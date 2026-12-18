# Subagents

What the orchestrator puts in each subagent's prompt, and how it notices one
that has stalled. Read before each dispatch.

**What every subagent prompt carries**, because a subagent knows only its
prompt: the step numbers it owns and the sequence in `SKILL.md`; the task and the use
cases it proves, quoted from the master plan; its worktree, branch and files;
the commands for each check in `assurance`; its evidence file's path and the
`check-pr.py` command; and that its report is a claim the orchestrator will
rerun. A reviewer's prompt carries the diff range and the spec, never the
implementer's account of them.

Every prompt also carries the file-edit rule, in these words: change files only
with the Read, Edit and Write tools; no `sed -i`, no python or node file
writes, no heredocs, `>` or `>>` or `tee` into files; Bash runs programs only;
a program's own output file (a test report, a build artifact) is fine. The
owner's standing rule: every subagent works this way, not one in a while.

Every prompt also carries the load rule: no synthetic CPU burner or load
generator; a timing or flaky reproduction runs as one job, under the repo's
heavy-check lock if it has one, and the pressure comes from shrinking the
budget inside the test.

Every prompt also carries this run's Owner corrections rows, so a correction
given mid-run reaches each later dispatch.

**How a subagent works without stalling**, in every prompt too: small edits,
committed and pushed after each item, never a large file in one call; a wait
on a pid or an output file, never on `pgrep -f` of a string the waiting
command itself contains, which matches that command and never ends; and a
deadline on every run it starts, in the test and under `timeout`, since a
runner can hang on a signal it handles without exiting.

**A silent subagent is stalled, not busy.** Read each dispatched subagent's
transcript as it runs. A worker silent for 10 minutes (no commit, no file
change, no process) is replaced: stop it with the harness's own stop
(`TaskStop`) and confirm it stopped, commit its tree as wip, and dispatch the
replacement from there. A subagent that ended its turn
while its own background run continues is not finished: stopping that run
wakes it, and it starts again beside its replacement, in the same worktree.

**A finished subagent's worktree is removed** when its work is merged: `ade rm`
(`git worktree remove` without ade), never forced, by the session that
dispatched it (write-goal, step 11). The owner: "are you closing/removing all
these completed sessions? I still see plenty of pending".

**Which subagents are running** is read from the harness's own list and each
one's shells, never from memory. One finished but held open by a shell it
started is still running; at the close, none is. A process is stopped by
its pid or its working folder, never by a pattern of the command that
started it: another agent's run matches the same pattern.

**gitleaks scans the branch only** (`--log-opts origin/main..HEAD`, or the PR diff), never full history; in a repo with a heavy lock, only under heavy. Chief-of-agents, 2026-12-17: a bare full-history `gitleaks detect` ran at 1340% CPU and pushed the machine's load to 89.

## Subagents on agy

When the repo sets `"subagents": "agy"` in `.claude/loopkit.json`, everything an L2 or L3 session dispatches below itself goes to agy instead of a Claude subagent (`models.md`).

- **Scope:** build steps, every kind of review, diagnosis, research, the owner read and the watch all go to agy; a plan step for any of them may say `Model: agy`. A build step uses `build` at the step's risk level; a review of a step or PR uses `review` at that step's or PR's risk level; design, diagnosis, research, the owner read and the watch use `review` at the risk level of the step they serve, `R1` when they serve none. The sessions at L0 to L3 stay as they are.
- **Start:** from the work's own worktree, use `config.subagent_start(cfg, kind, risk)`, which returns the start line up to the prompt, `<subagent_command> --model <id> -p`; the caller adds the prompt after it (built from `subagent_command`, default `agy --dangerously-skip-permissions` with no `-p` and no `--model` as `config.py` refuses a command that already carries either, and `subagent_models` for `build` or `review`, matching the `subagent_models_allowed` regexes in full, if set). Always name the model: an agent's default model has failed with a 404 before any change, while a named one worked.

  **Starting a run.** The session reads `subagent_command` and the model for the kind and risk level from `.claude/loopkit.json`, writes the brief to a file among its plan files, and runs, from the work's own worktree, `<subagent_command> --model <id> -p "Read the file <brief> and do what it says"` as a background command, so a long brief never passes through the shell; the run's final output is its report. A stalled run is stopped by its process id (`kill <pid>`), since the session's own task tools do not see it.
- **Permission prompts:** `--dangerously-skip-permissions` turns off the agent's own permission prompts for that one session. It removes prompts, not rules. The guard is the brief: every brief binds the run to its own worktree and branch and lists what still needs the owner (a force-push, a write to production outside the deploy, deleting a branch or data, a secret, spending money, mail or chat to a person).
- **File-edit rule:** files change only with the agent's own file tools (never `sed -i`, a script that writes files, a heredoc, `>`, `>>` or `tee`).
- **Review independence:** a review is a fresh run with its own read-only brief and its own instructions, never a continuation of the build's conversation, with the higher effort chosen by the model id in `subagent_models.review` (not by a flag) where the model family has one. A repo that wants the review on a different model sets `"review_model_differs": true` (default `false`).
- **Named agents:** a repo's own named agent (a UX reviewer, say) keeps its rule: its definition is the brief the run is given.
- **Watch and fallback:** watched like any worker (10 minutes with no commit, file change or process). After two unusable tries the step goes to the repo's default subagent (a Claude subagent on the model the kit names for that work), written as a `Ruling:` and reported to the parent with the step and the reason.
- **The record:** run `progress.py <slug> dispatch <plan>.<step> --runner <name> --model <id>` at each dispatch, so the progress file shows which subagent and model did each step and how long it took.
- **Reporting:** it reports in its final output and messages no other session.

**Which model.** The model comes from `subagent_models` by the kind of work (`build` or `review`) and the risk level: a build step is `build` at the step's risk level; a review of a step or PR is `review` at that step's or PR's risk level; design, diagnosis, research, the owner read and the watch are `review` at the risk level of the step they serve, `R1` when they serve none. Each entry is either one model id or a table `{"R0": "<id>", "R1": "<id>", "R2": "<id>"}` naming every level, filled by the host. A host that routes by complexity gives its stronger model to reviews and to R2 builds, and its faster one to R0 and R1 builds:

```json
"subagent_models": {
  "build": {"R0": "<fast-model>", "R1": "<fast-model>", "R2": "<strong-model>"},
  "review": {"R0": "<strong-model>", "R1": "<strong-model>", "R2": "<strong-model>"}
}
```

This example assumes `review_model_differs` is `false` (off), since `R2` uses `<strong-model>` for both `build` and `review`; with `review_model_differs` `true`, the kit compares at every risk level and refuses any level where they match.
