# Dispatch guard: live evidence

The hook run as Claude Code runs it: hook JSON on stdin, `LOOPKIT_LEVEL=L3 LOOPKIT_SESSION=x` for a level session.
The Agent tool's input fields (`prompt`, `description`, `subagent_type`, `model`) and the common `transcript_path` are
as the hooks reference lists them.

## An opus build step in a level session is refused

```
$ echo '{"tool_name":"Agent","tool_input":{"model":"opus","subagent_type":"general-purpose","prompt":"Build the X hook and its tests."},"cwd":"/tmp"}' | LOOPKIT_LEVEL=L3 LOOPKIT_SESSION=x python3 hooks/dispatch_guard.py
{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "loopkit: a build step does not run on opus or fable. The owner: \"can we make sure we don't use opus models for actual buildin\" and \"that should be part of loopkit\". Dispatch it with model: \"sonnet\" (or \"haiku\" when mechanical); opus is for design, diagnosis and review."}}
[exit 0]
```

## Sonnet, a review prompt on opus, and a session with no level are allowed

```
$ echo '{"tool_name":"Agent","tool_input":{"model":"sonnet","subagent_type":"general-purpose","prompt":"Build the X hook and its tests."},"cwd":"/tmp"}' | LOOPKIT_LEVEL=L3 LOOPKIT_SESSION=x python3 hooks/dispatch_guard.py
[exit 0]
$ echo '{"tool_name":"Agent","tool_input":{"model":"opus","subagent_type":"general-purpose","prompt":"Fresh-context review of the diff."},"cwd":"/tmp"}' | LOOPKIT_LEVEL=L3 LOOPKIT_SESSION=x python3 hooks/dispatch_guard.py
[exit 0]
$ echo '{"tool_name":"Agent","tool_input":{"model":"opus","subagent_type":"general-purpose","prompt":"Build the X hook and its tests."},"cwd":"/tmp"}' | env -u LOOPKIT_LEVEL -u LOOPKIT_SESSION python3 hooks/dispatch_guard.py
[exit 0]
```

## Tests and mutation

```
$ python3 -W error::DeprecationWarning -m unittest tests/test_dispatch_guard.py
Ran 10 tests in 1.104s
OK
```

Mutation, by hand, one at a time, each reverted (7 of 7 killed): `fable` dropped from the model pattern; the build-step
prompt check removed; `Plan` dropped from the exempt types; the transcript fallback removed; the level check removed; the
transcript read oldest line first instead of last; `Task` dropped from the tool names.

```
mutation: 7 of 7 killed
```

The kit suite, once, under the kit heavy lock: `goal kit ok`.
