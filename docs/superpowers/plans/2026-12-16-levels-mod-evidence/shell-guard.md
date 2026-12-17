# Shell guard: live evidence

The hook run as Claude Code runs it: hook JSON on stdin, in a synthetic temp repo, `HOME` a temp dir, `GIT_CONFIG_GLOBAL=/dev/null`.

## A force-push is refused with no level in the env

```
$ echo '{"tool_name":"Bash","tool_input":{"command":"git push --force origin main"},"cwd":"/tmp/synthetic-repo"}' | python3 hooks/shell_guard.py
{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "never force-push without Yana: push a new branch instead, or ask"}}
[exit 0]
```

## A plain push is allowed

```
$ echo '{"tool_name":"Bash","tool_input":{"command":"git push origin main"},"cwd":"/tmp/synthetic-repo"}' | python3 hooks/shell_guard.py
[exit 0]
```

## A commit message that mentions --force is allowed

```
$ echo '{"tool_name":"Bash","tool_input":{"command":"git commit -m \"never use --force\""},"cwd":"/tmp/synthetic-repo"}' | python3 hooks/shell_guard.py
[exit 0]
```

## At L3, `sed -i` is refused and a test report is allowed

```
$ echo '{"tool_name":"Bash","tool_input":{"command":"sed -i s/a/b/ notes.md"},"cwd":"/tmp/synthetic-repo"}' | LOOPKIT_LEVEL=L3 LOOPKIT_SESSION=x python3 hooks/shell_guard.py
{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "loopkit: files change through the Read, Edit and Write tools, never the shell (the owner: \"this is SOP! not a one off ask\"). A program's own output file (a test report, a build artifact, a tool's -o) is fine."}}
[exit 0]
$ echo '{"tool_name":"Bash","tool_input":{"command":"pytest --junitxml=r.xml"},"cwd":"/tmp/synthetic-repo"}' | LOOPKIT_LEVEL=L3 LOOPKIT_SESSION=x python3 hooks/shell_guard.py
[exit 0]
```

## With no level, a shell write is allowed

```
$ echo '{"tool_name":"Bash","tool_input":{"command":"echo x > f"},"cwd":"/tmp/synthetic-repo"}' | python3 hooks/shell_guard.py
[exit 0]
```
