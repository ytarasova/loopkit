# Release branch: two finish fixes and two skill lines

Design for one sonnet build step, on branch `kit/agent-levels-release`. Repo rules: see the top of
`2026-12-16-agent-levels-plan2-fixes.md` (the hexagon test: `src/core` names no git, commit, branch, chain, claude, PR,
gh, github, bun, node; person-facing words live in `src/core/words.ts`; adapters reach files and programs only through
the `Proc` port, argv only).

Found by the parent while reading PR #48's signal (2026-12-16 23:31 UTC).

## 1. The finish text runs its parts together

`send finish` in `src/core/modules/outcome.ts` appends the code host's text after a newline (`body += \n...`); the
transport shows it on one line as `merged (plan 2)merged: https://...`. Join with `; ` instead, on one line. Test
(`test/core/send.test.ts`): the message sent for a finish holds `<text>; merged: <link>`, and no newline.

## 2. The finish offers a worktree the goal still uses

`ghMerged` in `src/adapters/send.ts` ends its text with `the worktree on branch <PR head> is yours to remove`, which
names the pull request's branch, not where the goal works, and offers it even while the goal goes on.

- `Ports.merged` returns `{ text, place }` (or `{ why }`): `text` is `merged: <url> at <merge commit>`; `place` is
  where this goal works, as the adapter says it: `the worktree <path> on branch <current branch>`, from `git rev-parse
  --show-toplevel` and `git rev-parse --abbrev-ref HEAD` (refuse with `why` if either exits non-zero).
- The core decides the hand-off: when the work item is done (its derived state's `done`), the finish adds
  `<place> is yours to remove`; otherwise `<place> stays with this goal: it goes on`. Both words in `SEND`.
- Tests: core (`test/core/send.test.ts`, with a fake `merged`): a finish from an item not done says the place stays and
  never says "yours to remove"; from a done item it hands the place off. Adapter (`test/adapters/send.test.ts`, fake
  `Proc`): `place` names the top-level path and the current branch, not the pull request's head branch.

## 3. Two lines in `skills/orchestrate/SKILL.md`

- Sessions start with `ade new`, which runs `claude --dangerously-skip-permissions` through `ADE_AGENT`; never start
  one without it.
- Every subagent prompt carries two rules: files are read and changed with the Read, Edit and Write tools only, never
  `sed -i`, python or node file writes, heredocs, `>`, `>>` or `tee` into files (Bash runs programs); and heavy checks
  run one at a time machine-wide as `heavy <who> <command...>`.

## 4. A page built while claiming another session

The parent's correction (23:32 UTC): a child built its parent's page by setting `LOOPKIT_SESSION` to the parent's
name. Today `writePage` in `src/core/modules/pages.ts` refuses only when `ports.session` differs from the session
built, or when the store holds none of the session's items and the kept page lists some. Add: when the store holds
any work items and none of them belongs to the session being built (by `pageNameOf`), refuse, with words in `PAGES`
saying a page is built only by its own session, from a store holding its work, or by a session with no work items of
its own in a store that holds none. Test (`test/core/page.test.ts`), failing first: a store holding only goal-a's item,
with `ports.session` set to `orch`, refuses to build `orch`'s page; a store holding no items builds `orch`'s page (an
L2 with no work items of its own still builds its page). Pages stay cooperative: the README's trust note stays true.

## 5. An empty store claiming another session (the parent, 23:36 UTC)

Item 4 leaves a hole: an empty store with `LOOPKIT_SESSION=<parent>` still builds the parent's page. Close it with the
host's own session name, when the host knows it:

- `Ports.host?: string`: the name of the terminal session this process runs in. `src/cli.ts` sets it when `TMUX` is
  set, from `tmux display-message -p '#S'` through the `Proc` port (argv; trimmed; left unset when it exits non-zero
  or prints nothing). The helper lives in an adapter (for example `src/adapters/pages.ts`, `hostSession(env, proc)`).
- `writePage` refuses when `ports.host` is set and the session being built differs from it, whatever the store holds
  (words in `PAGES`). With no host name known, items 4's rules alone apply.
- Tests, failing first: an empty store, `host` = `goal-a`, building `orch` is refused; an empty store, `host` =
  `orch`, building `orch` builds; the adapter returns the tmux name from a fake `Proc` and nothing when `TMUX` is unset.
- `CHANGELOG.md` (Unreleased) and README's trust note: the known ceiling: outside tmux the host's session name is
  unknown, so an empty store can still claim another session's name; pages stay cooperative.

Write the failing test first for 1, 2, 4 and 5, see each fail, then fix. Then `bun run build:mod`.
