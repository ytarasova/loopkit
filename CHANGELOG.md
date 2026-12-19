# Changelog

<!-- scriv-insert-here -->

## 0.14.123

§V.6 says why tests are few (owner, 2026-12-18: "I only care about most important things to be tested! tests are insurance/tax we pay every day!").

| Change | Where |
| --- | --- |
| §V.6 opens with: tests are insurance paid for on every run, so only the most important behavior earns one | `skills/adopt/CONSTITUTION.md` |

## 0.14.122

The constitution names who may push to main directly (owner, 2026-12-18: "direct pushes are only for chief of agents with my permission!", after engineers' direct pushes cancelled main's publishing runs in ark).

| Change | Where |
| --- | --- |
| §VII.1 carries a per-repo line saying who may push to main directly; every other session lands through a PR | `skills/adopt/CONSTITUTION.md` |

## 0.14.121

The constitution says what a proper test is (owner, 2026-12-18: "I don't need tests like this! it is a waste of time and resources!", "remove all unit tests that do not cover core business logic", "make sure loopkit captures that tests should be... well proper tests").

| Change | Where |
| --- | --- |
| §V.6: a test proves core business logic through the public interface, or it is not written; no tests for tooling, scripts, CI plumbing, wiring, constants, copy or formatting, or for a behavior another tier proves; tooling is proven by running it; ask the owner when unsure | `skills/adopt/CONSTITUTION.md` |

## 0.14.120

heavy's slot count can follow the machine's CPUs (owner, 2026-12-18: "make it a function of cpus if possible", with local and remote slots kept apart).

| Change | Where |
| --- | --- |
| `HEAVY_SLOTS` or `<lock>.slots` may be `cpus/<d>`: this machine's CPUs divided by d, at least 1, so one slots file fits any machine | `bin/heavy`, `tests/test_heavy.py` |

## 0.14.119

A stuck check is caught, not waited out (owner, 2026-12-18: four engineers sat 2 h on a `make check` whose networked tests hung, polling it with `sleep 420`).

| Change | Where |
| --- | --- |
| Refusal (g): in a level session, a foreground Bash call with a `sleep` over 60 s is refused; run it with `run_in_background` and act on the completion notice | `hooks/shell_guard.py`, `tests/test_shell_guard.py` |
| Long checks run in the background with a timeout at `test_budget`; a check over budget or idle is reported to the lead at once; unit tests never reach the network | `skills/write-goal/SKILL.md` |
| Each watch tick looks at every engineer: a turn past 30 min or one command past 15 min is looked into that tick | `skills/lead/SKILL.md` |

## 0.14.118

Every check runs on a selective subset: agents run the tests and checks their change touches first, then the full dev-loop check once before the push (owner, 2026-12-18).

| Change | Where |
| --- | --- |
| New template clause §V.5: each test tier takes one file, several paths and a test-name filter; lint, typecheck and static analysis take the changed paths; subset first, full check once, then push; a check with no subset form is a dev-loop bug | `skills/adopt/CONSTITUTION.md` |
| Adopt reads each check's subset form, states the rule beside `test_budget`, and adds §V.5 to an existing constitution | `skills/adopt/SKILL.md` |
| Sequence step 2 builds with each check run only on the subset the change touches | `skills/write-goal/SKILL.md` |

## 0.14.117

Paginate PR changed files through `gh api` in `check-pr.py` instead of truncating at 100 files, failing when the API call fails or reaches GitHub's 3000-file limit.

| Change | Where |
| --- | --- |
| Paginate `repos/<owner>/<repo>/pulls/<n>/files` via `gh api --hostname <host> --paginate` using the PR's `url`, drop the 100-file warning, and fail on API errors, fewer paths than `changedFiles`, or at 3000 files | `skills/write-goal/scripts/check-pr.py` |
| Test user guide and surface checks past 100 files, enterprise hosts, `gh api` error and edge cases, `changedFiles`, renames, empty PRs, and the 3000-file cap | `skills/write-goal/scripts/test_goal_kit.py` |

Upgrading: no manual action needed.

## 0.14.116

`check-goal.py` drops its three subagent-era rules (Yana, 2026-12-18: "yes!!!"): a master plan no longer needs a lead model under "## Models", a step no longer needs a "Model:" line, and a step on opus or fable is no longer refused as a build step. No subagent runs a step; the session holding the goal builds every step.

| Change | Where |
| --- | --- |
| Remove the lead-model, per-step model and big-model-step checks and their patterns | `skills/write-goal/scripts/check-goal.py` |

Upgrading: no manual action needed. Goals that failed only these rules now pass.

## 0.14.115

Every session may edit files: the code edit guard is gone (Yana, 2026-12-18: "in loopkit allow all agents make edits!!!"). The chief and the project lead no longer get refused on Edit or Write.

| Change | Where |
| --- | --- |
| Remove the Edit/Write hook and the guard | `hooks/hooks.json`, `hooks/code_edit_guard.py` |
| Remove its test | `tests/test_code_edit_guard.py` |

Upgrading: no manual action needed. A repo's `code_edit_exempt` setting is now ignored.

## 0.14.114

The hive reads a level word (`lead`, `product-engineer`, `epic`, `worker`, `chief`) as its L-number, as `hooks/level.py` does, so a session set with `ade level <s> lead` stays reachable. A received message's frame is shorter: one hive line and the block, without the explanatory sentence.

| Change | Where |
| --- | --- |
| Map level words to L0 to L3 before the registry and identity checks | `hooks/hive.ts` |
| Drop the frame's explanatory sentence; shorten the unknown, team, unplaced and relayed lines | `hooks/hive.ts`, `skills/orchestrate/hive-rule.md`, `README.md` |
| Cover a level word from the env; follow the shorter frame | `hooks/hive.test.ts` |

Upgrading: no manual action needed. Sessions pick it up on `/reload-plugins`.

## 0.14.113

Handle `-h` and `--help` in `check-goal.py` and `check-pr.py` by printing the script docstring and exiting 0 before reading settings or goals.

| Change | Where |
| --- | --- |
| Handle `-h` and `--help` at the start of `main()` before loading settings or goals | `skills/write-goal/scripts/check-goal.py`, `skills/write-goal/scripts/check-pr.py` |
| Cover `-h` and `--help` without valid settings or goals for both scripts | `skills/write-goal/scripts/test_goal_kit.py` |

Upgrading: no manual action needed.

## 0.14.112

Add concise per-repo migration notes under `docs/migrations/` for Ark, `bd`, `ade`, and `loopkit`.

| Change | Where |
| --- | --- |
| Document deletions (kit tests, `fitness` assurance, CI gates), settings (`max_product_engineers`, `code_edit_exempt`, `assurance`), and no-subagent/lead-review skill changes per repository | `docs/migrations/ark.md`, `docs/migrations/bd.md`, `docs/migrations/ade.md`, `docs/migrations/loopkit.md` |

Upgrading: no manual action needed.

## 0.14.111

Fall back to default `docs/plans` in `hooks/level.py` `from_plan()` when `.claude/loopkit.json` is malformed, invalid, or cannot be loaded.

| Change | Where |
| --- | --- |
| Catch `(SystemExit, Exception)` around `config.load()` in `from_plan()` and fall back to `{"plans_dir": "docs/plans"}` | `hooks/level.py` |
| Cover all four new level words (`chief`, `lead`, `epic`, `worker`) and broken/invalid/deeply-nested `.claude/loopkit.json` fallback in `from_plan()` | `tests/test_level.py` |

Upgrading: no manual action needed.

## 0.14.110

Rename the `orchestrator` role and skill to `lead` (`project lead` in prose), moving `skills/orchestrate/SKILL.md` to `skills/lead/SKILL.md` with a one-release pointer at `skills/orchestrate/SKILL.md`.

| Change | Where |
| --- | --- |
| Move `skills/orchestrate/SKILL.md` to `skills/lead/SKILL.md` (`name: lead`) and leave a thin `skills/orchestrate/SKILL.md` pointer (`renamed to lead: use /loopkit:lead`); keep `skills/orchestrate/hive-rule.md` in place | `skills/lead/SKILL.md`, `skills/orchestrate/SKILL.md`, `skills/orchestrate/hive-rule.md`, `tests/test_hive.py` |
| Accept `lead_model` as an alias for `"orchestrator"` in `config.py`, `--lead-model` alongside `--orchestrator` in `new-goal.py`, and `Lead:` alongside `Orchestrator:` (plus `lead` in `NOT_BUILD`) in `check-goal.py`; keep `gemini-pro-orchestrator-neon` and `.claude/loopkit.json` `"orchestrator"` intact | `skills/write-goal/scripts/config.py`, `skills/write-goal/scripts/new-goal.py`, `skills/write-goal/scripts/check-goal.py` |
| Update role wording from `orchestrator` to `project lead` across skills, templates, and `README.md` | `skills/supervise/SKILL.md`, `skills/write-goal/SKILL.md`, `skills/write-goal/models.md`, `skills/write-goal/templates/master.md`, `skills/adopt/SKILL.md`, `skills/adopt/rollout.md`, `skills/intent/template.md`, `skills/optimize/contract.md`, `README.md` |

Upgrading: `/loopkit:orchestrate` points to `/loopkit:lead` for one release; existing `"orchestrator"` settings, `Orchestrator:` headers, and `--orchestrator` flags keep working.

## 0.14.109

Adopt the `product engineer` (`product-engineer`) role name and `max_product_engineers` setting alias alongside existing aliases, update role wording across skills, templates, `README.md`, and guard messages, and launch goals via `ade goal <goal.txt>`.

| Change | Where |
| --- | --- |
| Map `product-engineer` to `L3` alongside `epic`/`worker`/`L3` in `hooks/level.py` and `config.py`; accept and validate `max_product_engineers` with `max_epics`/`max_l3` aliases (new key wins) | `hooks/level.py`, `skills/write-goal/scripts/config.py`, `skills/write-goal/scripts/new-goal.py`, `skills/write-goal/scripts/check-goal.py`, `hooks/code_edit_guard.py` |
| Update skills, templates, and `README.md` to `chief`, `project lead`, and `product engineer` (`product-engineer` token), drop the `worker` level from docs while keeping `epic` as a work size, and start goals via `ade goal <goal.txt>` | `skills/orchestrate/SKILL.md`, `skills/orchestrate/hive-rule.md`, `skills/agy/SKILL.md`, `skills/supervise/SKILL.md`, `skills/write-goal/SKILL.md`, `skills/write-goal/models.md`, `skills/write-goal/owner-reader.md`, `skills/write-goal/templates/brief.md`, `skills/write-goal/templates/master.md`, `skills/write-goal/templates/goal-pr.md`, `skills/write-goal/templates/goal-production.md`, `skills/analysis-synthesis/SKILL.md`, `skills/adopt/SKILL.md`, `skills/adopt/rollout.md`, `skills/optimize/SKILL.md`, `README.md` |
| Test `product-engineer` -> `L3` in env, plan headers, code-edit guard, `new-goal.py`, and `max_product_engineers` precedence | `tests/test_level.py`, `tests/test_code_edit_guard.py`, `skills/write-goal/scripts/test_goal_kit.py` |

Upgrading: `product-engineer` and `max_product_engineers` are accepted alongside `epic`, `worker`, `max_epics`, and `max_l3`; no existing config breaks.

## 0.14.108

Document `max_epics` and `code_edit_exempt` in `skills/adopt/SKILL.md` settings table and example `.claude/loopkit.json`.

| Change | Where |
| --- | --- |
| Add `max_epics` (default `2`, `max_l3` fallback) and `code_edit_exempt` (default none / `[]`) rows and JSON example keys | `skills/adopt/SKILL.md` |

Upgrading: no manual action needed.

Drop the `worker` level from skills and templates, switch epic startup instructions to `ade goal <goal.txt>`, and keep lead-in-own-thread review with no subagents (wording only; Python code unchanged).

| Change | Where |
| --- | --- |
| Remove `worker` level wording and state three active roles (`chief`, `lead`, `epic` — one epic per goal set with `/goal`, building everything itself, no worker sessions or subagents) | `skills/orchestrate/SKILL.md`, `skills/orchestrate/hive-rule.md`, `skills/agy/SKILL.md`, `skills/supervise/SKILL.md`, `skills/write-goal/SKILL.md`, `skills/write-goal/templates/brief.md`, `skills/write-goal/templates/master.md`, `skills/write-goal/templates/goal-pr.md`, `skills/write-goal/templates/goal-production.md`, `skills/write-goal/owner-reader.md`, `skills/write-goal/models.md`, `skills/analysis-synthesis/SKILL.md` |
| Switch epic launch instructions from `ade new` plus a typed brief to `ade goal <goal.txt>` (sets `/goal` by tmux) | `skills/orchestrate/SKILL.md`, `skills/agy/SKILL.md`, `skills/supervise/SKILL.md`, `skills/write-goal/SKILL.md`, `skills/write-goal/templates/brief.md`, `skills/write-goal/templates/master.md`, `skills/write-goal/models.md` |

Upgrading: no manual action needed; code continues accepting `worker` for existing setups.

## 0.14.107

Nested git repos without their own `code_edit_exempt` setting now inherit the enclosing repo's `code_edit_exempt` in `hooks/code_edit_guard.py`.

| Change | Where |
| --- | --- |
| Walk enclosing git repositories in `repo_exempt()` when `code_edit_exempt` is unset in `.claude/loopkit.json` (while keeping explicit overrides, `.git` protection, and broken-config fail-closed behaviour) | `hooks/code_edit_guard.py` |
| Cover nested repo inheritance, explicit empty override, `.git` refusal, and broken-config fail-closed behaviour | `tests/test_code_edit_guard.py` |

Upgrading: no manual action needed. A nested repo or module inside an outer repo that sets `code_edit_exempt` inherits it unless the nested repo sets or breaks its own `code_edit_exempt`.

## 0.14.106

Exclude all loopkit tests when copying the kit into adopting repositories (`test_goal_kit.py`, any `test_*` under `skills/*/scripts`, and loopkit's `tests/`).

| Change | Where |
| --- | --- |
| Add `copy_kit.py` helper and CLI excluding `test_*`, `tests`, and `__pycache__` when copying kit files | `scripts/copy_kit.py` |
| Verify kit copies exclude `test_goal_kit.py`, synthetic `skills/*/scripts/test_*`, and `tests/` while keeping kit scripts | `tests/test_copy_kit.py` |
| Update `kit-in-a-repo` CI job to copy via `scripts/copy_kit.py` and verify no `test_*` files are copied | `.github/workflows/ci.yml` |
| State the no-kit-tests rule and list `test_goal_kit.py`, `skills/*/scripts/test_*`, and vendored `tests/` in "What a repo can delete" | `skills/adopt/SKILL.md`, `skills/adopt/rollout.md` |

Upgrading: adopting repositories may delete `test_goal_kit.py`, any `test_*` under `skills/*/scripts`, any vendored copy of loopkit's `tests/`, and any CI job running them.

## 0.14.105

Allow `L3` (`epic`/`worker`) main threads to edit code in sibling linked git worktrees of the same repository under the same parent folder as their `cwd` worktree.

| Change | Where |
| --- | --- |
| Allow `own_worktree_code_allowed()` when the edited linked worktree shares `--git-common-dir` and parent directory with the session's linked `cwd` worktree (still on a non-default branch, never `.git`, never main checkout, never another goal folder or repo) | `hooks/code_edit_guard.py` |
| Cover sibling linked worktree allowance and refusal of worktrees in another parent folder, another repo, `.git`, and the main checkout | `tests/test_code_edit_guard.py` |

Upgrading: no manual action needed. An epic session running from its goal state worktree can now edit code in sibling PR worktrees in the same parent directory.

## 0.14.104

Allow repos to exempt configured levels (for example `chief`) from the code-edit guard via `code_edit_exempt` in `.claude/loopkit.json`.

| Change | Where |
| --- | --- |
| Default and validate `code_edit_exempt` setting | `skills/write-goal/scripts/config.py` |
| Allow repo code edits when session level is in `code_edit_exempt` | `hooks/code_edit_guard.py` |
| Test listed vs unlisted `chief` exemptions | `tests/test_code_edit_guard.py` |

Upgrading: no manual action needed; default `code_edit_exempt` is `[]`. Set `"code_edit_exempt": ["chief"]` in `.claude/loopkit.json` where a repo exempts `chief`.

## 0.14.103

Slim loopkit test suite by ~90% (keeping security refusals and one happy path per main command) so the full suite runs under 1 minute.

| Change | Where |
| --- | --- |
| Keep security refusal tests only (drop 65s quadratic test and bulk cases) | `tests/test_shell_guard.py`, `tests/test_code_edit_guard.py`, `tests/test_linear_guard.py`, `tests/test_level.py` |
| Keep one happy path per main command (`new-goal`, `check-goal`, `check-pr`, `release`) | `skills/write-goal/scripts/test_goal_kit.py`, `tests/test_release.py` |
| Stub slow / non-security test modules | `tests/test_heavy.py`, `tests/test_heavy_guard.py`, `tests/test_dispatch_guard.py`, `tests/test_page_gate.py`, `tests/test_skill_guard.py`, `tests/test_agy_run.py` |

Upgrading: no manual action needed. Run `scripts/run-kit-tests` as before.

## 0.14.102

Remove CI check waits and gates from merging and releasing (CI workflows run as information only).

| Change | Where |
| --- | --- |
| Drop 15-minute PR and main check waits in release.py | `scripts/release.py` |
| Publish releases directly after version commit without awaiting checks job | `.github/workflows/release.yml` |
| Replace CI merge gates with local verification (CI informational only) | `skills/adopt/CONSTITUTION.md` |

Upgrading: no manual action needed. Merging and releasing no longer wait on CI checks; workflows continue to run for information only.

## 0.14.101

Allow `epic` (`L3`) sessions to edit code in their own linked git worktree, accept `chief`/`lead`/`epic`/`worker` alongside `L0`..`L3` (`chief` -> `L0`), validate `max_epics` with `max_l3` fallback, require `Built by:` and lead review in `check-pr.py`, and drop subagent evidence rules.

| Change | Where |
| --- | --- |
| Allow `L3` (`epic`/`worker`) main threads to write repo code in their own linked git worktree (never default branch or `.git`), keeping `chief` (`L0`), `L1`, and `lead` (`L2`) barred; normalise `chief`=`L0`, `lead`=`L2`, `epic`/`worker`=`L3` in `hooks/level.py`. | `hooks/code_edit_guard.py`, `hooks/level.py`, `tests/test_code_edit_guard.py` |
| Accept `chief`, `lead`, `epic`, and `worker` alongside `L0`..`L3` in `config.PARENT`, `check-goal.py`, `new-goal.py --level`, and `page.py`, and add validated `max_epics` (`1`..`9`, default `2`, `max_l3` fallback) in `config.py`. | `skills/write-goal/scripts/config.py`, `skills/write-goal/scripts/check-goal.py`, `skills/write-goal/scripts/new-goal.py`, `skills/write-goal/scripts/page.py` |
| Add `Built by:` and lead-review checks at R2 and R1-batched (old PRs warn only) in `check-pr.py`, drop required subagent/`Owner read` checks in `check-goal.py`/`check-pr.py`, and update affected test assertions. | `skills/write-goal/scripts/check-pr.py`, `skills/write-goal/scripts/check-goal.py`, `skills/write-goal/scripts/test_goal_kit.py` |

Upgrading: old names and levels keep working; set `max_epics` in `.claude/loopkit.json` to change the default 2; new PRs add a `Built by:` line and lead review at R2 and R1-batched (old PRs warn only); no running session is stopped.

## 0.14.100

The hive reads a sender's header again: the host now wraps every peer message in a `cross-session-message` tag, and the receiver strips that one outer wrapper before it looks for the `[hive {...}]` line.

| Change | Where |
| --- | --- |
| In `receipt()`, strip exactly one outermost wrapper (open line with a numeric socket id, an exact shape for `from-name` and `from-mode`, one `\n`, one close tag) and run the unchanged header checks on the inner text; an odd or absent shape, or a name or mode outside that shape, is left as it was, so it is framed as unknown. The wrapper's socket pid must equal the registry's pid for the sender the header names, or the message is framed as unknown; this pid binding, not the shape check, is what stops a forged header promoted by a raw quote in the sender's title. The helper `unwrap` is internal. Tests pin the shape check and the pid binding separately, including the known ceiling (the host's pid field is trusted as its `origin.plugin` is). | `hooks/hive.ts`, `hooks/hive.test.ts` |

## 0.14.99

Update skills, templates, and the code-edit guard refusal text for a lead-led, no-subagent agent hierarchy, retire adopting-repo kit tests, and remove manual mutation testing.

| Change | Where |
| --- | --- |
| Remove subagent dispatch across skills and templates (lead reviews in its own thread; all sessions interactive and visible via `ade new`, no `agy -p`/one-shot `agy-run`/hidden background processes; leads steer via `ade send <session> <text>` instead of raw `tmux`, while `hive_send` stays Claude-to-Claude; sizeable epics on Neon, Sonnet, or Opus chosen by the lead; hourly lead report to chief; `max_epics` = 2 / `max_l3` fallback; idle lead stops itself). | `skills/orchestrate/SKILL.md`, `skills/supervise/SKILL.md`, `skills/agy/SKILL.md`, `skills/write-goal/SKILL.md`, `skills/write-goal/templates/brief.md`, `skills/write-goal/templates/goal-pr.md`, `skills/write-goal/templates/goal-production.md`, `skills/analysis-synthesis/SKILL.md`, `skills/intent/SKILL.md`, `skills/optimize/SKILL.md` |
| Remove adopting-repo `test_goal_kit.py` prove-it and `fitness` assurance wording (add "What a repo can delete" list), remove manual mutation testing / seeded faults / time boxes / `Not run:` lines, and update `code_edit_guard.py` refusal text only. | `skills/adopt/SKILL.md`, `skills/adopt/CONSTITUTION.md`, `skills/adopt/rollout.md`, `skills/write-goal/references/evidence.md`, `hooks/code_edit_guard.py` |

Upgrading: adopting repos may delete any vendored kit test copy, CI job running `test_goal_kit.py`, and `fitness` assurance entry in `.claude/loopkit.json`.

## 0.14.98

Fix quadratic regex rescanning in the privacy checker on long dash-free letter runs, and replace the load-sensitive 5 s ceiling in `test_worst_case_lines_are_fast` with a linear scaling check.

| Change | Where |
| --- | --- |
| Anchor the hyphenated-word regex (`HYPHENATED`) in `_glued()` with `(?<![a-z])` so long dash-free letter runs scan in linear time instead of quadratic time, matching the `issue-prefix` regex. | `.github/privacy/check.py` |
| Replace the 5 s `process_time()` ceiling in `test_worst_case_lines_are_fast` with a best-of-3 scaling check (`t(20000) <= 2 * 4 * t(5000)`) across all four worst-case line shapes, and add `test_hyphenated_lookbehind_matches_old_pattern` proving identical matches across 3,022 fixed and random strings. | `.github/privacy/test_check.py` |

Upgrading: nothing to do; the privacy check's matches are unchanged (a test compares the old and new patterns).

## 0.14.97

The A2A daemon can record whether the old hive and its own registry agree on who sent a message, so the two can be compared before the hive is switched off.

| Change | Where |
| --- | --- |
| `verify` accepts an optional `hive` claim (`mark`, `sender`); a valid one is written to the audit line as `hive_mark`, `hive_sender`, `daemon_mark` (the mark a client prints) and `agree`, an invalid one is ignored and noted as `hive: invalid`, and it never changes the answer. The client gains `verify --hive-mark/--hive-sender` and a `shadow-report` command that counts agreement from the last 4 MiB of the audit log. | `a2a_daemon/registry.py`, `scripts/a2a.py`, `skills/a2a/SKILL.md`, `tests/a2a/test_registry.py`, `tests/test_a2a_client.py` |

## 0.14.96

The A2A client gains `sessions`, `register`, `stamp` and `verify` commands that talk to the daemon's peer socket.

| Change | Where |
| --- | --- |
| Add `sessions` (table of live registered sessions), `register`, `stamp --to NAME (--text-file F \| --sha256 HEX)` (hashes the exact UTF-8 bytes) and `verify (--text-file F \| --sha256 HEX) --sender-pid PID` (exit 0 above, 3 not_above, 4 unknown, 1 refused) to the stdlib client; the socket must be owned by the caller and not group or world accessible, replies are capped at 64 KiB with 5 s timeouts, and an odd verify answer fails closed to `unknown`. Document the four commands and the fail-closed rule in the a2a skill, and cover them with fake-socket tests. | `scripts/a2a.py`, `skills/a2a/SKILL.md`, `tests/test_a2a_client.py` |

## 0.14.95

The local A2A daemon now serves a Unix domain socket session registry and sender-verification endpoint over `<home>/peer.sock`.

| Change | Where |
| --- | --- |
| Extend `a2a_daemon/peer.py` with `LevelRecord`, `resolve_level_record`, `PeerRegistry.list_sessions`, and card fields; add `a2a_daemon/registry.py` (`SessionRegistry`, `PeerSocketServer`) serving `register`, `list`, `stamp`, and `verify` over `<home>/peer.sock` with `0600` permissions, stale-socket `st_dev`/`st_ino` checks, single-instance locking, 10-minute bounded stamps, and audit logging; wire `PeerSocketServer` into `a2a_daemon/server.py` `serve()`, and add tests in `tests/a2a/test_registry.py`. | `a2a_daemon/peer.py`, `a2a_daemon/registry.py`, `a2a_daemon/server.py`, `tests/a2a/test_registry.py` |

## 0.14.94

Test only: the `a2a_daemon` cancel tests now wait for the "canceled" audit record instead of reading the audit once, which made them flaky on CI.

## 0.14.93

A `mutation_levels` setting in `.claude/loopkit.json` names the risk levels that need a mutation result, and `check-pr.py` no longer lets "mutation: not-applicable" through at R2 on a diff that has code.

| Change | Where |
| --- | --- |
| `mutation_levels`: a list of R0, R1, R2 (default `["R1", "R2"]`, as before); a bad value is refused with the list named | `skills/write-goal/scripts/config.py` |
| "mutation: not-applicable, <why>" passes at R2, and at each level a repo lists in `mutation_levels`, only when every changed file matches `not_code` or sits under `plans_dir`; otherwise "N of M killed". R1 keeps its leniency by default | `skills/write-goal/scripts/check-pr.py` |

Upgrading: nothing to do for a repo that wants today's levels. A repo that wants mutation at R2 only sets `"mutation_levels": ["R2"]`. An R2 PR that wrote "mutation: not-applicable" on a code diff now needs "N of M killed".

## 0.14.92

Effort follows the ask and quality-at-speed rules across `write-goal`, `orchestrate`, `supervise` and `adopt`: goals quote the ask, estimate build hours and give each step a time budget with no size limit, preempt for the owner's ask, start first versions small, enforce one review and one fix round (always fixing open bug or security findings), keep the full local test suite in the loop within a `test_budget`, search earlier rulings before asking, report merged-and-live ETAs, and track per-goal build, review and wait hours in digests.

| Change | Where |
| --- | --- |
| Replace fixed step/plan size caps, slow-gate skipping and two-round wording with effort-follows-the-ask (1–6), preemption, ETA wait-ratio check, small first PRs with branch dependents, `test_budget` (default 5m) and fast-test recipe, one loop per push / one per laptop / failing-files-only fix rounds, search earlier rulings first (7–12), and quality-at-speed rules (a–d) without increasing any file's line count. | `skills/write-goal/SKILL.md`, `skills/write-goal/references/tracking.md`, `skills/write-goal/templates/master.md`, `skills/write-goal/templates/progress.md`, `skills/write-goal/templates/brief.md`, `skills/write-goal/templates/report.md`, `skills/orchestrate/SKILL.md`, `skills/supervise/SKILL.md`, `skills/adopt/SKILL.md` |
| Gate new goals (`EFFORT` version marker) in `check-goal.py` to require quoted asks in `## Asks` and a `Budget:` or `Estimate:` time budget per step without size limits, warn only on older goals, and add `effort_test` and seeded-fault gate coverage. | `skills/write-goal/scripts/check-goal.py`, `skills/write-goal/scripts/test_goal_kit.py` |

Upgrading: existing goals on earlier kit versions only warn on missing ask quotes or step time budgets; new goals must quote each ask and give every step a `Budget:` or `Estimate:` time budget.

## 0.14.91

`agy` tasks in `a2a_daemon` now run through `agy acp` with a daemon-owned settings directory and a permission guard that allows only listed read commands and file-tool writes inside the working folder; every other tool request is refused.

| Change | Where |
| --- | --- |
| Add `AgyBackend` over ACP (`agent-client-protocol==1.1.0`) with an isolated daemon-owned settings dir, deny-by-default permission guard, live steering, process-group cancellation, audit logging, fake-ACP tests, and live smoke script; wire it as the default `agy` backend in `a2a_daemon/server.py`. | `a2a_daemon/agy_backend.py`, `a2a_daemon/server.py`, `a2a_daemon/requirements.txt`, `scripts/agy_smoke.py`, `tests/a2a/` |

Upgrading: nothing to change.

## 0.14.90

New stdlib kernel-backed Unix domain socket caller identity core and tests for the local A2A daemon.

| Change | Where |
| --- | --- |
| Add stdlib `a2a_daemon/peer.py` (`get_peer_cred`, `snapshot_processes`, `walk_ancestry`, `classify_agent`, `canonicalize_tmux_socket`, `list_tmux_panes`, `resolve_level_session`, `PeerRegistry`) authenticating callers via kernel peer credentials (`LOCAL_PEERTOKEN` / `SO_PEERCRED`), single process-table snapshots with PID-reuse checks, fail-closed intervening-agent detection, and live tmux pane/server ancestry; add integration and unit tests in `tests/a2a/test_peer.py`. | `a2a_daemon/peer.py`, `tests/a2a/test_peer.py` |

Upgrading: nothing to change.

## 0.14.89

New stdlib A2A client CLI, routing skill, and fake-server tests for the localhost A2A daemon.

| Change | Where |
| --- | --- |
| Add stdlib `scripts/a2a.py` (`serve`, `send`, `send --async`, `wait`, `steer`, `cancel`, `status`, `smoke`) with local 8000-character brief cap, `X-Loopkit-Session` and `caller_has_api_key` forwarding, and token redaction; add `skills/a2a/SKILL.md` routing guide and `tests/test_a2a_client.py` stdlib fake-server test suite. | `scripts/a2a.py`, `skills/a2a/SKILL.md`, `tests/test_a2a_client.py` |

Upgrading: nothing to change.

## 0.14.88

`agy-run`'s fixed preamble now tells subagents to run whole-repo checks through `heavy <worktree> <command>` and checks on named files directly without `heavy`.

| Change | Where |
| --- | --- |
| Update `PREAMBLE_HEAVY` and its tests to specify running whole-repo checks (the full lint, type check or test tier) as `heavy <worktree> <command>`, never bare, and running checks on named files directly without `heavy`. | `skills/agy/scripts/agy-run`, `tests/test_agy_run.py` |
| Update the fixed-preamble description in the agy skill doc to use the exact updated heavy-checks wording. | `skills/agy/SKILL.md` |

Upgrading: nothing to change.

## 0.14.87

New `a2a_daemon` localhost A2A server shell with caller checks, per-backend queues, and append-only audit logging.

| Change | Where |
| --- | --- |
| Add `a2a_daemon/server.py` (official `a2a-sdk==1.4.1` on `127.0.0.1:7401` with `proxy_headers=False`, outermost Origin/Host/Bearer-token/64 KiB middleware, strict task metadata and text-only/8000-char brief checks, `allow.txt` and recursive `.env` guards, `ANTHROPIC_API_KEY` and opus checks, 2-`claude`/4-`agy` queues with 10-minute timeout, `0600` output and `audit.jsonl` logging, and stub backend), pinned `a2a_daemon/requirements.txt`, live-server tests under `tests/a2a/`, and the `a2a-tests` CI job. | `a2a_daemon/server.py`, `a2a_daemon/requirements.txt`, `tests/a2a/test_server.py`, `.github/workflows/ci.yml` |

Upgrading: nothing to change.

## 0.14.86

Roles and models, as text in the skills: at most three Claude layers (L1 on Opus, L2 and L3 on Sonnet), every session started on an explicit model, and relays that send blockers, decisions and rulings at once and the rest in digests.

| Change | Where |
| --- | --- |
| Layers, intake and goal creation by L1 and one fresh Opus subagent, the owner approving only scope changes, outward specs and R2, Opus only for intake, goal drafting, design decisions and R2 review. | `skills/supervise`, `skills/orchestrate`, `skills/intent`, `skills/write-goal` |
| Sessions start with an explicit `--model`; the supervisor's roll call switches an L2 or L3 session found on Opus; the brief names the session's model. | `skills/supervise`, `skills/orchestrate`, `skills/write-goal/templates/brief.md` |
| Workers follow `.claude/loopkit.json` `"subagents"` (`"claude"` default, or `"agy"` with `subagent_models.build` / `--risk` and Claude Code Sonnet on 429); an R2 review runs on Opus, not agy. | `skills/agy`, `skills/supervise`, `skills/orchestrate`, `skills/write-goal/templates/brief.md` |
| No serial waits: independent work runs at once, ready drafts are readied, waits name what they wait on. | `skills/supervise`, `skills/orchestrate`, `skills/write-goal/templates/brief.md` |
| Workers stop their background servers by pid; the L3 starts long-lived stacks; a worker idle 10 minutes is stopped. | `skills/supervise`, `skills/orchestrate`, `skills/write-goal/templates/brief.md` |
| The write-goal Common mistakes table moves to `references/mistakes.md`, to keep SKILL.md under 500 lines. | `skills/write-goal` |

Upgrading: nothing to change.

## 0.14.85

`agy-run` prepends a fixed rules preamble to every brief, and the agy, orchestrator and goal-brief docs require launching `agy` through `agy-run`.

| Change | Where |
| --- | --- |
| Prepend a short fixed rules preamble to every brief passed to `agy` (use `heavy <worktree> <command>` when `heavy` is on `PATH`, stop every background server started by pid before finishing, read no `.env` file or credential), with tests covering `heavy` present and absent on `PATH`. | `skills/agy/scripts/agy-run`, `tests/test_agy_run.py` |
| State in the agy and orchestrator skills and the goal brief template to always start `agy` through `agy-run`, never a direct `agy` call. | `skills/agy/SKILL.md`, `skills/orchestrate/SKILL.md`, `skills/write-goal/templates/brief.md` |
| Set `"subagents": "agy"` in loopkit's own `.claude/loopkit.json` (keeping the kit's public default `"claude"` in `config.py`). | `.claude/loopkit.json` |

Upgrading: nothing to change.

## 0.14.84

An L3 goal session may run on Sonnet. A master plan headed `Level: L3.` may name `Orchestrator: Sonnet 5.5`; Opus and Fable stay allowed, and other levels are unchanged.

| Change | Where |
| --- | --- |
| `check-goal.py` accepts a Sonnet orchestrator on an L3 master plan only. | `skills/write-goal/scripts/check-goal.py` |
| The goal templates say the session "plans, dispatches, reports" instead of "orchestrates". | `skills/write-goal/templates/goal-pr.md`, `goal-production.md` |
| The models page says an L3 may run on Sonnet. | `skills/write-goal/models.md` |

Upgrade note: nothing to do. An existing goal checks as before; to put an L3 on Sonnet, scaffold it with `new-goal.py --orchestrator "Sonnet 5.5"`.

## 0.14.83

`hooks/code_edit_guard.py` now fails closed with default settings on any configuration error instead of failing open.

| Change | Where |
| --- | --- |
| Catch `(SystemExit, Exception)` and validate a dict result in `repo_config()` so config errors (such as `RecursionError` on deeply nested JSON, `ImportError`, `TypeError`, or a non-dict config) fall back to `{}` and deny main-thread code edits with the default settings and wording. | `hooks/code_edit_guard.py`, `tests/test_code_edit_guard.py` |

Upgrading: nothing to change.

## 0.14.82

Repos can configure `"subagents"` (`"claude"` or `"agy"`) and `"subagent_models"` (`build` as a single model id or per-risk `R0`/`R1`/`R2` table) in `.claude/loopkit.json`, `agy-run --risk R0|R1|R2` selects the build model from that setting, and `code_edit_guard.py` names the agy route when `"subagents": "agy"`.

| Change | Where |
| --- | --- |
| Add `"subagents"` (`"claude"` default or `"agy"`) and `"subagent_models"` (`{}` default; only key `"build"`, a model id matching `[A-Za-z0-9][A-Za-z0-9._:@/-]*` or `{"R0": ..., "R1": ..., "R2": ...}`) to `config.load()`, accept an optional repo top path, catch `TypeError` on non-string `rollback_pattern`, and add `config.load_subagent_models()` for scoped `subagent_models` validation. | `skills/write-goal/scripts/config.py`, `skills/write-goal/scripts/test_goal_kit.py` |
| Add `--risk R0\|R1\|R2` to `agy-run` to resolve `--level build` models from `subagent_models.build` by loading `config.py` by file path and calling `load_subagent_models()`, keeping defaults when unset or on unrelated bad keys, leaving `review`/`probe` unchanged, and exiting 2 with one line on a missing loader, broken file, or invalid `subagent_models`. | `skills/agy/scripts/agy-run`, `tests/test_agy_run.py` |
| Update `hooks/code_edit_guard.py` so `"subagents": "agy"` names `/loopkit:agy` and `agy-run --level build` in its refusal without leaking settings, document both settings and `--risk`, and note that malformed settings where `main` failed open (such as `{"plans_dir": null}` or a non-object `.claude/loopkit.json`) now fall back to `docs/plans` and refuse code edits. | `hooks/code_edit_guard.py`, `tests/test_code_edit_guard.py`, `skills/agy/SKILL.md`, `README.md` |

## 0.14.81

New `token-spend.py` reports Claude token spend per task class (human, wake, notification, other, subagent) and per merged PR from Claude Code session transcripts.

| Change | Where |
| --- | --- |
| `token-spend.py` reads the current repo's transcripts (or `--match`) of the last `--days` days, counts each API response once, groups assistant rows into tasks, prices them at list price (cache read 2.5% to 10% of input by model, cache write 1.25x or 2x) and prints tokens, dollars, median and p90 per task for each class, the `agy` calls, and `Claude $ per merged PR` (`--merged N`, else `gh pr list`). `--json` prints the same numbers for a page. | `skills/write-goal/scripts/token-spend.py` |

Upgrading: nothing to change.

## 0.14.80

`progress.py` records each step's runner and model on its dispatch and finish lines.

| Change | Where |
| --- | --- |
| `dispatch <plan>.<step>` accepts optional `--runner <name>` and `--model <id>` flags (each one token of letters, digits, `.`, `_` and `-`, may not start with `-`, refused otherwise) and appends `; runner <name>, model <id>` to the Log stamp; without flags the line is unchanged. `report finish <n> --step <plan>.<step>` reads runner and model from the step's latest dispatch stamp and appends them at the end of the finish line. | `skills/write-goal/scripts/progress.py`, `skills/write-goal/templates/progress.md`, `skills/write-goal/scripts/test_goal_kit.py` |

## 0.14.79

Claude Code sessions can dispatch subagent work to the `agy` CLI (`gemini-pro-orchestrator-neon`, `gemini-4-neon-xhigh`, and `gemini-4-hydrogen-low`; no others) through `/loopkit:agy` while keeping orchestrators and L3 threads in Claude. `agy` is now the standard route for subagents, with permissions skipped (`--dangerously-skip-permissions`) and `--model` passed on every call (never `agy`'s default model).

| Change | Where |
| --- | --- |
| Add the `agy` skill (levels: `build` with `gemini-pro-orchestrator-neon` where `agy` routes Neon for planning and review and Hydrogen for edits and tests, `review` with `gemini-4-neon-xhigh` for every review including the UX review, `probe` with `gemini-4-hydrogen-low` for read-only lookups and counts; brief safety, quota, and credential rules; `agy acp` steering note; PR review line `self-review, by a fresh gemini-4-neon-xhigh context`) and `agy-run` wrapper script (defaults to `build`, always passes `--model` and `--dangerously-skip-permissions` without `--mode`, keeps `-p` last, honours `--cwd`, `--brief-file` including `-` for stdin, `--json`, `--add-dir`, `--timeout`, streams and writes private `0600` logs to `${TMPDIR:-/tmp}/loopkit-agy/`, supports `AGY_BIN`, forwards termination signals, exits 127 when missing, 126 when not executable, 124 on watchdog timeout, or 2 on bad usage). | `skills/agy/SKILL.md`, `skills/agy/scripts/agy-run`, `README.md`, `tests/test_agy_run.py` |
| Route subagent dispatches in the orchestrator, supervisor and goal-brief template through `/loopkit:agy` with those levels (never the `Agent` tool or forking to build), and record `agy` (allowed models: `gemini-pro-orchestrator-neon`, `gemini-4-neon-xhigh`, and `gemini-4-hydrogen-low`; `--dangerously-skip-permissions`) and Claude bypass mode as standard in the hive rule. | `skills/orchestrate/SKILL.md`, `skills/orchestrate/hive-rule.md`, `skills/supervise/SKILL.md`, `skills/write-goal/templates/brief.md` |

## 0.14.78

| Change | Where |
| --- | --- |
| The ratio check for the kit's scan timing tests is reverted: it flaked on main's release CI (the secret-scan input on Python 3.10). The 10 s CPU bounds are back until a steadier check exists. | `skills/write-goal/scripts/test_goal_kit.py` |

Upgrading: nothing to change.

## 0.14.77

`check-goal.py` accepts five gemini models on a plan step's `Model:` line, as whole tokens, besides haiku, sonnet and opus.

| Change | Where |
| --- | --- |
| A step's `Model:` line may name `gemini-pro-orchestrator-neon`, `gemini-4-neon-high`, `gemini-4-neon-xhigh`, `gemini-4-hydrogen-high` or `gemini-4-hydrogen-low`; any other gemini name or level (`gemini-cli`, `gemini`, `gemini-4-neon-low`, `gemini-4-neon-xhigh-low`) is still refused. The no-build-on-opus-or-fable rule is unchanged. | `skills/write-goal/scripts/check-goal.py`, `skills/write-goal/models.md`, `skills/orchestrate/SKILL.md`, `README.md` |
| Test: each name accepted, ten near-misses refused | `skills/write-goal/scripts/test_goal_kit.py` |

## 0.14.76

The tracker guard covers Linear and Jira (MCP, CLI and REST through Bash) at L1-L3: a tracker write goes to the L0 first, and a call to a tracker host passes only as a plain read.

| Change | Where |
| --- | --- |
| A Linear tool is `mcp__<server>__<tool>` whose server name holds `linear` anywhere, as before (`mylinear`, `linearapp`). `linear` only in the tool part (`mcp__foo__update_linear_regression`) is not a Linear write: a tool on another server is not one. The hook matcher covers the `linear`, `jira` and `atlassian` servers. | `hooks/linear_guard.py`, `hooks/hooks.json` |
| Jira MCP: on a server named `jira` (whole word) or holding `atlassian`, EVERY tool goes through the read list (get, list, search, lookup, fetch, download, whoami, extract; `batch_<verb>` reads the verb after `batch`; a leading `jira` or `confluence` is skipped), so `createIssueLink`, `createConfluencePage`, `confluence_delete_page` and `confluence_add_comment` are refused, `getConfluencePage` and `jira_download_attachments` pass; `atlassianUserInfo` is a read. An internal error is refused at L1-L3 (one stderr line), allowed at L0 and with no level. | `hooks/linear_guard.py` |
| The refusal names SendMessage and ListAgents, not `ade send`, and the `jira: <what, why, parent, owner, source>` prefix (`linear: …` still accepted). The skills that say where a tracker write goes say the same. | `hooks/linear_guard.py`, `README.md`, `skills/orchestrate/SKILL.md`, `skills/supervise/SKILL.md` |
| Bash: only simple commands of `curl`, `wget`, `http`, `https`, `xh` (`xhs`, `httpie`), `jira` and `acli` are judged; `git`, `rg`, `echo` and the like that name a tracker host are not. A client aimed at `*.atlassian.net`, `api.atlassian.com` or `api.linear.app` passes only as a plain GET/HEAD, with no body and only read-only options (an allow-list; combined short flags, `--expand-data`, httpie bodies, `@file`, a stdin pipe into httpie and unknown options are refused); `-G --data-urlencode` is a read. The host and path are normalised first (`..`, `//`, `%72`, a trailing dot, case); Confluence under `/wiki/` is not a tracker. A client word holding `$` or a backtick in a command that names a tracker host is judged the same way, and a host holding `$` with `/rest/` in the path is Jira. `eval`, and `xargs` of those programs, with a tracker host in the command fail closed. | `hooks/shell_guard.py` |
| On `api.linear.app`, curl may POST a literal GraphQL query: after `\uXXXX` escapes, whitespace, commas and comments (a comment ends at a newline or a CR), the document must start with `{` or `query`. A mutation, a fragment first, an `operationName`, a body holding `$` or a backtick, and a body it cannot read (`@file`, `@-`, a pipe) are refused; `mutation` inside a string or argument does not count. | `hooks/shell_guard.py` |
| Jira CLIs: an allow-list of read verbs (view, show, list, ls, search, me, open, serverinfo, version, help). The verb is the first word, or the second after a noun (`jira issue list`); a word right after a flag is that flag's value, not a verb. Any other verb is refused (`jira -p ABC issue create`, go-jira `jira create`, `jira close`, `jira mv`, `acli jira project create`). | `hooks/shell_guard.py` |
| A crash of the scan, of the level lookup or of the tracker rule, on a command naming a tracker host, `jira` or `acli`, is refused at L1-L3; other commands are allowed on a crash as before. | `hooks/shell_guard.py` |
| The adopt constitution and skill, `references/tracking.md` and the brief template ask for the repo's current period (a sprint, or a week label where one is used); no week label is required. The `tracker.week_label` key is unchanged and optional. | `skills/adopt/CONSTITUTION.md`, `skills/adopt/SKILL.md`, `skills/write-goal/references/tracking.md`, `skills/write-goal/templates/brief.md`, `skills/write-goal/scripts/test_goal_kit.py` |
| The privacy gate refuses any tracker id shaped like `KEY-n` (capitals, a dash, digits) in an added line or path, not only the named prefixes; `UTF-8`, `SHA-256`, `ISO-8601`, `ABC-123` and the like pass. | `.github/privacy/patterns.txt`, `.github/privacy/test_check.py` |
| Known gaps: python, node, bun and deno clients, `gh api graphql` and python urllib are not read; a heredoc body or stdin pipe is not read (httpie through `{ }`, `( )`, `\|&`, `bash -c`); `stdbuf` and `source <(...)` wrappers; client config through the environment or `~/.curlrc`; Confluence REST create; servers like `JiraCloud`. Known false refusals: a Linear query with `$variables`, `curl -G -d`, an option off the read list. | `hooks/shell_guard.py`, `hooks/linear_guard.py` |

| Change | Where |
| --- | --- |
| A `plugin` CI job runs `claude plugin test .` (every `*.test.ts`, today `hooks/hive.test.ts`) and `claude plugin validate .` with the CLI pinned to an exact version; it needs no login or key. | `.github/workflows/ci.yml` |
| A kit test fails when a hook command in `hooks/hooks.json` (or `plugin.json`) or a listed module names a file that does not exist. | `skills/write-goal/scripts/test_goal_kit.py` |
| write-goal says a repo that ships a mod runs `claude plugin test .` and `claude plugin validate .` before its tests. | `skills/write-goal/SKILL.md` |

Upgrading: nothing to change.

### Upgrading from 0.14.68

Nothing to change.

## 0.14.75

`check-pr.py` accepts a gemini model as a reviewer: only `gemini-4-neon-xhigh`.

| Change | Where |
| --- | --- |
| A Review line, the Self-review line and the Owner read line may name a gemini model, only `gemini-4-neon-xhigh`, as a whole token, at every risk level. R2's Review accepts opus, fable or `gemini-4-neon-xhigh`. Any other gemini name or level (`gemini-cli`, `gemini-4-neon-high`, `gemini-4-neon-xhigh/low`) is refused. The refusal messages name the accepted form. | `skills/write-goal/scripts/check-pr.py`, `skills/write-goal/SKILL.md`, `skills/write-goal/references/evidence.md` |

## 0.14.74

`check-pr.py` reads only the changed lines of a docs file against `risk_r2_diff`, so one edited entry no longer reads R2 because an unchanged line of its section matches.

| Change | Where |
| --- | --- |
| In a file matched by `not_code` or under `plans_dir`, `risk_r2_diff` is matched against the added and removed lines only, not the context lines `git diff -W` pulls in. Every other file keeps the whole hunk, so a change inside a risky function is still R2. | `skills/write-goal/scripts/check-pr.py`, `skills/write-goal/SKILL.md` |
| A test: a docs edit beside a matching unchanged heading reads R1, a docs edit whose own line matches is R2, a code edit inside a matching function is R2. | `skills/write-goal/scripts/test_goal_kit.py` |

Upgrading: a docs-only PR that was graded R2 only because an unchanged line near its edit matched a `risk_r2_diff` pattern may now claim R0 or R1. Nothing else changes.

## 0.14.73

Messages between sessions carry only merges, blockers, decisions and rulings, each naming the ETA of every open item.

`release.py <n>` refuses a PR the project orchestrator (L2) has labelled `hold`.

| Change | Where |
| --- | --- |
| Before anything else (before its first `git fetch`, the checks wait and the merge), `release.py <n>` reads the PR's labels, and reads them again right before `gh pr merge`: `hold` (any case) refuses with `PR #<n> is on hold: ask the L2`; labels it cannot read refuse with `PR #<n>: cannot read its labels, so it may be on hold: ask the L2`. `--dry-run` prints `hold: yes|no|unknown` and goes on; `--post-merge` and the resume of a merged PR never read labels. The L2 sets and clears `hold`; an L3 never removes it. | `scripts/release.py`, `README.md` ("Releasing"), `tests/test_release.py` |

| Change | Where |
| --- | --- |
| `ruff check .` runs the bug-finding rules (pyflakes F and syntax errors E9) locally in about 0.2 s and in CI's new `lint` job, ruff pinned to 0.15.20. `ruff.toml` sets the rules and target py310. The seven findings it had (two unused imports, three f-strings with no placeholder, two unused variables) are fixed. | `ruff.toml`, `.github/workflows/ci.yml`, `skills/write-goal/SKILL.md`, `scripts/release.py`, `skills/write-goal/scripts/check-goal.py`, `skills/write-goal/scripts/test_goal_kit.py`, `tests/test_heavy.py`, `tests/test_release.py` |

Upgrading: nothing to change. A repo with its own copy of the kit may add `ruff check .` to its checks.

| Change | Where |
| --- | --- |
| The ruff line moves into the write-goal checks block, so SKILL.md is back to 500 lines and the skill split test passes on main again. | `skills/write-goal/SKILL.md` |
| The five scan timing bounds in kit_flow_test go from 3 s to 10 s CPU until a ratio test replaces them. | `skills/write-goal/scripts/test_goal_kit.py` |

Upgrading: nothing to change.

## 0.14.72

| Change | Where |
| --- | --- |
| In an L0-L3 session (a session with no level is untouched) the shell guard refuses a Bash command with `no CPU burners: fake slowness in the test; to answer a prompt, use the installer's -y, or printf 'y\n' \|` when a command it runs is `yes`, `stress` or `stress-ng` (or a path ending in one), or when it has a `while true`, `while :` or `until false` loop and no `sleep` word anywhere in the command (a literal text check). `yes \| installer` is refused too. | `hooks/shell_guard.py`, `tests/test_shell_guard.py` |

`heavy` picks its lock per repo, so no session has to remember `HEAVY_LOCK`.

| Change | Where |
| --- | --- |
| `lock=<name>` on a `[repo <path>]` header of the default base's checks file (beside `cap=`, either order) gives that repo its own lock: slots, queue, log and checks (so caps) are `<dir of the default base>/<name>.*`. `HEAVY_LOCK` still wins; a name that is not a plain file name is ignored with one stderr line. | `bin/heavy`, `README.md`, `tests/test_heavy.py` |
| The heavy guard ignores a trailing `lock=<name>` like `cap=<n>`. | `hooks/heavy_guard.py`, `tests/test_heavy_guard.py` |

`bin/heavy`'s job log line gains two columns before the command, so lock wait can be summed per repo.

| Change | Where |
| --- | --- |
| The log line gains the enqueue time (UTC ISO) and the wait in whole seconds before the command. Order: who, start, elapsed, rc, load, cap-kill, enqueue, wait, command; `heavy status`'s "last cap hit" reads the new command column. A job that queued also prints `heavy: acquired HH:MM:SS (waited Ns)` on stderr. | `bin/heavy`, `README.md`, `tests/test_heavy.py` |

A type check, in the local loop and in CI.

| Change | Where |
| --- | --- |
| `uvx pyright@1.1.414` (basic mode, Python 3.10) over the kit's Python, and `tsc --noEmit` (strict) over `hooks/hive.ts` and its test; the engine's own types are `any` stand-ins, so calls into the engine are not checked. A `typecheck` job in CI runs both. | `pyrightconfig.json`, `tsconfig.json`, `.github/typecheck/claude-code.d.ts`, `.github/workflows/ci.yml`, `README.md` |
| The 109 basic-mode findings are cleared: type-only edits, targeted `# pyright: ignore[rule]` with a reason, and per-file rule switches in tests where a failed match raises and fails the test. | the Python scripts and `tests/` |

Upgrading: nothing to change. A repo with its own copy of the kit may add the same two commands to its CI.

### Upgrading from 0.14.71

The heavy log line has two new fields before the command (enqueue time, wait seconds): a reader that took the command from field 7 now reads field 9.

## 0.14.71

A released section now holds the whole change note: it lost its first lines when a note quoted scriv's own marker, and ran into the next heading.

| Change | Where |
| --- | --- |
| `release.py` hides scriv's marker text in a fragment while scriv collects (scriv cut the fragment at it), and leaves one blank line before the next `## ` heading. The `## 0.14.68` and later sections lost lines this way; they are restored from the squashed fragments. | `scripts/release.py`, `CHANGELOG.md`, `tests/test_release.py` |

| Change | Where |
| --- | --- |
| A `[repo <path>]` header's `cap=` was lost whenever another header followed it in the checks file, so that repo's checks ran uncapped. The matching header's cap now survives later headers; with several matching headers the last one's cap wins, as before. | `bin/heavy`, `tests/test_heavy.py` |

### Upgrading from 0.14.70

Nothing to change.

## 0.14.70

| Change | Where |
| --- | --- |
| Evidence by risk level: the R0/R1/R2 lines become a level table (what, evidence, target); one ask per PR; open to merge under 10 minutes; verification uses the standard tool; a repo that is not mission critical sets `"mutation": "none"` and keeps `risk_r2` to what can harm the owner's machine, data or credentials. | `skills/write-goal/SKILL.md`, `skills/write-goal/references/evidence.md` |
| The L2 dispatches at the lowest level the change allows, holds each PR to the open-to-merge rule and its level's target, and carries the ready-to-merge median and p90 in its sweep line. | `skills/orchestrate/SKILL.md` |
| The mutation check accepts `K not run (time box)` (mutants that lived = M - N - K), asks a `Not run:` line per cut mutant, refuses a run the box cut whole, and warns on an R1 above `r1_lines` changed lines. | `skills/write-goal/scripts/check-pr.py` |
| A `mutation` setting, `"required"` (default) or `"none"`: with `"none"` `check-pr.py` asks for no mutation result at any level and prints one note; validated. This repo sets `"none"` and cuts its `risk_r2` to `hooks/*`, `bin/heavy`, `scripts/release.py`, `.github/workflows/release.yml` and `.github/privacy/*`. | `skills/write-goal/scripts/config.py`, `skills/write-goal/scripts/check-pr.py`, `.claude/loopkit.json`, `skills/adopt/SKILL.md` |
| An `evidence` setting, `{"r1_lines": 200}`, validated: a positive whole number. | `skills/write-goal/scripts/config.py`, `skills/adopt/SKILL.md` |
| Tests for the cut run, the refused whole cut, the warnings, the CLI path and both settings. | `skills/write-goal/scripts/test_goal_kit.py` |

Upgrading: nothing to change in a repo, the defaults apply, with two changes for a repo on the default `"mutation": "required"`: a mutation line that says `K not run (time box)` now needs its `Not run:` lines (it passed without them before), and an R1 diff above `evidence.r1_lines` changed lines (default 200) gets a warning. A repo that is not mission critical adds `"mutation": "none"` to `.claude/loopkit.json`.

## 0.14.69

| Change | Where |
| --- | --- |
| `scripts/run-kit-tests [pytest arguments]` (one command) runs the kit's suite in parallel: `pytest -n auto -m "not serial"`, then the tests marked `serial` alone. It uses the python3's own pytest when that has pytest and pytest-xdist (CI installs them, pinned), else `uvx` with the same pins. `pytest.ini` collects `tests/test_*.py`, `.github/privacy/test_check.py` and test_goal_kit.py's `*_test` functions, with DeprecationWarning an error as before. pytest and pytest-xdist are dev-only: the kit stays stdlib. | `scripts/run-kit-tests`, `pytest.ini`, `.github/workflows/ci.yml` |
| `conftest.py`: each test starts in the repo top with its environment put back after it; test_goal_kit.py's tests run in the owner's zone and honour its quarantine; the privacy worst-case-line timing test (5 s of CPU) is marked `serial`. The long walk through the templates and scripts is its own test, `kit_flow_test`; `python3 test_goal_kit.py` is unchanged (it prints `goal kit ok` last). | `conftest.py`, `skills/write-goal/scripts/test_goal_kit.py` |
| Three test fixes the parallel run showed: `ps -ww` in test_heavy.py (no cut at 80 columns), and the dispatch guard test reading `VmHWM` on Linux (`ru_maxrss` is inherited across exec). | `tests/test_heavy.py`, `tests/test_dispatch_guard.py` |
| ci.yml: kit-tests installs pytest and pytest-xdist and runs `scripts/run-kit-tests` instead of the 12 steps; its concurrency group is the PR number, or the version commit release.yml calls it with, or the commit for a push to main, so pushes to main never queue behind each other. | `.github/workflows/ci.yml` |

Upgrading: nothing to change. A new `tests/test_*.py` file is collected without a step to add.

## 0.14.68

Ready PRs merge back to back and release as one version: a PR no longer edits `CHANGELOG.md`, it adds one fragment file, and `release.py <pr>` no longer needs the head to contain `main`.

| Change | Where |
| --- | --- |
| A PR's change note is one file under `changelog.d/` (any unique name). `release.py --post-merge version` collects the fragments with a pinned `scriv` (`uvx scriv==1.8.2 collect`, config in `changelog.d/scriv.ini`) into the new `## 0.14.N` section and deletes them; a `## Unreleased` section still works, and with both everything lands in one section. "Nothing to release" now means no fragment and no `## Unreleased`. The version commit's diff check accepts only the collected section (and the removed fragment files) next to the version lines and gate markers. | `scripts/release.py`, `changelog.d/scriv.ini`, `CHANGELOG.md` (one `<!-- scriv-insert-here -->` marker) |
| `release.py <pr>` drops the "head must contain origin/main" refusal. It requires GitHub to call the PR `MERGEABLE` (`UNKNOWN` is asked again a few times, bounded) and its checks green on the unchanged head, then squashes pinned to that head. Main's CI on the combined tree, in the release workflow, is the batch check; a red main means reverting the PR at fault. | `scripts/release.py` |
| The release workflow installs `uv` (`astral-sh/setup-uv`, pinned by sha) for the version step. Its `publish` job, with `statuses: write` for that job only, posts a `release/checks` commit status on the version commit linking the run (the called `ci.yml`'s check runs attach to the squash commit); a failed post fails the job. | `.github/workflows/release.yml` |
| `changelog.d/*.md` counts as not-code, like `CHANGELOG.md`, so a docs-only PR with a fragment can still claim R0. | `.claude/loopkit.json` |
| `CHANGELOG.md` gets a `<!-- scriv-end-here -->` line above `## Earlier` (scriv refuses the file without it); `collect` runs with `--no-add --no-edit`; the pinned scriv runs under `uvx --exclude-newer`, so its dependencies cannot move. The workflow's version step runs `release.py --post-merge version --no-push` with no write token (`persist-credentials: false`); a separate step with the token runs `--post-merge push --sha S`. README: "A red main after a version commit" | `CHANGELOG.md`, `scripts/release.py`, `.github/workflows/release.yml`, `README.md` |
| The Releasing section says all of this; the tests run the real `scriv` for fragments, a mix with `## Unreleased`, two PRs squashed back to back, a head behind main, a conflicting PR and the diff self-check. | `README.md`, `tests/test_release.py` |

### Upgrading from 0.14.67

Write your change note as `changelog.d/<branch>.md` (`uvx scriv==1.8.2 create`, or by hand) instead of under `## Unreleased`. The `release` workflow runs `uvx`; the runner gets it from `setup-uv`. Keep the `<!-- scriv-insert-here -->` line under the title of `CHANGELOG.md`.

## 0.14.67

A copy of the kit vendored at any depth (for example under a vendor/ folder) runs its copy test.

| Change | Where |
| --- | --- |
| The copy test copies the kit's own folder and imports from its `scripts`, so it no longer assumes the folder is named `write-goal` and sits one level under the copied folder. | `skills/write-goal/scripts/test_goal_kit.py` |

### Upgrading from 0.14.66

Nothing to change. A repo with its own copy of the kit copies test_goal_kit.py again.
## 0.14.66

The guards refuse a command too long to read instead of reading it slowly.

| Change | Where |
| --- | --- |
| `hooks/heavy_guard.py`: a Bash command over 64 KB (UTF-8 bytes; the longest in a day of sessions was 26 KB), or with more than 100 `<<` (heredocs and here-strings), is refused unread with "command too long for the guard to read: split it", at L0 to L3 in the shell guard and the heavy guard and at L2 and L3 in the page gate; both checks run first, in constant time. With no level the heavy guard judges only the first 64 KB and lets the rest through (also when the cut leaves a heredoc open, or the text holds more than 100 `<<`). Reading a command is quadratic in its shell keywords and its here-strings: a 276 KB command of repeated `while` took 4.7 s in the shell guard, and `bash<<<b ` repeated 1,800 times (16 KB) took 14 s, past a hook's timeout, which lets the command run. A command whose `<<` count times its size is over 256 KB (4 here-strings at 64 KB, 100 at 2.6 KB) is refused too, and nested `find -exec` is read in linear time (30 of them took over a minute). Worst plain input at the cap (`{ xargs `): measured 2.8-3.4 s CPU in shell_guard; a test checks that CPU at 64 KB is under 4.5 times the CPU at 32 KB, so a machine's speed cancels out. | `hooks/heavy_guard.py`, `hooks/shell_guard.py`, `hooks/page_gate.py`, `tests/test_shell_guard.py`, `tests/test_heavy_guard.py`, `tests/test_page_gate.py` |

### Upgrading from 0.14.65

Nothing to change. A command over 64 KB must be split.

## 0.14.65

heavy's own stderr lines can no longer kill it when the reader is gone (a closed pipe left the slot held by a dead process).
## 0.14.64

Each merge reports its risk level, its target time and the actual time, so evidence is balanced against delivery speed.

| Change | Where |
| --- | --- |
| `progress.py <slug> dispatch <plan>.<step>` stamps the Log with `dispatched Plan <plan> step <step>` when a step starts (per step, never per goal). | `skills/write-goal/scripts/progress.py` |
| `report finish <n> --step <plan>.<step> "<text>"` ends the finish line with `level R<n>, target <t>m, actual <a>m`: the level from the step's `Risk:` line (check-goal's parser, now shared as `step_risk`), targets R0 15m, R1 45m, R2 120m as the named constant `TARGETS`, the actual from the step's latest dispatch stamp to the merge stamp. No stamp reads `actual unknown (no dispatch stamp)`, never a guess; past the target the line adds `over target`. | `skills/write-goal/scripts/progress.py`, `skills/write-goal/scripts/check-goal.py` |
| The progress template and the write-goal skill describe the two. | `skills/write-goal/templates/progress.md`, `skills/write-goal/SKILL.md` |
| A test for each level, within target, over target and no dispatch stamp. | `skills/write-goal/scripts/test_goal_kit.py` |

### Upgrading from 0.14.63

Nothing to change. Dispatch each step with `progress.py <slug> dispatch <plan>.<step>` and finish it with `--step`; a finish without `--step` reads as before.

## 0.14.63

- The shell guard refuses, at L2 and L3 (main thread and subagents), the shell paths to a goal's master plan (`*-master.md`): `rm` of a master or of a folder that holds one (`rm -rf docs/plans`; one level deep, plus the plans folders), `chmod`, `chown` and `truncate` on a master, `mv` of one (or onto an existing one), and `cp`, `install`, `rsync` and `ln` that OVERWRITE one (an existing master as destination or link, or a folder that is a plans folder or already holds that name; a new master, copying from one and linking to one are allowed); `git checkout [rev] -- path`, `git checkout <existing path>` and `git restore path` where the path is a master or a folder holding one (one level deep, plus the plans folders `docs/plans` and `docs/superpowers/plans`; a restore that excludes the masters is allowed, and the reason names it: `git checkout <rev> -- <paths> ':!*-master.md'`; only `:!`, `:^`, `:(exclude)` and `:(top,exclude)` are read, with or without a folder prefix, and an exclude counts only for the masters it matches). What the guard does not read fails closed: any other pathspec magic in a checkout or restore, and, on a command that names a `*-master.md` or a plans folder (or runs in one), a `$`, a backtick, a glob character, an option other than plain short ones without `t` (`-t`, `--target-directory=`, `--no-clobber`; `--` is fine), or a folder that does not exist (a `cd "$X"` before it); for `cp`, `install`, `rsync` and `ln` only the options and the destination are read, not the sources. And `git switch`, `git checkout <branch>` and `git checkout -b|-B` when the repo is on a `state/*` branch (a goal's state worktree; the branch is read with one `git symbolic-ref`, 2 s limit, fail open). At L0, L1 and with no level they pass.

## 0.14.62

- `hooks/dispatch_guard.py`: the session-model tail read (since 0.14.38) read a non-regular file such as /dev/zero or a FIFO without limit; it now opens regular files only and reads at most 4 MB from the end.

## 0.14.61

A copy of the kit in another repo no longer fails its tests on that repo's bot authors.

| Change | Where |
| --- | --- |
| The "names the kit's user" scan runs only in the plugin's own repo (where a plugin manifest sits above `scripts/`); in a copy it prints one `skipped:` line, because it would read the host repo's authors, not the kit's. | `skills/write-goal/scripts/test_goal_kit.py` |

### Upgrading from 0.14.60

Nothing to change. A repo with its own copy of the kit copies test_goal_kit.py again.

## 0.14.60

The page gate now fails closed: at L2 and L3 a gated report (`progress.py <slug> report finish|merged|live|signal`) is refused when `check-page.py` crashes, exits other than 0 or 1, exits 1 with nothing on stdout (a traceback), or times out, and when the gate itself errors.

| Change | Where |
| --- | --- |
| A check-page.py timeout, an exit other than 0 or 1, and exit 1 with an empty stdout (a crash) are refused with the deny JSON naming the exit code (and the last stderr line) or the timeout, and "Fix check-page.py or the page, then report again". The gate's own internal error is refused at L2 and L3 when the command text holds both `progress.py` and `report` (any other command, L0, L1, no level, and an unreadable level stay open). "No page yet" prints `page_gate: no page yet for <slug>; allowing` on stderr. Still open: no slug, no check-page.py (a repo without the kit), and exit 1 with "has no HTML at" (no page yet). | `hooks/page_gate.py`, `README.md`, `tests/test_page_gate.py`, `tests/fixtures/stub-check-page.py` |

### Upgrading from 0.14.59

Nothing to change. A broken check-page.py now blocks `report finish|merged|live|signal` until it is fixed instead of letting the report through.

## 0.14.59

Releases run in CI: merging a PR is the last human step, and releases stop queueing behind one person's terminal.

| Change | Where |
| --- | --- |
| A `release` workflow runs on every push to `main`, one run at a time. When `main`'s CHANGELOG has `## Unreleased` it writes the version commit (`release.py --post-merge version`, with the same diff self-check), calls `ci.yml` on it, then tags `v0.14.N`, fast-forwards `release/0.14` and creates the GitHub release `--latest` (`--post-merge publish`). Its own commit never starts another release. Two close merges can release as one version: the notes list every PR found in the squash commits since the last tag. | `.github/workflows/release.yml`, `scripts/release.py` |
| `ci.yml` can be called (`workflow_call`, optional `ref`); its triggers are unchanged; every job has a `timeout-minutes` (the release jobs 15, the checks 30). | `.github/workflows/ci.yml` |
| `release.py <pr>` now stops after the squash; `--full` keeps the old whole run. Every `gh` call names its repo (`$GITHUB_REPOSITORY`, else origin's URL), every git and `gh` call has a timeout, and the version commit's code is shared by both paths. | `scripts/release.py`, `tests/test_release.py` |
| The Releasing section describes the workflow and what branch protection must allow. | `README.md` |

### Upgrading from 0.14.58

Allow `github-actions` to push to `main` in any branch-protection ruleset, or the workflow's version commit is refused. Run `release.py <pr>` for the PR side only; add `--full` for the old behaviour, which races the workflow: either side's version commit may win, the loser refuses, and the end state is correct.

## 0.14.58

- `hooks/dispatch_guard.py`: in an L2 or L3 session of any model, a dispatch on opus or fable must have a `description`
  whose first word (case-insensitive, leading punctuation stripped) is review, design, diagnose (or diagnosis),
  research, audit or verify; else it is refused with `start the description with review/design/diagnose/research/audit/verify, or use
  model: "sonnet" for a build (e.g. "Review: owner read of <goal>", "Verify: UX walk of <flow>")`; the owner-reader and
  UX-walk text in write-goal says to dispatch with those descriptions. On opus or fable means: an explicit `model` of
  opus or fable (a model that is not a string counts as none), no model and a type whose agent file pins opus or fable,
  no model and no pin with `CLAUDE_CODE_SUBAGENT_MODEL` naming opus or fable, `CLAUDE_CODE_SUBAGENT_MODEL_FORCE=1` with
  that variable naming opus or fable (any non-fork call), or a fork in an opus or fable session. A fork that meets the
  rule is now allowed (0.14.38 refused every fork); `Fork` and `explore` match like `fork` and `Explore`. The no-model
  rule is unchanged and judged first. Sonnet and haiku dispatches pass with any description. The write-goal,
  orchestrate and supervise skills say the same in plain words.

## 0.14.57

R0 is text and docs only: `check-pr.py` refuses an R0 claim when a changed file is not matched by the repo's `not_code` patterns and not under `plans_dir`.

| Change | Where |
| --- | --- |
| An R0 body whose diff changes a file not matched by `not_code` (default: Markdown) and not under `plans_dir` fails with `R0 is text and docs only (files matched by not_code): <file> is not; claim R1 or R2`. When the changed files cannot be read, R0 behaves as before. | `skills/write-goal/scripts/check-pr.py` |
| README and the write-goal skill say so. | `README.md`, `skills/write-goal/SKILL.md` |

### Upgrading from 0.14.56

A PR that claims R0 for a code or config change now claims R1 or R2. A repo whose R0 changes include config files may add their patterns to `not_code`.

## 0.14.56

`bin/heavy` can cap one check's run time, and logs every job. With no `cap=` set and no `HEAVY_MAX_HOLD`, nothing changes except the log line.

| Change | Where |
| --- | --- |
| Time caps, none by default: `cap=<seconds>` on a `[repo <path>]` header of `<HEAVY_LOCK>.checks` (the repo's default) or at the end of a command line (that command's), found by the current folder and a word-prefix match; `HEAVY_MAX_HOLD=<seconds>` overrides for one run, `0` means none. Past the cap, the check's own process group gets TERM, then KILL after `HEAVY_KILL_GRACE` (10 s); heavy frees the slot, exits 124 and prints `heavy: <who> stopped after <elapsed>s (cap <cap>s from <env\|line\|section>): <command>; slot freed`. | `bin/heavy`, `README.md`, `tests/test_heavy.py` |
| One log line per job in `<HEAVY_LOCK>.log`: who, start (UTC ISO), elapsed s, exit code, 1-minute load, `cap-kill` or empty, command, tab-separated. `heavy status` ends with `last cap hit: ...` after a cap kill. The log is never rotated, is created with mode 600, and a failed write prints nothing. A cap kill frees the slot only after the whole group is gone (KILL after the grace, even when the leader left on TERM); the timer signals only while its heavy is alive (same pid and start time), so a SIGKILLed heavy leaves its check uncapped and nothing can hit a stranger's process: never kill heavy with -9. | `bin/heavy`, `README.md`, `tests/test_heavy.py` |
| The heavy guard ignores a trailing `cap=<n>` on a header or a list line, so a capped line still matches its command. | `hooks/heavy_guard.py`, `tests/test_heavy_guard.py` |

## 0.14.55

write-goal's SKILL.md is under 500 lines: the evidence, tracking and landing detail moved verbatim to `references/`, and SKILL.md keeps the always-required rules and says when to read each reference.

| Change | Where |
| --- | --- |
| `references/evidence.md` (complete evidence, release notes and user guide, mutation, security), `references/tracking.md` (the tracking page, the tracker) and `references/landing.md` (the delivery ladder, landing, the after-merge watch, shipping in phases); SKILL.md keeps a short summary of each with a "Read references/<x>.md when ..." line. | `skills/write-goal/SKILL.md`, `skills/write-goal/references/` |
| Tests that check SKILL.md's text read SKILL.md plus `references/*.md`; a new test keeps SKILL.md and each reference under 500 lines and every reference named in SKILL.md. | `skills/write-goal/scripts/test_goal_kit.py` |

### Upgrading from 0.14.54

Nothing to change. A repo with its own copy of the kit copies SKILL.md and the new `references/` folder.

## 0.14.54

The Bash guards (heavy guard, shell guard, page gate) share one command reader in `hooks/heavy_guard.py`; it now sees commands that were hidden from it, and an unreadable one is refused at L2 and L3.

- The reader reads `eval '...'`, `xargs [opts] cmd`, `dash` and `ksh` with `-c` (besides sh, bash, zsh), a shell fed by a heredoc (`bash <<EOF`, `bash -s <<'EOF'`: the body is the script), `echo '...' | sh` and `printf '...' | bash`, `uv run [value options] cmd`, `sudo [opts] cmd`, `setsid`, `trap 'cmd' EXIT`, `find -exec|-execdir|-ok cmd {} \;` (or `+`), `parallel cmd ::: args`, `watch [-n N] cmd`, `su -c 'cmd'`, `builtin`, `doas`, a here-string fed to a shell, and (shell guard only, for force-push only) the remote command of `ssh host 'cmd'`. So force-push, `pkill`, a shell write, a heavy check and a gated report are found inside them.
- The shell guard refuses, at L2 and L3, a command whose inside cannot be read: `eval "$X"`, `bash -c "$CMD"`, a shell fed by a pipe from anything but a literal `echo` or `printf` (`curl x | bash`, `cat s.sh | sh`, `some | bash -s`), `xargs sh -c "$1"`, `trap "$X" EXIT`, `ssh host "$CMD"`, `parallel ::: "$@"`. The reason says "write it as a plain command" and names the readable form (for `curl x | bash`: download with `curl -o <file>`, read it, then `bash <file>`). `eval "$(cmd)"` (a substitution) is allowed, its body is read; what it prints is not, except a fetch: `eval "$(curl u)"` is refused like `curl u | sh`. An `ssh` remote command is read for force-push only, past its options and `--`. Past 50 nested reads the shell guard refuses with "too deeply nested to read". At L0, L1 and with no level they pass; the heavy guard and the page gate never refuse them.
- The level is read after the command is parsed, and only when the command has a shell write or an unreadable part (shell guard) or a gated report (page gate): most Bash commands no longer cost the level's git calls.
- Closes a shell-guard bypass present in at least 0.14.41–0.14.52 (a `>` hidden behind 100 arithmetic spans and a `#` in `${x:+ #}`): the shell guard reads at most 100 arithmetic spans per command and now fails closed when it runs out with another span ahead, so such a command is refused as a write at L2 and L3. Five quoted, unclosed `$((` also use up that budget (they cost more, to keep the work bounded), and are refused the same way.
- The reader is one pass per judge: a 280 KB command is judged in under a second of CPU in each guard.

## 0.14.53

The hive: sessions with a level message each other by loopkit name over Claude's own session messaging, a receiver is
told whether a message comes from above it, and one rule says when a routed ruling of the owner's is acted on without
her.

| Change | Where |
| --- | --- |
| The hive mod (new): identity by `level.py`'s rules (the env; outside tmux the level file for the Orca terminal, then the one for the Orca workspace, with the same three rules as `from_orca`; then `level.py` itself); one registry file per session in `<state>/loopkit-hive/`, never written over another running session's; the `hive_send` and `hive_list` tools; ahead of each message from another session one `[hive <code>] from ...` line, then the sender's words in a block delimited by that random per-message code, so nothing in them can pass as the hive's line (a message inside the session's own agent team, and one the engine could not place, are framed the same way); one function over one table of the engine's origin kinds says what each delivery becomes, and a kind the table does not list is framed as unknown; a sender's header counts only as the first line and is taken out only when the hive accepted it, and the hive's line repeats no name, ID or path that only the message gives; a system prompt section with the session's name, level, parent and the rule. Nothing registered, written or changed in a session with no level. | `hooks/hive.ts`, `hooks/hooks.json` (`modules`), `hooks/hive.test.ts` |
| The rule for a routed ruling (new), one copy: act on a verbatim quote that the hive marks as from above, or that the host's own record of the sender's session shows as the owner's own typed turn (`orca agent read <id> --limit 100 --json` under Orca; never a file path the sender gives; a match shows only that she typed those words to that session); the quote wins over the sender's reading; a rule a peer wrote is not a rule; the count goes back up before a wide action; the EXCEPTIONS that still need the owner's word in the session. | `skills/orchestrate/hive-rule.md` |
| Sender side, in the Messaging section and job 4: with the hive, the address comes from the registry by loopkit name (`hive_send <name>`), not from a tmux pane id, which a session in the Orca app does not have; the pane-id way stays for a session without the hive; the shape of a routed ruling; what to do on a refusal (answer the objection once with evidence, never repeat, tell the owner what would release it); the first read of a host with no level or progress files is from transcripts only, with its limit stated. | `skills/supervise/SKILL.md` |
| Receiver side, in the Messaging section: with the hive, `hive_send <name>` and the registry in place of the pane-id lookup; only the line before the block is the hive's; a routed ruling is taken by `hive-rule.md`; the count goes back up before a wide action. A goal session takes a routed ruling by the same rule. | `skills/orchestrate/SKILL.md`, `skills/write-goal/SKILL.md` |
| A Hive section, with the security ceiling: the registry is plain files, so a process of the same user can claim a name; what the hive checks without cryptography. | `README.md` |
| A test that the rule has one copy with one EXCEPTIONS section and that the three skills point to it. | `tests/test_hive.py`, `.github/workflows/ci.yml` |

### Upgrading from 0.14.52

Update the plugin and reload (`/reload-plugins`, or a new session). A session
joins the hive when it has a level: the `LOOPKIT_*` env, or a level file in `<state>/ade-levels/`. The exceptions list
in `hive-rule.md` is provisional until the owner rules on it. A stopgap rule kept in a `CLAUDE.md` for routed rulings
can go once every session runs this version. A repo with its own copy of the kit copies the three `SKILL.md` files and
`hive-rule.md`; the mod itself runs only from the plugin.

## 0.14.52

A `merge_label` setting: a repo whose main branch only takes merges through a merge train names the train's label, and `land-stack.py` labels the PR and waits for the train instead of running `gh pr merge`, stopping if what merged is not the head it checked.

| Change | Where |
| --- | --- |
| `merge_label` in `.claude/loopkit.json` (a non-empty string, no comma; absent: today's `gh pr merge` path). With it land-stack adds the label after the same checks, never runs `gh pr merge`, and waits for MERGED (an hour; `LAND_STACK_WAIT`, `LAND_STACK_POLL`). A head moved after the checks while open removes the label and stops; a merged head that is not the checked one stops before anything else, on this run and on a rerun (the checked head is recorded in the git dir). A send-back, a PR closed without merging and a wait that runs out each stop with their own message. | `skills/write-goal/scripts/land-stack.py`, `skills/write-goal/scripts/config.py` |
| The adopt skill's settings table documents the key. | `skills/adopt/SKILL.md` |

### Upgrading from 0.14.51

Nothing to change. A repo that lands through a merge train sets `merge_label`.
## 0.14.51

The write-goal kit runs from a byte-for-byte copy: a repo that vendors its scripts and templates, with SKILL.md beside them, can run the kit's tests and keep its own clause numbering and house vocabulary.

| Change | Where |
| --- | --- |
| SKILL.md names the constitution clauses it cites in words, not numbers, and two sentences no longer say "silently". | `skills/write-goal/SKILL.md` |
| Tests that read SKILL.md or `agents/walker.md` beside `scripts/` skip with one printed line in a copy (they still fail in the plugin's own repo); the kit's-user scan and the levels test's docs walk read only the kit's own files in a copy. | `skills/write-goal/scripts/test_goal_kit.py` |

### Upgrading from 0.14.50

Nothing to change. A repo with its own copy of the kit copies SKILL.md and test_goal_kit.py again.
## 0.14.50

The privacy check's own speed test measures CPU time, not wall time, so it no longer fails on a busy CI runner.

| Change | Where |
| --- | --- |
| `test_worst_case_lines_are_fast` times each worst-case line with `time.process_time()` instead of `time.time()`; the 5 second limit and message are unchanged. | `.github/privacy/test_check.py` |

### Upgrading from 0.14.49

Nothing to change. A repo with its own copy of the privacy check's tests may make the same change in its copy.

## 0.14.49

The guards know a session's level when it runs in the Orca app, where there is no tmux to ask.

| Change | Where |
| --- | --- |
| A new source for the level, after ade's level file through tmux and before the master plan. Only when `LOOPKIT_LEVEL` is unset, tmux gave no level, and `ORCA_TERMINAL_HANDLE` or `ORCA_WORKSPACE_ID` is set: every file in the same `ade-levels` folders is read, in the same order. The file whose `ORCA_TERMINAL=` line equals `$ORCA_TERMINAL_HANDLE` says; with none, the file whose `ORCA_WORKSPACE=` line equals `$ORCA_WORKSPACE_ID`. Two or more files naming the terminal, or (with none naming it) the workspace, is no level. The session is the file's name (a name outside the session pattern is skipped); level and parent are its `LOOPKIT_LEVEL=` and `LOOPKIT_PARENT=` lines. No folder, no match, or a matched file with no valid level is no level from this source. It runs no subprocess and writes nothing. | `hooks/level.py`, `README.md` |
| The hook tests drop `ORCA_*` from the environment they run in, so a suite run inside Orca reads no real level file. | `tests/` |

### Upgrading from 0.14.48

Nothing to change. A repo with its own copy of the kit has nothing to copy: the hooks ship in the plugin. A session in Orca gets a level only when the host (ade) writes its level file with an `ORCA_TERMINAL=` or `ORCA_WORKSPACE=` line; without one, behaviour is as before. The Messaging sections of the orchestrate and supervise skills still find a session's address through its tmux pane id; they are not changed here.

## 0.14.48

A release script: the version is picked at merge time, so parallel PRs stop renumbering by hand.

| Change | Where |
| --- | --- |
| `scripts/release.py <pr> [--dry-run] [--repo <path>]` releases a PR without touching it: it waits for the PR's checks on its unchanged head, squash-merges pinned to that head, then on `origin/main` writes the next `v0.14.<n>` into `plugin.json`, `config.py`, the `## Unreleased` heading (and its `### Upgrading from <prev>` line) and every `NAME = (0, 14, x)  # set at merge` constant (the marker becomes `# since 0.14.N`), commits `release: loopkit 0.14.N` and pushes it to `main` (plain; one redo if `main` moved), waits for `main`'s checks on that commit, fast-forwards `release/0.14` and creates the release. Red or no checks on `main` means no tag. It refuses on a dirty tree, a head without `origin/main`, no `## Unreleased`, or a `## 0.14.N` already there. Run again on a merged PR to resume. `--dry-run` ends with `dry run: would release loopkit 0.14.N`. | `scripts/release.py` |
| Tests build a scratch repo with a bare origin and fake `gh` through the script's one runner function; CI runs them. | `tests/test_release.py`, `.github/workflows/ci.yml` |
| A "Releasing" section tells PRs to write `## Unreleased` and mark new gate constants. | `README.md` |

## 0.14.47

Two fixes to `check-pr.py`'s risk levels: `risk_r2_diff` never matches git's hunk headers, and a change to `.claude/loopkit.json` always counts as R2.

| Change | Where |
| --- | --- |
| `risk_r2_diff` matches changed and context lines only, never `@@` hunk headers: with `git diff -W` a header names the function before the changed one, which graded a harmless change R2. The one-character `+`/`-`/space prefix is still stripped, so `^def x` anchors work. | `skills/write-goal/scripts/check-pr.py` |
| A change to `.claude/loopkit.json` (case-insensitive; a rename away counts) is R2 whatever `risk_r2` says; R0 or R1 is refused. R1 with no `risk_r2` or `risk_r2_diff` list reads only the changed file names for it and skips the check when they cannot be read. | `skills/write-goal/scripts/check-pr.py` |
| README and the write-goal skill: run `check-pr.py` in CI on the base's checkout, so the settings and the checker come from the base. | `README.md`, `skills/write-goal/SKILL.md`, `skills/write-goal/scripts/config.py` |

### Upgrading from 0.14.46

Nothing to change. A PR that edits `.claude/loopkit.json` now claims R2. A repo whose CI runs `check-pr.py` from the PR's own checkout should switch to the base's checkout, as this repo's `check-pr.yml` does.

## 0.14.46

The owner's ask, made permanent: agents message each other with ListAgents and SendMessage, and never type into another session's pane, where the owner types.

| File | Change |
| --- | --- |
| `skills/orchestrate/SKILL.md` | A Messaging section: agents message with ListAgents and SendMessage only, never by typing into a pane (`ade send`, `tmux send-keys`); the exceptions are a slash command such as `/reload-plugins`, or a target that is not a Claude session, and then only into an empty input with no dialog open. A session's address is found by matching its tmux pane id to its ListAgents row, looked up again after a restart, and an answer goes to the `from` address. Each report line goes to the parent with SendMessage. Job 3: a subagent reports in its final report and messages no other session. Job 9: a tracker write goes to L0 with SendMessage, never through the L1. |
| `skills/supervise/SKILL.md` | A Messaging section with the same rule, exceptions, pane id lookup, restart lookup and `from` answer. Tracker filings and fixed-by reports go to the chief of staff with SendMessage, straight from the session that has them or through its L2, not through the L1 (job 7). Each report reaches L1 with SendMessage, and an owner decision goes to the L0 with SendMessage. |
| `skills/write-goal/SKILL.md` | A goal session reports to its parent with SendMessage, not the host's message, in both the levels paragraph and the `progress.py report` line. A tracker write goes to the chief of staff with SendMessage, straight or through the L2. |
| `skills/write-goal/templates/brief.md` | A Messages rule: agents message with ListAgents and SendMessage only, never by typing into a pane. A subagent reports in its final report and messages no other session. A tracker write goes to the chief of staff with SendMessage, straight or through the L2. |
| `skills/write-goal/templates/progress.md` | The report line's send to the parent is SendMessage, a separate step. |

### Upgrading from 0.14.45

Nothing to configure. The hooks' own texts still name `ade send`; they change in their own release. A repo with its own copy of the kit copies the three SKILL.md files and the two templates.

## 0.14.45

A goal's independent chunks are built in parallel: 3 to 6 builder lanes, one PR per chunk, never stacked, fed from a ranked queue.

| Change | Where |
| --- | --- |
| Job 3: the L2 puts the lanes rule in each L3's brief and holds it at each sweep. The L3 fans independent chunks out to sonnet builder subagents, 3 to 6 at once while chunks wait, never above `max_parallel` (default 5), within the heavy-check lock and memory. Each lane has its own worktree and PR off main; one chunk is one PR, at most 4 h; independent chunks are never stacked. | `skills/orchestrate/SKILL.md` |
| Job 10: a ranked queue of PR-sized chunks a day ahead, from the goals, the issue tracker (reading only), review follow-ups and flaky tests. The top chunk goes to an L3 with an idle lane at each sweep. | `skills/orchestrate/SKILL.md` |
| The L1 checks that each L2 keeps that queue and that no lane is idle while it holds a ready chunk. | `skills/supervise/SKILL.md` |

### Upgrading from 0.14.44

Nothing to change. To run 6 lanes, set `max_parallel` to 6 in `.claude/loopkit.json` (the default is 5); a goal already running keeps the number it was created with.

## 0.14.44

A flake quarantine: a flaky test is listed the day it is found, with an owner, an issue and a last day, and skipped in the open until then.

| Change | Where |
| --- | --- |
| `quarantine.py` (new): `add`, `check`, `list`. The `until` day defaults to 7 days after the added day. `check` fails on an expired or malformed line. | `skills/write-goal/scripts/quarantine.py` |
| The kit's suite reads `.claude/loopkit/quarantine.txt` first, skips a listed test with a `quarantined:` line, fails on an expired or malformed entry, and prints a notice for a name that is none of its tests. | `skills/write-goal/scripts/test_goal_kit.py` |
| The same-day rule: a flaky test is quarantined the day it is found. | `skills/write-goal/SKILL.md` |

### Upgrading from 0.14.43

Nothing to change. A repo with no quarantine file sees no difference. A repo with its own copy of the kit copies `quarantine.py` and `test_goal_kit.py`.

## 0.14.43

| Change | Where |
| --- | --- |
| A `push_state` setting in `.claude/loopkit.json` (bool, default true; a non-bool is refused). After a stamp, `progress.py` now prints `then commit and push your state branch; rebuild the page locally with page.py <slug>`, or with `false` `then commit (state stays local); rebuild the page locally with page.py <slug>`; the artifact URL is no longer printed. `check-goal.py` no longer tells a run to publish or republish the tracking page: it is built locally with `page.py`. loopkit's own repo sets `push_state` to false. | `skills/write-goal/scripts/config.py`, `skills/write-goal/scripts/progress.py`, `skills/write-goal/scripts/check-goal.py`, `skills/adopt/SKILL.md`, `.claude/loopkit.json` |

### Upgrading from 0.14.42

Nothing to change. A repo whose state branch should stay local sets `push_state` to `false` in `.claude/loopkit.json`.

## 0.14.42

A `pr_body` setting: a repo whose CI gates read another PR-body shape describes it once, and `check-pr.py` and `check-goal.py` then check bodies in that shape. Repos that do not set it see no change.

| Change | Where |
| --- | --- |
| `pr_body` in `.claude/loopkit.json`, every key optional: `verification` (the heading holding Assurance and the use cases), `review` (the review section's heading), `review_lines` (the lines that section must have), `own_review` (the line naming the reviewing model), `quiet` (spellings of a no-change release note), and the booleans `signal_bold`, `docs_line`, `notes_h3` and `ui_optout`. The defaults are the kit's own shape; `config.py` refuses a malformed value. | `skills/write-goal/scripts/config.py`, `skills/write-goal/scripts/check-pr.py` |
| `check-goal.py` passes the setting to every place it checks a PR body. | `skills/write-goal/scripts/check-goal.py` |
| The adopt skill's settings table documents the key. | `skills/adopt/SKILL.md` |

### Upgrading from 0.14.41

Nothing to change. A repo with its own copy of the kit whose CI reads another PR-body shape sets `pr_body` instead of editing the checks, and copies `config.py`, `check-pr.py` and `check-goal.py`.

## 0.14.41

The owner's ask: the level guards work in the sessions already running, not only in ones ade starts from now on.

- `hooks/level.py`: with `LOOPKIT_LEVEL` unset and `TMUX` set, the level is read from ade's level file for the tmux
  session (`tmux -S <socket> display-message -p -t $TMUX_PANE '#{socket_path}|#{session_name}'`, the socket must be
  `TMUX`'s, a trailing `~term` is stripped, the name must fit loopkit's session pattern; no `TMUX_PANE` is no level
  from this source), in `$ADE_STATE/ade-levels/` when `ADE_STATE` is set, else `~/.local/state/ade-levels/` (where ade
  writes) and, only when that file is missing, `$XDG_STATE_HOME/ade-levels/`. Order: env, ade's level file, the master
  plan. A tmux error or timeout (the git timeout), or a missing or damaged file, is no level from that source.
  Before this, a running session had no `LOOPKIT_*` env and no `state/` branch, so every level guard was off in it. After
  `/reload-plugins`, every running L2 and L3 session gets all the level guards on main: the code-edit guard (the main
  thread is refused Edit and Write to repo code and dispatches a subagent), the page gate (on report commands), the
  Linear guard (tracker writes refused at L1 to L3), the dispatch guard (an opus L2 or L3 session names the model of
  every dispatch) and the shell guard (file writes refused).
- `hooks/shell_guard.py`: the shell-write refusal now ends "To change a file: use the Write/Edit tool; for long output
  use run_in_background or pipe to tail."
- `hooks/page_gate.py`: the refusal ends "rebuild it locally with page.py <slug>, then report again. Do not publish:
  pages stay local." When the repo top has no `skills/write-goal/scripts/page.py` or `.claude/skills/write-goal/scripts/page.py`,
  it names the plugin's copy, `python3 "$CLAUDE_PLUGIN_ROOT/skills/write-goal/scripts/page.py" <slug>`, written literally.
  A repo with no page file, or no `check-page.py`, is allowed (a test).
- `hooks/shell_guard.py`: `cmd 2>/dev/null|head` (a device redirect glued to a pipe, `;`, `&` or `)`) was read as a
  write to the file `/dev/null|head`; the target now ends at the first of `;&|)`.

### Upgrading from 0.14.40

Run `claude plugin marketplace update loopkit && claude plugin update loopkit@loopkit`, then `/reload-plugins`. Nothing to
configure. After the reload, running L2 and L3 sessions get all five guards: code-edit, page gate, Linear, dispatch and shell.
>
## 0.14.40

The kit's own scan speed tests measure CPU time, not wall time, so they no longer fail on a busy machine.

| Change | Where |
| --- | --- |
| The five speed checks on adversarial input (the credential scan, the image scan, the comment scan, the mutation rule and the release notes rule) time with `time.process_time()` instead of `time.time()`; the 3 second limits are unchanged. | `skills/write-goal/scripts/test_goal_kit.py` |

### Upgrading from 0.14.39

Nothing to change. A repo with its own copy of the kit's tests may make the same change in its copy.

## 0.14.39

A `clauses` setting: the constitution clause numbers the kit cites come from settings, so a repo whose constitution numbers its rules differently can take the kit unchanged. Repos that do not set it see no change.

| Change | Where |
| --- | --- |
| `clauses` in `.claude/loopkit.json`: `{"<rule name>": "§<clause>"}` over ten stable rule names; a partial map keeps the kit's own number for the rules it leaves out. The defaults, the kit's current numbers, live in one `CLAUSES` dict. `config.py` refuses a non-dict, an unknown name, a non-string value and a value that is not a clause number. | `skills/write-goal/scripts/config.py` |
| `check-goal.py` requires the mapped number for the people-or-data rule and names the mapped clause in the owner-correction message; `new-goal.py` fills `{{CLAUSE:<name>}}` in the templates, which render as before with the defaults. | `skills/write-goal/scripts/check-goal.py`, `skills/write-goal/scripts/new-goal.py`, `skills/write-goal/templates/` |
| The adopt skill lists the ten names and says to set `clauses` instead of rewriting the cites. | `skills/adopt/SKILL.md` |

### Upgrading from 0.14.38

Nothing to change. A repo with its own copy of the kit whose constitution numbers these rules differently sets `clauses` instead of editing the cites, and copies `config.py`, `check-goal.py`, `new-goal.py` and the templates.

## 0.14.38

The owner's ask: a build step never runs on opus or fable.

- `hooks/dispatch_guard.py`, a PreToolUse hook on `Agent|Task` (Python 3.10+, stdlib only, reusing `hooks/level.py`). In an
  L2 or L3 session whose own model is opus or fable (read from the transcript tail, `<synthetic>` skipped), an Agent call
  that names no model is refused: `name the model: model: "sonnet" for a build, "opus" for review, design or diagnosis`.
  Any `tool_input.model` is a deliberate choice and passes; so does a type whose agent definition pins a model other than
  `inherit` (repo `.claude/agents`, then `~/.claude/agents`, then the newest plugin cache version; found by file name,
  not by the frontmatter `name:`), so does `CLAUDE_CODE_SUBAGENT_MODEL` set to something other than `inherit`, opus or
  fable for a type with no pin (forced for any non-fork call by `CLAUDE_CODE_SUBAGENT_MODEL_FORCE=1` with sonnet or
  haiku), and the types `Explore`, `Plan`, `claude-code-guide`, `web-fetch` and `statusline-setup`, allowed by design
  (read-only helpers; Plan and Explore may run on opus). A subagent's call is judged on its own transcript when it exists.
  Every fork there is refused (a fork runs on the session's model; prompts are never read). L0, L1, no level, or any
  error allows the call.

### Upgrading from 0.14.37

Run `claude plugin marketplace update loopkit && claude plugin update loopkit@loopkit`, then `/reload-plugins`;
`hooks/hooks.json` gains a PreToolUse hook on `Agent|Task`. Nothing to configure. An L2 or L3 session on opus or fable
must now name a model on every Agent call (or use a type whose definition pins one).

## 0.14.37

A `test_commands` setting: a repo whose test commands the kit does not know (`make test-db`, `make scenarios`) lists them, and `check-pr.py` then treats them as test runs, the same as `pytest`. Repos that do not set it see no change.

| Change | Where |
| --- | --- |
| `test_commands` in `.claude/loopkit.json`: a list of regexes on a command line, added to the built-in test runners, never replacing them; the default is empty. `config.py` refuses a non-list, a non-string entry and a pattern that does not compile, each with its message. Chained commands keep the existing rule (`make test-db && curl ...` is still a live run). It is separate from `runner`, which names the one command entry point goal files must use. | `skills/write-goal/scripts/check-pr.py`, `skills/write-goal/scripts/config.py`, `skills/adopt/SKILL.md` |

### Upgrading from 0.14.36

Nothing to change. A repo whose use cases were wrongly accepted with only its own test command's output may list that command in `test_commands` (word-bounded, e.g. `make test-db\b`).

## 0.14.36

Risk levels for goal steps: on goals of this kit or later, each open step of a master plan names its level, `Risk: R0|R1|R2 because <reason>`, and the skills state the levels and the run rules that go with them. Goals on an older kit print what they printed before.

| Change | Where |
| --- | --- |
| `check-goal.py` refuses an open (not ticked) master-plan step with no `Risk:` field, a level other than R0, R1 or R2, or no reason on the same line (a reason starting with another `Field:` does not count); bold and backticks around the field are fine. Ticked steps and goals on a kit before 0.14.36 are not checked. The gate is `RISK_STEPS` in `check-pr.py`. | `skills/write-goal/scripts/check-goal.py`, `skills/write-goal/scripts/check-pr.py` |
| The master template shows the field on each step, and its model line reads: opus or fable only for R2 and design; sonnet builds; haiku for mechanical work. | `skills/write-goal/templates/master.md` |
| write-goal's SKILL.md gains "Risk levels and run rules": R0, R1 and R2 and their evidence (R2 for paths and patterns in the repo's `risk_r2` and `risk_r2_diff`, plus guards, locks, privacy, auth and design); at most 2 review rounds per PR, then the reviewer splits blockers from follow-ups and the orchestrator decides; one lock trip per change; no stacking; opus or fable only for R2 and design; the orchestrator may raise a level; the owner sets any depth. The orchestrate and supervise skills point to it. | `skills/write-goal/SKILL.md`, `skills/orchestrate/SKILL.md`, `skills/supervise/SKILL.md` |

### Upgrading from 0.14.35

A repo with its own copy of the kit copies `check-goal.py`, `check-pr.py`, `templates/master.md` and the three SKILL.md files. Goals started on this kit give each open step a `Risk:` field; goals on an older kit are unchanged.

## 0.14.35

Wording: a plan's landing instead of "rung" (a merge to main, a merge set, or one plan PR), in the skill, the templates, the constitution and `check-goal.py`'s comments and messages; the identifier `RUNGS` is `LANDINGS`. No check changes what it accepts: goal files still say `Lands:` and `landed:`. One message reads differently: a ticked step "names no landing". The word "rung" is banned in some repos' prose, so a repo can now copy the kit unchanged.

| Change | Where |
| --- | --- |
| "rung" becomes "landing" (28 lines) | `skills/write-goal/SKILL.md`, `skills/write-goal/scripts/check-goal.py`, `skills/write-goal/scripts/test_goal_kit.py`, `skills/write-goal/templates/master.md`, `skills/write-goal/templates/progress.md`, `skills/adopt/CONSTITUTION.md` |

### Upgrading from 0.14.34

A repo with its own copy of the kit copies the six files above; nothing in a goal changes.

## 0.14.34

The owner's ask: a level session's finish, merged, live and signal reports wait for a current page.

- `hooks/page_gate.py`, the page gate: a third PreToolUse hook on Bash. In an L2 or L3 session, `progress.py <slug> report
  finish|merged|live|signal ...` is refused while `check-page.py <slug>` fails, with check-page's failure lines and "rebuild
  it with page.py <slug>". `ade send` and every other command pass. Fails open with no slug, no check-page.py, no page
  yet, a 20 s timeout (one deadline for the command; the check runs in its own process group and a timeout kills it, node
  children included) or any error. Read through interpreter flags (`python3 -B progress.py`), `uv run`, `heavy` and
  `./progress.py`, `python3.14t` and `pypy3`; a `cd` it cannot resolve uses the session's folder. Not read: `uv run --with
  x`, a heredoc fed to `bash`, `eval`, `xargs`, `dash -c`, a variable in the kind or the script path. `merged` is gated ahead of time: `progress.py` does not take that kind today. L0, L1 and no level are
  untouched.

### Upgrading from 0.14.33

Run `claude plugin marketplace update loopkit && claude plugin update loopkit@loopkit`, then `/reload-plugins`.
`hooks/hooks.json` gains a third PreToolUse hook on Bash. Nothing to configure.

## 0.14.33

Risk levels for PRs: a PR body names its level, `Risk: R0|R1|R2 because <reason>`, and `check-pr.py` holds it to that level's evidence. A small change outside a repo's risky paths ships with lighter evidence (R0); a change touching them cannot claim a low level.

| Change | Where |
| --- | --- |
| A PR body carries `Risk: R0\|R1\|R2 because <reason>` (bold and backticks around it are fine; one whole-word level; the reason on the same line). A body without it, with another level, with two levels, or with no reason is refused. Step evidence files and `--closed` runs are not checked for it. | `skills/write-goal/scripts/check-pr.py` |
| New optional settings in `.claude/loopkit.json`, checked when the config loads: `risk_r2`, fnmatch globs over the changed paths, and `risk_r2_diff`, regexes matched against every line of each `git diff -W` hunk (header, context and changed lines), so a change carries its whole enclosing function. R0 or R1 touching either is refused, naming the file and the glob, or the file, the line and the regex. | `check-pr.py`, `config.py` |
| R0 above 50 changed lines is refused. Evidence by level: R0 needs no mutation result and one Review line; R1 is as before and accepts `mutation: not-applicable, <why>`; R2 is as before and its Review names opus or fable. | `check-pr.py` |
| The diff is read as bytes (paths from `--name-only -z`, hunks with `--text --no-textconv --ignore-submodules=none`), so quoted, non-ASCII, renamed and binary-treated files are all seen; a diff that cannot be read fails R0 and R1. A PR number uses `refs/remotes/pr/head` when it is at the PR's head, else fetches the head and base itself. | `check-pr.py` |
| The check-pr workflow still checks out the base and first fetches the PR head with the job's read-only token, not persisted, so the check works in private repos; the adopt skill says to copy that step. loopkit's own `risk_r2` covers the checkers, `config.py`, `progress.py`, `hooks/*`, `bin/heavy`, `.github/privacy/*` and `.github/workflows/*`. | `.github/workflows/check-pr.yml`, `skills/adopt/SKILL.md`, `.claude/loopkit.json` |

### Upgrading from 0.14.32

Every PR body needs a `Risk:` line (the PR template shows one to replace). A repo with its own copy of the kit copies `check-pr.py` and `config.py`; a private repo also copies the fetch step from `.github/workflows/check-pr.yml`. Optionally list risky paths in `risk_r2` and code patterns in `risk_r2_diff`.

## 0.14.32

The owner's ask: the main thread of an L2 or L3 session writes no code; a sonnet or haiku subagent does.

- `hooks/code_edit_guard.py`, a PreToolUse hook on Edit, Write, MultiEdit and NotebookEdit (Python 3.10+, stdlib only,
  reusing `hooks/level.py`). In an L2 or L3 session's main thread (no `agent_id` in the input) a write to a file in a git
  working tree (and the rest of `.git/`) is refused with a reason that says to dispatch a sonnet subagent (haiku when
  mechanical). Allowed, by the path relative to the repo top: `<plans_dir>/`, `docs/superpowers/plans/`,
  `.claude/loopkit/`, the pages folder (`LOOPKIT_PAGES`, else `<git-common-dir>/loopkit/pages`) and any path in no git
  tree. Subagents (and in-process teammates: both carry `agent_id`), L0, L1 and sessions with no level are
  untouched. A slow or broken git, or any internal error, allows the write (one line on stderr). The hook writes no `.pyc`.

### Upgrading from 0.14.31

Run `claude plugin marketplace update loopkit && claude plugin update loopkit@loopkit`, then `/reload-plugins`;
`hooks/hooks.json` gains a PreToolUse hook on Edit, Write, MultiEdit and NotebookEdit. Nothing to configure. In an L2 or
L3 session the main thread now dispatches a sonnet subagent (haiku when mechanical) for any code edit; plan, progress,
evidence and page files, subagents, L0 and L1 are unchanged.

## 0.14.31

The owner's ask: a level session does not write to the issue tracker itself; the L0 does.

- `hooks/linear_guard.py`, a PreToolUse hook on Linear MCP tools (matcher `mcp__.*[Ll][Ii][Nn][Ee][Aa][Rr].*`; Python
  3.10+, stdlib only). In an L1, L2 or L3 session, main thread and subagents, every Linear tool is refused unless it is a
  read: the first word of the part after the last `__` is `get`, `list`, `search`, `whoami` or `extract`. The refusal says where to send the change (`ade send chief-of-staff "linear: ..."`). L0 and no level
  pass. Linear writes through Bash or another connector are not seen. Any internal error allows
  the call (one line on stderr). Tests: `tests/test_linear_guard.py`, in CI's kit-tests list.

### Upgrading from 0.14.30

Run `claude plugin marketplace update loopkit && claude plugin update loopkit@loopkit`, then `/reload-plugins`;
`hooks/hooks.json` gains a PreToolUse hook on Linear MCP tools. Nothing to configure. A level session (L1 to L3) that
changed something in Linear now sends the change to the L0 (`ade send chief-of-staff "linear: ..."`); reading is unchanged.

## 0.14.30

The owner's ask: a session never force-pushes, and a level session never changes a file through the shell.

- `hooks/shell_guard.py`, a second PreToolUse hook on Bash (Python 3.10+, stdlib only, reading commands with the heavy
  guard's reader). Force-push, in every session and subagent: `git push` with `--force`, `-f` (also in `-fu`),
  `--force-with-lease[=..]`, `--force-if-includes`, `--mirror` (or an abbreviation, `--mir`) or a `+refspec` is refused
  with "never force-push without Yana: push a new branch instead, or ask". Shell writes, in a level session only:
  `sed -i`, `perl -i`, a `>` or `>>` into a file, `tee FILE`, and `python -c` (also `-Bc`) or `node -e` code that writes
  a file are refused (`/dev/null`, `/dev/stderr`, `/dev/stdout`, `/dev/tty`, `/dev/fd/N`, fd dups, arithmetic such as
  `(( n > 0 ))`, quoted text, heredoc bodies and a program's own `-o` file pass). With no level, shell writes are
  allowed. When both hit, the force-push reason is given. Any internal error allows the command. A command wrapped in
  `heavy <who>` or `loopkit heavy <who>` is read as the command it wraps. A heredoc fed to python or node is scanned with
  that language's write patterns; one fed to bash, sh or zsh is read as commands. The hook writes no `.pyc`.
- Pattern kills, in every session and subagent: `pkill` and `killall` (through wrappers, `bash -c`, `heavy`, a full
  path) are refused with "kill your own pids only (kill <pid>); a pattern kill can stop other sessions' work". `kill`
  targets are not checked yet; `kill 123` and quoted text pass.
- `hooks/heavy_guard.py`: the shared reader's `strip` and `walk` take `into_heavy` (default off, so the heavy guard reads
  exactly what it did); the shell guard passes it on.
- `hooks/level.py`: the level from `LOOPKIT_LEVEL` with `LOOPKIT_SESSION` (and `LOOPKIT_PARENT`), and, only when
  `LOOPKIT_LEVEL` is unset, from the header of the goal's master plan (`Level: L3. Parent: <session>.`), found by the
  `state/<slug>` branch or by `LOOPKIT_SESSION`.
- `tests/test_shell_guard.py` and `tests/test_level.py`, both in CI.

### Upgrading from 0.14.29

Update the plugin and restart the session; `hooks/hooks.json` gains the second Bash hook. Nothing to configure.
A session that force-pushes on purpose now pushes a new branch, or asks the owner to run it. A level session that
wrote files through the shell (`cat > f`, `sed -i`) uses the Edit and Write tools; a test report or build output
written by the program itself is unaffected.

## 0.14.29

Three `check-goal.py` fixes. (1) One ETA per plan: from the plan-ETA kit (0.14.26), a second `- Plan <N> ETA:` line for the same plan, or two `ETA:` times on one plan line, fails (`Plan N has <k> ETA lines under ## What is left: keep one.`); before, only the first line was read, so a second one in UTC or in the past passed. Two `ETA:` times on the Tracking line fail the same way from 0.14.26 (`the Tracking line has <k> ETAs: keep one.`); a kit below 0.14.26 gets no new failure. (2) The ETA may sit anywhere on the Tracking line after the URL, and on a plan line, with a word before `ETA:` and text after the zone (`Goal ETA: 2026-12-17 14:00 EST, then the review`); before, it had to end the line. This is a false-red fix on every kit: it only removes wrong failures, and the UTC and before-Now checks read it as before. (3) A `Tracking:` line below the first section fails with `the Tracking line is under ## <section>: move it above the first section` instead of "no tracking page", on every kit: the same failure count, clearer text.

### Upgrading from 0.14.28

Copy `skills/write-goal/scripts/check-goal.py`.

## 0.14.28

The kit's own tests start far fewer processes; no check changes what it reports.

| Change | Where |
| --- | --- |
| The tests call `check-goal.py`, `check-pr.py`, `progress.py` and `new-goal.py` in-process through one helper, `run()`, which sets argv and the working directory, captures both streams, turns `SystemExit` into the return code, and always restores argv and the working directory and resets the git-facts cache. `run_cli` keeps a real-process run of each script (`cli_test`), and a case that needs another environment (a time zone) runs as a real process. | `skills/write-goal/scripts/test_goal_kit.py` |
| `check-goal.py` reads its three git facts (top level, branch, whether `.superpowers` is ignored) through `git_fact()`, cached by the resolved working directory and never shared across repos, with `reset_git_facts()`; each is read only when the check needs it, so `check-ignore` runs only when `.superpowers/` exists. A real run is one check per process, so its answers are unchanged. `git_facts_test` and `git_fact_reset_test` cover two repos in one process, a branch switch between calls, and the ignore state. | `skills/write-goal/scripts/check-goal.py`, `skills/write-goal/scripts/test_goal_kit.py` |
| Process starts per test, before and after: C8's 397 to 228, C9's 174 to 106, C3's 166 to 96, the estimates test's 168 to 112, the reports test's 149 to 85, C4's 98 to 64, C1's 47 to 28. Every Python start of a script is gone; the rest are git reads, since the cache is reset after every call. | `skills/write-goal/scripts/test_goal_kit.py` |

### Upgrading from 0.14.27

A repo with its own copy of the kit copies `skills/write-goal/scripts/check-goal.py` and `test_goal_kit.py`. A copy whose tests are in another language can run the scripts in-process its own way; nothing in a goal changes.

## 0.14.27

`bin/heavy` queue order and cleanup fixes (main's CI was red on `test_heavy.py` under Python 3.14).

| Change | Where |
| --- | --- |
| The queue is ordered by start epoch, then by pid as numbers (it compared the whole ticket name as text on an epoch tie, so `E-10010` queued before `E-9990`). | `bin/heavy` |
| Owner line 2 is heavy's own pid and start time, one field `<pid>@<ps -o lstart= without whitespace>`, once its check runs. A dead slot is cleared on the second poll that sees the same line; while the check pid is dead, line 2's heavy pid keeps the slot for at most 30 polls (`HEAVY_HOLD_POLLS`), and only while that pid is alive with the recorded start time, so a waiter cannot clear a slot while its holder cleans up and a reused pid does not hold it. Line 1 and field 2 (the check's pid) are unchanged; `heavy status` shows line 1 (plus ` [cleanup pending]`, below). A one-line owner keeps the two-poll rule. | `bin/heavy`, `README.md`, `tests/test_heavy.py` |
| A holder whose check has ended keeps its slot for at most `HEAVY_HOLD_POLLS` polls (default 30, about 5 minutes at the default 10 s poll), so a stopped (Ctrl-Z) heavy cannot hold it forever. The start time is read with `LC_ALL=C TZ=UTC ps -o lstart=` at both ends, so a holder and a waiter in other time zones or locales compare the same string. `heavy status` appends ` [cleanup pending]` to a slot whose check pid is dead and whose line-2 heavy is alive (it cannot know how many polls a waiter has counted, so it does not say "overdue"). | `bin/heavy`, `README.md` |
| Older copies' and the hand-made script's `status` print a `<pid>@<start>` line under a slot that the new kit holds (they print the whole owner file). A zombie still answers `kill -0` (it does on Linux), so a stopped heavy there may keep its slot while its ended check is an unreaped zombie, until the heavy runs again. | `bin/heavy` |
| The reference copy used by the cross-tool tests sorts its queue the same way. | `tests/fixtures/heavy-reference.sh` |

### Upgrading from 0.14.26

Copy `bin/heavy`. A hand-made copy of the lock script should sort its queue with `sort -t- -k1,1n -k2,2n`.

## 0.14.26

Plan ETAs: besides the goal's ETA on the Tracking line, each open plan carries its own, `- Plan <N> ETA: YYYY-MM-DD HH:MM <zone>`, under `## What is left` in the progress file, in the owner's local time and restated at every state change. A plan is open while a `Plan <N> step` line in `## Steps` is unticked or it has none; a finished plan needs no line. `check-goal.py` refuses an open plan with no ETA, one in UTC, and one before the Now line (in this machine's zone). Goals started on an older kit print what they printed before.

### Upgrading from 0.14.25

Copy `check-goal.py`, `check-pr.py`, `templates/progress.md` and `SKILL.md` (all under `skills/write-goal/`).

## 0.14.25

The `Lands:` check reads a step numbered `1a.`. It read steps with its own pattern and skipped them, while the model and estimate checks read them through `plan_steps()`, so a `1a.` step with no `Lands:` line passed. A goal on an older kit prints what it printed before.

| Change | Where |
| --- | --- |
| From the kit named by `LANDS_1A`, the landing check and the model check read a plan's steps through `plan_steps()`: a `1a.` step (or a `- ` step) with no `Lands:` line or no model fails like a plain one. The steps still end at the first line starting with `**`, so a trailing bold paragraph is not part of the last step. | `check-goal.py`, `check-pr.py`, `test_goal_kit.py` |

### Upgrading from 0.14.24

Copy `skills/write-goal/scripts/check-goal.py` and `check-pr.py`.

## 0.14.24

The privacy checker drops redundant matching paths (the letters-only token prefix, the dash-run joining and the whole-token set); the substring scan already yields the same strings. Behaviour unchanged. A new test pins the scan's length and dash bounds with made-up words.

### Upgrading from 0.14.23

Copy `.github/privacy/check.py`.

## 0.14.23

Pages piece 3: the checker. `check-page.py <slug> [<date>] [--html <file>]` (or `--html <file>` alone) judges a goal's page: it must render and be as current as the progress file. Nothing is published anywhere.

| Change | Where |
| --- | --- |
| `check-page.py` prints `ok` (exit 0) or one line per failure (exit 1). A missing, unreadable, empty or blank HTML fails. Comments are ignored; `data-loopkit="header"`, `"own"` and `"children"` must each be an element attribute; inline JSON and importmap scripts must parse; classic and module scripts are checked with `node --check` (a note on stderr when node is absent, or for another script type). The page's `As of` stamp must be at or after the progress file's Now stamp. With `--html` and no slug only the render check runs. | `check-page.py`, `test_goal_kit.py`, write-goal SKILL.md |
| Each `node --check` has a 10 s limit (a script that does not finish is a failure line); only the first 50 scripts, 1 MB in all, are checked with node, with a note on stderr for the rest. Script bodies are never altered, and the As-of search ignores comments. | `check-page.py` |
| `progress.py` runs `check-page.py` after any stamp when the goal's page file exists, and prints its failures after check-goal's. The stamp stands. | `progress.py` |

### Upgrading from 0.14.22

Copy `skills/write-goal/scripts/check-page.py` and `progress.py`.

## 0.14.22

The page's children section is filled (pages piece 2). A page built without `--session`, or for a session with no children, is unchanged: "No children."

| Change | Where |
| --- | --- |
| `page.py <slug> --session <name>` adds one row to the children section for each goal in `plans_dir` whose master plan header says `Parent: <name>`: slug and title, Level, Now stamp, Now (cut to 160 characters), steps ticked of total, the last Reports line, and the page's file name when `<plans_dir>/<date>-<slug>-page.html` exists. All text is escaped. A child that cannot be read (no progress file, no Now paragraph) gets one row saying so. More than 100 rows are cut; the 200 KB rule still refuses a page that is too big | `page.py`, SKILL.md |

### Upgrading from 0.14.21

Copy `skills/write-goal/scripts/config.py`, `check-goal.py` and `page.py`. Nothing else changes.

## 0.14.21

The close check (levels piece P3). It holds goals on `Kit: 0.14.21` or later; a goal on an earlier Kit prints exactly what it printed before.

| Change | Where |
| --- | --- |
| `check-goal.py` fails a ticked `Plan N step M` whose line names no merge (`merged: #<n>`, or `merged: none: <reason>` for a step that merged nothing), a `merged: none:` with an empty reason, and a `merged: #<n>` with no `live merged: #<n>` or no `signal merged: #<n>` line in `## Reports` (text or `none: <reason>`; an empty reason fails). The `Live:` and `Signal reading:` evidence checks of 0.14.5 are unchanged. New gate `CLOSE` in `check-pr.py`. | `check-goal.py`, `check-pr.py`, `test_goal_kit.py`, orchestrate and supervise SKILL.md |

### Upgrading from 0.14.20

Copy `skills/write-goal/scripts/check-goal.py` and `check-pr.py` (the `CLOSE` gate). A goal moves onto the close check when its master plan's `Kit:` line is raised to `0.14.21`; each ticked step then needs `merged: #<n>` (or `merged: none: <reason>`), and each merge a `progress.py report live` and `report signal` line.

## 0.14.20

The kit's suite now runs in a repo's own copy of the kit (`.claude/skills/write-goal`), where no `CHANGELOG.md`, `.claude-plugin/plugin.json` or `README.md` sits above it: the check that read `CHANGELOG.md` crashed there, and now skips when the file is absent (and still asserts the same when it is present). CI proves it with a `kit-in-a-repo` job that copies `skills/write-goal` into a bare git repo and runs the suite there.

### Upgrading from 0.14.19

Copy `skills/write-goal/scripts/test_goal_kit.py`.

## 0.14.19

The heavy guard failed open on a loaded machine, and refused a bare version flag.

| Change | Where |
| --- | --- |
| The repo of a command's folder is decided from the path first: a `[repo <path>]` section matches a folder equal to `<path>`, under `<path>/`, or under `<path>.worktrees/` (realpaths, `~` expanded). Git is asked only when no section's path decides. Before, `git rev-parse` timed out after 10 s under load, and a listed check such as `make pre-queue` was allowed exactly then. The deny text names the worktree by the nearest folder with a `.git` entry under `<path>.worktrees/`; paths compare without case on macOS | `hooks/heavy_guard.py` |
| Two shapes of a version or help question are allowed, nothing else: `<program> <flag>` (no shell, no path; `--version`, `--help`, `-h`, and `-v` only for `tsc`, `node`, `bun`, `npm`, `npx`, `make`, `yarn`, `pnpm`) and `node\|bun\|bunx\|npx [x] <target> <flag>` with the target's basename one of those (`node /x/node_modules/.bin/tsc -v`). `bash pre-queue -h`, `node q.mjs --help`, `pytest -v` and `tsc -v -p x` still match their list lines | `hooks/heavy_guard.py` |
| New tests: git unable to answer with the check in the repo, its subfolder, `<path>.worktrees/x` and through a symlink (refused), in sibling `<path>2` (allowed), another worktree layout through git, `~` in the list, one real 10 s git timeout, the worktree's name, case on macOS, and the flag both ways | `tests/test_heavy_guard.py` |

### Upgrading

`claude plugin update loopkit@loopkit`, then `/reload-plugins`. No list or setting changes.

## 0.14.18

The land-stack scenario test starts about 20% fewer git processes, so it stays inside its time on a busy machine. No goal or PR check changes, and `land-stack.py` is unchanged.

| Change | Where |
| --- | --- |
| The git the scenario starts (its own helper's, `land-stack.py`'s and the fake gh's) runs with automatic maintenance and gc off, and the test's bare origin does not start upkeep on each push (`receive.autogc=false`). The fake gh reads branch heads from the bare origin with `for-each-ref` instead of `ls-remote`. 1,907 git processes per run before, 1,524 after. | `skills/write-goal/scripts/test_goal_kit.py` |

### Upgrading from 0.14.17

Nothing to copy for goals. A repo whose copy of the kit has its own land-stack test with a fake gh can make the same three changes there.

## 0.14.17

A goal can write its own page (pages piece 1). Nothing changes for a goal that does not run `page.py`; no check reads the page yet.

| Change | Where |
| --- | --- |
| `page.py <slug> [<date>] [--session <name>] [--out <file>]` writes one goal's page as static HTML, with no script, from its master plan and progress file: the title, Level, Parent, `As of <the progress file's Now stamp> UTC` (never the clock) and the Tracking link; then Now, Waiting on, In flight, What is left, Steps with their ticks and `landed:` text, and the Reports lines. All text is HTML-escaped and the page stays under 200 KB. The default path is `<plans_dir>/<date>-<slug>-page.html`. `--session` is accepted and ignored until the children's roll-up; the children section reads "No children." | `page.py`, `templates/page.html`, SKILL.md |
| The page's three sections are elements marked `data-loopkit="header"`, `"own"` and `"children"`. A repo's own `.claude/loopkit/page.html` wins over the kit's template | `templates/page.html` |

### Upgrading from 0.14.16

Copy `skills/write-goal/scripts/page.py` and `skills/write-goal/templates/page.html`. Nothing else changes.

## 0.14.16

`check-pr.py`'s screenshot count was slow on long PR bodies, since 0.14.5. Two causes in `images()`, both fixed. No goal or PR verdict changes: a body counts the same images as before, only faster.

| Change | Where |
| --- | --- |
| A bare https image URL is matched once from each `https://` (the text is split there and the old pattern is matched at each piece's start), instead of from every position: a megabyte of `https://` took minutes and now takes milliseconds | `skills/write-goal/scripts/check-pr.py` |
| `images()` reads the text once: one `IMAGE.finditer` collects each image and the text between images, where the bare-URL scan runs. Before, the bounded image pattern ran twice, which made main's image speed test fail on slow runners | `skills/write-goal/scripts/check-pr.py` |
| The speed test gains `'https://' * 125_000` and `'https://a.png ' * 70_000` (3 s limit unchanged); new asserts keep two URLs joined by a comma counted as two, and `X.jpg:large`, `a.png!thumb`, `a.png;v=1`, `HTTPS://...` counted | `skills/write-goal/scripts/test_goal_kit.py` |

### Upgrading from 0.14.15

A repo with its own copy of the kit (ade, bd, and any copy from 0.14.5 on) copies `skills/write-goal/scripts/check-pr.py`, or ports its `PICTURE_URL`, `HTTPS` and `images()`. Nothing else changes.

## 0.14.15

Report lines (levels piece P2). The report checks hold goals on `Kit: 0.14.15` or later; a goal on an earlier Kit prints exactly what it printed before.

| Change | Where |
| --- | --- |
| The progress file has `## Reports` after `## Owner corrections`: one stamped line per report to the parent (`blocker`, `decision`, `finish`, `live`, `signal`; merge as `merged: #<n>`, or `none: <reason>` on live and signal). `progress.py report <kind> [<n>] [--none "<reason>"] "<text>"` writes it, makes the section if the file has none, and refuses an unknown kind, a missing or non-numeric number, `--none` elsewhere or with a blank reason, and a multi-line text. A Reports stamp over 5 minutes ahead of the clock fails `check-goal.py` (Kit 0.14.15 and later; `report` itself works on any goal). A blank report text is refused. | `progress.md`, `progress.py`, `check-goal.py`, `check-pr.py`, SKILL.md |

### Upgrading from 0.14.14

Nothing to copy. A goal on `Kit: 0.14.15` or later gets the Reports stamp check; to adopt it on a running goal, raise its master plan's `Kit:` line.

## 0.14.14

The kit's examples use neutral issue ids. No goal check changes: goals on any Kit print what they printed under 0.14.13.

| Change | Where |
| --- | --- |
| Example and test issue ids are `ABC-123` (and `ABC-9` where a second is needed); CHANGELOG lines that quoted ticket titles describe the change instead. The ticket pattern is unchanged. | `skills/write-goal/SKILL.md`, `templates/brief.md`, `templates/report.md`, `scripts/check-goal.py`, `scripts/test_goal_kit.py`, `CHANGELOG.md` |

### Upgrading from 0.14.13

Nothing to copy.

## 0.14.13

The privacy gate no longer names what it guards. No goal check changes: goals on any Kit print what they printed under 0.14.12.

| Change | Where |
| --- | --- |
| The pattern file keeps each named word (a company, an internal repo, an issue prefix, a person) only as a SHA-256 hash with a label. The checker hashes each added line's words, their letters-only prefixes, short dash-joined runs and the letter runs inside them, so a word glued to other letters is still refused; an issue prefix counts only with digits after it. Home-path rules stay plain. A line or path over 20,000 characters fails as too long to check, and the job stops after 10 minutes. | `.github/privacy/`, `.github/workflows/privacy.yml`, README |

### Upgrading from 0.14.12

Nothing to copy for goals. A repo that copied the gate copies `.github/privacy/check.py` and writes its own named words into `patterns.txt` as hashes: `python3 -c 'import hashlib,sys;print(hashlib.sha256(sys.argv[1].lower().encode()).hexdigest())' <word>`.

## 0.14.12

The owner's ask: the heavy-check lock with slots, in the kit, so any machine can have it and not only the one with a
hand-made `~/.local/bin/heavy`.

- `bin/heavy`, one short bash file: `heavy <who> <command...>` runs a heavy check (a linter, a type check, a test tier)
  in one of N machine-wide slots, first come first served, and `heavy status` lists the slots and the queue. N is
  `HEAVY_SLOTS`, else the number in `<lock>.slots`, else 2, read again at every poll; a value that is not a whole number
  from 1 to 999 falls through to the next source. Slots, queue tickets, owner lines, stale-holder clearing and the
  command's exit code (128+n on a signal) are those of the hand-made script, so the two share slots and queue.
- Hardening over that script: `<who>` is refused (exit 2) when empty or holding whitespace or control characters; the
  owner line has control characters turned into spaces and trailing whitespace trimmed; release removes a slot only
  while its owner file still holds the run's own line, never one someone took over; a failed owner write releases the
  folder; a non-file entry in the queue is skipped; a signal reaches a waiter at once, not after its sleep.
- The slot is claimed by its owner file, created with noclobber (O_EXCL), not by `mkdir`: `mkdir` from uutils coreutils
  (Ubuntu 26.04) succeeds on an existing folder, so two heavies could both take slot 1. The hand-made script still has
  that race against itself, so a kit run and a hand-made run can still collide on such a machine.
- The check runs in its own process group with heavy's stdin: a piped check reads its pipe (a terminal is not handed
  on: the check reads `/dev/null`, as a background group reading the tty would hang with the slot held), and INT, HUP or
  TERM reaches the check's children too (heavy exits 130, 129 or 143 after they end), so none outlives its slot. A
  waiting heavy ends its poll sleep at once on INT. Once the check runs, the owner line's pid is the check's, so a
  SIGKILL to heavy alone leaves the slot held until the check ends. Because the check's pid dies before its heavy has
  cleaned up, a slot whose pid is gone is cleared only when the same dead owner line is seen on two polls in a row: a
  crashed holder's slot is freed one poll later. The current hand-made script has the same two-poll rule (and releases
  only a slot that names its own pid); older hand-made copies lack it, so beside one a waiter of theirs can still take a
  slot whose kit holder is mid-cleanup. The kit holder's cleanup is not the one that deletes a new claim unless it
  stalls for longer than one poll.
- `tests/test_heavy.py` (CI runs it in the `kit-tests` job): slots, queue order, stale slots and tickets, signals, exit
  codes, the slot-count sources, and first come first served against a copy of the hand-made script
  (`tests/fixtures/heavy-reference.sh`).
- README, "Heavy checks": the commands, the environment and files, how to install it, and the scoped checks-list format
  that the heavy guard (0.14.11) reads.

### Upgrading from 0.14.11

Nothing changes until you install `bin/heavy`. Back up a hand-made copy, then link this one from a clone at a
stable path (README, "Heavy checks": `mkdir -p ~/.local/bin`, `mv ~/.local/bin/heavy ~/.local/bin/heavy.bak`,
`ln -s <clone>/bin/heavy ~/.local/bin/heavy`; not the versioned plugin cache, which breaks at the next update). The
existing `~/.local/bin/heavy` shares the same lock, slots and queue, so both can run during a move. The hand-made script
defaults to 3 slots and this one to 2: on a machine with no `~/.local/state/ark-heavy.lock.slots` file, installing this
one drops the cap to 2, and during a move the two tools count slots differently. Write the number you want into that
file (for example `echo 3 > ~/.local/state/ark-heavy.lock.slots`) so both agree and every waiter follows it at once.

## 0.14.11

The heavy guard: a second hook in the plugin, beside the duplicate-skill guard (PreToolUse `Bash`). It refuses a command that starts with a line of the machine's heavy-check list (`<HEAVY_LOCK>.checks`) in that repo or its worktrees unless it runs under `heavy <who> ...`, and, in every repo, a full-history `gitleaks detect` / `gitleaks git` (no `--log-opts`, `--staged`, `--pre-commit`, `--no-git`). It treats every session and subagent alike and never reads `LOOPKIT_LEVEL`. No goal check changes: goals on any Kit print what they printed under 0.14.7.

| Change | Where |
| --- | --- |
| The guard and its hook wiring. | `hooks/heavy_guard.py`, `hooks/hooks.json` (Bash entry added) |
| 45 tests, run by CI's `kit-tests`. | `tests/test_heavy_guard.py`, `.github/workflows/ci.yml` |
| "Hooks" section: the heavy guard as a subsection. | `README.md` |

### Upgrading from 0.14.10

Update the loopkit plugin on each machine (`/plugin update loopkit@loopkit`, then restart the session): the hook loads with it. The guard is then on for every session in a repo that the checks list names, and its gitleaks rule is on everywhere, with or without a list. Without a `.checks` file only the gitleaks rule applies. To get past a refusal, run the command as `heavy <who> <command>`.

## 0.14.10

A master plan names its level and parent. A goal finishes on its own kit's rules, so the check below holds goals whose master
plan says `Kit: 0.14.10` or later (the gate is `LEVELS` in `check-pr.py`); an earlier goal prints exactly what it printed before.

| Change | Where |
| --- | --- |
| The master plan's header carries `Level: L3. Parent: <session>.` on its own line. L0 and L1 report to the owner (an L1's parent stays L0); L3 to its L2, or to the L1 in a repo with no L2; only L0 has no parent (`Parent: none (L0 reports to the owner)`). | `master.md`, SKILL.md |
| `new-goal.py --level L0\|L1\|L2\|L3` (default L3) and `--parent <session>`: required unless L0, refused with L0. | `new-goal.py` |
| `check-goal.py` fails a master plan with no level, an L1 to L3 with no parent (or `none`), a parent that is not one session name, and an L0 that names a parent. | `check-goal.py` |
| gitleaks scans the branch only (`--log-opts origin/main..HEAD`, or the PR diff), never full history; in a repo with a heavy lock, only under heavy: a bare full-history `gitleaks detect` ran at 1340% CPU and pushed the machine's load to 89. | SKILL.md (Security), `subagents.md` |
| Upgrade: `new-goal.py` now needs `--parent <session>` for every goal below L0 (`--level L0` takes none), because a new goal's master plan names its parent. | `new-goal.py`, `adopt/SKILL.md` |

### Upgrading from 0.14.9

Copy `check-goal.py`, `check-pr.py`, `config.py`, `new-goal.py`, `templates/master.md`, `write-goal/SKILL.md`, `write-goal/subagents.md`, the `orchestrate` and `supervise` skills and the README. `new-goal.py` now needs `--parent <session>` for every goal below L0. A goal moves onto the level checks by saying `Kit: 0.14.10`.

## 0.14.9

A privacy gate for this public repo. No goal check changes: goals on any Kit print what they printed under 0.14.7.

| Change | Where |
| --- | --- |
| A CI job fails a pull request that adds a line with a home path, an internal project or company name, an internal issue id, or a person's handle (the repo's own name and the plugin's author excepted). Only added lines count. It runs the base branch's checker, so a pull request cannot loosen the gate that judges it; on the gate's own first pull request it skips with a notice. | `.github/privacy/`, `.github/workflows/privacy.yml`, README |

### Upgrading from 0.14.8

Nothing to copy for goals. A repo that wants the same gate copies `.github/privacy/` and `.github/workflows/privacy.yml` and edits `patterns.txt` to its own names.

## 0.14.8

Repo skills win: a hook in the plugin (until now skills only). In a repo that has its own `.claude/skills/<name>/SKILL.md`, the plugin's `loopkit:<name>` is refused, as a Skill call and as a typed `/loopkit:<name>`, and the message names the repo's own `<name>` to use. Outside such a repo nothing changes. It treats every session and subagent alike and never reads `LOOPKIT_LEVEL`. No check change.

| Change | Where |
| --- | --- |
| The guard and its hook wiring (PreToolUse `Skill`, UserPromptSubmit). | `hooks/skill_guard.py`, `hooks/hooks.json` (new) |
| The `repoSkillsWin` option, default on. | `.claude-plugin/plugin.json` |
| 28 tests, run by CI's `kit-tests`. | `tests/test_skill_guard.py`, `.github/workflows/ci.yml` |
| "Hooks" section. | `README.md` |

### Upgrading

Update the loopkit plugin on each machine (`/plugin update loopkit@loopkit`, then restart the session): the hook loads with it, on by default. A repo that copied a loopkit skill into its own `.claude/skills/` now gets its copy; to keep running `loopkit:<name>` there, set the plugin option `repoSkillsWin` to false, or start the session with `LOOPKIT_REPO_SKILLS_WIN=0`.

## 0.14.7

The agent levels on the 0.14 kit, as skills. No check changes: goals on any Kit print what they printed under 0.14.6.

| Change | Where |
| --- | --- |
| The level table: L0 chief of staff reports to the owner; L1 chief of agents reports to L0; L2 project orchestrator (one per repo) reports to L1; L3 goal session reports to its L2, or to the L1 in a repo with no L2. Only L0 reports to the owner directly. | `skills/orchestrate`, `skills/supervise`, README |
| `orchestrate` (L2): dispatch goals with write-goal, watch their progress files, take their reports, clean up after each merge. | `skills/orchestrate/SKILL.md` (new) |
| `supervise` (L1): read every L2's and L3's progress file on its own schedule, route the owner's rulings, report to L0. | `skills/supervise/SKILL.md` (new) |

### Upgrading from 0.14.6

Copy `skills/orchestrate/`, `skills/supervise/` and `skills/write-goal/SKILL.md`; `config.py` and `plugin.json` carry the version. Nothing else changes.

## 0.14.6

Pieces of at most 4 hours, shipped as they finish. A goal finishes on its own kit's rules, so every check below holds goals
whose master plan says `Kit: 0.14.6` or later; a goal on `Kit: 0.14.5` or older prints exactly what it printed before. The
owner, 2026-12-16: "for loopkit - I need each task to be shippable in pieces with a MAXIMUM! size of 4h! if we cannot deliver
something in 4h it is too big!", "always keep shipping!", "ideal size is 1h or less!", "the item should not take more than
1-2d to build total", "anything larger will need to be split into smaller deliverable pieces", "similar to epic (days to
weeks) -> task (days) -> subtask (hours)", "for linear it is top level item -> subitem -> checklist".

| Change | Where |
| --- | --- |
| Three levels: epic (a master plan, no cap) -> task (one `## Plan N:`, at most 16h) -> subtask (one step, 1h or less ideally, 4h at most). 16h is two 8-hour days: the kit defined no day before, so this release does. In the tracker: epic = top-level issue, task = sub-issue, subtasks = its checklist. | SKILL.md (Size), `analysis-synthesis` |
| Each plan step carries `Estimate: 1h` (`1.5h`, `2h 30m`, `90m`); none fails, over 4h fails, over 1h warns. | `check-goal.py`, `master.md` |
| A plan whose steps' estimates total over 16h fails; the master plan as a whole has no cap. | `check-goal.py` |
| Once a step's work is merged, its worktree is removed with `ade rm` (`git worktree remove` without ade), never forced; a finished subagent's too. Kept: the session's own, the state branch's, open PRs' and live work's. The owner: "are you closing/removing all these completed sessions? I still see plenty of pending". | SKILL.md (step 11), `subagents.md` |
| A step whose evidence passes `check-pr.py` but is not ticked is finished: `check-goal.py` prints `next: ship Plan N step M ...` first (`progress.py` reprints it); two finished and unshipped fail, and so does the last one left. | `check-goal.py`, `progress.py` |
| The kit repo's own lessons file, with this lesson. | `.claude/loopkit/lessons.md` |
| Main back to green: the "names the kit's user" test skips commit authors that are not people (one lowercase word, `[bot]`); `.gitleaksignore` for the fake test token in commit `8462bb1`. | `test_goal_kit.py`, `.gitleaksignore` |

From 0.14.6, main and release/0.14 point at the same commit at each release: the release PR merges to main, then release/0.14 is fast-forwarded to that merge commit.

### Upgrading from 0.14.5

**1. Copy these files:** `skills/write-goal/scripts/` `check-goal.py`, `check-pr.py`, `config.py`, `progress.py`, `test_goal_kit.py`;
`skills/write-goal/templates/master.md`; `skills/write-goal/SKILL.md`; `skills/write-goal/subagents.md`; `skills/analysis-synthesis/SKILL.md`;
`.claude-plugin/plugin.json` (only loopkit itself). A repo that keeps its own adapted copies merges these changes into them.

**2. The estimate format:** `Estimate: <time>` on each plan step, next to `Model:` and `Lands:`: `45m`, `1h`, `1.5h`, `2h 30m` or
`90m`. Only the first `Estimate:` on a step counts. 16h a plan is two 8-hour days.

**3. A goal moves onto these rules by saying `Kit: 0.14.6`** in its master plan. Until then it keeps its 0.14.5 rules.

**4. Check after copying:** `python3 skills/write-goal/scripts/test_goal_kit.py` ends "goal kit ok"; `check-goal.py <slug>` on a
goal still on `Kit: 0.14.5` gives the verdict it gave before.

## 0.14.5

The owner's feedback on how work lands (the delivery ladder). A goal finishes on its own kit's
rules, so every check below holds goals whose master plan says `Kit: 0.14.5` or later; a goal on an earlier kit may carry
the old "stacked PRs" needle in its goal text. The owner: "a lot of small merge commits when possible, then fall back to
merge sets in GitHub, and if that is not possible, then one big PR", and "okay, each merge follows loopkit? evidence,
proof of work, go live, signal verification etc?".

| Change | Where |
| --- | --- |
| The delivery ladder replaces "stacked PRs, one per plan": each step lands as the smallest unit main can hold, its own PR to main (rung 1, the default), else a merge set landed together (rung 2), else one plan PR (rung 3), and rungs 2 and 3 carry their reason. `land-stack.py` still lands rung 2 and 3 stacks. | SKILL.md, the goal and master templates, constitution §VII.7, adopt |
| C1: the goal text carries "ladder" (a goal on an earlier kit may carry "stacked PRs" instead). | `check-goal.py` |
| C2: every master plan step carries `Lands: main`, `Lands: set <name>: <reason>` or `Lands: plan PR: <reason>`; none, or a set or plan PR with no reason, fails. | `check-goal.py`, `master.md` |
| C3: a ticked step names `landed: main\|set <name>\|plan PR`; one missing, one above the plan's rung, and one that differs with no `Ruling: ... Plan N step M` line fail. A step only moves down the ladder, by a ruling. | `check-goal.py`, `progress.md` |
| C4: a step closes only with its deployed sha and its signal read over its window. `check-pr.py --closed` wants `Live: <7 to 40 hex>` and `Signal reading: <text with a number>` (or `not-applicable: <why>`, printed as a note so a reviewer sees it); bold, backticks and letter case around either line are fine; `check-goal.py` runs it on every ticked step's evidence file. A step waiting on its signal does not hold the next step. | `check-pr.py`, `check-goal.py` |
| C5: a command line chaining a runner with a non-runner (`make test && curl ...`, `pytest; ./bin/x`, `pytest \| tee out`) is a live run; only a line whose every segment is a runner is a test run. Plumbing (`cd`, `export`, `source`, `.`, `VAR=value`, `tee`, `tail`, `head`, `grep`, `cat`, `sort`, `wc`, `sed`, `true`, `echo`; never one holding `$(`, `<(` or a backtick) does not count as a program: `cd api && pytest` and `pytest \| tail -3` are test runs. | `check-pr.py` |
| C6: a fenced block with no `$ ` line starts with a runner (`pytest -q`, then `3 passed`) is a test run; a runner's name elsewhere in the line is not. | `check-pr.py` |
| C7: a markdown link or a bare https URL ending in .png, .jpg, .jpeg, .gif or .webp counts as a screenshot. | `check-pr.py` |
| C8: code-writing steps run on sonnet, or haiku for mechanical work; opus or fable only for orchestration, design, diagnosis and review. A build step failing twice goes back to its design, then is rebuilt on sonnet, never up to opus. `check-goal.py` fails a step on opus or fable unless its title (its words before the first colon or period, after fresh-context, whole-*, final, ux or security) starts with design, review, diagnose or orchestrate and the whole step before its `Model:` names no second build verb (after a comma, semicolon, colon, period, "and" or "then"; or "<word> fixes"); the same rule as loopkit main's `src/core/plan.ts` (48bc006, "plan --check reads the whole step"). The goal templates keep their three rules (a late people choice is a ruling under Waiting on, a ticked step is never redone, the state branch is never main or a plan branch). The goal's length advice is 3,800 characters (/goal refuses over 4,000). The owner: "can we make sure we don't use opus models for actual buildin". | `check-goal.py`, `models.md`, SKILL.md, goal templates |
| C9: a repo with a `tracker` setting gets an `Issue: <ID-123> <title>` line (`#42` for GitHub Issues) in each master plan, and `check-goal.py` fails one without it. A goal tracks one parent issue, files sub-issues of a named parent, puts follow-ups into the plan first, labels issues worked this week, takes work on the repo's own tooling and process to the maintenance track, and writes to the tracker through the hand-off the repo names. New setting `tracker` (`parents`, `week_label`, `handoff`, `maintenance_track`), asked by `adopt`. | `config.py`, `master.md`, `brief.md`, SKILL.md, constitution §VII.8 |
| C10: every goal session and every subagent the kit starts changes files only with the Read, Edit and Write tools (no `sed -i`, python or node file writes, heredocs, `>`, `>>` or `tee` into files); Bash runs programs only, and a program's own output file (a test report, a build artifact) is fine. The owner: "ensure to make all agents use edit/write/read tools as opposed to shell scripting where applicable", "this is SOP! not a one off ask". `check-goal.py` fails a goal without "Read, Edit and Write". Sessions the kit starts say they run with `--dangerously-skip-permissions` (the `ADE_AGENT` setting). | `check-goal.py`, `goal-pr.md`, `goal-production.md`, `brief.md`, `subagents.md`, SKILL.md, CONSTITUTION.md |
| Fresh-review fixes: C8 reads a plan's steps as loopkit main does (`1a.` and `- ` lines are steps, continuation lines join, only a heading or a bold label without a colon ends Steps); the goal templates point to write-goal's The tracker instead of repeating it, so a goal filled at 80 characters a blank (100 for the spec and Granted) stays within 4,000; goal-production keeps "from every source named"; the Issue line is `Issue: ABC-12: <title>` in the template, SKILL.md and C9's message; the scripts pass `maxsplit` as a keyword (a DeprecationWarning on Python 3.13). | `check-goal.py`, goal templates, `master.md`, SKILL.md |
| Load rule: no session or subagent starts a synthetic CPU burner or load generator; a timing or flaky reproduction runs as one job, under the repo's heavy-check lock if it has one, and the pressure comes from shrinking the budget inside the test. | `brief.md`, `subagents.md`, SKILL.md |
| UX review: a product notice is at most two short sentences, the risk first in plain words, then the one action, no internal terms; detail goes behind a "Why?" link or into the docs. The owner: "extremely verbos and unreadable". | SKILL.md |
| Review and run rules: sequence steps 6 to 8 start together on one head with one fix batch (a risky path keeps correctness before quality); a second finding of one class changes the check, a third open round sends the step back to planning; a worker silent 10 minutes (no commit, no file change, no process) is replaced; a red on main is fixed first as its own PR ahead of the run's steps; a rung 1 step opens its PR to main when its sequence passes, its body its evidence file. | SKILL.md, `subagents.md` |
| Setup publishes the tracking page and fills its link and ETA in step 2, before step 3's check; `brief.md` carries the line that starts the goal. | SKILL.md, `brief.md` |

### Upgrading from 0.14.4

**1. Copy these files** (`git diff --stat d88f692 HEAD -- skills .claude-plugin`, 16 files):
- `skills/write-goal/`: `SKILL.md`, `models.md`, `subagents.md`; `scripts/` `check-goal.py`, `check-pr.py`, `config.py`, `new-goal.py`, `test_goal_kit.py`; `templates/` `brief.md`, `goal-pr.md`, `goal-production.md`, `master.md`, `progress.md`.
- `skills/adopt/`: `CONSTITUTION.md`, `SKILL.md`.
- `.claude-plugin/plugin.json`: only loopkit itself.

A repo that keeps its own adapted copies (its goal template at `.claude/loopkit/goal.md`, its own SKILL.md limits) merges these changes into them; it does not overwrite them.

**2. Your goal template must take two rule lines**, or `check-goal.py` fails "goal lost a rule". Take these sentences from `templates/goal-pr.md` (and `goal-production.md`), word for word:
- the ladder: "the delivery ladder: each step lands as the smallest unit main can hold (its own PR to main, else a merge set, else one plan PR), as its Lands line says, only ever down, by a ruling."
- the file-edit rule: "Files change only with the Read, Edit and Write tools, in every session and subagent (§VI.11)."

`check-goal.py` looks for the words `ladder` (any case) and `Read, Edit and Write` in the goal text. Checked on a scaffolded goal with both sentences removed: on `Kit: 0.14.4` only "ladder" is missing, and a goal that still says "stacked PRs" passes, so a 0.14.4 goal is not hurt; with neither "ladder" nor "stacked PRs" it fails, so add one. `Read, Edit and Write` is not checked on 0.14.4. On `Kit: 0.14.5` both fail, and "stacked PRs" no longer stands in for "ladder". Fix: paste the two sentences into the repo's goal template (and into goals already on 0.14.5).

**3. Settings (optional).** `.claude/loopkit.json` may carry `tracker`: `{"parents": {"<kind>": "<issue id>"}, "week_label": "...", "handoff": "<how a tracker write is made>", "maintenance_track": "...", "maintenance_parent": "..."}`. Every key is optional, the values are strings, any other key is refused. Only a repo that sets `tracker` needs an `Issue: ABC-12: <title>` line in each master plan (C9); a repo without it is unchanged.

**4. Checks to run after copying:**
- `python3 skills/write-goal/scripts/test_goal_kit.py` (works in a copy without `.claude-plugin`); it ends "goal kit ok".
- `check-goal.py <slug>` on each running goal: the same verdict as before for a goal on `Kit: 0.14.4`.
- `check-pr.py <body file>` on a recent PR body.
- `check-pr.py <evidence file> --closed` on a merged step's evidence file.

**5. What changes for a session** (a goal whose master plan says `Kit: 0.14.5` or later):
- each plan step carries a `Lands:` line (`main`, `set <name>: <reason>` or `plan PR: <reason>`); each ticked step carries `landed:`.
- a step closes with `Live: <sha>` and `Signal reading:` lines.
- opus or fable only for design, review, diagnosis and orchestration steps; the orchestrating session writes no code.
- files change only with the Read, Edit and Write tools; no load generators.
- a product notice is at most two short sentences.

A goal pinned to `Kit: 0.14.4` keeps its 0.14.4 rules until it bumps Kit.

## 0.14.4

The owner's feedback on two goals running on 0.14.3 (every goal publishes a tracking page with
its evidence). A goal finishes on its own kit's rules, so the checks below hold goals whose master plan says
`Kit: 0.14.4` or later, except two: the tracking line with its ETA, which every goal carries, and the live-proof
check on a PR, which holds every PR.

- Every goal publishes a tracking page: a claude-artifacts page, private to its owner, published before the run's first
  push and republished at every push of the progress file. Its link and the run's ETA are the progress template's
  first line, `Tracking: <link> ETA: 2026-12-17 14:00 EST`: the ETA from measured durations, in the owner's local
  time with its zone as `date +%Z` prints it (a name or an offset, `-03`), never UTC (GMT only from a machine on GMT).
  `check-goal.py` fails a progress file with no such line, an ETA in UTC, or one earlier than the Now line. The page shows the ETA and each open plan's, Now, each plan and step
  with its state, every PR with its CI and merge state, the gates with baseline and last reading, Waiting on, the
  rulings, and each step's and PR's evidence on the page. The run ends with one self-contained evidence report page.
  A stopgap on the 0.14 line until a repo takes 0.15's `loopkit report --html`. The owner: "how come there is not
  tracking artifact in either of these sessions?", "it should be there!", "a tracking page also include ETA!!!!",
  "ETA is in the local time!!!".
- A use case is proven on a running stack: the curl request and its response, the CLI command and its console output,
  UI screenshots at an https URL. Tests are Assurance only; `check-pr.py` fails a step or PR whose use case is shown
  only by test-runner output (a runner's command, or with no command, what runners print), and a "Supports UC" section
  never stands in for one. The owner: "did you actually asked for evidence?" and "it is only tests; I don't see
  anything that proves that it actually worked: screenshots, console output, etc".
- `templates/brief.md`, the brief a supervisor sends to start a goal session, asks for both, carries the owner's
  grants with their commands, and is sent as the session's first argument. A long `/goal` typed into a running
  session lands as pasted text and never arms: start it as the first argument, or as a short pointer goal carrying
  its `Done means:` line, then read for "Goal set".
- An owner's answer relayed to a run carries their quoted words and the option they picked, nothing that narrows it.
  An orchestrator glossed "tenant secrets!" as one operator tenant's; the owner: "wait, not system tenant! we need per
  tenant!".
- `check-pr.py <PR> --ready`, run before a PR is marked ready or put to review, fails while the PR conflicts with its
  base or a reviewer's change request is open at its head.
- A step a run refuses or cannot take goes to the owner under Waiting on as a command they can run, never to another
  session.
- A merge grant names its command in the owner's words (`gh pr merge --squash --admin` once its pre-merge checks
  pass, RFCs included, when that is their word); `check-goal.py` fails a Granted or Authority clause that grants
  merging with no command. A run on 0.14.3 refused the owner's standing admin-merge because the goal named only the
  merge train.
- `templates/report.md`, the shape of every report to the owner: two or three lines of summary, then Waiting on,
  Blocked, In flight and Idle holders. Each decision says what it is and where it came from, the run's recommendation,
  and what happens until the owner answers; one already answered in the session, mail or Slack is never asked again.
  The progress template's Waiting on says the same.
- A ticket id carries its title at its first mention in each goal file's prose (`ABC-123 "title"`; code, output and
  links are not read, and a link's slug titles it), and evidence files carry no em-dash; `check-goal.py` fails both.
- No file grows forever: past 80 KB `check-goal.py` fails the progress file and the lessons file (it warned before);
  history goes to a dated summary beside them.
- `progress.py` ends each stamp by naming the tracking page to republish.
- Only a transcript's user messages are the owner's words: text drawn dim in a session's prompt box is Claude Code's
  suggestion, never the owner's instruction (`owner-reader.md`, The watch).
- A repo keeps no `/ship` command or skill of its own. The built-in `/ship` opens a PR and watches it, `/steward`
  watches one; `adopt` writes into `CLAUDE.md`, which both read, how a PR is opened here (its evidence body, checked
  by `check-pr.py` before and after `gh pr create`) and what to watch after a merge, by name. A project `/ship` shadowed the built-in, and its
  copy of the PR rules was ported by hand at every release. The owner: "incorporate '/ship' from anthropic for
  loopkit as needed and remove our custom 'ship' skill".

## 0.14.3

The minors 0.14.0's review left open:

- `owner-reader.md` is read before each dispatch, as `subagents.md` is (`SKILL.md`, While it runs).
- Work held on an ask moves from In flight to "What is left", naming the ask, so held work alone keeps no watch due.
- The watch reads each in-flight transcript's entries stamped after the last `Watched:` time, never a whole one.
- The progress template lists `watch` among the stamp verbs.
- `optimize` names the principle its checks are cases of.
- `optimize` never installs evo for the user or the project. `evo install claude-code` put evo's plugin, with hooks
  on every prompt, tool call and stop, into every session of the user. Now only the CLI is installed, and the run's
  session alone loads the plugin, from a git-ignored clone in its worktree (`claude --plugin-dir`). The owner: "make
  sure evo doesn't install global or project level hooks - only for agents that need it!"

## 0.14.2

- A goal finishes on the rules of the kit it started with, wherever the checker runs. `new-goal.py` writes
  `Kit: <version>` into each master plan; `check-goal.py` and `check-pr.py` (a step's file, through `--master` or the
  master plan beside its evidence folder) ask for the Owner read and the watch only when that line says 0.14 or later.
  A master plan with no `Kit:` line is a goal started before 0.14: `check-goal.py` warns that those two are not
  checked. Before, a goal started on 0.13 failed every finished step the moment it ran a 0.14 checker, for instance
  after merging main into a plan branch.

## 0.14.1

- `write-goal/owner-reader.md` said a missing watch counted its age from the run's first Log entry; since 0.14.0's
  review, the first dispatch stamps the watch and work in flight with no stamp fails at once. The text now says so.
  `SKILL.md` lists `watch` among the stamp verbs. Found while porting 0.14.0 into the repos that use the kit.

## 0.14.0

The run judges its work as the owner would, before the owner has to. One optimize run and its follow-on goal showed
why: every measure was met and not the goal behind it (a score up while flows stayed unusable, walks passing on data
fixed by hand), and about half the catches came from a reader outside the run, relayed by the owner.

- `write-goal` states its principle first: done means the work's user can do it in the product, unaided, and the owner
  would accept it.
- The owner's reader (`write-goal/owner-reader.md`): a fresh context carrying the intent, the Asks and every
  correction the owner gave, asked one question, what would the owner object to here. It reads the plan, each
  dispatch, each task (step 8 of the sequence), each PR and each message claiming done. An object goes back as work;
  an ask holds only the work that depends on it. `check-pr.py` fails a step's evidence file without its
  `Owner read, by a fresh <model> context:` line.
- The watch: a fresh pass at least every 30 minutes while work is in flight, over the progress diff and the tails of
  the running transcripts. `progress.py <slug> watch` stamps it, first with the first dispatch; while work is in flight, `check-goal.py`
  fails a watch over 45 minutes old, or none.
- The walker (`write-goal/agents/walker.md`): a browser and nothing else, so no walk fixes data by hand. Each flow
  reports `works unpatched` or `blocked at <step>`. The UX review gains where a click lands, hidden or off-screen
  controls, validation that does not say what to fix, and click counts.
- Main's tests are not changed to make a branch pass; a test failing on main, or a live fault found there, goes to the
  owner as its own PR off main.
- A correction reaches the run the turn it is given: every later dispatch carries the Owner corrections rows, and a
  live run takes its own owner's correction mid-run (`rollout.md`, rule 8). The lessons file is a setting, `lessons`,
  and `check-goal.py` treats it as a kit file, so a lesson left only on a run's branch fails.
- `optimize`: a usability check observes the running product, never its source, and usability steps and outcome
  checks weigh half each by default.
- Smaller: an "eta?" is answered with a time and what moved it; a process is stopped by its pid or folder, never by a
  pattern of its command.

Upgrading from 0.13: set `lessons` when the repo's lessons file is not `.claude/loopkit/lessons.md`; copy
`write-goal/agents/walker.md` to `.claude/agents/walker.md`, naming the repo's browser tools. A goal started on 0.13
keeps its kit (its step files have no Owner read line), so upgrade between goals.

## 0.13.5

Seven owner corrections from one optimize run and its follow-on goal, where the run answered each in the moment and
wrote down none:

- `write-goal`: a correction from the owner is a row of Owner corrections the turn it is given, and the retro reads
  every owner message of the run against the table. Each PR reaches the owner as its own message, with its link, when
  it opens and before any merge the run makes: a PR under the owner's own login notifies nobody. To the owner,
  "merged" means into main; a task combined into its plan branch is "in the plan branch".
- `write-goal/subagents.md`: which subagents are running is read from the harness's list and their shells, never from
  memory; none is left held open by a shell at the close.
- `intent`: each grant quotes the originator's words and when; a grant with no words was not given.
- `optimize`: when people use the result through screens, a case's checks read what a person can do there (reach it,
  pick each choice, open a row, save), and the landing reports usable `k` of `n` beside the score. A score had risen
  from 0.18 to 0.43 while two of six flows could be finished. A walkthrough shows the finished result first, then the
  steps that failed. A held-out case is spent once a later goal studies its build; the next check needs fresh cases.

## 0.13.4

- `progress.py` reports a `check-goal.py` that stopped before judging the goal (a usage error, a crash) as a failure,
  with its last line. 0.13.3 printed `check-goal: ok` for it.

## 0.13.3

- `progress.py` runs `check-goal.py` after every stamp and prints each failure, so a state change shows what lags: a
  live view not updated since the Now line, a progress file to archive, a ticked step with no evidence. The stamp
  stands either way; the run fixes a failure before its next step or puts it under Waiting on. A run that checked
  only when a task merged left its live view nine hours behind through a loop and a landing.

## 0.13.2

- `write-goal`'s subagent rules move to `subagents.md`, with what every prompt carries, and gain three lessons from an
  optimize run whose subagents stalled silently for 43 and 85 minutes. Every prompt now asks for small edits pushed
  after each item, a wait on a pid or a file and never on `pgrep -f` of the waiting command's own string, and a
  deadline on every run. The orchestrator reads each transcript as it runs. After 15 minutes with no tool call it stops
  the subagent, confirms it stopped, commits its tree as wip and dispatches the replacement. `SKILL.md` keeps a
  pointer and one Common mistakes row, and stays under 500 lines.

## 0.13.1

- `write-goal`'s retro tidies the repo's lessons after adding to them: two that say one thing merge; one is removed only
  after `git grep` shows what it names is gone; one another adopter also holds moves into loopkit. The lessons file
  only grew before.

## 0.13.0

- `optimize` no longer holds cases out by default. Intake decides it with the owner:
  - none: every case trains, and the landing PR waits for the owner even under a merge grant;
  - at the landing: held-out cases are scored in the baseline and on the cut-down winner only, and a winner below the
    floor does not land;
  - every experiment: the held-out floor is an evo gate, at held-out cases x `k` sessions an experiment.

  The master plan records the choice. A floor near zero is reported to the owner before round one.

## 0.12.9

- `optimize` intake: a session loads evo only if it started after the install, so the run's session starts then, with
  `EVO_TELEMETRY=0`. A run whose session predated the install had to hand over to a new one mid-run.

## 0.12.8

- `optimize`'s walkthrough has two parts: the build, everything the solver made as its owner sees it in the system's
  own tools for making it, with the try's transcript; and the use, as before. Either alone leaves half unseen.
- Intake decides what a solver hears when it stops to ask though its task did not say it would: a standing reply in
  every case's replies, or the try ends there.
- The held-out gate prints its verdict only (`--verdict-only`): evo's agents read gate output, so held-out scores or
  transcripts printed there showed the loop the held-out cases.
- The scorer gives the solver an allowlisted environment with its model and effort pinned, and stops every solver it
  started when it is interrupted or its parent dies.
- `own_tests` on a baseline that already fails some checks compares failures, not counts, with the test and
  typecheck configs frozen.

## 0.12.7

- `optimize` closes the gaps it finds, not only scores them. After the baseline each gap goes in a gap ledger with
  its evidence, the checks it fails and its state. An experiment may build a whole missing capability, with its
  migration, tests and docs. The landing PR lists each gap closed, with its commit, and each gap still open, with what
  was tried; the open ones start the next run.

## 0.12.6

- `optimize` runs a task that waits on its user: a case's optional `replies.md` holds that user's answers, and the
  scorer sends them in one session with `--input-format stream-json`, the next one after each turn ends. A one-shot
  `claude -p` ended the try at the first question.

## 0.12.5

- `optimize`'s evidence text is generic: an outcome covers the main path, what the result must refuse and the edge
  cases the task implies, and each walkthrough carries the evidence `write-goal` asks of that kind of change, rather
  than the skill naming screens, roles or kinds of system. What a walkthrough covers in one system belongs in its
  repo, in the run's intake.

## 0.12.4

- `optimize` asks for complete evidence of what each case built. A case's outcome and checks cover the result in
  use: the main path, validation and the edge cases the task implies, not only that a thing was created. The baseline
  and the landing walk each case's result as its user would (a UI through `write-goal`'s UX review, with screenshots
  of every state), and the landing PR carries those walkthroughs before and after.
- The scorer takes `--keep`, which leaves each case's last try standing for that walkthrough.

## 0.12.3

- `optimize` takes a written intake: `/optimize <intake file>` starts at Discover and runs on as one goal, so the
  prompt names the run and nothing else. Intake now ends as that file.
- `contract.md` names the evo install for Claude Code (`evo install claude-code`), pins the CLI back to 0.8.0 after
  it, and checks it with `evo doctor`.

## 0.12.2

- `optimize` stays in the host's harness, on its own sign-in: evo's workers are the host's subagents, and the scorer
  runs each solver try as a headless `claude -p` limited to the system's public surface (`contract.md`, the scorer).
  No separate API key or SDK.

## 0.12.1

- `optimize` runs its own Discover step between intake and the suite: it reads the system's public surface, how a
  clean start is made, what can check a result and the gate suite, and maps each case's gaps before any score.
  adopt no longer reads these itself; it points to the step.

## 0.12.0

A loop for work that has no finished state, only a score to raise.

- A new skill, `optimize`: a system (a product, an API, an MCP server, a library, a prompt set, a pipeline) is scored
  on many of its users' tasks at once, and a loop changes the system until the score rises. evo
  (github.com/evo-hq/evo) runs the search; loopkit supplies the cases, the scorer contract, the gates and the landing.
- The score is built to be trusted: each case is tried `k` times and reports a lower bound, the suite and the scorer
  are frozen for a run, a third of the cases are held out and watched for leaks, a change that fits one case instead
  of improving the system is failed, and what only a reader can judge is reported beside the score, never in it.
- One run lands as one PR, the smallest diff that keeps the winner's score, with its body checked by `check-pr.py`.
- `skills/optimize/contract.md` holds the exact parts: a case's files, what the scorer must do, the gate commands,
  and the evo commands, cited from evo 0.8.0.
- A house rule for the kit itself: it stays generic (README, Customizing).

Upgrading from 0.11: nothing changes for a repo that does not optimize. One that will: copy `skills/optimize/` into
its copy of the kit, and follow adopt's "A repo that will optimize". Installing evo adds hooks to the host and sends
anonymous telemetry unless turned off, so it waits for the owner's word, per repo.

## 0.11.1

- Rollout: a port lands with the repo's own `land-stack.py`, which judges the PR with the repo's checker and
  settings; loopkit's copy judges a repo with no `.claude/loopkit.json` by loopkit's defaults.

## 0.11

The loop runs end to end on its own, with evidence kept as it is made.

- A new skill, `analysis-synthesis`: take any work apart into pieces that each
  verify alone, put it back together verifying every join, send work back to
  the level that caused a failure (each return changes something; a repeat
  goes one level up; at the top the piece is parked and the rest ships), and
  keep evidence as it is made.
- Intake is the one owner session: `intent` walks each outcome's data and
  asks the grants (open PRs, merge, or ship in phases) up front. The plan no
  longer waits for approval: a fresh context checks it against the intent and
  the owner gets a notice (`check-goal.py` drops the approval check). A
  people-or-data choice found late takes the option that changes least for
  people, as a ruling under Waiting on; a shipping run does not deploy that
  path until the owner has seen it (§VIII.4).
- `new-goal.py --ends-at production` ships a goal phase by phase where the
  intent grants it, from `.claude/loopkit/goal-production.md`; the master plan
  records `Ends at:` and `check-goal.py` judges the goal by it.
- Evidence is gathered, not rebuilt: `check-pr.py` accepts assurance from an
  earlier commit when only the goal's own files and `not_code` paths (a new
  setting, Markdown by default; narrow it where Markdown runs) changed since,
  renames counted on both names; the CI check fetches history to compare,
  and `goal.md` carries each use case's proof forward while its code is
  unchanged.
- One review per task, two on a risky path (§VI.3). A check that flips is
  filed and listed, never counted green; a warning is answered with a retake,
  a diff or a run (§VI.7). Plans stack on the plan they need.
- Corrections only one repo needs go in its `.claude/loopkit/lessons.md`
  (§VI.10); the run-shaped UX bullets and shell gotchas left the kit for it.
- A running goal finishes on the kit it started with (`adopt/rollout.md`).

Upgrading from 0.10: set `fetch-depth: 0` in the repo's `check-pr` workflow,
narrow `not_code` where Markdown runs, copy `goal-production.md` into `.claude/loopkit/` if the
repo may ship, create `.claude/loopkit/lessons.md` (move any repo-specific
lessons into it), and refill `.claude/loopkit/goal.md` from the new template.
A running goal needs nothing.

<!-- scriv-end-here -->
## Earlier

Upgrading from 0.9: every deliverable (a PR, a body file, a goal's
`evidence/goal.md`) carries `## Release notes`, a paragraph in its users'
words or "No user-visible change.", and `## User guide`, the guide it
updated, by repo path or https URL. A step's evidence file needs neither, so
an open goal's ticked steps still pass; its open PRs and its `goal.md` add the
two sections. Adopters add constitution §II.9 and the two sections to their
PR template.

Upgrading from 0.8: `mutation` joins the default `assurance` list. Every
changeset with logic shows "N of M killed" in its fenced output, with a
`Survivor: <mutant>, <why>` line per mutant that lived; a change with none
writes `mutation: not-applicable, <why>`. A repo on the default list: upgrade
between goals, or add a mutation result to the evidence file of every step
already ticked in an open goal, since `check-goal.py` re-checks them all. A
repo with its own list adds `mutation` to keep the check.

Upgrading from 0.7: optionally, with the owner's yes, copy
`.github/workflows/check-pr.yml` (set its `KIT` line) and
`.github/pull_request_template.md` into the repo (adopt, step 8).
`check-pr.py` no longer reads text inside HTML comments, and `land-stack.py`
judges the newest run of each check.

Upgrading from 0.6: Signal lines need a threshold and a window, the
Self-review line names its model, a PR's Assurance names the commit it ran
on, and progress files need "## Owner corrections".

Upgrading from 0.5: add
`security` to a repo's own `assurance` list and the line to its PR bodies.

Upgrading from 0.4: master plans need `## Asks`; progress files need a timed
Now line, "What is left", an `Approved by` line before any ticked step, and
In flight lines that end with a time left (one ending in a UTC time now
fails); goals need "§VIII.4", "progress.py" and "after a compaction".

Upgrading from 0.3: master plans need `## Models` and a `Model:` on every
step; the `implementer` and `reviewer` settings are gone.

Upgrading from 0.2: `check-goal.py` now fails a goal without `check-pr.py`, a
master plan without `## Use cases`, and a ticked step without its evidence
file. Add them to goals already written before running it again.
