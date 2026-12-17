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

## An agy builder

When the repo sets `"builder": "agy"` in `.claude/loopkit.json`, build steps run with `agy` instead of a sonnet subagent (`models.md`).

- **How a step starts:** from the lane's own worktree, run `agy --dangerously-skip-permissions --model <model> -p "<the step's prompt>"`. Name the model (`agy models` lists them): agy's default model has failed with a 404 before any change, while a named one worked.
- **What the flag does:** it turns off agy's own permission prompts for that one session. The guard is then the brief and the rules, not agy's prompts, so every brief binds the run to its own worktree and branch and lists what still needs the owner: a force-push, a write to production outside the deploy, deleting a branch or data, a secret, spending money, mail or chat to a person.
- **File-edit rule:** the file-edit rule holds for agy as for any subagent. Files change only with the agent's own file tools (read and edit tools, never `sed -i`, a script that writes files, a heredoc, `>`, `>>` or `tee`).
- **Watch and fallback:** it is watched like any worker (10 minutes with no commit, file change or process). When agy cannot start, exits non-zero, or stalls twice, the step goes to a sonnet subagent, written as a `Ruling:` and reported to the parent.
- **Reporting:** it reports in its final output and messages no other session.
