# Rolling out a loopkit change to the repos that adopted it

> **Unavailable until iteration 2:** the PR check, kit tests and stack lander named below are removed; the steps naming them say what to do by hand.

Each repo that ran `adopt` keeps its own copy of the kit, in its own words. A loopkit change therefore reaches a repo only when
it is ported into that copy. Run these steps in order. A step starts only when the one before it passed.

1. **Land it in loopkit first.**
   - Open a PR whose body carries the evidence sections (the PR check that enforced them is unavailable until iteration 2).
   - The repo's own tests must be green (the kit tests are unavailable until iteration 2).
   - Mutation: disable each new rule in turn and show the suite fails each time. Run every suite uncached, and restore each file in a `finally`. A cached run can make a "killed" false. End with the unmutated suite passing.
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
4. **Dispatch one subagent per adopter, all at once.** Use sonnet; use opus when the port must map onto an existing structure
   that differs from loopkit's (`write-goal/models.md`). Each subagent works:
   - in its own worktree on a new branch, cut from `origin/main`, or from local `main` for a repo whose changes stay local;
   - with its own backup directory for mutation testing, never a shared one;
   - by the write-goal sequence: tests, mutation, simplify, a self-review and the constitution, with its PR body (or body file)
     carrying the evidence sections (the PR check is unavailable until iteration 2);
   - without merging. A local-only repo is never pushed, and `gh` is never run against it.
5. **Forward loopkit fixes that land while the ports run.** Send each running port the new commit range and a one-line reason.
6. **Verify each port yourself before landing it.** A port's report is a claim, so check it:
   - Rerun the repo's own tests.
   - Read its PR body against the evidence sections. (Running the PR check and diffing it and its workflow against loopkit's are unavailable until iteration 2.)
   - Read its mutation list and its character counts.
   - Check for files clobbered by another port.
7. **Land each port by its repo's rule:** merge the PR, push to main, or fast-forward local main. A port merges on
   its evidence like any PR (constitution §VII.3), a constitution change included; it waits on the owner only when the
   evidence is insufficient, naming what is missing. Where that is
   a stack lander (unavailable until iteration 2), run the repo's own copy: it judges the PR with the repo's checker and settings, and loopkit's copy
   would judge a repo with no loopkit settings file (one that keeps its settings as constants in its own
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
