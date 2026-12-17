# Heavy guard: the repo decided from the path (live run)

Hook JSON piped into `python3 hooks/heavy_guard.py`, with `PATH` first holding a fake `git` that sleeps 60 s (the hook's
10 s git timeout applies as shipped), a synthetic list, and a synthetic folder layout. Machine load average during the
run: 44, so the 1 to 8 s elapsed times are Python start-up under load; none of those runs asked git.

```
$ cat <tmp>/bin/git
#!/bin/sh
exec sleep 60
$ cat <tmp>/lock.checks
[repo <tmp>/app]
make pre-queue
bash scripts/pre-queue.sh
pytest $
tox
tsc
$ ls -a <tmp>/app.worktrees/a/b          # a two-level worktree folder, with a .git file
.git
```

Each run: `printf '{"tool_name":"Bash","tool_input":{"command":"<cmd>"},"cwd":"<folder>"}' | HEAVY_LOCK=<tmp>/lock PATH=<tmp>/bin:$PATH python3 hooks/heavy_guard.py`

```
== make pre-queue in app.worktrees/a/b        (refused, git never asked; named for the folder with .git: `b`)
{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "heavy guard: `make pre-queue` is on the heavy-check list for this repo: run it as `heavy b make pre-queue` so one runs at a time."}}
exit 0

== tsc --version in app.worktrees/a/b         (a lone version flag: allowed, no output)
exit 0

== bash scripts/pre-queue.sh -h in app.worktrees/a/b   (a script may ignore -h: refused)
{"hookSpecificOutput": {... "permissionDecisionReason": "heavy guard: `bash scripts/pre-queue.sh` is on the heavy-check list ... run it as `heavy b bash scripts/pre-queue.sh -h` ..."}}
exit 0

== pytest -v in app/sub                       (-v is verbose for pytest: refused)
{"hookSpecificOutput": {... "heavy guard: `pytest $` is on the heavy-check list for this repo: run it as `heavy app pytest -v` ..."}}
exit 0

== tox -v in app/sub                          (refused)
{"hookSpecificOutput": {... "heavy guard: `tox` is on the heavy-check list for this repo: run it as `heavy app tox -v` ..."}}
exit 0

== make pre-queue in app2                     (a sibling, not under app/ or app.worktrees/: no path decides,
                                               git is asked, hangs, times out after 10 s, fails open: allowed)
exit 0
elapsed 10.05s
```

Before the first change, a listed check in `app.worktrees/x` waited out git's 10 s timeout and was allowed (`repo_of`
returned `(None, None)`); the tests `test_path_decides_with_git_hanging` and the rest were red on that code (see the PR's
Assurance).
