# Shared command reader: live evidence

The three Bash guards (`hooks/heavy_guard.py`, `hooks/shell_guard.py`, `hooks/page_gate.py`) read a command with one reader, in
`hooks/heavy_guard.py`. This round: it sees what was hidden from it, and an unreadable command is refused at L2 and L3.
Everything below is synthetic (temp git repos, a stub `check-page.py`); the replay's raw output stays on the author's machine.

## Red first, on the base commit (4306e4b hooks, the new tests)

```
$ python3 -W error::DeprecationWarning -m unittest tests/test_shell_guard.py tests/test_heavy_guard.py tests/test_page_gate.py
test_shell_guard: FAILED (failures=3, errors=1): test_hidden_commands_are_read, test_hidden_writes_are_refused_at_a_level,
  test_unreadable_commands_are_refused_at_l2_and_l3, test_the_level_is_read_only_when_the_command_needs_it (error)
test_heavy_guard: FAILED (failures=1): test_a_check_hidden_in_eval_xargs_or_a_fed_shell_is_read
test_page_gate:   FAILED (failures=3): test_a_report_hidden_in_eval_xargs_or_a_fed_shell_is_read,
  test_the_level_is_read_only_when_a_report_is_there, test_uv_run_value_options_are_skipped
```

The second batch (sudo, setsid, trap, find -exec, parallel, watch, su -c, ssh, and the 280 KB timing test), red before the code
for it: shell guard 4 failures (3 wrapper tests and the timing test, 1.08 s), heavy guard 1, page gate 1.

## What is read and what is refused (the hook, as Claude Code runs it, at L3)

```
dash -c 'git push -f'                         refused: never force-push ...
xargs pkill                                   refused: kill your own pids only ...
bash <<'EOF' / echo x > f / EOF               refused: ... `cmd > file` is a shell write ...
eval 'echo x > f'                             refused: ... a shell write ...
echo 'git push -f' | sh                       refused: never force-push ...
find . -exec git push -f {} \;                refused: never force-push ...
ssh host 'git push -f'                        refused: never force-push ...
eval "$CMD"                                   refused: ... write it as a plain command.
curl -s x | bash                              refused: ... write it as a plain command.
cat s.sh | sh                                 refused: ... write it as a plain command.
some | bash -s                                refused: ... write it as a plain command.
trap "$X" EXIT / ssh host "$CMD"              refused: ... write it as a plain command.
the same unreadable ones at L1, L0, no level  allowed
xargs rm / bash scripts/x.sh / echo hi | cat  allowed (and the 16 commands the owner listed, plus 30 more, in test_no_false_refusals)
```

## Mutation: 11 of 11 killed

Each mutant applied alone, the named tests run, then reverted (`git checkout -- hooks`).

```
eval read off (`eval` -> `evalX`)                       -> shell test_hidden_commands_are_read, heavy and page eval tests FAILED (5)
heredoc-fed shell not read (`and False`)                -> heavy and page heredoc tests FAILED (2)
unreadable refusal off (`if False and lv`)              -> test_unreadable_commands_are_refused_at_l2_and_l3 FAILED, level test ERROR
shell guard level read first (early return removed)     -> test_the_level_is_read_only_when_the_command_needs_it FAILED
xargs option skip off (`set()` for XARGS_VALUE)         -> test_hidden_commands_are_read FAILED
uv value skip off (`i += 1`)                            -> page test_uv_run_value_options_are_skipped, heavy uv case FAILED
pipe-fed unreadable allowed (`return [], False`)        -> test_unreadable_commands_are_refused_at_l2_and_l3 FAILED
dash and ksh removed from SHELLS                        -> shell test_hidden_commands_are_read, page eval test FAILED
page gate level read first (early return removed)       -> test_the_level_is_read_only_when_a_report_is_there FAILED
sudo wrapper off (`sudoX`)                              -> shell and heavy wrapper tests FAILED
re-scan per command (heredoc_scripts called per word)   -> test_a_280_kb_command_is_judged_in_under_a_second FAILED (18.8 s CPU)
```

## Speed

Profiled first: the reader was linear (160 KB in 0.6 s, 320 KB in 1.3 s) but slow by a constant: the shell guard walked the
command three times and parsed the heredoc line twice, and the heavy guard recomputed each word's forms for every list line.
CI then measured the heavy guard at 1.44 s (a slower runner), so: one walk per judge, the parse of a text cached (the walk and
the redirect check read the same one), `last_command` and the forms memoized, a heredoc line with no shell or interpreter
word in it not parsed for one, and a repeated command judged once. A 280 KB command (35,000 `echo a; ` and a quoted heredoc)
is now judged in about 0.26 s of CPU (shell guard), 0.06 s (heavy guard) and 0.07 s (page gate); 28,000 distinct commands
(353 KB): 0.28, 0.34 and 0.06 s. The tests count CPU time, so a loaded machine does not fail them. The re-scan mutant
(`heredoc_scripts` per command) still fails the test: 88 s.

## Replay: the last 24 h of real Bash commands through `shell_guard.judge` at L3

The level is forced with `LOOPKIT_LEVEL=L3 LOOPKIT_SESSION=replay`. The base commit and this branch, the same transcripts:

```
base 4306e4b : commands 33713, unique 32087, refused 3124
this branch  : commands 33676, unique 32053, refused 3134
this branch, by rule: shell write 3037, pattern kill 68, force-push 19, "write it as a plain command" 10
refused here and not on the base: 10, all "write it as a plain command"; refused on the base and not here: 0
```

(The two runs read transcripts that were growing; the 34 commands that differ in the totals are new commands, none refused on the base only.)

The 10: four `eval "$(<script> | sed ...)"` startup lines, five loops that run `eval "$K $c"`, and one
`sed ... | sh` inside `sh -c`. Each is a command whose inside cannot be read, which is the rule. WRONG (a legitimate form
refused): 0. The legit forms in the replay, refused only for a real file write inside, as on the base: `heavy <who> <cmd>`
(0 write-free refused), `timeout ... bash -c` (0), `gh ... | jq` (0), `ade send` with quotes (0), `git commit` with a heredoc (0).
Refused shapes, synthetic: `cmd > <file>`, `cat > <file> <<EOF`, `sed -i '' ... <file>`, `heavy <who> bash -c 'make ... > <log>'`,
`python3 - <<EOF` with `open(<file>, 'w')`, `tee <file>`, `pkill -f <pattern>`, `git push --force-with-lease`.

## Round 1 of the review (blocker and follow-ups)

The review found one blocker: `eval "$(<script> | sed ...)"` was refused as unreadable, though its body is walked (a write
inside it is caught). Now an `eval` whose arguments are each only a `$( )` or backtick substitution is read through the
bodies; what they print cannot be read, so this is an accident guard, not an adversarial one. `eval "$X"`, `eval "$K $c"`,
`eval "$(a) b"` and `eval $'echo x > f'` (`$'..'` has its own mask letter, Q) stay refused. Also in this round:

- `bash -c "$CMD"` (any shell `-c` string that starts with a bare variable) is refused like `eval "$X"`; `bash -c "$HOME/x.sh"` is not.
- The pipe-into-shell refusal stays, on purpose (the README says so).
- `ssh host '<cmd>'` is read for force-push only; its writes and kills are not this machine's.
- `builtin` and `doas` are stripped like `sudo`; `trap -- 'cmd' EXIT` is read; `bash <<< 'cmd'` is read like a heredoc.
- The refusal names the unreadable part and the readable form (`eval "$X"`: run the command itself, or `eval "$(<cmd>)"` with
  `<cmd>` written out; `curl x | bash`: download it with `curl -o <file>`, read it, then `bash <file>`; `cat f | sh`: `bash f`;
  `trap "$X"`, `ssh host "$CMD"`: write the command out).
- Deep nesting fails closed: past 50 nested reads the shell guard refuses with "too deeply nested to read; write it as a plain
  command" at L2 and L3 (allowed at L0, L1 and with no level); the heavy guard and the page gate stop reading there and do not
  refuse or fail. The depth is checked before each recursion, so no RecursionError reaches the hook's fail-open.

Mutation, this round: 9 of 9 killed (eval of only substitutions off, `bash -c "$CMD"` allowed, `builtin` not stripped,
`doas` not stripped, `trap --` not skipped, here-strings not read, the depth check off, the ssh force-push reading off, `$'..'`
masked as X).

### Replay on the new head (the last 24 h, L3, every project; then the ark projects alone)

```
every project: commands 37264, unique 35361, refused 3106
  write: python writing a file 1260, cmd > <file> 1005, sed -i 233, cmd >> <file> 220, cat > <file> <<EOF 219, tee <file> 64, other 8
  pattern kill 69, force-push 19
  "write it as a plain command" 9: eval of a variable 6 (five loops that run eval "$K $c", one eval "$TLINES"),
    a variable as the -c string 2 (bash -c "$CMD", sh -c "$SH"), a pipe into a shell 1 (sed ... | sh)
ark projects: commands 17874, unique 17157, refused 1920
  python writing a file 878, cmd > <file> 563, cmd >> <file> 151, sed -i 138, cat > <file> <<EOF 120, tee <file> 37, other 5
  pattern kill 27, "write it as a plain command" 1 (sed ... | sh inside sh -c)
```

The shapes the owner named, in the ark projects: `heavy <who> timeout <n>m make ...` (54 seen, 15 refused, all real writes),
`ade send` with quoted multi-line text (84 seen, 64 refused for a real write elsewhere in the command), `gh ... --jq` with pipes
(295, 14), for-loops over sessions (327, 68) and `cd <worktree> && ...` (12,052, 1,413, one of them the `sed ... | sh`
above): no write-free refusal in any shape. The `eval "$(bash scripts/stack-env.sh | sed ...)"` startup line was not in
the window (it had aged out); the same forms judged directly at L3 are allowed.

## Round 2 delta review (final): two blockers and follow-ups, folded

- B1: OpenSSH reads options after the host too and drops `--`, so `ssh h -t git push -f` and `ssh h -- git push -f` hid a
  force-push; the options after the host and a `--` are skipped (refused in every session). F5: `-P` takes a value.
- B2: an `eval` or `-c` text made only of substitutions is read through their bodies, except when a body's first command
  is `curl` or `wget`: that is a download, refused at L2 and L3 with the download text (`eval "$(curl -s u)"`,
  `sh -c "$(curl -fsSL u)"`); `eval "$(ssh-agent -s)"` and `bash -c "$(cat f)"` stay allowed (the eval-output limit is documented).
- F1: a first word that starts with an expansion and has more after it is unknown (`eval "$(a)b"`, `bash -c "${PRE}${CMD}"`);
  `$HOME/x.sh`, `${D}/run.sh`, `x=$1 make` are known. The masks are now two sentinel characters (U+2460, U+2461), so a command
  named `Xvfb` or `Qt5` can never collide with a mask.
- F3: a remote `ssh` chain past the depth limit is refused (as a force-push is), in every session.
- Follow-ups, not built: F2 (`$'...'` decoded instead of masked) and F4 (ssh is stricter than the other readers on substitutions).

Mutation, this round: 6 of 6 killed (ssh options after the host not skipped, `-P` not a value option, the fetch check off,
the mixed-word rule off, the masks back to X and Q, the remote depth check off).

Replay on this head against a5be7dd, the same transcripts, L3, every project and the ark projects:

```
every project: refused 3088 on both; new refusals 0; refusals dropped 0
ark projects : refused 1893 on both; new refusals 0; refusals dropped 0
```

## Owner note

`eval "$(<script> | sed 's/^/export /')"` (loading a script's variables) is allowed: its body is read. `eval "$VAR"`,
`bash -c "$VAR"` and a script piped into a shell from `curl`, `cat` or another command are refused at L2 and L3; write the
command out as a plain command.
