New `token-spend.py` reports Claude token spend per task class (human, wake, notification, other, subagent) and per merged PR from Claude Code session transcripts.

| Change | Where |
| --- | --- |
| `token-spend.py` reads the current repo's transcripts (or `--match`) of the last `--days` days, counts each API response once, groups assistant rows into tasks, prices them at list price (cache read 2.5% to 10% of input by model, cache write 1.25x or 2x) and prints tokens, dollars, median and p90 per task for each class, the `agy` calls, and `Claude $ per merged PR` (`--merged N`, else `gh pr list`). `--json` prints the same numbers for a page. | `skills/write-goal/scripts/token-spend.py` |

Upgrading: nothing to change.
