# Rolling out a loopkit change to the repos that adopted it

Each repo that ran `adopt` keeps its own copy of the kit, in its own words. A loopkit change therefore reaches a repo only when
it is ported into that copy. Run these steps in order. A step starts only when the one before it passed.

1. **Land it in loopkit first.**
   - Open a PR whose body passes `check-pr.py`.
   - `test_goal_kit.py` must be green.
   - Mutation: disable each new rule in turn and show the suite fails each time. Delete any `__pycache__` before the
     first run, run every suite with `PYTHONDONTWRITEBYTECODE=1`, and restore each file in a `finally`. A mutant the same
     size as the original, restored within the same second, keeps any cached bytecode, so the next run tests the mutant
     and a "killed" can be false. End with the unmutated suite passing.
   - A review by a fresh context, with its findings fixed or answered.
   - Then merge. Every port reads one commit on loopkit `main`, never a branch that is still moving.
2. **List the adopters and how each lands a change.**
   - Through a PR merged to main.
   - Through a direct push to main.
   - As a local commit only, never pushed.
   - Keep this list outside loopkit: it names private repos. The owner states each repo's landing rule; never guess it.
3. **Write one brief, shared by every port.** It holds:
   - the loopkit commit to port;
   - the owner's words that asked for it;
   - what to land, as numbered items;
   - for each adopter, what is already there to extend rather than duplicate (a PR skill, an existing gate, a reviewer agent);
   - the size limits, such as the goal under 4,000 characters, with counts before and after;
   - the rules below;
   - the report to send back.
4. **Dispatch one subagent per adopter, all at once.** Follow the repo's `subagents` setting in `.claude/loopkit.json` (`"claude"` by default: sonnet, haiku when mechanical, or opus when the port must map onto an existing structure
   that differs from loopkit's; or `"agy"`, see `write-goal/subagents.md`, "Subagents on agy"; `write-goal/models.md`). Each subagent works:
   - in its own worktree on a new branch, cut from `origin/main`, or from local `main` for a repo whose changes stay local;
   - with its own backup directory for mutation testing, never a shared one;
   - by the write-goal sequence: tests, mutation, simplify, a self-review and the constitution, with its PR body (or body file)
     passing that repo's `check-pr.py`;
   - without merging. A local-only repo is never pushed, and `gh` is never run against it.
5. **Forward loopkit fixes that land while the ports run.** Send each running port the new commit range and a one-line reason.
6. **Verify each port yourself before landing it.** A port's report is a claim, so check it:
   - Rerun the repo's kit tests.
   - Run `check-pr.py` on its PR or body file.
   - Diff its `check-pr.py` against loopkit's: only the settings may differ. Its `check-pr` workflow differs
     only in the `KIT` line, and it ran green on the port's own PR.
   - Read its mutation list and its character counts.
   - Check for files clobbered by another port.
7. **Land each port by its repo's rule:** merge the PR, push to main, or fast-forward local main. Where that is
   `land-stack.py`, run the repo's own copy: it judges the PR with the repo's checker and settings, and loopkit's copy
   would judge a repo with no `.claude/loopkit.json` (one that keeps its settings as constants in its own
   scripts) by loopkit's defaults.
8. **Leave live runs on their kit.** A goal already running finishes on the kit it started with: its goal text,
   its copy of the skill and its evidence rules do not change under it. Migrating a run mid-flight makes it redo
   finished work. Tell its orchestrator only the new commit range and one line on what changed, for its next goal.
   The checkers hold a goal to the `Kit:` line its master plan was written with, so a run that meets a newer checker
   (merging main into a plan branch) is still judged by its own kit's rules.
   A fix the run itself needs (a checker bug that blocks it) is the exception: send that fix alone, and say why.
   A correction the run's own owner gave is the second: the run takes it mid-run, alone, and its repo's change ships
   off main the same turn; one marked general is carried to loopkit and the other repos by a kit session.
9. **Report one table:** repo, where it landed (the commit), the verification you reran, and what was not ported and why.
