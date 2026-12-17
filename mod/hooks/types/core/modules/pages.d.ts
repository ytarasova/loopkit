import type { Here, Loopkit } from "../index";
import { type Own, type Page } from "../page";
import type { Ports } from "../ports";
/** The page of `session` as it would be built now, and the folder it was built from. The working folder's work time counts only for the session this host works for. */
export declare function freshPage(ports: Ports, session: string, here?: boolean): Promise<{
    fresh: Page;
    kept: Page | undefined;
    own: Own[];
}>;
/** Why `session`'s page is not whole or not current (page.ts pageCheck); none with no pages folder wired. */
export declare function checkPage(ports: Ports, session: string): Promise<string[]>;
/** Refuses a session that is not the terminal session this process runs in, when the host names it; none known allows it. */
export declare function requireHost(ports: Ports, session: string): Promise<void>;
/** Builds and keeps `session`'s page; `published`, the link its copy was just published at. */
export declare function writePage(ports: Ports, session: string, published?: string): Promise<Page>;
/** The session that names the focused work item's page. */
export declare function focusedSession(h: Here): Promise<string>;
export declare function pagesOps(h: Here): Pick<Loopkit, "page" | "pageCheck" | "pageCounts">;
