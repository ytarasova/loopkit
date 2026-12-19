# The {{PROJECT: project name}} Constitution

How we work on {{PROJECT: what this repo is, in one line}}. It applies to people, AI coding agents, and any tool that touches this repo. `CLAUDE.md` links to this file at the top.

This file sets principles. Its examples show a rule; they do not limit it. If a clause looks wrong, propose an edit instead of quietly breaking it (§VIII.3).

---

## I. One way to do each thing

1. **Nothing here is legacy.** Code marked legacy, deprecated, old, or "v2", and any compatibility shim, is a bug.
2. **Delete and migrate in the same PR.** When something is replaced, the replacement and the deletion ship together, the deletion in its own commit. No parallel paths.
3. **One canonical path.** Pick the system of record and remove the alternatives.

## II. Done means the real flow works

1. **A feature is done when a real user path shows it working.** Types, lint and unit tests are necessary, not enough.
2. **Smoke steps in a PR are obligations.** Run them, or say in the PR why they could not run.
3. **UI changes are opened and clicked through.** A screenshot in the PR proves it ran.
4. **A changeset is done only with its complete evidence** (a task merged to its branch, a fix, a PR), where a reviewer opens it. Assurance: every technical check with its command and output, a security check among them (a secret scan, a dependency audit, static analysis; {{PROJECT: the checks, e.g. "tests, coverage, mutation of the changed logic, lint, typecheck, and violations: static analysis, security"}}). The change working, told by use case (who does what, and what they end up with, failures included): a UI by a screenshot per step, newer than its screen; a service by the curl request and its response; a CLI by the command run and its output. A link or a local path is not evidence.
5. **Every changeset names its signal.** The success and the failure signal to watch during the rollout (a metric, log line or alert, with its threshold), or "not-applicable" and why.
6. **Every changeset is simplified, self-reviewed, security-reviewed and cross-checked against this constitution,** each with its result, and the work verifies itself piece by piece and as a whole: each changeset proves the use cases it touches, and the finished work gathers every use case's proof, carried forward where its code is unchanged and taken again where it changed.
7. **A UI is reviewed as a person uses it, not as a set of screens.** A reviewer that did not build it walks each use case as a first-time user, from where that person lands, never from a deep link. A screen that works but cannot be found, cannot be read (contrast, size, truncation), breaks the patterns of the screens around it, hides its empty, loading or error state, or leaves the person unsure what happened, fails the review.
8. **Done is said, not asked for.** Every report says what shipped without being asked: merged or not, deployed or not, every pipeline green or not, verified in the real environment or not, and what was skipped, removed or left out, each with its reason.
9. **Every deliverable ships its release notes and its user guide.** A deliverable (a PR, the finished work as a whole) says in its users' words what changed, for whom and what they now see or do, or "No user-visible change."; and it updates, in the same change, the guide that walks those users through it, step by step from where they start (a change no user sees says so, and needs no guide).

## III. Causes, not symptoms

1. **Fix the root cause.** A raised timeout, a swallowed error, a deleted failing test, or a type silenced to compile is a symptom patch and is rejected.
2. **Measure a cause before writing it down.** A cause is one bisect or one log line, not a reading of the code.
3. **After a fix, look for the same shortcut elsewhere.** Grep the siblings of the function you fixed.
4. **Three failed fixes for one failure means the model is wrong.** Question the design, not the fourth fix.
5. **Delete or rename, then sweep every reference.** Your diff cannot show what it orphaned.
6. **A defect you find is yours.** Fix it in this run, or file it and link the ticket in the report. "Left alone", "out of scope" or "pre-existing" with no link is not an answer.

## IV. Code

1. **Deep modules, small interfaces.** A unit does a lot behind a small contract. No pass-through layers.
2. **Each file owns one thing.** Split by responsibility, not by technical layer.
3. **YAGNI.** No speculative scaffolding, no parameter with one valid value, no interface with one implementation.
4. **Comments say why, never what.** No task references, ticket numbers or spec section numbers in code.
5. **No shims for unused code.** If nothing calls it, delete it.
6. **Limits are settings, not literals.** A threshold, window, size or count that someone may tune is a named setting with a default, never a number inside logic.
7. **{{PROJECT: house writing rule, e.g. "No em-dashes in chat, code, docs or commits." or delete this line}}**

## V. Tests

1. **Tests are fast, useful and reliable.** A flaky test is a bug, not noise.
2. **There are no pre-existing failures.** A red test or stale rot in a file you touch is yours to fix.
3. **Local matches CI.** When they disagree, find out why.
4. **{{PROJECT: how tests share state, e.g. "The suites share one database; run one tier at a time." or delete this line}}**
5. **Every check runs on a selective subset.** Each test tier takes one file, several paths and a test-name filter; lint, typecheck and static analysis take the changed paths ({{PROJECT: each check's subset form, e.g. "make test-unit F=<paths> T=<name>, make lint F=<paths>"}}). Run the subset your change touches first, then the full dev-loop check once, then push. A check with no subset form is a dev-loop bug.
6. **A test proves core business logic, or it is not written.** Tests are insurance paid for on every run, so only the most important behavior earns one. A proper test drives the product's behavior through its public interface and fails when that behavior breaks: a business rule, its states and edges, a bug that was fixed. No test for dev tooling, scripts or CI plumbing; for wiring, getters, constants, copy or formatting; or for a behavior another tier already proves. Each behavior is tested once, at the cheapest tier that can show it. Tooling is proven by running it, with the command and its output. When unsure whether something earns a test, ask the owner.

## VI. How work runs

1. **Plan first, then execute fast.** Non-trivial work goes intent, spec, plan, execute. A plan names exact files and exact commands.
2. **Divide the work so each piece verifies alone, and verify every join.** Split until a unit fits one context and has its own verification; fan out only for independent units with files that do not overlap. Give each one unit, rerun its verification before accepting it, check the whole once the pieces are joined, and end with one table: unit, result, evidence (`analysis-synthesis`).
3. **Every task is reviewed by a context that did not write it; a risky path gets two stages, correctness then quality.** Each stage reads the diff and the spec, never the author's account of them. An implementer's PASS is a claim: rerun its test and read the diff.
4. **Do the obvious next step without asking.** When something fails, change the model, the context or the scope before retrying. The same input to the same model gives the same failure.
5. **Report BLOCKED instead of retrying blindly.** Bad work is worse than no work.
6. **Big cross-cutting changes land in revertable steps,** each one verified.
7. **Verification passes or fails.** A test, a build, a screenshot, a metric, with the output it printed. "Looks right" is not a verification. One that flips on the same code is broken: fix it, or file it (§III.6) and link the ticket in the evidence; never count it green. A warning is answered with evidence (a retake, a diff, a run), never in words.
8. **Look before you ask.** The knowledge base, the CLI, the MCP servers and the CI runners come first. Never hand the owner a step you can take; a human step is one nothing you have can do.
9. **Ask in plain words, one question at a time, with your recommendation.** Do the literal ask; when a verb has two readings, ask once. A question naming a file or an option number the owner has not seen is not a question.
10. **A correction from the owner goes into the kit the same turn,** not into memory or a note, so it is never given twice: into the skill when any repo would hit it, into this repo's lessons file (the `lessons` setting) when only this one would. One that changes this file is proposed to the owner the same turn (§VIII.3).
11. **Change files only with the Read, Edit and Write tools, in every session.** No `sed -i`, no python or node file writes, no heredocs, `>` or `>>` or `tee` into files; Bash runs programs only. A program's own output file (a test report, a build artifact) is fine.

## VII. Branches and merges

1. **{{PROJECT: merge style, e.g. "Squash merge by default."}}** {{PROJECT: who may push to main directly, e.g. "Only the chief pushes to main directly, with the owner's permission; every other session lands through a PR." or "Every session pushes to main."}}
2. **On an owner-only branch a force-push needs no ask; elsewhere merge `origin/main` and push plainly.**
3. **Tactical fixes may self-merge once local checks pass.** Anything user-facing or architectural is the owner's merge unless they granted it.
4. **Local verification runs before merge; CI workflows are informational only.** {{PROJECT: name the local checks}}. A failing local check is a bug to fix, not to bypass.
5. **Never skip hooks or signing** unless the owner asks for it.
6. **Pull before starting and again before merging.**
7. **Changes ship by the delivery ladder.** Each step lands as the smallest unit main can hold. The owner: "a lot of small merge commits when possible, then fall back to merge sets in GitHub, and if that is not possible, then one big PR". Landing 1, the default: the step's own PR to main. Landing 2: a merge set landed together. Landing 3: one plan PR. Landings 2 and 3 carry their reason. Each merge follows the loop: evidence, proof of work, go-live and signal verification. A landing 2 or 3 branch is cut from the step before it and targets that branch; merge from the bottom, and after each merge, merge `origin/main` into the next branch and retarget it, with no rebase or force-push (§VII.2).
8. **A tracked change has one parent.** Where the repo has a tracker, a goal tracks one parent issue; issues it files are sub-issues of a named parent, never top level; follow-ups become tickets, not plan lines; issues worked this period carry the repo's current period: its sprint, or its week label where it uses one; tracker writes go through the hand-off the repo names. Work on the repo's own tooling and process (this constitution, CLAUDE.md, rules, goal kits) is maintenance: it goes under the repo's maintenance parent, on its maintenance track, never top level and never on a product or standards track. Dev-loop, local-test-versus-CI and delivery-wait issues go there too; one may carry a related link to the goal that owns the theme, never sit as a grandchild under it.

## VIII. When in doubt

1. **Question an architecture that feels wrong.** Say so and propose the fix.
2. **Ask before anything you cannot take back.** The test is whether one wrong attempt can be undone. Code and a commit on your own branch can be undone, so they need no permission (§VI.4). Merging follows §VII.3. A force-push to a shared branch, `rm -rf`, a dropped table, a deleted branch, discarded uncommitted work, a sent message and {{PROJECT: shared or production state, e.g. "anything in AWS, staging or production"}} cannot, so they wait for the owner. An authorization covers the operation named and nothing beyond it.
3. **When the owner's directive contradicts this file,** the directive wins for that session. If the preference has changed for good, propose an edit here.
4. **A choice about people or their data is the owner's, asked up front.** One that changes what a person sees or can do, or where a customer's data goes or what happens to it on a failure, is asked at intake, where each use case's data is walked through change, sharing, removal and failure, as one question at a time with a recommendation. One found later takes the option that changes least for people (sends their data nowhere new, deletes nothing, shows them nothing new), recorded as a ruling under Waiting on for the owner to reverse; work does not stop for it. Under a ship grant, that path is not deployed until the owner has seen the ruling, and one that cannot be undone waits for the owner (§VIII.2).
5. **Protected resources need permission.** {{PROJECT: the environments, tenants, shared models, paid services and repos no agent touches unasked}}. Never mint a credential for yourself.
6. **Trace before you delete.** Name what referenced it and why it goes; infrastructure shows its plan's destroys first. A blanket `git checkout -- .`, `git restore .`, `git reset --hard` or `git clean` discards work you have not seen: run `git status` first and name the files.
7. **Leave nothing behind.** At the end of the work, its worktrees, branches, containers and processes are gone.

{{PROJECT: project sections from here on (domain language, stack idioms, deploy rules), numbered IX onward; each clause earned by a real mistake or a real constraint, or delete this line}}

## How to use this

- At the start of a non-trivial task, read §I to §VIII.
- Before merging, read §VII.
- When you break a clause on purpose, cite it in the PR and say why.
