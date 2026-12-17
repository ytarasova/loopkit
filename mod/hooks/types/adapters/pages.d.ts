import type { Page } from "../core/page";
import type { Ports, Proc } from "../core/ports";
/** How far a page may trail what it reflects, by default: 30 minutes. */
export declare const LAG_MINUTES = 30;
/** One page as a person reads it: its as-of and last event, its own items, its children, what it sent and received. */
export declare function pageHtml(p: Page): string;
/**
 * The terminal session this process runs in: tmux's own name for its pane's session; none when TMUX or TMUX_PANE is
 * unset (tmux would name the most recent session), when tmux takes over 2 s, fails or prints nothing.
 */
export declare function hostSession(env: Record<string, string | undefined>, proc: Proc): Promise<string | undefined>;
/**
 * The folder LOOPKIT_PAGES names, else `<git common dir>/loopkit/pages` (shared by a repo's worktrees), read and written
 * through argv only; the lag is LOOPKIT_PAGE_LAG minutes (default 30). A page that does not read as one is left out.
 */
export declare function pagesFrom(env: Record<string, string | undefined>, proc: Proc): NonNullable<Ports["pages"]>;
