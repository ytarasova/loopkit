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
{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "loopkit: files change through the Read, Edit and Write tools, never the shell (the owner: \"this is SOP! not a one off ask\"). `cmd > file` is a shell write: use the program's own output flag. A program's own output file (a test report, a build artifact, a tool's -o) is fine."}}
[exit 0]
$ echo '{"tool_name":"Bash","tool_input":{"command":"pytest --junitxml=r.xml"},"cwd":"/tmp/synthetic-repo"}' | LOOPKIT_LEVEL=L3 LOOPKIT_SESSION=x python3 hooks/shell_guard.py
[exit 0]
```

## With no level, a shell write is allowed

```
$ echo '{"tool_name":"Bash","tool_input":{"command":"echo x > f"},"cwd":"/tmp/synthetic-repo"}' | python3 hooks/shell_guard.py
[exit 0]
```

## After review: what a wrapper, a heredoc, a mirror push and arithmetic do

Run on the final head with `LOOPKIT_LEVEL=L3 LOOPKIT_SESSION=x`; the reason is cut to its first words here ("force" is the
force-push reason, "write" the shell-write reason); no line means allowed, exit 0.

```
git push --mirror origin                                  -> deny (force)
heavy w git push -f                                       -> deny (force)
heavy w sed -i s/a/b/ f                                   -> deny (write)
bash <<EOF / git push -f / EOF                            -> deny (force)
python3 - <<'EOF' / open('f','w').write('x') / EOF        -> deny (write)
node <<'EOF' / require('fs').writeFileSync('f','x') / EOF -> deny (write)
python3 - <<'EOF' / print(1) / EOF                        -> allowed
git commit -F - <<'EOF' / msg / EOF                       -> allowed
(( n > 0 )) && echo y                                     -> allowed
echo $(( 3 > 2 ))                                         -> allowed
echo x > f                                                -> deny (write)
```

## A pattern kill is refused with no level, a kill by pid is not

```
pkill -f test_goal_kit.py          -> deny (kill your own pids only (kill <pid>); a pattern kill can stop other sessions' work)
bash -c 'killall node'             -> deny (same reason)
kill -9 $(pgrep x)                 -> deny (kill your own pids only: kill <pid>, kill $!, kill $pid or kill %1; a pattern or group kill can stop other sessions' work)
kill -9 -1, kill 0, kill -- -1234  -> deny (same reason: a signal to -1 reaches every process the user owns; 0 and -N are groups)
kill -9 -$(cat pgidfile)           -> deny (same reason: a target is read as written, a substitution cannot hide)
kill 123, kill -TERM 123, kill %1  -> allowed
kill "$pid", kill $!, kill -l 0    -> allowed
echo "pkill x"                     -> allowed
```
