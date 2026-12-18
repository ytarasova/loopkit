A `mutation_levels` setting in `.claude/loopkit.json` names the risk levels that need a mutation result, and `check-pr.py` no longer lets "mutation: not-applicable" through at R2 on a diff that has code.

| Change | Where |
| --- | --- |
| `mutation_levels`: a list of R0, R1, R2 (default `["R1", "R2"]`, as before); a bad value is refused with the list named | `skills/write-goal/scripts/config.py` |
| "mutation: not-applicable, <why>" passes at R2, and at each level a repo lists in `mutation_levels`, only when every changed file matches `not_code` or sits under `plans_dir`; otherwise "N of M killed". R1 keeps its leniency by default | `skills/write-goal/scripts/check-pr.py` |

Upgrading: nothing to do for a repo that wants today's levels. A repo that wants mutation at R2 only sets `"mutation_levels": ["R2"]`. An R2 PR that wrote "mutation: not-applicable" on a code diff now needs "N of M killed".

