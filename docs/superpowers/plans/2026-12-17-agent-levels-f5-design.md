# F5: `page --check` checks that the page renders

Written on opus before the build; one sonnet step. From the parent (chief-of-agents), 2026-12-17: an L2 page rendered
empty for 2.5 hours because of a missing comma in its data, while its version kept updating, so the freshness checks
passed. Ships as 0.15.5, after `kit-levels-mod`'s 0.15.4.

Repo rules: the top of `2026-12-16-agent-levels-plan2-fixes.md` (hexagon words, person-facing words in
`src/core/words.ts`, adapters through `Proc` with argv).

## What `page --check` adds

Besides the record checks it runs now, it reads the page's HTML, `<session>.html` in the pages folder, or the file
named by `--html <file>` (a saved copy of a published page, for example), and fails when:

1. **A script does not parse.** Every inline `<script>` with no `src`: a classic script (no `type`, or
   `text/javascript`) is compiled and never run (`new Function(text)`); `application/json` and `application/ld+json`
   blocks are parsed with `JSON.parse`; `type="module"` scripts (published artifact pages often use them; the parent,
   2026-12-17) are parsed without running by a module parser the adapter is given: `pagesFrom(env, proc,
   parseModule?)`, and `src/cli.ts` (the one place allowed `Bun.`) passes `text => void new Bun.Transpiler({ loader:
   "js" }).scan(text)`, which throws on a syntax error. Where no parser is given (the mod's sandbox), a module script
   is never passed silently: the output says `module script <n> not checked`. The failure names the script (its index, and its `id` if any) and the parser's
   message.
2. **A required section is missing.** loopkit's own HTML (`pageHtml`) marks its sections with `data-loopkit`: the
   header `data-loopkit="header"` holding the as-of and the last event (the last event only when the page has one),
   `data-loopkit="own"` and `data-loopkit="children"`. Each missing one is named. A page with no `data-loopkit`
   marks at all (a page another tool made) is checked for its scripts alone, and the message says its sections were
   not checked; a port that wants the full check writes the same marks (README).
3. **No HTML.** `<session>.html` missing beside its `.json`: "page "<s>" has no HTML".

The message: what is broken, at most two short sentences, for example `page "orch" does not render: its script 2
("data") does not parse: Expected ',' or ']' after array element.` and `page "orch" lacks its children section.`

## Where it lives

- Adapter, `src/adapters/pages.ts`: the pages port gains `htmlOf(session): Promise<string | undefined>` (reads the
  file through `Proc`), and a pure exported `renders(html): string[]` that lists the problems (scripts by a small
  scan for `<script ...>...</script>`, case-insensitive; marks by attribute). The parse lives in the adapter: it is
  how this host reads HTML.
- Core: `checkPage` adds the adapter's problems (through the port, as `pages.renders?(session, file?)` or the two
  calls above), with the words in `PAGES` (`unparsed`, `lacks`, `noHtml`, `unmarked`).
- `pageHtml` gains the three `data-loopkit` marks. Pages built before 0.15.5 lack them: the check says to rebuild
  (`loopkit page`) in the same message.
- CLI: `page --check [<session>] [--html <file>]`.

## Tests (failing first)

- `test/adapters/pages.test.ts`: a page whose `<script>const data = [1, 2 3];</script>` fails, naming the script and
  the parser's message; a JSON block with a missing comma fails; a page from `pageHtml` passes; a page with the
  children mark removed fails naming the children section; a page with no marks and a good script passes with the
  "sections not checked" note only if that is designed as a pass (it is: a note, not a failure, written in the
  output); `--html` reads the named file; a missing `.html` fails.
- `test/core/page.test.ts`: `checkPage` carries the render problems.

## Live and signal

- Go-live: the merge commit on `main`, tagged `v0.15.5` with its GitHub release.
- Signal, Success (window: the first hour; source: command output from `main`, the parent's reply): `page --check
  --html <copy>` on a deliberately broken copy of a real page (a comma removed from a script data array) exits 1
  naming the script error; `page --check loopkit-orchestrator` on the parent's real page passes (after it rebuilds
  its page on 0.15.5, so it carries the marks) or names exactly what is missing. Failure: the broken copy passes, or
  the real page fails for a reason that is not true.
