# Plan 3, the parts kept by kit-agent-levels: design

Written on opus before the build; the build is one sonnet step. Branch `kit/agent-levels-plan3` off `main` (0.15.2).
Inputs: the master plan's A18, A19 (plan 3 part) and "Plan 3 additions"; `2026-12-16-agent-levels-plan3-design.md`
section 3 and the "Pages and the chain" hook of section 4; follow-ups F1 and F2. The rest of plan 3 (levels, loops,
the L1 skill, the code-edit and opus-dispatch hooks) is `kit-levels-mod`'s (PR #53 open, touching
`mod/hooks/loopkit.ts`, `levels.ts`): keep edits to `mod/hooks/loopkit.ts` to the few lines named below.

Repo rules: the top of `2026-12-16-agent-levels-plan2-fixes.md` (hexagon: `src/core` names no git, commit, branch,
chain, claude, PR, gh, github, bun, node; person-facing words in `src/core/words.ts`, never "stale"; adapters reach
programs only through `Proc`, argv). The mod runs in the mods sandbox: no `process`; programs through `procOf($)`;
environment through `$.env.get`.

## 1. A step's close waits for its merges' go-live and signal (core, A19)

`iter close` (the close gate in `src/core/index.ts`) is refused while the work item has a delivered `finish` report
for a change with no delivered `live` and no delivered `signal` for the same change. The refusal names each change
and what it lacks ("merge 52: no go-live, no signal reading"), and the fix (`loopkit send live|signal <text> --merged
<change>`). Words in `SEND` or `PAGES`. Tests (`test/core/send.test.ts` or a new `test/core/chain.test.ts`), failing
first: an item with a finish for 7 and nothing after it cannot close a step; with live only, still refused, naming the
signal; with live and signal, it closes; an undelivered live does not count.

## 2. Status line page items (core function, mod draw)

- Core, `src/core/page.ts`: `pageCounts(session, folder, failing)` → `{ outOfDate, decisions, handedOff }`:
  `outOfDate`, the number of pages among this session's and its children's that `failing` names (the caller passes
  the sessions whose `pageCheck` fails); `decisions`, received `decision` reports on this page and its children's
  pages with no `acked`; `handedOff`, received `finish`, `live` or `signal` reports on this page whose text says the
  worktree is the parent's to remove (the `SEND` hand-off words), with no `acked`. Pure; tested in
  `test/core/page.test.ts`.
- Mod: the status facts gain these three counts when a pages folder and a session are known; `draw.ts` shows each only
  when not zero: `N pages out of date`, `N decisions wait on the owner`, `N worktrees to clean up`. Computed where the
  status is computed now (`show` at `turn.complete`, `session.start`, `/loopkit`). The mod's `loopkit(...)` ports gain
  `pages` (the adapter `pagesFrom`, given an env object read with `$.env.get` for `LOOPKIT_PAGES`, `LOOPKIT_PAGE_LAG`),
  `session` (`LOOPKIT_SESSION`) and `host` (`hostSession`): export what the bundle needs from the mod's core entry.
  A failure to read pages leaves the counts out and logs one line; it never blocks the turn.
- Scope (the parent, 2026-12-17, agreed with `kit-levels-mod`, so `draw.ts` has one editor): all status-line counts
  are this step's, including `kit-levels-mod`'s step 5 (its master plan on `kit/levels-mod`, ask B3, UC-M4: "An L1
  or L2's status line shows `N decisions wait on the owner` and `N finished not cleaned`, each only when not zero").
  So the three texts are `N pages out of date`, `N decisions wait on the owner`, `N finished not cleaned` (the last
  counts `handedOff`: a finished worktree handed to this session and not yet acknowledged as removed). Decisions and
  finished are shown for a session whose level is L1 or L2 when the level is known (`LOOPKIT_LEVEL`, or the level
  `kit-levels-mod`'s `levels.ts` keeps once on `main`), and for any session with a page when it is not; pages out of
  date for any session with a page. `kit-levels-mod`'s step-6 sandbox checks these counts on `main` after this merges.
- Tests: `bun run test:mod` cases: counts drawn when not zero, absent at zero, absent with no pages folder; decisions
  and finished not drawn for a known L3.

## 3. The out-of-date page hook (mod)

A classic `PreToolUse` hook with matcher `{ tool: "Bash" }`, denying there (lesson from `kit-levels-mod`'s review: a
`tool.call` hook on Bash holds every Bash call and turns off its move to the background, see `host.ts`'s note; its
guards do the same). When the command runs `loopkit send finish` or `loopkit iter close` (match
`\bloopkit\b[^;&|]*\b(send\s+finish|iter\s+close)\b`, also through `bun <...>/cli.ts`), the hook runs `pageCheck` for
the session (as `loopkit page --check` would) and, when it fails, returns `{ deny }` naming the failures and the fix
(`loopkit page`, or the parent's page is the parent's to rebuild). A check that cannot run (no pages folder, no
session) allows the call: the core gate still refuses at the command. Every refusal and every allow-on-error is one
line in the mod's log. A new file `mod/hooks/pagehooks.ts` holds it; `loopkit.ts` gains one registration line.
Tests in `bun run test:mod`: a finish on an out-of-date page is denied with the reason; on a current page allowed; a
command that is neither passes untouched; no pages folder allows and logs.

## 4. F1: `plan --check` step kinds (`src/core/plan.ts`)

Read build verbs in the whole step text before `Model:`, not only its title; after `and`/`then` require a build verb
(so "Review and approve the PR" passes); end Steps on any bold line that is not a model line (`**Gates:**` ends it).
Tests in `test/core/plan.test.ts`: "Review: build the adapter. Model: opus" fails; "Review and approve the PR. Model:
opus" passes; a `**Gates:**` line ends Steps; this repo's master plans still pass.

## 5. F2: the host refusal's hint (`src/core/words.ts`, `src/core/modules/pages.ts`)

The refusal suggests `loopkit decide session <terminal>` only when the refused session is the focused item's session;
otherwise it says the session is claimed and names none. CHANGELOG: items made in one tmux session with no `--session`
share that session's page. Tests in `test/core/page.test.ts`.

## 6. Release

Root `.claude-plugin/plugin.json` 0.15.3; CHANGELOG `## 0.15.3` with one bullet per part; after merge: tag `v0.15.3`
on the merge commit, GitHub release from that section. Signal (named in the PR): from `main`, in this worktree inside
tmux, `loopkit iter close` on an item with a finish and no go-live is refused naming the change; the status line
shows the counts in a live session (or, if no live session can be driven, `bun run test:mod` output and the counts
from `pageCounts` on the shared folder); the parent confirms.

Build: one sonnet step, tests first for 1-5; then a fresh opus review, CI, merge, chain.

## Round 2 (the fresh review of PR #55 at 48bc006)

Tests first, each seen failing before the fix.

1. **The hook refuses closes where pages do not apply (important), `mod/hooks/pagehooks.ts`.** Check the page only
   when the target work item (the `--item` named in the command, else the focused one) has a parent, as the core gate
   does; for a finish also check the parent's page, as the core does. Tests: a root item's `iter close --done` passes
   with no pages; an item with a parent and an out-of-date page is refused; an `--item` target is the one checked.
2. **The hook matches quoted text (important).** Match only when `loopkit` (or `bun[x] [run] <path>/cli.ts`) is the
   program: at the start of the command or right after `;`, `&`, `|`, `(` or a newline, after optional `NAME=value`
   assignments. Tests: `git commit -m "loopkit send finish"`, `grep -rn "loopkit iter close" docs` and a heredoc
   commit holding the words pass; `loopkit iter close --done`, `X=1 loopkit send finish x --merged 7`, `cd a &&
   bun src/cli.ts iter close` are checked.
3. **F2 dropped the fix (important), `src/core/modules/pages.ts`, `words.ts`.** `requireHost` takes `own`: true for
   `item new` and `decide session` (the caller names its own session: a mismatch is a mistake, and the words give
   `loopkit decide session <terminal>` or `--session <terminal>`); for `page`, the hint only when the refused session
   is the focused item's, else "claimed". Tests: `decide session kit-agent-levle` in tmux `kit-agent-levels` is
   refused naming `kit-agent-levels`; `item new --session x` names `--session kit-agent-levels`.
4. **The close gate and the hand-off (important).**
   - Scope: a close is refused only for finishes recorded since the iteration being closed was opened (its
     iteration record's time), so an old finish never blocks later steps.
   - The way out for a merge that never goes live: `send live <why not> --merged <n>` and `send signal <reading,
     "none"> --merged <n>` count; the words of the refusal say so.
   - The order, in `skills/orchestrate/SKILL.md` and README: merge, `send finish`, `send live`, `send signal` (each
     says the worktree stays), close the step; when that close was the last step (the item is now done), send
     `send finish --merged <n>` once more: it hands the worktree off ("is yours to remove") and counts in the
     parent's "finished not cleaned". `--not-used` closes and `send` itself are not gated; say so.
   - Tests: a finish in iteration 1 with no live does not block closing iteration 2; a finish in the open iteration
     does; a `live` saying it never went live plus a `signal` reading none unblock it; after the last close a second
     finish hands off.
4a. **The parent's checks (2026-12-17).**
   - Scope of both the core gate and the hook: page checks apply only to a work item with a parent, in a repo with
     pages (the pages folder exists and holds at least one page); a root item, and a repo without pages, close and
     finish normally. Tests: both, in core and in the hook.
   - The hook parses the command; text inside quotes never matches. Tests include `git commit -m 'iter close'` and
     `grep 'send finish' docs`.
   - The way out is explicit, never a loophole around the owner's rule ("each merge follows loopkit? evidence, proof
     of work, go live, signal verification"): `send live --none <reason> --merged <n>` and `send signal --none
     <reason> --merged <n>` record the report with a flag `none: true` (schema: optional flag; sample in
     `test/core/schema.test.ts`); the reason is the report's text and must be non-empty (empty or spaces refused,
     tested). A plain `live`/`signal` text never counts as "none". The page shows such a merge as `not live: <reason>`
     / `no signal: <reason>`, distinct from a go-live or a reading, and the parent's roll-up shows the same for the
     child's item. Tests: empty reason refused; `--none` unblocks the close; the page and the parent page show
     `not live: <reason>`.
5. **Nits.** Read the pages folder once per status (pass it to the checks); build the pages port once per environment,
   not per turn; `withPages` reads the `e` copy, not the module cache.

Done when: `bunx tsc --noEmit` clean; `bun test test/core`; `bun test test/adapters/pages.test.ts
test/adapters/send.test.ts`; `bun run test:mod`; `bun run build:mod`; nothing committed.
