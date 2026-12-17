# Dispatch description: live evidence

The hook run as Claude Code runs it: hook JSON on stdin, `LOOPKIT_LEVEL=L3 LOOPKIT_SESSION=x` for a level session, the
transcript a JSONL file whose last assistant line names the session's model (opus here). A refusal is a deny JSON on
stdout; an allow prints nothing.

```
$ python3 hooks/dispatch_guard.py   # tool_name Agent, an opus session, L3 unless noted
{"subagent_type":"general-purpose","model":"opus","description":"Review the diff"}  -> (nothing: allowed)
{"subagent_type":"general-purpose","model":"opus","description":"build x"}         -> deny: "start the description with review/design/diagnose/research/audit/verify, or use model: \"sonnet\" for a build"
{"subagent_type":"fork","description":"Diagnose the gate"}                         -> (nothing: allowed; 0.14.38 refused every fork)
{"subagent_type":"fork","description":"port x"}                                    -> deny: the same text
{"subagent_type":"general-purpose","model":"sonnet","description":"build x"}       -> (nothing: allowed)
{"subagent_type":"general-purpose","description":"Review x"}                        -> deny: "name the model: model: \"sonnet\" for a build, \"opus\" for review, design or diagnosis" (the no-model rule, judged first)
{"subagent_type":"general-purpose","model":"opus","description":"build x"}, L1     -> (nothing: allowed)
{"subagent_type":"Explore","model":"opus","description":"build x"}                 -> (nothing: allowed)
```

## Tests and mutation

Tests were written first: 8 of 21 failed on 77c9d27 (0.14.38) before the hook changed; all 21 pass after.

Mutation, by hand, one at a time, each reverted (6 of 6 killed): the first-word check loosened to a prefix match; opus
detection narrowed to the word `opus` (this one first survived: the tests refused only lower-case `opus`; refusals for
`FABLE`, `Opus` and `claude-fable-5-2` were added, and it is killed); the fork rule made to ignore the session model; the
fork rule made to ignore the description; the pin path made to allow every pin; punctuation stripping narrowed to spaces.

```
mutation: 6 of 6 killed
```

## Replay

Every Agent/Task call of the last 24 hours in this machine's session transcripts (all projects), each judged as an L3
session on that session's real model at that point (an upper bound: L0 and L1 sessions are included, and the guard allows
them). The rewrite prefixes the matching word (Review, Design, Diagnose, Research, Audit, Verify) to the description of a
dispatch whose description or prompt opening is such a task.

```
files=976 dispatches=875
(a) refused as written: 230
      no-model rule (unchanged from 0.14.38): 69
      description rule: 161 (explicit opus or an opus-pinned type 159, fork 2)
(b) description-rule refusals that are real reviews/designs/audits: 132; still refused after the rewrite: 0
    refused after the rewrite: 98 = 69 no-model + 29 description refusals that are not such a task
      (owner-reader passes 18, implementers, UX walks, forks that own a build)
```
