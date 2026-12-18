Repos can configure `"subagents"` (`"claude"` or `"agy"`) and `"subagent_models"` (`build` as a single model id or per-risk `R0`/`R1`/`R2` table) in `.claude/loopkit.json`, `agy-run --risk R0|R1|R2` selects the build model from that setting, and `code_edit_guard.py` names the agy route when `"subagents": "agy"`.

| Change | Where |
| --- | --- |
| Add `"subagents"` (`"claude"` default or `"agy"`) and `"subagent_models"` (`{}` default; only key `"build"`, a model id matching `[A-Za-z0-9][A-Za-z0-9._:@/-]*` or `{"R0": ..., "R1": ..., "R2": ...}`) to `config.load()`, accepting an optional repo top path. | `skills/write-goal/scripts/config.py`, `skills/write-goal/scripts/test_goal_kit.py` |
| Add `--risk R0\|R1\|R2` to `agy-run` to resolve `--level build` models from `subagent_models.build` via `config.load()`, keeping defaults when unset, leaving `review`/`probe` unchanged, and exiting 2 with one line on invalid settings. | `skills/agy/scripts/agy-run`, `tests/test_agy_run.py` |
| Update `hooks/code_edit_guard.py` so `"subagents": "agy"` names `/loopkit:agy` and `agy-run --level build` in its refusal without leaking settings or changing allow/refuse decisions, and document both settings and `--risk`. | `hooks/code_edit_guard.py`, `tests/test_code_edit_guard.py`, `skills/agy/SKILL.md`, `README.md` |
