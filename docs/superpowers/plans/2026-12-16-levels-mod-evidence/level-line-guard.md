# Level-line guard: live evidence

The hook run as Claude Code runs it: hook JSON on stdin, `LOOPKIT_LEVEL=L3 LOOPKIT_SESSION=x` in the env, in a synthetic git repo `$R`
holding `docs/plans/2026-12-17-x-master.md` with the header `Level: L3. Parent: boss.`. No line but the exit means allowed.

```
$ echo '{"tool_name":"Edit","tool_input":{"file_path":"$R/docs/plans/2026-12-17-x-master.md","old_string":"Level: L3.","new_string":"Level: L1."},"cwd":"$R"}' | LOOPKIT_LEVEL=L3 LOOPKIT_SESSION=x python3 hooks/code_edit_guard.py
{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "loopkit: a session does not change its own level. The Level line of a master plan is set by the parent; ask it (ade send <parent>) if it is wrong."}}
[exit 0]
$ echo '{"tool_name":"Edit","tool_input":{"file_path":"$R/docs/plans/2026-12-17-x-master.md","old_string":"Kit: 0.14.30","new_string":"Kit: 0.14.31"},"cwd":"$R"}' | LOOPKIT_LEVEL=L3 LOOPKIT_SESSION=x python3 hooks/code_edit_guard.py
[exit 0]
$ echo '{"tool_name":"Write","tool_input":{"file_path":"$R/docs/plans/2026-12-17-x-master.md","content":"# Master\n\nno level\n"},"cwd":"$R"}' | LOOPKIT_LEVEL=L3 LOOPKIT_SESSION=x python3 hooks/code_edit_guard.py
{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "loopkit: a session does not change its own level. The Level line of a master plan is set by the parent; ask it (ade send <parent>) if it is wrong."}}
[exit 0]
```

## Mutation: 3 of 3 killed

| Mutant | Killed by |
|---|---|
| MultiEdit reads only its first edit | test_multiedit_second_edit_changing_the_level_line_refused |
| any `.md` file counts, not only `*-master.md` | test_level_line_rule_needs_a_master_plan_and_a_level |
| the Level line is searched in the whole file, not before the first `## ` | test_edit_of_another_line_allowed (after a first run in which this mutant survived and the test gained a plan with a Level line only after its first `## `) |

```
mutation: 3 of 3 killed
```

## After Opus round 1: the strictest of several dated masters, and the folds

Four more hand mutants, each reverted: `min` for `max` in the strictest-level rule (test_two_dated_masters_give_the_strictest_level);
`lower()` removed from the `-master.md` match (test_master_plan_name_is_matched_ignoring_case); the early return for a subagent's
non-master edit removed (test_subagent_edit_of_a_non_master_file_reads_no_level); the CRLF normalisation removed
(test_identical_crlf_write_allowed).

```
mutation: 7 of 7 killed
```

The blocker end to end is test_a_second_dated_plan_file_does_not_remove_the_level: with the level read from the plan (no env
level), the main thread Writes a second-dated `-progress.md`, a second-dated `-master.md` with no Level line, and one with L0;
after each, a main-thread Write to `src/x.py` is still refused as an L3.
