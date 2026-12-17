# loopkit pages per layer on the 0.14 kit (design and plan)

Written 2026-12-17 by `kit-agent-levels` (L3, parent `loopkit-orchestrator`), on Opus as the design step; build steps run
on sonnet. Base: `main` (the 0.14 line, from `v0.14.6`). The ask (chief-of-agents through the parent): a page template with
the children's roll-up, and `check-page.py` for currency and render, with `--html`. Pages stay frozen for publishing
(nothing goes to claude.ai); the template and the checker are code and go ahead. It reuses what loopkit 0.15.5 proved:
F5's render check, and the page's `data-loopkit` marks.

It needs the levels work's `Level:` and `Parent:` header lines (levels piece 1). Piece 1 of this plan starts after that
merges. Release numbers follow the parent's ruling: whichever piece is ready to merge first takes the next number, the bump
is the last edit, and each merged piece is a release.

## The page

`skills/write-goal/scripts/page.py <slug> [<date>] [--session <name>] [--out <file>]` writes one goal's page as static
HTML. It has no script of its own, so it renders the same in any viewer and nothing in it can fail to parse. The default
path is `<plans_dir>/<date>-<slug>-page.html`. The page is built from the goal's master plan and progress file, and the
template is `skills/write-goal/templates/page.html` (repo copies in `.claude/loopkit/` win, as for the other templates).

The page has three sections, each marked:

- **`data-loopkit="header"`:** the title, `Level` and `Parent` from the master plan, and `As of <stamp> UTC`. The stamp
  is the progress file's `**Now (...)**` stamp, never the clock, so the page says how current it is. The tracking link and
  the ETA come from the progress file's Tracking line when there is one.
- **`data-loopkit="own"`:**
  - the Now text;
  - Waiting on;
  - In flight;
  - What is left (with times left);
  - Steps with their ticks and `landed:`/`merged:`;
  - the `## Reports` lines when the file has them.
- **`data-loopkit="children"`:** the roll-up. With `--session <name>` (the page's own session), every goal in
  `plans_dir` whose master plan says `Parent: <name>` gets one row:
  - goal (slug and title);
  - level;
  - its Now stamp and text, cut to 160 characters;
  - steps ticked of total;
  - its last report line;
  - its page's file name when that page exists.

  When no goal names it, or no session is given, the section reads "No children."

All text is HTML-escaped, so a goal's own words never become markup. The page keeps under 200 KB; a longer Log is not
shown. Only the state is shown, not the history.

## The checker

`skills/write-goal/scripts/check-page.py <slug> [<date>] [--html <file>]` exits 1 on any failure, prints one line per
failure, and prints `ok` otherwise.

1. **The HTML.** Read the default path or `--html <file>`, which is opened as a file even when the name is `-`. A missing,
   unreadable, empty or blank file fails: `page "<slug>" has no HTML at <path>.` or `... has an empty HTML.`
2. **Render.**
   - `<!-- -->` comments are stripped first, so a commented-out script is not checked.
   - Each required mark must be an attribute of an element, not text: `data-loopkit="header"`, `"own"` and `"children"`.
   - Inline `<script type="application/json">` and `importmap` blocks must pass `json.loads`.
   - Inline classic scripts (no type, or a JavaScript type, matched as a whole attribute name) are checked with
     `node --check` on a temporary file when `node` is on PATH. Without node, each gets the note `script <n> not checked
     (no node)`.
   - `type="module"` gets `node --check --input-type=module` through stdin.
   - Other types get a note.

   Messages are at most two short sentences: `page "<slug>" does not render: its script 2 ("data") does not parse: <the
   parser's first line>.`
3. **Currency.**
   - The page's `As of <stamp> UTC` must be at or after the progress file's Now stamp: `page "<slug>" is out of date: as of
     <page stamp>, the progress file at <now stamp>; rebuild it with page.py <slug>.`
   - With `--html` and no slug, only the render check runs.

`progress.py` (after any stamp) also runs `check-page.py` when the goal's page file exists. It prints that check's failures
after check-goal's, as a reminder to rebuild; the stamp stands.

## Plan (0.14.6's rules)

Each piece is its own PR to `main`, shipped as its evidence is in, with one fresh sonnet review. Total about 4h 30m.

1. The page: `templates/page.html`, `page.py` with header and own sections, escaping, the default path; tests red first
   (a goal's page shows its Level, Parent, Now and steps; `<b>` in a Now text appears escaped; a page has all three marks).
   Proves UC1. Model: sonnet. Estimate: 1h 30m. Lands: main.
2. The roll-up: `--session` and the children section; tests (two child goals and one unrelated goal give two rows, with
   ticked of total and the last report; no children reads "No children."). Proves UC2. Model: sonnet. Estimate: 1h.
   Lands: main.
3. The checker: `check-page.py`, with render (comments, marks, JSON, node or the note) and currency, `--html`, and
   `progress.py`'s reprint. Tests red first, including a broken data array (a comma removed) failing and naming the
   script, a commented-out broken script passing, `--html -` failing, a page older than its Now failing, and a rebuilt
   page passing. Proves UC3. Model: sonnet. Estimate: 1h 30m. Lands: main.
4. Release and signal: on a real goal, `page.py` builds its page and `check-page.py` passes. A copy with one comma removed
   from an added data script fails naming the script, and a stale copy fails naming both stamps. Model: opus
   (orchestration). Estimate: 30m. Lands: main.

Use cases:

- **UC1:** a goal session builds its page from its own files.
- **UC2:** an L2 or L1 page rolls up its children.
- **UC3:** a session learns its page is broken or out of date, with the fix in one line.
