# Dispatch guard: live evidence

The hook run as Claude Code runs it: hook JSON on stdin, `LOOPKIT_LEVEL=L3 LOOPKIT_SESSION=x` for a level session, the
transcript a JSONL file whose last assistant line names the session's model. The Agent tool's input fields
(`subagent_type`, `model`) and the common `transcript_path` are as the hooks reference lists them. A refusal is a deny JSON
on stdout; an allow prints nothing.

```
$ python3 hooks/dispatch_guard.py   # tool_name Agent, an opus session
{"subagent_type":"general-purpose"}                  -> deny: "name the model: model: \"sonnet\" for a build, \"opus\" for review, design or diagnosis"
{"subagent_type":"general-purpose","model":"sonnet"} -> (nothing: allowed)
{"subagent_type":"general-purpose","model":"opus"}   -> (nothing: allowed, a deliberate choice)
{"subagent_type":"Explore"}                          -> (nothing: allowed)
{"subagent_type":"fork","model":"sonnet"}            -> deny: "a fork runs on this session's opus model: dispatch a named agent instead (model: \"sonnet\" for a build, \"opus\" for review)"
```

The same call on a sonnet session, or with `LOOPKIT_LEVEL=L1`, prints nothing.

## Tests and mutation

```
$ python3 -W error::DeprecationWarning -m unittest tests/test_dispatch_guard.py
Ran 14 tests
OK
```

Written first: 11 of 14 failed against the previous hook. Mutation, by hand, one at a time, each reverted (5 of 5 killed): the
no-model rule removed; the pin lookup ignored; the fork rule removed; the scope widened to L1; the `<` skip removed.

```
mutation: 5 of 5 killed
```

## Replay

Every Agent/Task call of the last 24 hours in this machine's session transcripts, each judged as an L3 session on that
session's real model at that point (an upper bound: L0 and L1 sessions are included, and the guard allows them).

```
files=905 total=813 refused=83
refused by rule: no model 81 (general-purpose 52, no type 25, one custom type 4), fork 2
```
