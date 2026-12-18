`agy-run` prepends a fixed rules preamble to every brief, and the agy, orchestrator and goal-brief docs require launching `agy` through `agy-run`.

| Change | Where |
| --- | --- |
| Prepend a short fixed rules preamble to every brief passed to `agy` (use `heavy <worktree> <command>` when `heavy` is on `PATH`, stop every background server started by pid before finishing, read no `.env` file or credential), with tests covering `heavy` present and absent on `PATH`. | `skills/agy/scripts/agy-run`, `tests/test_agy_run.py` |
| State in the agy and orchestrator skills and the goal brief template to always start `agy` through `agy-run`, never a direct `agy` call. | `skills/agy/SKILL.md`, `skills/orchestrate/SKILL.md`, `skills/write-goal/templates/brief.md` |
| Set `"subagents": "agy"` in loopkit's own `.claude/loopkit.json` (keeping the kit's public default `"claude"` in `config.py`). | `.claude/loopkit.json` |

Upgrading: nothing to change.

