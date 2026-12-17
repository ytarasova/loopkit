# loopkit

How to run multi-day, unattended Claude Code sessions in a repo: a
constitution, an intent interview, and `/goal` files with a checker. The
skills are generic; `adopt` fits them to each repo.

| Skill | Does |
| --- | --- |
| `loopkit:adopt` | Reads the repo, asks what it cannot read, writes `CONSTITUTION.md`, `.claude/loopkit.json`, `.claude/loopkit/goal.md` (and `goal-production.md` where a goal may ship) and `.claude/loopkit/lessons.md`. |
| `loopkit:intent` | Interviews you about a problem and writes the intent: problem, outcome, constraints, proof, open questions. |
| `loopkit:write-goal` | Turns an intent or spec into three files (goal, master plan, progress) and checks them before you run `/goal`. |
| `loopkit:analysis-synthesis` | Takes any big piece of work apart into pieces that each verify alone, and puts it back together verifying every join, with a lead per subtree when one context is not enough. |
| `loopkit:optimize` | Sets up a score over many of a system's users' tasks and the loop that raises it, with evo doing the search: cases, a scorer, gates against a false gain, and one PR per run. |
| `loopkit:orchestrate` | The project orchestrator (L2) for one repo: dispatches goals, reads their progress files and reports, cleans up after each merge. |
| `loopkit:supervise` | The chief of agents (L1): reads each L2's and L3's progress file and reports, routes the owner's rulings, reports to the owner, copying L0 on landings. |

Agents run in four levels. L0 (chief of staff) reports to the owner; L1 (chief of agents) to the owner, its parent field L0; L2 (project
orchestrator, one per repo) to L1; L3 (a goal session) to its L2, or to the L1 in a repo with no L2. L0 and L1 report to
the owner; L2 and L3 report up their chain, never to the owner directly, except a decision only she can take, which goes up
through their parent. A goal names its level and parent in its master plan. L2 and L3 write no code themselves: subagents build.
## Install

Needs the `superpowers` plugin (`subagent-driven-development`, `writing-plans`)
and Python 3.10 or newer (macOS's own `/usr/bin/python3` is 3.9 and fails). Repos with a UI also use `frontend-design`, `playwright` and
`chrome-devtools-mcp` (its `a11y-debugging`) for the UX review.

```
/plugin marketplace add ytarasova/loopkit
/plugin install loopkit@loopkit
```

## The loop

1. `/loopkit:adopt` once per repo.
2. `/loopkit:intent <a sentence>`: the interview, then the intent file. It is
   the one session you give the work: it walks the data, asks the choices
   about people and their data, and records your grants (open PRs, merge, or
   ship in phases).
3. A spec or plan, when the design is open.
4. `/loopkit:write-goal`: baselines measured, master plan and progress file
   written, `check-goal.py` prints `ok`.
5. `/goal <contents of the goal file>`. The run orchestrates on
   `orchestrator`, fans out up to `max_parallel` `implementer` subagents in
   their own worktrees, has each change reviewed by a `reviewer` subagent that
   did not write it, ships each plan as a PR stacked on the plan it needs,
   sends work back to the level that caused a failure,
   records each dispatch before it starts, and writes every state change to the progress file, so it can
   resume after compaction or a restart. It publishes a tracking page (a claude-artifacts page, private
   to you) at its first push, linked at the top of the progress file, and republishes it at every push:
   where the run is, each plan, step, PR and gate, and each step's evidence.
6. The run ends when the gates hold (merged or shipped, when granted), or
   when it hits a step only you can take: then it records it under "Waiting
   on", pushes and stops. It ends with one self-contained evidence report page. Read
   "Waiting on" and "Rulings" on the tracking page. No part is done without
   its complete evidence in its PR: tests and their output; screenshots
   (UI), curl request and response (service) or the command's run (CLI);
   success and failure signals for the rollout; simplify, self-review and
   the constitution cross-checked. `check-pr.py <PR>` checks it, and CI runs it on every PR.

Lessons from the owner's corrections across runs are built in: asks tracked
from the intent to the final message, choices about people and their data
asked at intake, times
stamped from the clock (`progress.py`), a time left on every open item, a
fuller UX walk, and an ending that cleans up and says what shipped.

Security is part of every changeset's proof: `security` is in the default
`assurance` (a secret scan, a dependency audit, static analysis), the Review
needs a `Security review:` line, and `check-pr.py` fails a body or evidence
file carrying anything shaped like a credential. The loop closes after the PRs too: `land-stack.py` lands a stack in order
(retarget first, merge up, stop before a fix is lost), each Signal line
carries a threshold and a window to watch after the deploy, evidence is
written once and gathered rather than rebuilt, and every owner correction ends
as a kit change, or a lesson in the repo, shipped off main.

Work with no finished state, only a score to raise across many user tasks, takes `/loopkit:optimize` in place of
step 3: it discovers what the system offers and lacks, writes the cases, the scorer and the gates, measures the baseline, and hands the search to evo
(github.com/evo-hq/evo, installed only on the owner's word). Unattended, it runs as a goal through steps 4 to 6.
Each run ends as one PR with its evidence, or with a report that nothing valid was found. The parts that must be exact: `skills/optimize/contract.md`.

Rolling a loopkit change out to repos that adopted it: `skills/adopt/rollout.md`.

Models: the intent says which orchestrator the work needs ("This is best
handled by Fable 5.2, because ..." or Opus 5.5), and the master plan names a
model per step (haiku, sonnet or opus), from `write-goal/models.md`.

What changed in each version, and how to upgrade: [`CHANGELOG.md`](CHANGELOG.md).

## Heavy checks

`bin/heavy` keeps a machine's heavy checks (a linter, a type check, a test tier) from running all at once across
sessions and worktrees. It is one bash file; the kit does not install it.

```
heavy <who> <command...>   # run the command in a free slot, waiting first come, first served
heavy status               # each slot and its holder, then the queue in order
```

`<who>` is one word, no whitespace or control characters (name it after the worktree). The command's exit code is
passed through (128+n when a signal ended it); the slot is released on any exit, kill included. The command runs in
its own process group with heavy's stdin (`echo hi | heavy w cat` works; a terminal is not handed on, the command reads
`/dev/null`). INT, HUP or TERM sent to heavy goes to that whole group, and heavy exits 130, 129 or 143 once the command
has ended, so no child outlives its slot. Once the command runs, the owner line's pid is the command's, so a SIGKILL to
heavy alone leaves the slot held until the command ends. The owner file is the claim on a slot: bash creates it with
noclobber, because `mkdir` from uutils coreutils (Ubuntu 26.04) can succeed on a folder that already exists.

- `HEAVY_LOCK`: the base path, default `~/.local/state/ark-heavy.lock`. Slot 1 is the folder `<base>`, slot n is
  `<base>.n`, each with an `owner` file (`<who> <pid> <start UTC> <command>`).
- `HEAVY_SLOTS`, else the number in `<base>.slots`, else 2: how many slots, read at every poll, so editing the file
  changes it for every waiter at once. A value that is not a whole number from 1 to 999 falls through to the next.
- `<base>.queue/`: one ticket per waiter, `<epoch>-<pid>`; only the oldest live tickets, as many as there are free
  slots, may take one. A ticket whose pid is gone is cleared; a slot whose pid is gone is cleared when the same dead
  owner line is seen on two polls in a row, so a crashed holder's slot is freed one poll later (this keeps a waiter from
  taking a slot whose holder is still cleaning up; older hand-made copies lack this check; the current one has it). A slot with no
  pid is stale after 60 minutes.
- `HEAVY_POLL`: seconds between polls, default 10 (the tests use 1).

Install, from a clone of this repo kept at a stable path (`<clone>` below):

```
mkdir -p ~/.local/bin
[ -e ~/.local/bin/heavy ] && mv ~/.local/bin/heavy ~/.local/bin/heavy.bak   # a hand-made copy, kept as a backup
ln -s <clone>/bin/heavy ~/.local/bin/heavy
```

Do not link into the plugin cache (`~/.claude/plugins/cache/.../<version>/bin/heavy`): its path carries the version, so
the link breaks at the next plugin update; if you link it anyway, link again after each upgrade. Whether Claude Code
puts a plugin's `bin/` on the Bash tool's `PATH`: this build's plugin API types (`provides.bin`: "the folder joins
`PATH` whole") say it does, so an installed loopkit may already offer `heavy` to sessions; that was read from the types,
not run, and it does not reach a terminal outside Claude Code, so the link above stays the install. Any other copy of the
script, or of a port that follows the same layout, shares the same slots and queue.

Reference only, nothing reads it yet: the scoped checks list a guard planned for a later 0.14 release will use, the file
`<HEAVY_LOCK>.checks`. A `[repo <path>]` header opens a section for one repo: the repo's main folder, the one whose
`.git` is the git common dir, `~` expanded; a worktree counts as its repo. Under it, one command prefix per line,
matched word by word. Blank lines and `#` lines are skipped; a line outside any section, or under a bad header, is ignored.

```
[repo ~/Projects/example]
# a prefix matches a command that starts with those words
npm run lint
make pre-queue
```

## Hooks

The plugin's hooks live in `hooks/hooks.json`; each script is Python 3.10+, stdlib only, and judges every session and
subagent alike (it does not read `LOOPKIT_LEVEL`, `LOOPKIT_SESSION` or `LOOPKIT_PARENT`). Claude Code loads
`hooks/hooks.json` from an enabled plugin by itself (`/plugin install loopkit@loopkit`, then restart the session).

### Repo skills win

`hooks/skill_guard.py`. A repo on the kit may carry its own `.claude/skills/<name>/SKILL.md`. In that
repo (the git top level of the session's folder; a worktree is its own repo, its checkout carries the skills) the plugin's
`loopkit:<name>` does not run: the repo's own `<name>` wins.

- Claude's Skill call `loopkit:<name>` is refused with: `this repo has its own <name> skill (.claude/skills/<name>); use "<name>", not "loopkit:<name>"`.
- A prompt that starts with `/loopkit:<name>` is blocked with the same text, `type "/<name>"` instead of `use "<name>"`.
- Allowed, with no output: a folder outside git, a name without the `loopkit:` prefix, a name the repo has no copy of.
  Any error inside the hook is allowed too (one line on stderr). It writes nothing and uses no network.

**The switch** is `repoSkillsWin`, on by default. It is a plugin option (`userConfig` in `plugin.json`, boolean; Claude
Code passes it to hooks as `CLAUDE_PLUGIN_OPTION_REPOSKILLSWIN`); set it in the plugin's settings to false to let
`loopkit:<name>` run beside the repo's skill. The docs do not say how a false boolean is exported, so the hook reads the
variable as off when it is set to `0`, `false`, `off` or `no`, and as on when unset or empty; that export format is
unverified. The sure way is the env var `LOOPKIT_REPO_SKILLS_WIN` set to one of those values (`0` is the usual), which
switches it off for every session started from that shell. Tests: `python3 -m unittest tests/test_skill_guard.py`.

## Customizing

- Per repo: edit `.claude/loopkit.json` (models, reviewer, subagent count, runner,
  rules the checker must see in every goal) or `.claude/loopkit/goal.md`.
- `.claude/loopkit/master.md` or `progress.md` in a repo replace this kit's
  templates for that repo.
- For everyone: edit the templates in `skills/write-goal/templates/` and the
  core clauses in `skills/adopt/CONSTITUTION.md`.
- The kit stays generic: no domain or product concepts (one domain's nouns, a
  particular stack). What is specific to one system lives in that
  system's repo, in its adoption.

From this repo, `python3 skills/write-goal/scripts/test_goal_kit.py` checks the
scripts and `python3 tests/test_heavy.py` the heavy-check lock; CI runs both on Python 3.10 and 3.14 on every PR and push to main, and gitleaks over each PR's commits and each push to main.

This repo is public, so a privacy gate (`.github/workflows/privacy.yml`) fails any PR whose diff adds a line
with a home-directory path, an internal repo or company name, a tracker issue id or a personal handle (the
patterns are in `.github/privacy/patterns.txt`; only added lines count, and the repo's own name is allowed).
Check a branch locally with `python3 .github/privacy/check.py origin/main HEAD`.

The intent skill credits Matt Pocock's `grilling` and Switch Dimension's
`molten-validate`, both MIT.
