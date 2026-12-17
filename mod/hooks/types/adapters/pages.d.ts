import type { Page, Render } from "../core/page";
import type { Ports, Proc } from "../core/ports";
/** How far a page may trail what it reflects, by default: 30 minutes. */
export declare const LAG_MINUTES = 30;
/** One page as a person reads it: its as-of and last event, its own items, its children, what it sent and received. */
export declare function pageHtml(p: Page): string;
/**
 * What a page's HTML holds that stops it rendering: each inline script (no `src`, not in a comment) that does not parse, never
 * run (classic JavaScript types: `new Function`; JSON and importmap blocks: `JSON.parse`; module: `parseModule`, which throws
 * on a syntax error, else listed in `unchecked`; any other type, or a compile that is not a SyntaxError: listed in `skipped`),
 * and each `data-loopkit` section mark (an attribute of an element, not text) it lacks (`unmarked`: it has none at all, a page
 * another tool made; `old`: and its title is loopkit's own, built before the marks).
 */
export declare function renders(html: string, parseModule?: (text: string) => void): Render;
/**
 * The terminal session this process runs in: tmux's own name for its pane's session; none when TMUX or TMUX_PANE is
 * unset (tmux would name the most recent session), when tmux takes over 2 s, fails or prints nothing.
 */
export declare function hostSession(env: Record<string, string | undefined>, proc: Proc): Promise<string | undefined>;
/**
 * The folder LOOPKIT_PAGES names, else `<git common dir>/loopkit/pages` (shared by a repo's worktrees), read and written
 * through argv only; the lag is LOOPKIT_PAGE_LAG minutes (default 30). A page that does not read as one is left out.
 */
export declare function pagesFrom(env: Record<string, string | undefined>, proc: Proc, parseModule?: (text: string) => void): NonNullable<Ports["pages"]>;
