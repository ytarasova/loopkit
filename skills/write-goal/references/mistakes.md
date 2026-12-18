This file belongs to [`SKILL.md`](../SKILL.md): what goes wrong when its rules are skipped.

## Common mistakes

| Mistake | What happens |
| --- | --- |
| A subagent waited on, not watched | It stalls without saying so for an hour, and no message wakes it. |
| `check-goal.py` run only when a task merges | The live view lags, the progress file outgrows a resume and evidence goes missing for hours of loop or landing, unseen. |
| The facts go into the goal | `/goal` refuses it, or the rules get cut to make room. |
| Status goes into the goal or the master plan | The goal drifts from the run, and a resume cannot tell facts from state. |
| The progress file is updated only at the end | After compaction the run redoes merged work, or merges twice. |
| The gate is "tests green" | Tests pass while nothing the user sees changes; the goal reads as met. |
| An open decision is left open | The run stops at it, or guesses. |
| A cause is written without being measured | The run fixes the wrong thing with authority. |
| A permission is not granted at intake | The run stops on a step it could have taken. |
| A walk that edits data to pass | The flow works for the tester, not for the person. |
| The owner's view left to the owner | They catch what the run should have, and relay it back. |
| A use case proven by its tests alone | Everything is green and nobody has seen it work; the owner asks for a screenshot or a console run. |
| A long `/goal` typed into a running session | It lands as pasted text, never arms, and the session idles; start it as the first argument and read for "Goal set". |
| A grant written as a process ("through the merge train") | The run refuses the merge the owner meant; write the grant in the owner's words with its command. |
| A refused step handed to another session | It runs without the owner's word, or bounces between sessions; it goes to the owner as a command. |
| No tracking page, or one republished only now and then | The owner asks where the run is and whether evidence was taken, and reads markdown on a branch to find out. |
| A grant written without the owner's words | The run takes a step the owner never allowed, and does not stop to ask. |
| A human step is not listed | The run waits on it forever, or works around it. |
| A failing check is answered in words (a caption, "a false alarm", "passes alone") | The fault ships under a description of it; retake, fix, or file it. |
| One PR for the whole goal | Review cannot keep up, and one bad plan holds back every good one. |
| A set or a plan PR with no reason | The default was landing 1; without a reason nobody can tell a real constraint from convenience. |
| A step ticked at merge, before it is live and its signal read | It is called done on a deploy nobody checked. |
| Implementers share a checkout | Their edits and test runs collide; one worktree each. |
| The implementer reviews its own change | It reads the diff for what it meant; the blind spot passes. |
| A time is typed or reckoned | It lands ahead of the clock and the owner stops trusting every ETA. |
| A kit fix is committed on the feature branch | It ships hidden in the feature's PR, and no other run or repo gets it; ship it off main. |
| A Self-review line does not say who reviewed | Nobody can tell the implementer from a fresh context; name the model and the context. |
