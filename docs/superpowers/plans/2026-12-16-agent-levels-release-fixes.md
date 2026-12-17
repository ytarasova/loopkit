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

Write the failing test first for 1, 2, 4 and 5, see each fail, then fix.

## Round 2 (the fresh review of PR #52 at 89e91b5)

Tests first, each seen failing before the fix.

1. **A goal's own page refused inside tmux (important).** The host check applies only when this store holds none of
   the session's work items: a store holding the session's items builds its page whatever the terminal is called (a
   goal named by its item id, a subagent in the goal's tmux session). An empty store, or one holding only other
   sessions' items, building a session that differs from the host is refused, as now. `loopkit page` exits 1 when it
   refuses. Tests: with host `kit-agent-levels`, a store holding item `goal-x` (no session set) builds page `goal-x`;
   an empty store building `orch` with host `goal-a` is refused, exit 1 through the CLI with `TMUX` set (fake `Proc`
   or a fake host in the kit).
2. **tmux names another session (important), `hostSession` in `src/adapters/pages.ts`.** Run `tmux display-message -t
   <TMUX_PANE> -p '#S'`; no host name when `TMUX` or `TMUX_PANE` is unset. Test with a fake `Proc` that the argv holds
   `-t` and the pane.
3. **The tmux call can hang every command (important).** `Ports.host` becomes a function `() => Promise<string |
   undefined>`, called only when a page is built; the adapter call has `{ timeoutMs: 2000 }` and gives `undefined` on
   a timeout or a non-zero exit. Test: a command that builds no page never calls it; a timeout gives no host name.
4. **The hand-off comes only with the finish (important).** Split where the goal works out of `Ports.merged`:
   `Ports.place?: () => Promise<{ text } | { why }>` (the adapter's `the worktree <path> on branch <branch>`).
   `finish`, `live` and `signal` each end with the place line: `<place> is yours to remove` when the work item is
   done, else `<place> stays with this goal: it goes on`. The skill says the parent removes a worktree only on a
   report that says it is its to remove, and that a goal's last report of its last merge carries it. Tests: a
   `signal` from a done item hands off; a `live` from an item not done says it stays.
5. **Docs (important).** `skills/orchestrate/SKILL.md` and `README.md`: the finish names the worktree path and branch,
   and hands the worktree off only when the work item is done; a session's name is its ade (tmux) session's name.
   The `notHost` words say the same and the `notOwnStore` words add "make your standing item first".
6. **Nits.** `test/adapters/send.test.ts`: the `other` case asserts the place's path, not the pull request's branch,
   or is dropped. `outcome.ts`: read the store once for the finish. `CHANGELOG.md` 0.15.2: rewrap to the file's width
   and say the new behaviour in one paragraph.

7. **Seeding a claimed session (the parent, 2026-12-16).** Item 1 lets a store holding the session's items build its
   page, so a child could seed one with `item new --session <parent>`. Apply the host check where a session is set:
   `item new --session <s>` and `decide session <s>` are refused when the host name is known and differs from `<s>`
   (words in `PAGES` or `PARENT`, naming the terminal session). Not `decide parent`: a parent is who the goal reports
   to and always differs from its own terminal. With no host name known (outside tmux, or `TMUX_PANE` unset) both are
   allowed: the stated ceiling, in README and CHANGELOG. Tests: with host `kit-agent-levels`, `item new --session
   loopkit-orchestrator` is refused and `--session kit-agent-levels` is made; `decide session loopkit-orchestrator` is
   refused; with no host, both are allowed.

Done when: `bunx tsc --noEmit` clean; `bun test test/core/send.test.ts test/core/page.test.ts test/adapters/send.test.ts
test/adapters/pages.test.ts test/core/hexagon.test.ts` and the test file holding item 7's tests pass; `bun run
build:mod` run; nothing committed.

## Round 3 (the re-review of PR #52 at e2d4f29)

1. **The shared store defeats the host check (important).** A repo's worktrees share one store, so the parent's
   standing item is in every child's store and round 2's "only when the store holds none of the session's work" never
   fires: inside tmux as `kit-agent-levels`, `LOOPKIT_SESSION=orch loopkit page` built `orch`. Rule instead: whenever
   the host name is known, `writePage` refuses a session that differs from it (round 1's rule), whatever the store
   holds. To keep a goal named by its item id building its own page inside tmux, `item new` with neither `--session`
   nor `LOOPKIT_SESSION` records the host name as the item's session when one is known. Tests first: the reviewer's
   scratch case (an item `l2 --session orch` made with no host; then host `kit-agent-levels`, `ports.session = "orch"`,
   building `orch` is refused); `item new` inside tmux with no session given records the host name, and its page
   builds; with no host name known, everything is allowed as before (the ceiling).
1a. **An existing item named for another session (the parent).** An item whose recorded session differs from the host
   name: its page build is refused, exit 1, with words that name the fix, `loopkit decide session <host name>`; after
   that decide the page builds. Tested both ways.
2. **Nit.** `skills/orchestrate/SKILL.md`: the L3 runs `item new --parent <L2> --session <its own session>` in its own
   session; the L2 never makes an item under a child's session.

Done when: tsc clean; `bun test test/core/send.test.ts test/core/page.test.ts test/adapters/send.test.ts
test/adapters/pages.test.ts test/core/hexagon.test.ts` pass; `bun run build:mod` run; nothing committed. Then `bun run build:mod`.
