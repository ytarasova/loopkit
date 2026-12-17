---
name: adopt
description: Use when setting up loopkit in a repo, or on "adopt loopkit", "set up goals here", "add a constitution", "make write-goal work in this repo", when new-goal.py says to run adopt first, or when the owner changes how their runs work (orchestrator model, implementer model, how many subagents, what is hands-off).
---

# Adopt loopkit in a repo

loopkit's skills are generic; the repo supplies the facts. This skill reads
the repo, asks the owner only what the repo cannot say, and writes six
things:

| File | Holds | Read by |
| --- | --- | --- |
| `CONSTITUTION.md` | How work is done here: the core clauses plus the repo's own. | every session, `write-goal`'s goal text |
| `.claude/loopkit.json` | The knobs below. | `new-goal.py`, `check-goal.py`, `intent` |
| `.claude/loopkit/goal.md` | The goal template with this repo's commands written in; `goal-production.md` beside it when a goal here may be granted shipping. | `new-goal.py` |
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
  "ban_em_dash": true
}
```

| Key | Means |
| --- | --- |
| `owner` | Who the run hands questions and the PR to. |
| `ends_at` | `pr`: the goal ends at an open PR the owner merges. `production`: it ships and ends on gates read after deploy, and gates need a window. |
| `orchestrator`, `max_parallel` | The default orchestrator model (a goal can take another: the intent recommends Opus 5.5 or Fable 5.2, `write-goal/models.md`), and up to `max_parallel` subagents at once, each on the model its step names and in its own worktree. |
| `runner` | The one entry point for commands (`make`, `rake`, `just`, `./bin/dev`). Empty when the repo has none; then drop the runner sentence from the goal template. |
| `bypass` | Backticked commands that skip the runner. The checker fails a goal or master plan that uses one. |
| `goal_rules` | `{"text": "rule"}`: text every goal must keep, for rules a run here cannot do without. |
| `clauses` | `{"people_data": "§IX.4"}`: this repo's clause for each rule the kit cites (names in `config.py` `CLAUSES`); a rule left out keeps the kit's number. |
| `assurance` | The technical checks every changeset shows run, by the name its evidence uses: tests, coverage, mutation (the changed logic's mutants, "N of M killed", with the repo's tool named), lint, typecheck, violations (static analysis, fitness), security (a secret scan, a dependency audit). A repo's list replaces the default, so keep `mutation` and `security` in it. |
| `surfaces` | Which changed files are a UI, a service or a CLI. `check-pr.py` then asks the PR for use-case screenshots, a curl request and response, or the command's run. |
| `view` | A live view the owner reads besides the tracking page every goal publishes, if any (a Claude Doc, a board). `progress.py <slug> view` stamps its update; `check-goal.py` fails a view older than the progress file's Now line. Empty when there is none. |
| `rollback_pattern` | A regex every plan's Rollback must match, e.g. `[a-z-]+-production:\d+` for a task definition revision. |
| `ban_em_dash` | Fail any goal file with an em-dash. |
| `lessons` | The repo's lessons file (default `.claude/loopkit/lessons.md`). `check-goal.py` treats it as a kit file, so a lesson left only on a run's branch fails. |
| `not_code` | Regexes on changed paths that never make a PR's assurance stale (default: Markdown). Narrow it where Markdown runs: prompts, agent definitions, skills. |
| `push_state` | `true` (default) or `false`. After a `progress.py` stamp the line it prints tells the run to commit and push its state branch; `false` says commit only, so the state stays local (use it where the repo is public). Either way it says to rebuild the page locally with `page.py <slug>`. A non-bool is refused. |
| `pr_body` | Only for a repo whose CI reads another PR-body shape: `{"verification": "<heading holding Assurance, then the ### UC<n> use cases>", "review": "<heading>", "review_lines": {"<what>": "<regex>"}, "own_review": "<regex of the line naming the reviewing model>", "quiet": ["<regex of a no-change note>"], "signal_bold", "docs_line", "notes_h3", "ui_optout": true}`. Each key is optional and replaces loopkit's own (see `PR_BODY` in `check-pr.py`); `check-pr.py` and `check-goal.py` both read it. |
>| `test_commands` | Regexes on a command line: test runners of this repo, added to the built-in ones (`make test`, `pytest`, `bun test` and the like) so a use case shown only by their output is refused as evidence. Default none, e.g. `["make test-db\\b", "make scenarios\\b"]`. A pattern matches anywhere in a command, so bound it: `make test-db` alone would also match `make test-dbx`. |
| `tracker` | Only for a repo with an issue tracker: `{"parents": {"<kind>": "<issue id>"}, "week_label": "<label>", "handoff": "<how a tracker write is made>", "maintenance_track": "<the track for the repo's own tooling and process>", "maintenance_parent": "<the parent issue it goes under>"}`. With it, each master plan names the parent issue it tracks (`Issue: <ID> <title>`), and the brief carries the parents by kind (constitution §VII.8). Leave the key out when there is no tracker. |
| `signal_checks` | `{"<name>": "<command>"}`: the checks `post-merge.yml` can run after a merge, for the PR whose `## Signal` holds a line `Signal check: <name>`. A name is `[a-z0-9-]{1,40}`; the command is never taken from a PR body. Every command must be read-only (a `curl`, a query, a status read; nothing that writes, deploys or spends). Default none. |

Changing a model or the subagent count later is an edit to
`.claude/loopkit.json` alone; the next `new-goal.py` picks it up. Changing
`ends_at` also means re-copying and refilling `.claude/loopkit/goal.md` (step
5), because the repo's copy is made from one template or the other. A goal
whose intent grants shipping uses `new-goal.py --ends-at production`, which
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
   deployed environments, another team's repo); who merges what; whether the repo has an issue tracker, and if so its parent
   issues by kind, its week label, how a tracker write is made, and the parent issue and track for work on the repo's own tooling and process, which also takes dev-loop, local-test-versus-CI and delivery-wait issues (each may carry a related link to the goal that owns the theme, never sit under it). Nothing a
   grep could answer.
3. **Write `.claude/loopkit.json`.** Only keys that differ from the defaults
   in `write-goal/scripts/config.py` need to be there; write them all anyway,
   so the owner sees every knob.
4. **The constitution.**
   - None yet: copy `<base>/CONSTITUTION.md` and fill every
     `{{PROJECT: ...}}`. A project clause goes in only if a real mistake or a
     real constraint earned it; delete a line that has neither.
   - One exists: keep it, and its numbering. Add only the core clauses it
     lacks: fresh-context review with "PASS is a claim" (template §VI.3),
     "Ask before anything you cannot take back" with the reversibility test
     (§VIII.2), causes before symptoms (§III), no pre-existing failures
     (§V.2), pass-or-fail verification (§VI.7), the delivery ladder (§VII.7). Then note
     the repo's own number for each clause the kit cites, by its `CLAUSES` name in
     `config.py`: `people_data`, `irreversible`, `file_edit`, `no_hacks`, `root_cause`,
     `three_fixes`, `evidence_from`, `evidence_to`, `authority`, `owner_correction`;
     step 5 needs them.
5. **The goal template.** Copy `<base>/../write-goal/templates/goal-<ends_at>.md`
   to `.claude/loopkit/goal.md`. Fill each `{{PROJECT: ...}}` with this
   repo's exact commands, read from the runner and CI, not guessed. Set
   `clauses` to the constitution's real numbers; the `{{CLAUSE:name}}` cites follow it. Leave `{{FILL: ...}}`
   and the `{{UPPERCASE}}` names alone; they are per goal. Add a line for
   any skill the repo uses to review (PRs open through the built-in `/ship`,
   step 6), and drop any line naming a plugin that is not installed, except `superpowers`, which loopkit needs.
   A filled goal should stay under 3,800 characters (`check-goal.py` warns
   over 3,800, fails over 4,000): cut project lines before rules. When a goal
   here may end differently from `ends_at` (the owner may grant shipping, or
   only PRs), fill the other template too, as
   `.claude/loopkit/goal-<ending>.md`; `new-goal.py --ends-at <ending>` reads
   it. Create the lessons file (`lessons`, default `.claude/loopkit/lessons.md`)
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
     only if the code does not show it;
   - how a PR is opened here: its body, written to a file, is the
     changeset's complete evidence, checked by the command that runs
     `check-pr.py` here (the runner's task when it has one) on the file
     before `gh pr create --body-file` and on the PR number after; and what
     to watch after a merge, by name (the workflows a merge triggers and the
     environment each deploys to).

   The built-in `/ship` (commit, open the PR, review it, fix, watch it until
   merged or closed) and `/steward` (watch it) read `CLAUDE.md`, and only the
   owner can start them, so the repo keeps no ship command or skill of its
   own: a project `/ship` shadows the built-in. Delete one the repo has, after
   moving anything only it knew into that bullet.
7. **Prove it.** Run `<base>/../write-goal/scripts/test_goal_kit.py`. Then scaffold
   a goal with `new-goal.py --slug adopt-smoke --title "Adopt smoke" --parent <your session>`,
   confirm it writes three files with no `{{PROJECT:` and the knobs filled
   in, run `check-goal.py adopt-smoke` (it must fail only on unfilled placeholders
   and the unfilled `Done means:` line), and delete the three files it wrote.
8. **Check PRs in CI, when the owner wants it.** Ask first: the check fails every PR without the four
   sections, so ask whose PRs it judges (only the owner's account, which agents push as; every human's;
   none yet). Copy loopkit's `.github/workflows/check-pr.yml` into the repo, set its `KIT` line to the
   repo's copy of the write-goal scripts, and narrow its `if:` to the owner's answer; it always skips bots
   such as dependabot. It runs `check-pr.py` on each PR, drafts
   included, again on each push and body edit. It runs the base branch's checker and settings, so a PR
   cannot loosen the gate that judges it, and a PR that changes the checker is judged by the old one until
   it merges. A private repo needs the workflow's fetch step (the PR head, with the job's read-only token):
   copy it from loopkit's `check-pr.yml`; without it R0 and R1 PRs fail closed, the diff being unreadable.
   Where the repo's plan allows branch protection or rulesets, ask the owner to make the
   `check-pr` check required; where it does not, `land-stack.py` still refuses a PR whose newest run is
   red. Prove it on the next PR: the check runs and passes on its body (the PR that adds the workflow has
   no checker on its base yet if the kit lands with it).
   Copy `.github/pull_request_template.md` too, so every PR opens with the six sections to fill; a repo
   with its own template gains the six sections instead. Its guidance sits in HTML comments, which
   `check-pr.py` does not read, so an unfilled template fails every section.
   **The post-merge signal, when the owner wants it** (step 8a). Copy loopkit's `.github/workflows/post-merge.yml` and set its
   `KIT` line to the repo's copy of the write-goal scripts. After each push to the default branch it comments `live: <sha>` on each PR
   the push merged, runs the check that PR's `Signal check: <name>` line names, and comments `signal: pass`, `fail`, `did not finish`
   or `not run, <why>`, with a link to the run. It posts only fixed text, never the check's output. Set up:
   - Put each check in `signal_checks` of `.claude/loopkit.json`, and every command read-only. The names are the whole menu a PR can pick from. A PR can also add its own entry
     and name it, because the check runs on the merged tree: the R2 review of a change to `.claude/loopkit.json` is what guards that.
   - Add `.claude/loopkit.json` and `.github/workflows/*` to the repo's `risk_r2`: a change to either decides what runs after a merge.
     Add the repo's copies of `post-merge.py`, `config.py` and `check-pr.py` too: the report step runs `post-merge.py` with a token that writes to PRs, and `find` runs the others.
   - The workflow's `KIT` line is the one path to set (for example `.claude/skills/write-goal/scripts`); the checkouts and every script call read it.
   - Create the label `signal-failed` (`gh label create signal-failed --color B60205`). A failed signal puts it on the PR; a later pass takes it off.
   - A private repo runs the check on GitHub-hosted (ephemeral) runners only: never a self-hosted runner, which keeps its disk between runs.
   - A merge pushed with the workflow's own `GITHUB_TOKEN` starts no workflow, so merge with a person's or an app's token.
   - This version is for a repo with no separate deploy, where on main is live. A repo that deploys after the merge would say `live`
     before it is: leave the workflow out until the kit can start it after the deploy.
   Nothing runs for a PR from a fork or a bot, one whose body was edited after the merge, or one with no known check. The first run
   cannot be tried before a merge: make the first merge's comment the proof.
9. **Land it the repo's way:** a branch and a PR per the constitution's
   merge rules, stacked on any open loopkit PR in the repo. Report the knobs you set and every answer you
   chose for the owner, so they can change one.

## Common mistakes

| Mistake | What happens |
| --- | --- |
| Replacing an existing constitution with the template | The repo's earned clauses and their numbers are lost, and every cite to them breaks. |
| Guessing a gate command | The run's first gate fails on a typo, or passes on a command that tests nothing. |
| Copying another repo's project clauses | Rules with no mistake behind them here; the run follows them anyway. |
| Leaving `{{PROJECT: ...}}` in the goal template | `new-goal.py` refuses to run. |
| Putting preferences in the goal template | They drift per repo. Models and counts live in `.claude/loopkit.json`. |
| Keeping a repo's own `/ship` command | It shadows the built-in `/ship`, and its copy of the PR rules drifts from the kit's at every port. |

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
