A stuck check is caught, not waited out (owner, 2026-12-18: four engineers sat 2 h on a `make check` whose networked tests hung, polling it with `sleep 420`).

| Change | Where |
| --- | --- |
| Refusal (g): in a level session, a foreground Bash call with a `sleep` over 60 s is refused; run it with `run_in_background` and act on the completion notice | `hooks/shell_guard.py`, `tests/test_shell_guard.py` |
| Long checks run in the background with a timeout at `test_budget`; a check over budget or idle is reported to the lead at once; unit tests never reach the network | `skills/write-goal/SKILL.md` |
| Each watch tick looks at every engineer: a turn past 30 min or one command past 15 min is looked into that tick | `skills/lead/SKILL.md` |
