# Page gate: live evidence

The hook run as Claude Code runs it: hook JSON on stdin, in a synthetic temp git repo whose `skills/write-goal/scripts/check-page.py`
is a stub (`tests/fixtures/stub-check-page.py`) with `STUB_EXIT` and `STUB_OUT` set per run. `LOOPKIT_LEVEL=L3 LOOPKIT_SESSION=x` unless noted.

## A report is refused while the page is stale

```
$ echo '{"tool_name":"Bash","tool_input":{"command":"python3 skills/write-goal/scripts/progress.py g report merged 5 \"done\""},"cwd":"/tmp/synthetic-repo"}' | STUB_EXIT=1 STUB_OUT='page "g" is out of date: as of 10:00, the progress file at 11:00; rebuild it with page.py g.' python3 hooks/page_gate.py
{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "loopkit: the goal's page is stale or broken, so this report is not recorded yet:\npage \"g\" is out of date: as of 10:00, the progress file at 11:00; rebuild it with page.py g.\nrebuild it with page.py g (local only; pages stay local), then report again."}}
[exit 0]
```

## The same command with a passing page, at L1, or with no page yet is allowed

```
$ ... STUB_EXIT=0 python3 hooks/page_gate.py
[exit 0]
$ ... LOOPKIT_LEVEL=L1 STUB_EXIT=1 python3 hooks/page_gate.py
[exit 0]
$ ... STUB_EXIT=1 STUB_OUT='page "g" has no HTML at docs/plans/x-page.html.' python3 hooks/page_gate.py
page_gate: check-page.py exit 1, no page or no verdict; allowing
[exit 0]
```

## Mutation: 6 of 6 killed (round 1 added the last two)

Each mutant applied alone, the named test run, then reverted.

```
level check removed (L1 gated)            -> test_no_level_and_low_levels_allowed FAILED
"blocker" added to the gated kinds        -> test_other_kinds_and_other_commands_allowed FAILED
missing-page text no longer fails open    -> test_missing_page_fails_open FAILED
reader replaced by cmd.split()            -> test_wrapped_forms_refused FAILED
interpreter flags no longer skipped       -> test_interpreter_flags_and_launchers_are_read_through FAILED
killpg replaced by p.kill()               -> test_timeout_kills_the_children_too ERROR (the child outlived the timeout)
```

Round 2 (3 tests red against the round 1 head, then green): `cd "$(git rev-parse --show-toplevel)" && ...`, `cd $W` and
`cd "$UNSET"` now use the session's folder and are refused; `python3.14t`, `pypy3`, `pypy` and `python` are read; the deadline
is clamped to 1..20 s (a non-finite value is 20 s).

Round 1 tests were written first and shown red against the previous head (3 failed: interpreter flags and `uv run`, the
child left behind by a timeout, one deadline for the whole command), then the code was changed and they passed.

The tests were written after the first version of the hook, not before; each test was shown to fail by the mutant that removes
the behavior it pins.
