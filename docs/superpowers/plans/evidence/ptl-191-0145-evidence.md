# PTL-191 loopkit 0.14.5: live CLI evidence

Kit commit ccb6613 (origin/kit/0.14.5), read-only checkout. Every command below ran for real in a fresh git repo (`git init`) holding a goal scaffolded by `new-goal.py --slug demo`, with the repo's own filled goal template at `.claude/loopkit/goal.md` and `"runner": "make"` in `.claude/loopkit.json`, until `check-goal.py demo` printed `ok`. Files changed only with the Read, Edit and Write tools between runs.

Every command ran as `python3 -W error::DeprecationWarning <kit>/skills/write-goal/scripts/<script>`; the shown commands shorten that path to `check-goal.py` and `check-pr.py`. Output is copied exactly.

### UC1 A goal author who plans a step must say how it lands, and why when it is not a plain PR to main

```
# plan step 1 has no Lands line
$ check-goal.py demo
FAIL: "Plan 1: Queue parser" step 1 has no landing ("Lands: main", "Lands: set <name>: <reason>" or "Lands: plan PR: <reason>")
1 failing

# step 1 now ends "Lands: set api:" (empty reason)
$ check-goal.py demo
FAIL: "Plan 1: Queue parser" step 1 landing has no reason: a set or a plan PR says why a PR to main cannot hold it
1 failing

# step 1 now ends "Lands: set api: the two migrations must land together"
$ check-goal.py demo
ok
```

### UC2 A step that landed on a different rung than planned is caught unless a Ruling names the step and it moved down

```
# plan says "Lands: main"; the ticked step says "landed: plan PR"; no Ruling line
$ check-goal.py demo
FAIL: Plan 1 step 1 landed on plan PR but the plan says main: the landed rung differs from the plan, so a "Ruling: Plan 1 step 1 ..." line is needed
1 failing

# plan now says "Lands: set api: the two migrations must land together"; the ticked step says "landed: main" (higher up the ladder)
$ check-goal.py demo
FAIL: Plan 1 step 1 landed on main, up the ladder from its plan (set api): a step only moves down it, to a bigger unit
1 failing

# plan back to "Lands: main"; step says "landed: plan PR"; progress file gains "Ruling: Plan 1 step 1 lands as the plan PR, not main; ..." under Rulings
$ check-goal.py demo
ok
```

### UC3 A step that writes code cannot run on opus, while design and review steps can

```
# step 1 is "Implement the parser. Proves UC1. Model: opus. Lands: main."
$ check-goal.py demo
FAIL: "Plan 1: Queue parser" step 1 is on opus and names no design, review, diagnosis or orchestration: a step that writes code runs on sonnet, or haiku for mechanical work
1 failing

# step 1 is "Design the queue. Proves UC1. Model: opus. Lands: main."
$ check-goal.py demo
ok

# step 1 is "Build X. Proves UC1. Model: sonnet. Lands: main." followed by the line "- Fresh-context review. Model: opus."
$ check-goal.py demo
ok

# step 1 is "Implement the parser. Proves UC1. Model: sonnet. Lands: main."
$ check-goal.py demo
ok
```

### UC4 A repo with a tracker must name the parent issue in its master plan, and a repo without one is not asked

```
# loopkit.json gains a "tracker" key; the master plan has no Issue line
$ cat .claude/loopkit.json
{
  "runner": "make",
  "tracker": {}
}
$ check-goal.py demo
FAIL: master plan has no "Issue: ABC-12: <title>" line: the parent issue this goal tracks, with its title
1 failing

# master plan gains the line "Issue: ABC-12: Queue parser"
$ check-goal.py demo
ok

# the tracker key and the Issue line are both removed
$ cat .claude/loopkit.json
{
  "runner": "make"}
$ check-goal.py demo
ok
```

### UC5 A goal that drops the rule that files change only with Read, Edit and Write is rejected

```
# the "Files change only with the Read, Edit and Write tools ..." sentence is deleted from the goal
$ check-goal.py demo
FAIL: goal lost a rule: the file-edit rule, files change only with the Read, Edit and Write tools (no "Read, Edit and Write")
1 failing

# the sentence is restored
$ check-goal.py demo
ok
```

### UC6 A step closes only with its deployed sha and a signal reading, or a stated reason there is no signal

```
# evidence body has neither a Live line nor a Signal reading line
$ check-pr.py docs/plans/2026-12-17-demo-evidence/uc6.md --closed
FAIL not closed: no "Live: <sha>" line (7 to 40 hex): the sha deployed, the merge commit on main for a kit
FAIL not closed: no "Signal reading: <reading>" line
2 failure(s)

# added "Live: 3e40606" (the demo repo's commit) and "Signal reading: not-applicable:" with no reason
$ check-pr.py docs/plans/2026-12-17-demo-evidence/uc6.md --closed
note: Signal reading not-applicable: 
FAIL Signal reading is not-applicable with no reason: say why no signal applies ("not-applicable: no deploy")
1 failure(s)

# Signal reading is now "0 failed checks of 12 over 24 h"
$ check-pr.py docs/plans/2026-12-17-demo-evidence/uc6.md --closed
ok

# Signal reading is now "not-applicable: a docs-only change"
$ check-pr.py docs/plans/2026-12-17-demo-evidence/uc6.md --closed
note: Signal reading not-applicable: a docs-only change
ok
```

### UC7 A use case shown by a run against a live program passes, and one shown only by a test runner does not

```
# UC1's proof block is "$ make test && curl -s localhost:8080/x" with the response {"job":"x","state":"pending"}
$ check-pr.py docs/plans/2026-12-17-demo-evidence/uc6.md
ok

# UC1's proof block is now "$ cd api && pytest -q" with the output "3 passed"
$ check-pr.py docs/plans/2026-12-17-demo-evidence/uc6.md
FAIL UC1 is proven only by test-runner output: tests are Assurance; show it working on a running stack, its output or a screenshot
1 failure(s)
```

### UC8 A goal started on the old kit 0.14.4 is not held to the new Lands rule

```
# master plan now says "Kit: 0.14.4" and step 1 has no Lands line
$ check-goal.py demo
ok
```
