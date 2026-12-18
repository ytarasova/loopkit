Allow `epic` (`L3`) sessions to edit code in their own linked git worktree, accept `chief`/`lead`/`epic`/`worker` alongside `L0`..`L3` (`chief` -> `L0`), validate `max_epics` with `max_l3` fallback, require `Built by:` and lead review in `check-pr.py`, and drop subagent evidence rules.

| Change | Where |
| --- | --- |
| Allow `L3` (`epic`/`worker`) main threads to write repo code in their own linked git worktree (never default branch or `.git`), keeping `chief` (`L0`), `L1`, and `lead` (`L2`) barred; normalise `chief`=`L0`, `lead`=`L2`, `epic`/`worker`=`L3` in `hooks/level.py`. | `hooks/code_edit_guard.py`, `hooks/level.py`, `tests/test_code_edit_guard.py` |
| Accept `chief`, `lead`, `epic`, and `worker` alongside `L0`..`L3` in `config.PARENT`, `check-goal.py`, `new-goal.py --level`, and `page.py`, and add validated `max_epics` (`1`..`9`, default `2`, `max_l3` fallback) in `config.py`. | `skills/write-goal/scripts/config.py`, `skills/write-goal/scripts/check-goal.py`, `skills/write-goal/scripts/new-goal.py`, `skills/write-goal/scripts/page.py` |
| Add `Built by:` and lead-review checks at R2 and R1-batched (old PRs warn only) in `check-pr.py`, drop required subagent/`Owner read` checks in `check-goal.py`/`check-pr.py`, and update affected test assertions. | `skills/write-goal/scripts/check-pr.py`, `skills/write-goal/scripts/check-goal.py`, `skills/write-goal/scripts/test_goal_kit.py` |

Upgrading: old names and levels keep working; set `max_epics` in `.claude/loopkit.json` to change the default 2; new PRs add a `Built by:` line and lead review at R2 and R1-batched (old PRs warn only); no running session is stopped.

