# Heavy guard: the repo decided from the path (live run)

Hook JSON piped into `python3 hooks/heavy_guard.py`, with `PATH` first holding a fake `git` that sleeps 60 s (the hook's
10 s git timeout applies as shipped), a synthetic list, and a synthetic folder layout. Machine load average during the
run: 30 to 34. None of the refusals below asked git: the path decided.

```
$ cat <tmp>/bin/git
#!/bin/sh
exec sleep 60
$ cat <tmp>/lock.checks
[repo <tmp>/app]
make pre-queue
bash pre-queue
node q.mjs
bun q.mjs
pytest $
tsc
$ ls -a <tmp>/app.worktrees/a/b          # a two-level worktree folder, with a .git file
.git
```

Each run: `printf '{"tool_name":"Bash","tool_input":{"command":"<cmd>"},"cwd":"<folder>"}' | HEAVY_LOCK=<tmp>/lock PATH=<tmp>/bin:$PATH python3 hooks/heavy_guard.py`

A script run by an interpreter from its own folder (here `<tmp>/app/sub`) with a lone flag is refused:

```
== bash pre-queue -h in app/sub
{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "heavy guard: `bash pre-queue` is on the heavy-check list for this repo: run it as `heavy app bash pre-queue -h` so one runs at a time."}}
exit 0
elapsed 0.04s

== node q.mjs --help in app/sub
{"hookSpecificOutput": {... "heavy guard: `node q.mjs` is on the heavy-check list for this repo: run it as `heavy app node q.mjs --help` ..."}}
exit 0

== bun q.mjs --help in app/sub
{"hookSpecificOutput": {... "heavy guard: `node q.mjs` is on the heavy-check list ... `heavy app bun q.mjs --help` ..."}}
exit 0
```

The real version questions pass (no output, exit 0, 0.04 s each):

```
== tsc --version in app/sub
exit 0
== node /x/node_modules/.bin/tsc -v in app/sub
exit 0
== make --help in app/sub
exit 0
```

The repo is still decided from the path, and the worktree named for its folder with a `.git` entry:

```
== make pre-queue in app.worktrees/a/b
{"hookSpecificOutput": {... "run it as `heavy b make pre-queue` so one runs at a time."}}
exit 0
elapsed 0.03s
```

A folder outside every listed path (the sibling `app2`) has no path to decide it: git is asked, hangs, times out after 10 s, and
the guard fails open, as before (the test `test_slow_git_times_out_and_fails_open` runs this once, 10.5 s):

```
== make pre-queue in app2
exit 0
elapsed 10.05s
```
