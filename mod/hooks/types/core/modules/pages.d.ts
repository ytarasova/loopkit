import type { Here, Loopkit } from "../index";
import { type Own, type Page } from "../page";
import type { Ports } from "../ports";
import { type LkRecord } from "../records";
/** The page of `session` as it would be built now, and the folder it was built from. The working folder's work time counts only for the session this host works for. */
export declare function freshPage(ports: Ports, session: string, here?: boolean): Promise<{
    fresh: Page;
    kept: Page | undefined;
    own: Own[];
}>;
/** Why `session`'s page is not whole or not current (page.ts pageCheck); none with no pages folder wired. `folder`: the pages as already read. */
export declare function checkPage(ports: Ports, session: string, read?: Page[], html?: string): Promise<string[]>;
/** What a page check passed over without failing: no marks to check sections by, module scripts nothing could parse. */
export declare function pageNotes(ports: Ports, session: string, html?: string): Promise<string[]>;
/**
 * The page failures that stop a work item's step from closing, or its finish from being sent (`finish`: its parent's page
 * too). Pages apply only to an item with a parent, in a repo that has pages (the folder holds at least one); a root item
 * and a repo without pages close and finish normally.
 */
export declare function gateFailures(ports: Ports, item: string, records: LkRecord[], finish?: boolean): Promise<string[]>;
/**
 * Refuses a session that is not the terminal session this process runs in, when the host names it; none known allows it.
 * `own`: the caller names its own session (item new, decide session), so a mismatch is a mistake and the fix is named
 * (`decide`: loopkit decide session <terminal>; `new`: --session <terminal>). Else the fix is named only when the
 * refused session is the focused work item's.
 */
export declare function requireHost(ports: Ports, session: string, own?: "decide" | "new"): Promise<void>;
/** Builds and keeps `session`'s page; `published`, the link its copy was just published at. */
export declare function writePage(ports: Ports, session: string, published?: string): Promise<Page>;
/** The session that names the focused work item's page. */
export declare function focusedSession(h: Here): Promise<string>;
export declare function pagesOps(h: Here): Pick<Loopkit, "page" | "pageCheck" | "pageNotes" | "pageCounts" | "pageGate">;
