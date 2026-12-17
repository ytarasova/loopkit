# Heavy guard: the repo decided from the path (live run)

Hook JSON piped into `python3 hooks/heavy_guard.py`, with `PATH` first holding a fake `git` that sleeps 60 s (the hook's
own 10 s git timeout is the default, not overridden), a synthetic list, and a synthetic folder layout. Machine load
average during the run: 33 (`python3 -c pass` took 0.02 s).

```
$ cat <tmp>/bin/git
#!/bin/sh
exec sleep 60
$ cat <tmp>/lock.checks
[repo <tmp>/app]
make pre-queue
tsc
$ ls -d <tmp>/app/sub <tmp>/app.worktrees/x <tmp>/app2        # plain folders, no git repo anywhere
```

Each run: `printf '{"tool_name":"Bash","tool_input":{"command":"<cmd>"},"cwd":"<folder>"}' | HEAVY_LOCK=<tmp>/lock PATH=<tmp>/bin:$PATH python3 hooks/heavy_guard.py`

```
== make pre-queue in app.worktrees/x          (the worktree layout: refused, git never asked)
{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "heavy guard: `make pre-queue` is on the heavy-check list for this repo: run it as `heavy x make pre-queue` so one runs at a time."}}
exit 0
elapsed 0.04s

== make pre-queue in app/sub                  (under the repo: refused)
{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", ... run it as `heavy app make pre-queue` ...}}
exit 0
elapsed 0.04s

== tsc --version in app.worktrees/x           (a lone version flag: allowed, no output)
exit 0
elapsed 0.04s

== make pre-queue in app2                     (a sibling, not under app/ or app.worktrees/: no path decides,
                                               git is asked, hangs 10 s, times out, fails open: allowed)
exit 0
elapsed 10.05s
```

Before the change, the first run waited out git's 10 s timeout and was allowed (the 0.14.16 `repo_of` returned
`(None, None)`); the test `test_path_decides_with_git_hanging` failed red on that code (see the PR's Assurance).
`tsc -v -p x` in `app.worktrees/x` is still refused (`heavy x tsc -v -p x`).
