This file belongs to the "Every changeset is done only with its complete evidence", "Release notes and the user guide", "Mutation" and "Security" parts of the lifecycle section of [`SKILL.md`](../SKILL.md).

**Every changeset is done only with its complete evidence** (the constitution's
rules on complete evidence, a named signal, review, and UI review): a task merged to its plan branch, a fix, and each PR. Nothing is ticked,
merged up or opened without it. Four sections, checked by
`python3 <base>/scripts/check-pr.py <PR number | evidence file>`, which CI
also runs on every PR with the base branch's checker (adopt, step 8), so a body missing its evidence is a red
check that `land-stack.py` will not land:

- `## Assurance`: every check in `assurance` (tests, coverage, mutation,
  lint, typecheck, violations, security, by default), each with its command and the output it
  printed in a fenced block, naming the commit it ran on; on a PR, the head,
  or an earlier commit when only Markdown and the goal's own files changed
  since (`check-pr.py <PR>` checks). Evidence is written once, by whoever
  produced it, when it was produced; a commit that changes no code never
  makes it be taken again.
  Counts are what ran, on the changeset's own commit
  (the reviewer checks this; the script cannot).
- `## Evidence`, told by use case: a `### UC<n> <who does what>` per use case
  from the master plan that the changeset proves, failure cases included, each
  with its proof for the surface the master plan gives it (check-goal passes
  the table; `--master <file>` does for a PR), taken on a running stack as its
  user meets it: UI, a screenshot per step taken after the
  last change to its screen; service, the curl request and the response it got;
  CLI, the command run and its console output. Tests are Assurance, never a
  use case's proof: `check-pr.py` fails a use case shown only by test-runner
  output (`$ pytest`, `$ make test`, "12 passed"). Images go at an https URL a reviewer can
  open: commit them to an `evidence/<slug>` branch and link
  `https://github.com/<org>/<repo>/blob/evidence/<slug>/<file>?raw=true`. A
  path in a scratchpad, `/tmp` or a git-ignored folder renders for nobody. A
  report or doc link may follow; it never replaces the evidence.
- `## Signal`: a line starting `Success` and one starting `Failure`, each the
  metric, log line or alert to watch during the rollout, with a threshold and
  a window to read it over ("above 99% for 1 h", "0 5xx within 15 minutes of
  the deploy"); or `not-applicable` and why.
- `Risk: R0|R1|R2 because <reason>` (a PR body, above the sections): R0 needs no
  mutation result, one Review line and at most 50 changed lines; R1 may write
  `mutation: not-applicable, <why>`; R2's Review names opus or fable. A change
  touching the repo's `risk_r2` paths or `risk_r2_diff` patterns is R2.
- `## Review`: a line each, `Simplify: <result>`, `Self-review, by <model> in
  a fresh context: <result>`, `Security review: <result>`, `Constitution:
  <result>`; the self-review by a context that did not write the change.

**Release notes and the user guide, on every deliverable** (the constitution's
release notes and user guide rule). A deliverable is what a person receives: each PR, and the goal's whole
in `evidence/goal.md`; a step's evidence file is a piece of one and needs
neither. Two more sections, which `check-pr.py` checks on a PR, a body file
and `goal.md`:

- `## Release notes`: one paragraph in its users' words: what changed, for
  whom, and what they now see or do. Benefit first, present tense, no PR or
  issue numbers (receipts stay in the PR). A change no user sees writes
  `No user-visible change.`
- `## User guide`: the guide that walks those users through the change, by
  repo path or https URL, and what this change added to it. The guide is a
  how-to: for each use case, what the person does and what they get, from
  where they start; it is updated in the same change, so it never trails the
  code. `not-applicable, <why>` only beside `No user-visible change.`

Where the repo has its own release-notes or user-guide skill, write them with
it.

At the goal's end, `goal.md`'s release notes cover the whole goal, and its
guide walks every use case. The reviewer reads both as a first-time user: do
the notes say what changed for them, and do the guide's steps work on the
final code.

**Mutation, on every changeset with logic.** Coverage shows a line ran, not
that a test checks it. Run a mutation framework on the lines the changeset
changed, run only the tests that cover them, and end the fenced output with
`N of M killed`. A repo with no framework names one; nobody hand-mutates. Per
language: Python, cosmic-ray (below; loopkit ships `cosmic-ray.toml`) or the
repo's mutmut (`mutmut run`, its own config); JS and TS, Stryker
(`npx stryker run --incremental`); Ruby, mutant (`--since origin/main`). Each
survivor gets a line `Survivor: <mutant>, <why it stands>`: equivalent to the
original, or the test that now kills it; "no time" is not a reason. A change
with no logic (docs, config, plumbing with no branch) writes
`mutation: not-applicable, <why>`.

cosmic-ray mutates files in place, so run it in a throwaway worktree of HEAD
(commit first). Edit `module-path` and `test-command` in `cosmic-ray.toml` to
your files and their covering tests (a command with no shell syntax: cosmic-ray
runs it without a shell; in `test_goal_kit.py` call just your test functions).
The filter diffs `origin/main...HEAD` (your branch's own changes, from the
merge-base), so a branch behind main does not mutate main's newer lines; `git
fetch` first, because a stale `origin/main` makes every line since it look new.

```
T=$(mktemp -d) && git worktree add --detach $T/tree HEAD && cd $T/tree
uvx --from cosmic-ray cosmic-ray init cosmic-ray.toml mut.sqlite
uvx --from cosmic-ray cr-filter-git --config cosmic-ray.toml mut.sqlite   # skips mutants on lines you did not change
timeout 600 uvx --from cosmic-ray cosmic-ray exec cosmic-ray.toml mut.sqlite
uvx --from cosmic-ray cr-report --show-pending mut.sqlite                 # every job; --surviving-only --show-diff for the survivors
cd - && git worktree remove --force $T/tree
```

The time box is 10 minutes for R1 (`timeout 600`) and 20 for R2 (`timeout 1200`):
GNU `timeout` (from coreutils; installed as `gtimeout` on some Macs), or under
`heavy` its own cap, `HEAVY_MAX_HOLD=600 heavy <who> uvx ... cosmic-ray exec ...`
(exit 124 when the cap stops it; a cap on a line of the checks list works too).
heavy's cap counts from the slot, so the wait in its queue comes on top of it.
Parallel workers: cosmic-ray's http distributor, not set up here.

Write check-pr's line from cr-report's numbers, and paste cr-report's own output
in the same fenced block so the numbers can be checked. Count from the report:
`total jobs`, `complete`, `surviving mutants` (V), S the `WorkerOutcome.SKIPPED`
lines (filtered: not on a changed line; `complete` includes them) and I the
`TestOutcome.INCOMPETENT` lines (the test could not start: a command that needs
a shell; fix the command). Then M = complete - S - I; killed = M - V;
K = (total - complete) + I. Write `killed of M killed` and, when K is more than
0, `, K not run (time box)` (or `(could not start)` for the incompetent ones)
with a `Not run: <mutant>` line for each; `--show-pending` lists the jobs the
box stopped. A test that exceeds `timeout` counts as killed (cosmic-ray's own
rule). Run `cosmic-ray baseline cosmic-ray.toml` first if unsure the command
passes unmutated. `check-pr.py` checks the count and the survivor lines; the
reviewer checks that every new branch had a mutant.

**Security, on every changeset.** Assurance includes `security`: a secret scan
of the diff (gitleaks or trufflehog), a dependency audit (the package
manager's audit), and static analysis where the repo has it (semgrep, bandit,
CodeQL), each with its output. gitleaks scans the branch only (`--log-opts origin/main..HEAD`, or the PR diff), never full history; in a repo with a heavy lock, only under heavy (chief-of-agents, 2026-12-17: a bare full-history `gitleaks detect` ran at 1340% CPU and pushed the machine's load to 89). The review (step 6) reads the diff for input
handling, authorization, data exposure and secrets; `security-review` runs it
on a branch, and the `security-guidance` hooks see each edit. `check-pr.py`
fails a body or evidence file that carries anything shaped like a credential:
blank tokens, keys, signed URLs and passwords in every curl exchange and CLI
run before it is written down. The failure names the line, never the value.

A UI changeset also carries `UX review: <result>`, and each UI use case shows
its flow, two screenshots or more, from where the person lands to what they
end up with. Use the skills already installed rather than writing new ones:

- building it: `frontend-design:frontend-design`, so the screen starts from a
  design, not from whatever renders;
- walking it: [`agents/walker.md`](../agents/walker.md), a browser and nothing
  else, so no data is fixed by hand: each flow reports `works unpatched` or
  `blocked at <step>`;
- reading it: `chrome-devtools-mcp:a11y-debugging` for contrast, sizes and
  names;
- judging it: the repo's UX reviewer agent when it has one, otherwise a fresh
  subagent given this list.

The reviewer gets the running app and the use cases, not the diff. It walks
each use case as a first-time user, from the app's entry point, never a deep
link, at the widths people use, and fails:

- navigation a person could not follow to the feature, or back out of;
- a click that lands where the person cannot tell where they are, or a
  control hidden, off-screen or out of reach at some width;
- a validation or error message that does not say what to fix, or a task
  that takes more clicks than the screens around it;
- text that cannot be read: low contrast, too small, truncated, overlapping;
- a screen that breaks the patterns of the screens around it (layout, names,
  controls, where actions sit);
- a missing or unclear empty, loading, error or success state;
- an outcome the person cannot see, or copy that does not say what happened;
- a product notice longer than two short sentences: the risk first, in plain
  words, then the one action; no internal terms; detail goes behind a "Why?"
  link or into the docs (the owner: "extremely verbos and unreadable");
- a screen judged in one state only: walk every state the change reaches;
- whatever the repo's lessons add.

A fault on a shared screen that the change puts in front of people is in
scope; it is not "shared, unchanged".

Each failure is fixed and the walk taken again; its result goes on the line.
Screens that each work but do not add up to a usable flow are the failure this
review exists for.

What to show, and what not:

- Tag a use case `(ui)` only when its outcome is something new a person sees.
  A claim that something is unchanged is proven by the tests that pin it
  (`cli`), never by screens of the unchanged thing.
- Screens show only the app the change touches, web and terminal apart,
  nothing cut off. A faulty capture is retaken, never captioned.
- A step that proves no use case itself but enables one (a fake, a client,
  plumbing) writes `### Supports UC<n> <how>` with its tests' output, and a
  live run of it (the client against the running stack) where one exists. It
  never stands in for the use case: the step that delivers it proves it live.

The script checks shape, not truth: that a screenshot is newer than its
screen, that output came from the changeset's commit, and that failure cases
are among the use cases are the reviewer's to check.

The loop verifies itself piece by piece and as a whole. A step's file is
`<plans_dir>/<date>-<slug>-evidence/<plan>.<step>.md`, named
in parentheses on its ticked line; `check-goal.py` fails a ticked step without
one that passes. A PR body gathers its plan's steps: their assurance (on the
PR's head, or carried over while no code changed), every use case the plan
proves, the signal and the review. Run
`check-pr.py <PR>` after opening it; with the PR it also checks the changed
files against `surfaces`. Before a PR is marked ready or put to anyone for
review, `check-pr.py <PR> --ready` also fails while it conflicts with its
base or a reviewer's change request is open at its head. Once every step is ticked, the whole:
`<plans_dir>/<date>-<slug>-evidence/goal.md`, on the top of the last unit after
the last code commit, gathers every use case in the master plan: each one's
proof from the step that gave it, carried over with its commit while the code
it covers is unchanged, taken again only where it changed, plus the whole's
own gates on the final code. It passes the same check as a deliverable (release notes and the guide too); `check-goal.py` fails without it. Showing the owner the evidence is the run's job,
never a human step: a run that ends "waiting for the owner to see the screens"
with the screens in its scratchpad has shown nothing.
