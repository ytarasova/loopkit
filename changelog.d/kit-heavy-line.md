`agy-run`'s fixed preamble now tells subagents to run whole-repo checks through `heavy <worktree> <command>` and checks on named files directly without `heavy`.

| Change | Where |
| --- | --- |
| Update `PREAMBLE_HEAVY` and its tests to specify running whole-repo checks (the full lint, type check or test tier) as `heavy <worktree> <command>`, never bare, and running checks on named files directly without `heavy`. | `skills/agy/scripts/agy-run`, `tests/test_agy_run.py` |
| Update the fixed-preamble description in the agy skill doc to use the exact updated heavy-checks wording. | `skills/agy/SKILL.md` |

Upgrading: nothing to change.

