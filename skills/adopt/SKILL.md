---
name: adopt
description: Use when setting up loopkit in a repo, or on "adopt loopkit", "set up goals here", "add a constitution", "make write-goal work in this repo", when the goal scaffold says to run adopt first, or when the owner changes how their runs work (orchestrator model, implementer model, how many subagents, what is hands-off).
---

> **Unavailable for now:** The goal scaffold, goal check, PR check, progress stamp and stack lander are not available until loopkit's TypeScript replaces it (iteration 2). The prose below still applies; the commands do not.

# Adopt loopkit in a repo

loopkit's skills are generic; the repo supplies the facts. This skill reads
the repo, asks the owner only what the repo cannot say, and writes six
things:

| File | Holds | Read by |
| --- | --- | --- |
| `CONSTITUTION.md` | How work is done here: the core clauses plus the repo's own. | every session, `write-goal`'s goal text |
| The repo's loopkit settings file (its path is decided in iteration 2) | The knobs below. | the goal scaffold, the goal check, `intent` |
| `.claude/loopkit/goal.md` | The goal template with this repo's commands written in; `goal-production.md` beside it when a goal here may be granted shipping. | the goal scaffold |
| `.claude/loopkit/lessons.md` | Corrections only this repo needs, kept out of the kit: a heading, filled by each run's retro. Elsewhere, name it in `lessons`. | `write-goal`, the owner's reader |
| `.claude/agents/walker.md` | `write-goal/agents/walker.md`, its `tools:` rewritten for the browser this repo uses. | UX review, the owner's reader |
| `CLAUDE.md` | A link to the constitution, and where gate baselines are read. | every session |

## The knobs

```json
{
  "owner": "Sam",
  "plans_dir": "docs/plans",
  "intent_dir": "docs/specs",
  "ends_at": "pr",
  "orchestrator": "Opus 5.5",
  "max_parallel": 5,
  "runner": "make",
  "bypass": ["npx", "npm run", "pytest"],
  "goal_rules": { "one tier at a time": "test tiers share a database" },
  "assurance": ["tests", "coverage", "mutation", "lint", "typecheck", "violations", "security"],
  "surfaces": { "ui": ["^web/src/"], "service": ["^api/"], "cli": ["^cli/"] },
  "view": "Claude Doc",
  "rollback_pattern": "",
  "ban_em_dash": true,
  "tracker": { "parents": { "security": "ABC-57" }, "week_label": "W51", "handoff": "ask the tracker owner", "maintenance_track": "Reliability", "maintenance_parent": "ABC-90" }
}
```

| Key | Means |
| --- | --- |
| `owner` | Who the run hands questions and the PR to. |
| `ends_at` | `pr`: the goal ends at its PRs merged on their evidence (constitution §VII.3), or one held open naming the evidence it lacks. `production`: it ships and ends on gates read after deploy, and gates need a window. |
| `orchestrator`, `max_parallel` | The default orchestrator model (a goal can take another: the intent recommends Opus 5.5 or Fable 5.2, `write-goal/models.md`), and up to `max_parallel` subagents at once, each on the model its step names and in its own worktree. |
| `runner` | The one entry point for commands (`make`, `rake`, `just`, `./bin/dev`). Empty when the repo has none; then drop the runner sentence from the goal template. |
| `bypass` | Backticked commands that skip the runner. The checker fails a goal or master plan that uses one. |
| `goal_rules` | `{"text": "rule"}`: text every goal must keep, for rules a run here cannot do without. |
| `assurance` | The technical checks every changeset shows run, by the name its evidence uses: tests, coverage, mutation (the changed logic's mutants, "N of M killed", with the repo's tool named), lint, typecheck, violations (static analysis, fitness), security (a secret scan, a dependency audit). A repo's list replaces the default, so keep `mutation` and `security` in it. |
| `surfaces` | Which changed files are a UI, a service or a CLI. The PR check then asks the PR for use-case screenshots, a curl request and response, or the command's run. |
| `view` | The live view the owner reads, if any (a Claude Doc, a board). The progress stamp (`<slug> view`) stamped its update, and the goal check failed a view older than the progress file's Now line. Empty when there is none. |
| `rollback_pattern` | A regex every plan's Rollback must match, e.g. `[a-z-]+-production:\d+` for a task definition revision. |
| `ban_em_dash` | Fail any goal file with an em-dash. |
| `lessons` | The repo's lessons file (default `.claude/loopkit/lessons.md`). The goal check treated it as a kit file, so a lesson left only on a run's branch failed. |
| `not_code` | Regexes on changed paths that never make a PR's assurance stale (default: Markdown). Narrow it where Markdown runs: prompts, agent definitions, skills. |
| `tracker` | Only for a repo with an issue tracker: `{"parents": {"<kind>": "<issue id>"}, "week_label": "<label>", "handoff": "<how a tracker write is made>", "maintenance_track": "<the track for the repo's own tooling and process>", "maintenance_parent": "<the parent issue it goes under>"}`. With it, each master plan names the parent issue it tracks (`Issue: <ID> <title>`), and the brief carries the parents by kind (constitution §VII.8). Leave the key out when there is no tracker. |

Changing a model or the subagent count later is an edit to
the repo's loopkit settings file alone (the goal scaffold that picked it up is unavailable until iteration 2). Changing
`ends_at` also means re-copying and refilling `.claude/loopkit/goal.md` (step
5), because the repo's copy is made from one template or the other. A goal
whose intent grants shipping needs the goal scaffold --ends-at production (unavailable until iteration 2), which
reads `.claude/loopkit/goal-production.md`; fill that one too when the repo
can ship.

Paths below are relative to this skill's base directory, shown when the skill
loads; `write-goal` is its sibling, `<base>/../write-goal`. Resolve them to
absolute paths before running anything from the target repo.

## Steps

1. **Read before asking.** `CLAUDE.md`, any `CONSTITUTION.md`, the runner
   (`Makefile`, `Rakefile`, `justfile`, `package.json` scripts), the CI
   workflows (which checks are required, which run on main after merge), the
   deploy path and its rollback, how tests share state (which suites can run
   at once in separate worktrees), what makes a fresh worktree runnable
   (dependencies, `.env`, ports), and the last 30 commits for fixes that taught a lesson. State what you found.
2. **Ask the frontier in one round,** numbered, each with your recommended
   answer: `owner`; `ends_at`; the four model knobs (recommend the defaults
   above); what is hands-off beyond the constitution's list (paid calls,
   deployed environments, another team's repo); who merges what (recommend
   §VII.3's default: any PR merges on its evidence, and waits on the owner
   only when the evidence is insufficient); whether the repo has an issue tracker, and if so its parent
   issues by kind, its week label, how a tracker write is made, and the parent issue and track for work on the repo's own tooling and process, which also takes dev-loop, local-test-versus-CI and delivery-wait issues (each may carry a related link to the goal that owns the theme, never sit under it); and where a change is live (the source its go-live reading comes from). Nothing a
   grep could answer.
3. **Write the repo's loopkit settings file.** Only keys that differ from the defaults listed above
   need to be there; write them all anyway,
   so the owner sees every knob.
4. **The constitution.**
   - None yet: copy `<base>/CONSTITUTION.md` and fill every
     `{{PROJECT: ...}}`. A project clause goes in only if a real mistake or a
     real constraint earned it; delete a line that has neither.
   - One exists: keep it, and its numbering. Add only the core clauses it
     lacks: fresh-context review with "PASS is a claim" (template §VI.3),
     "Ask before anything you cannot take back" with the reversibility test
     (§VIII.2), causes before symptoms (§III), no pre-existing failures
     (§V.2), pass-or-fail verification (§VI.7), the delivery ladder (§VII.7). Then note the
     repo's own numbers for those six; step 5 needs them.
5. **The goal template.** Copy `<base>/../write-goal/templates/goal-<ends_at>.md`
   to `.claude/loopkit/goal.md`. Fill each `{{PROJECT: ...}}` with this
   repo's exact commands, read from the runner and CI, not guessed. Rewrite
   the `§` cites to the constitution's real numbers. Leave `{{FILL: ...}}`
   and the `{{UPPERCASE}}` names alone; they are per goal. Add a line for
   any skill the repo uses to open PRs or review, and drop any line naming a
   plugin that is not installed, except `superpowers`, which loopkit needs.
   A filled goal should stay near 3,000 characters (the goal check, unavailable until iteration 2, warned
   over 3,000 and failed over 4,000): cut project lines before rules. When a goal
   here may end differently from `ends_at` (the owner may grant shipping, or
   only PRs), fill the other template too, as
   `.claude/loopkit/goal-<ending>.md` (the goal scaffold --ends-at <ending>, unavailable until iteration 2, read
   it). Create the lessons file (`lessons`, default `.claude/loopkit/lessons.md`)
   with a heading: the corrections only this repo needs go there, and
   write-goal reads it. Copy `<base>/../write-goal/agents/walker.md` to
   `.claude/agents/walker.md`, its `tools:` renamed for the browser this repo
   uses, one by one: never a wildcard, and never a tool that runs code in the
   page, sends its own request or reads the repo.
6. **`CLAUDE.md`.** Subagents load `CLAUDE.md`, not the goal or linked
   files, and it is what survives compaction, so it carries what every
   context must see, and nothing else:
   - a link to `CONSTITUTION.md` near the top;
   - the hands-off list in one sentence (§VIII.2 plus step 2's answers);
   - "During a /goal run, state is the newest `<plans_dir>/*-progress.md`;
     read it before acting.";
   - where gate baselines are read (CI runs, deploy status, logs, metrics),
     only if the code does not show it.
7. **Prove it.** **Unavailable until iteration 2:** the kit tests, the goal scaffold and the goal check are removed, so skip this step. It ran the kit tests, scaffolded a goal (slug `adopt-smoke`), confirmed it wrote three files with no `{{PROJECT:` and the knobs filled in, ran the goal check (which had to fail only on unfilled placeholders and the unfilled `Done means:` line), and deleted the three files.
8. **Check PRs in CI, when the owner wants it.** **Unavailable until iteration 2:** the PR check and its workflow are removed, so skip this step. It asked first whose PRs it judged (only the owner's account, which agents push as; every human's; none yet), because the check failed every PR without the four sections. The workflow was copied into the repo, with its kit path set to the repo's copy of the write-goal scripts and its `if:` narrowed to that answer; it always skipped bots such as dependabot. It ran the PR check on each PR, drafts included, again on each push and body edit, using the base branch's checker and settings, so a PR could not loosen the gate that judged it. The owner was asked to make that check required where the repo's plan allowed branch protection or rulesets; the stack lander (also removed) refused a PR whose newest run was red. `.github/pull_request_template.md` was copied too, so every PR opened with the six sections to fill; its guidance sits in HTML comments, which the PR check did not read, so an unfilled template failed every section.
9. **Land it the repo's way:** a branch and a PR per the constitution's
   merge rules, stacked on any open loopkit PR in the repo. Report the knobs you set and every answer you
   chose for the owner, so they can change one.

## Common mistakes

| Mistake | What happens |
| --- | --- |
| Replacing an existing constitution with the template | The repo's earned clauses and their numbers are lost, and every cite to them breaks. |
| Guessing a gate command | The run's first gate fails on a typo, or passes on a command that tests nothing. |
| Copying another repo's project clauses | Rules with no mistake behind them here; the run follows them anyway. |
| Leaving `{{PROJECT: ...}}` in the goal template | The goal scaffold refuses to run. |
| Putting preferences in the goal template | They drift per repo. Models and counts live in the repo's loopkit settings file. |

## A repo that will optimize

Only where the owner wants an `optimize` loop here. Reading the system (its public surface, a clean start, what can
check a result, the gate suite) is that skill's Discover step, and its questions (the solver, the cases' sources, the
caps, whether evo may be used) are its intake; adopt repeats neither. Add to
`CLAUDE.md` one sentence: the suite under `optimize/` is frozen during a run. Add `.evo-plugin/` to `.gitignore`:
a run clones evo's plugin there and loads it for its own session only (`optimize/contract.md`).

## Rolling out a later loopkit change

Each adopted repo keeps its own copy of the kit, so a loopkit change reaches it only when ported. Follow
[`rollout.md`](rollout.md): land it in loopkit first, then one port per repo in parallel, verified by the orchestrator, landed by
each repo's own rule, and every live goal run told to pull it.
