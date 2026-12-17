# Level from ade's level file: live evidence

A running session has no `LOOPKIT_*` env (ade sets it only when it starts a session) and a builder worktree has no master
plan, so `level()` gave no level and the shell-write refusal was off. Now `level()` asks tmux for the session and reads
ade's level file.

## Before: 39de803 (0.14.30) gives no level in a running ade session

In an ade session with `TMUX` set, `LOOPKIT_LEVEL` unset, a worktree with no master plan:

```
$ python3 -c "import sys; sys.path.insert(0,'hooks'); import level, shell_guard; print(level.level('.')); print(shell_guard.judge(\"sed -i 's/a/b/' x.txt\", '.'))"
None
None
```

## After, live: this session (tmux session `<session>`, level file says L3)

```
$ echo "LOOPKIT_LEVEL=${LOOPKIT_LEVEL-unset} ADE_STATE=${ADE_STATE-unset}"; tmux -S "${TMUX%%,*}" display-message -p -t "$TMUX_PANE" '#{socket_path}|#{session_name}'
LOOPKIT_LEVEL=unset ADE_STATE=unset
<ade socket>|<session>
$ python3 -c "import sys; sys.path.insert(0,'hooks'); import level, shell_guard; print(level.level('.')); r = shell_guard.judge(\"sed -i 's/a/b/' x.txt\", '.'); print('refused' if r else 'ALLOWED'); print('allowed' if not shell_guard.judge('git status', '.') else 'REFUSED git status')"
{'level': 'L3', 'session': '<session>', 'parent': '<orchestrator session>'}
refused
allowed
```

(The calls only read; nothing ran `sed`.)

## After, from a fresh clone of the branch (the /reload-plugins case: no restart)

A fresh `git clone --branch kit/0.14-level-from-ade`, a fake `tmux` on PATH (tests/fixtures/fake-tmux.sh), a temp
`ADE_STATE` with `ade-levels/demo` = `LOOPKIT_LEVEL=L3`, `LOOPKIT_PARENT=lead`, `TMUX` and `TMUX_PANE` set, no `LOOPKIT_*`:

```
$ git log --oneline -1
9a123a7 loopkit: guards read a session's level from ade's level file through tmux
$ env -u LOOPKIT_LEVEL -u LOOPKIT_SESSION PATH=$S/bin:$PATH ADE_STATE=$S/st TMUX=/synthetic/sock,1,0 TMUX_PANE=%1 FAKE_TMUX_OUT='/synthetic/sock|demo' python3 -c "..."
{'level': 'L3', 'session': 'demo', 'parent': 'lead'}
refused
allowed
```

## Tests red on 39de803, green on the branch

On 39de803 with the new tests: 5 errors and 5 failures (the ade-file cases, the shell guard's `sed -i` case); the
`>/dev/null|head` case failed on the shell guard until its one-line fix.

## Mutation (7 of 7 killed)

Each applied alone to `hooks/level.py`, `tests/test_level.py` run, then reverted: the socket check off (killed by
`test_socket_mismatch_is_none`); the `~term` strip removed (`test_term_suffix_is_stripped`); the name pattern allowing `/`
(`test_a_name_cannot_walk_out_of_the_levels_dir`); the name length 65 (`test_session_name_must_fit_the_pattern`); ade's file read
before the env (`test_env_level_wins_over_the_file`); the tmux timeout 99 s (`test_tmux_timeout_is_none_and_fast`); `~/.local/state`
before `$XDG_STATE_HOME` (`test_xdg_state_home_comes_before_the_home_default`). Two mutants (the `/` and 65) lived at first,
because the file the name pointed at did not exist; the tests now create it, and both died.

## Replay of the last 24 h of real Bash commands at L3

32,329 commands in the last 24 h (30,780 unique) through `shell_guard.judge` with `LOOPKIT_LEVEL=L3`. 3,150 refused:
3,063 shell writes, 68 pattern kills and 19 force-pushes (the numbers grow as the transcripts do). One false refusal found, and fixed in this PR:
`cmd 2>/dev/null|head` (a device redirect glued to a pipe), 3 commands. Every other write refusal holds a real
redirect to a file, `tee`, `sed -i` or a script writing a file; none is a commit message, a `gh`, `ade send`, `heavy`
or `timeout` command with no write in it. Refused shapes, synthetic: `cmd > <file>`, `cmd >> <file>`,
`cat > <file> <<EOF`, `{ cat <file>; printf …; } > <file>`, `sed -i '' … <file>`, `heavy <who> bash -c 'make … > <log>'`,
`python3 - <<EOF` with `open(<file>, 'w')`, `tee <file>`.
