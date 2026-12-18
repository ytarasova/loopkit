| Change | Where |
| --- | --- |
| A `plugin` CI job runs `claude plugin test .` (every `*.test.ts`, today `hooks/hive.test.ts`) and `claude plugin validate .` with the CLI pinned to an exact version; it needs no login or key. | `.github/workflows/ci.yml` |
| A kit test fails when a hook command in `hooks/hooks.json` (or `plugin.json`) or a listed module names a file that does not exist. | `skills/write-goal/scripts/test_goal_kit.py` |
| write-goal says a repo that ships a mod runs `claude plugin test .` and `claude plugin validate .` before its tests. | `skills/write-goal/SKILL.md` |

Upgrading: nothing to change.

