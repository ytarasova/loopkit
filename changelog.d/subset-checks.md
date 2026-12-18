Every check runs on a selective subset: agents run the tests and checks their change touches first, then the full dev-loop check once before the push (owner, 2026-12-18).

| Change | Where |
| --- | --- |
| New template clause §V.5: each test tier takes one file, several paths and a test-name filter; lint, typecheck and static analysis take the changed paths; subset first, full check once, then push; a check with no subset form is a dev-loop bug | `skills/adopt/CONSTITUTION.md` |
| Adopt reads each check's subset form, states the rule beside `test_budget`, and adds §V.5 to an existing constitution | `skills/adopt/SKILL.md` |
| Sequence step 2 builds with each check run only on the subset the change touches | `skills/write-goal/SKILL.md` |
