This file belongs to the "The delivery ladder", "Landing a set or a plan PR", "After the merge: watch" and "Shipping in phases" parts of the lifecycle section of [`SKILL.md`](../SKILL.md).

**The delivery ladder.** Each step lands as the smallest unit main can hold.
The owner: "a lot of small merge commits when possible, then fall back to
merge sets in GitHub, and if that is not possible, then one big PR". Landing 1,
the default: the step's own PR to main, opened when its sequence passes.
Landing 2: a merge set, steps landed together because none can sit on main
alone. Landing 3: one plan PR. A set or a plan PR carries its reason in the
master plan's `Lands:` line. "Each merge follows loopkit": every PR, whatever
its landing, carries its evidence, its signal, its go-live (`Live:`) and its
signal's reading (`Signal reading:`). A step moves down the ladder (to a
bigger unit) by a ruling, never up; step 10 and At the end compare the landing it
used with the plan's `Lands:`.

**Landing a set or a plan PR**, when the intent's Grants name merging or the
owner says to (a landing 1 PR is merged by the grant's own command):
`python3 <base>/scripts/land-stack.py <bottom PR> ... <top PR>` prints what
it would do; `--run` lands the lowest open PR and stops. It lands only a PR
from this repo, based on main and holding it, with its checks complete and
green (`--allow-no-checks` for a repo without CI), `check-pr` passing, nothing
else stacked on its branch, and the next PR holding every non-merge commit of it (a fix
made below and never merged up would otherwise be lost). It merges matching
the head it checked, confirms GitHub says MERGED (a merge queue only queues),
retargets the next PR to main, and deletes the branch only while its tip is
the merged commit and no open PR uses it. It never merges main up itself: it
prints the commands, and you run them, resolve any conflict, re-run that PR's
assurance on its new head, update its body, and run it again. A PR of the
stack merged earlier (a queue, by hand) is finished first, and that run stops
there: the PR above goes onto its base, and its branch is deleted under the
same conditions. `--method rebase` keeps each commit's author. A merge-up
would leave a merge commit beside the original copies of commits main now
holds rewritten, which GitHub refuses to rebase, so with it the tool prints one
rebase per branch instead, as one command that stops at the first failure:
replay that branch's own commits from the head it read onto where the branch
below now is, and push with a lease on that head. No local branch is touched
(they are stale after), and a push made since is refused. Re-run the
assurance of every PR it moved. If the run stops before the lines ran, the
next run prints them again. A branch the repo deleted on merge is reported
gone, not a stop.

**After the merge: watch.** Each PR's Success and Failure lines carry a
threshold and a window (`check-pr.py` fails them without). Once it deploys,
read each signal over its window, from the source it names, and write the
reading under the PR and in its evidence file, with the sha that went live:
the repo's go-live source (e.g. an authenticated health endpoint whose sha is checked
for ancestry against the merge commit; a kit's go-live is its merge commit on the release branch). A Failure reading rolls back first, then is fixed
(the constitution's causes-not-symptoms rule). When the run has ended by then, schedule the reading before it ends
(the `schedule` skill: one run at the end of the longest window).

**Shipping in phases**, when the Grants say ship (`ends_at: production`, or
`new-goal.py --ends-at production`): each plan is a phase. Land it, deploy
it, read its signals over their windows, then the next phase on green. A
Failure reading rolls back, sends the work back (to building, or to planning
when the plan was wrong), and ships it again. The run repeats until every plan
is live and its signals read green, or a piece is parked with its evidence.
