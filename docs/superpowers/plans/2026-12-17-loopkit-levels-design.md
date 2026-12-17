# loopkit levels and evidence per layer (design and plan)

Written 2026-12-17 by `kit-agent-levels` (L3, parent `loopkit-orchestrator`), on Opus as the design step; every build step
runs on sonnet. Base: `main` = `release/0.14` = `v0.14.6` (`81ad5e3`). It was designed as 0.14.6 (on
`kit/agent-levels-after-f5`) before the sizing rule took that number. The release number is 0.14.7 unless `kit-levels-mod`'s
open #59 merges first, then 0.14.8; written `<V>` below. The levels' gate constant and the version bump land in piece 1.

The ask (loopkit-orchestrator, the owner's "okay", then "there is no usage freeze - keep going"):
1. a goal names its level and parent;
2. the progress file records report lines per merge;
3. `check-goal.py` refuses a ticked step whose merge has no live and signal line, or a `none: <reason>`;
4. the orchestrate (L2) and supervise (L1) skills on 0.14, with the level table.

There is no mod and no hooks. The worktree cleanup the first draft carried shipped in 0.14.6.

## Version numbers (the parent's ruling, 2026-12-17)

Whichever piece, ours or `kit-levels-mod`'s, is ready to merge first takes the next number ("always keep shipping!"); no
piece waits to keep an order. The version bump is the last edit before merge, rebased on the current main:
- `plugin.json`;
- `config.KIT`;
- the CHANGELOG heading;
- the piece's gate constant.

Each merged piece is a release: tag, GitHub release as Latest, `release/0.14` fast-forwarded to main, and its signal. Each
merge is told to `kit-levels-mod` with its version and commit. The builder writes the gate with a placeholder version,
`(0, 14, 99)`, and the CHANGELOG section under `## Unreleased`; the bump replaces both.

## The version gate

`check-pr.py` gains `LEVELS = (0, 14, <n>)` beside `LIVE`, `LADDER` and `SIZING`, and `config.KIT` becomes `"<V>"`. Every
new check runs only when `check_pr.owner_rules(master, LEVELS)`. A goal on an earlier Kit prints exactly what it printed
under v0.14.6 (compared output, as 0.14.6 did).

## 1. Level and parent (master plan header)

The two lines go in the master plan's header, not the goal text. The goal templates sit near `/goal`'s 4,000 characters
(the parent agreed).

- `templates/master.md` header, after `Kit: {{KIT}}. Ends at: {{ENDS_AT}}.`: `Level: {{LEVEL}}. Parent: {{PARENT}}.`
- `new-goal.py --level L0|L1|L2|L3` (default `L3`) and `--parent <session>`.
  - `--parent` is required unless `--level L0`, and refused with `--level L0`.
  - L0 writes `Parent: none (L0 reports to the owner)`.
- `check-goal.py` fails when:
  - the master plan has no `Level: L0|L1|L2|L3`;
  - the level is L1 to L3 and `Parent:` is missing or empty;
  - L0 names a parent other than `none`.

  A parent is one session-name token: letters, digits, `.`, `_` and `-`.
- Message example: `master plan names no level: add "Level: L3. Parent: <session>." to its header (L1 reports to L0; L3 to
  its L2, or to the L1 in a repo with no L2).`

## 2. Report lines (`## Reports` in the progress file)

`templates/progress.md` gains `## Reports` after `## Owner corrections`. It holds every report the session sends its
parent, one line each, newest last, written only by `progress.py`:

```
- 2026-12-17 05:10 UTC: finish merged: #61: PR #61 merged at 3f2a9c1
- 2026-12-17 05:12 UTC: live merged: #61: v0.14.7 at 3f2a9c1 on main
- 2026-12-17 05:40 UTC: signal merged: #61: Success: check-goal refused the step missing its signal, passed it with one
- 2026-12-17 05:41 UTC: live merged: #62 none: a docs-only change, nothing deploys
- 2026-12-17 06:00 UTC: blocker: the deploy pipeline is red on main
```

- **Kinds:** `blocker`, `decision`, `finish`, `live` and `signal`.
- **Merge numbers:** `finish`, `live` and `signal` carry `merged: #<n>`; `blocker` and `decision` may.
- **`none: <reason>`:** `live` and `signal` may carry it in place of the text.

`progress.py report <kind> [<n>] [--none "<reason>"] "<text>"` writes the line at the end of `## Reports`. If the section
is missing, it makes one after `## Owner corrections`. It refuses:
- an unknown kind;
- `finish`, `live` or `signal` without a number;
- `--none` on another kind, or with an empty or blank reason;
- a multi-line text.

Sending the report to the parent stays the session's own step (the host's message, e.g. `ade send`), named in the
orchestrate skill. The Reports stamps join the "no stamp ahead of the clock" check.

## 3. The close check

In `check-goal.py`'s ticked-step loop, for goals on Kit `<V>` or later, a ticked `Plan N step M` names its merge:
`merged: #<n>`, or `merged: none: <reason>` for a step that merged nothing, such as one landed in a set merged later.

- No `merged:`: `Plan 1 step 2 names no merge: add "merged: #<n>" (or "merged: none: <reason>") to its line.`
- `merged: none:` with an empty reason: `Plan 1 step 2 has "merged: none" with no reason: say why nothing merged.`
- `merged: #12` with no `live merged: #12` line in Reports: `Plan 1 step 2 (merge #12) has no live report: run
  progress.py report live 12 "<where it runs>", or report live 12 --none "<why it is never live>".` The same for `signal`.
- A `live` or `signal` line whose `none:` reason is empty fails like the `--none` refusal.

0.14.5's evidence-file `Live:` and `Signal reading:` checks stay as they are.

## 4. The skills (text)

- **`skills/orchestrate/SKILL.md`** (new on 0.14; L2). Adapt main-0.15's text (in git history at `3531f40`) with
  `ee456eb`'s level rows. Every 0.15 CLI and mod part is replaced by the 0.14 kit:
  - goals from `write-goal`;
  - state in each goal's progress file;
  - reports via `progress.py report` plus the host's message to the parent;
  - the chain as finish, live and signal lines;
  - `check-goal.py` as the close check.

  Include the level table and: "Only L0 reports to the owner directly. A repo with no L2 has its goal sessions as L3, with
  the L1 as their parent."
- **`skills/supervise/SKILL.md`** (new on 0.14; L1), from branch `kit/levels-supervise` (closed #49). Its mod parts are
  cut: `/loopkit level`, the scheduled roll call, pages and the status line. The L1 reads each L2's and L3's progress file
  and `## Reports` on its own schedule.
- **`skills/write-goal/SKILL.md`**: a short "Levels and reports" paragraph pointing to both skills.
- **`README.md`**: the skills list and an agent-levels paragraph.
- The goal templates are untouched.

## Plan (0.14.6's rules: an Estimate per step, at most 4h, shipped as each finishes)

Each piece is its own PR to `main`. After each merge, `release/0.14` is fast-forwarded to the merge commit with a plain
push, checked as an ancestor first. The tag `v<V>` goes on the last piece's merge, then the release and the signal. Pieces 1
and 4 run side by side; pieces 2 and 3 follow 1, since they touch the same files. Total about 6h, under the 16h a task may
take.

1. Level and parent: the gate, `config.KIT`, `plugin.json` `<V>`, a CHANGELOG `<V>` section, `templates/master.md`,
   `new-goal.py --level/--parent`, the check-goal level checks; tests red first, the old-Kit output diff, mutants. Proves
   UC1. Model: sonnet. Estimate: 1h 30m. Lands: main.
2. Report lines: `templates/progress.md` `## Reports`, `progress.py report`, the stamp check; tests red first, mutants.
   Proves UC2. Model: sonnet. Estimate: 1h 30m. Lands: main.
3. The close check: `merged:` on ticked steps, live and signal lines per merge; tests red first, the old-Kit diff,
   mutants. Proves UC3. Model: sonnet. Estimate: 1h 30m. Lands: main.
4. The skills: orchestrate and supervise on 0.14, the write-goal paragraph, README; text only. Proves UC4. Model: sonnet.
   Estimate: 1h. Lands: main.
5. Release: tag `v<V>` on the last merge, GitHub release as Latest, the signal on a real goal's copy, in which a ticked
   step missing its signal line is refused and passes once `progress.py report signal` adds it. Model: opus
   (orchestration). Estimate: 30m. Lands: main.

Use cases:
- **UC1:** a goal author's plan names its level and parent, or is refused with the fix.
- **UC2:** a session records each report with the clock's stamp, and bad reports are refused.
- **UC3:** a step closes only with its merge's live and signal lines (or a reason).
- **UC4:** an L1 and an L2 on the 0.14 kit find their skill and the level table.

Every PR body passes `check-pr.py`. Each piece gets one fresh review on sonnet, a context that did not write it.
