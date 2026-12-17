# Dispatch guard: live evidence

The hook run as Claude Code runs it: hook JSON on stdin, `LOOPKIT_LEVEL=L3 LOOPKIT_SESSION=x` for a level session. The
Agent tool's input fields (`prompt`, `description`, `subagent_type`, `model`) and the common `transcript_path` are as the
hooks reference lists them. Each line below is `<tool_input> -> <what the hook printed>` (a refusal is a deny JSON on stdout,
its reason cut here; an allow prints nothing).

```
$ python3 hooks/dispatch_guard.py   # tool_name Agent, cwd /tmp
{"model":"opus","prompt":"Build the X hook and its tests."}   -> deny: "loopkit: a build step must name its model: add model: "sonnet" (or "haiku" when mechanical) to this Agent call (or pin it in the agent's definition). Opus and fable are for design, diagnosis and review. The owner: ..."
{"prompt":"Build the X hook and its tests."}                  -> deny (same: an omitted model is not named)
{"model":"sonnet","prompt":"Build the X hook and its tests."} -> (nothing: allowed)
{"model":"opus","prompt":"Do not review; build X."}           -> deny (the opening is not review)
{"model":"opus","prompt":"Fresh-context review of the diff."} -> (nothing: allowed)
{"subagent_type":"fork","model":"sonnet","prompt":"Build X."} with a transcript whose last lines are an opus assistant message and a `<synthetic>` one
                                                              -> deny: "loopkit: a fork runs on the session's model, which is opus or fable here, whatever model it names: use a sonnet subagent, not a fork ..."
```

## Tests and mutation

```
$ python3 -W error::DeprecationWarning -m unittest tests/test_dispatch_guard.py
Ran 16 tests
OK
```

Round 1's fixes were written test first: 12 of the 16 tests failed against the round-1 hook before the code changed.
Mutation, by hand, one at a time, each reverted (6 of 6 killed): the opening anchor `^` removed; the closing `\b` removed;
the explicit-model rule replaced by "refuse only an opus or fable model"; the fork rule removed; the `<` skip removed; the
transcript window doubling removed.

```
mutation: 6 of 6 killed
```
