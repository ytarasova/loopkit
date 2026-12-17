| Change | Where |
| --- | --- |
| Evidence by risk level: the R0/R1/R2 lines become a level table (what, evidence, target); one ask per PR; open to merge under 10 minutes; verification uses the standard tool; a repo that is not mission critical sets `"mutation": "none"` and keeps `risk_r2` to what can harm the owner's machine, data or credentials. | `skills/write-goal/SKILL.md`, `skills/write-goal/references/evidence.md` |
| The L2 dispatches at the lowest level the change allows, holds each PR to the open-to-merge rule and its level's target, and carries the ready-to-merge median and p90 in its sweep line. | `skills/orchestrate/SKILL.md` |
| The mutation check accepts `K not run (time box)` (mutants that lived = M - N - K), asks a `Not run:` line per cut mutant, refuses a run the box cut whole, and warns on an R1 above `r1_lines` changed lines. | `skills/write-goal/scripts/check-pr.py` |
| A `mutation` setting, `"required"` (default) or `"none"`: with `"none"` `check-pr.py` asks for no mutation result at any level and prints one note; validated. This repo sets `"none"` and cuts its `risk_r2` to `hooks/*`, `bin/heavy`, `scripts/release.py`, `.github/workflows/release.yml` and `.github/privacy/*`. | `skills/write-goal/scripts/config.py`, `skills/write-goal/scripts/check-pr.py`, `.claude/loopkit.json`, `skills/adopt/SKILL.md` |
| An `evidence` setting, `{"r1_lines": 200}`, validated: a positive whole number. | `skills/write-goal/scripts/config.py`, `skills/adopt/SKILL.md` |
| Tests for the cut run, the refused whole cut, the warnings, the CLI path and both settings. | `skills/write-goal/scripts/test_goal_kit.py` |

Upgrading: nothing to change in a repo, the defaults apply, with two changes for a repo on the default `"mutation": "required"`: a mutation line that says `K not run (time box)` now needs its `Not run:` lines (it passed without them before), and an R1 diff above `evidence.r1_lines` changed lines (default 200) gets a warning. A repo that is not mission critical adds `"mutation": "none"` to `.claude/loopkit.json`.

