A repo can pick its agy build model per risk, or keep its work away from agy, with `subagents` and `subagent_models` in `.claude/loopkit.json`.

| Change | Where |
| --- | --- |
| `subagents` is `"agy"` (default) or `"claude"`; under `"claude"` `agy-run` exits 2 and names a Claude Sonnet subagent, and `check-goal.py` refuses a step on a gemini model. | `skills/write-goal/scripts/config.py`, `skills/write-goal/scripts/check-goal.py` |
| `subagent_models.build` is one build model or an `R0`/`R1`/`R2` table of them; `agy-run --risk` picks the row. Without it, builds stay on `gemini-pro-orchestrator-neon`. | `skills/agy/scripts/agy-run` |

Upgrading: nothing to change. `agy-run` now reads `.claude/loopkit.json` of the repo at `--cwd`, so a bad settings file stops it.

