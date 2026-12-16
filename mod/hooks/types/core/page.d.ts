import { type LkRecord, type Report } from "./records";
import type { State } from "./derive";
/** The newest event a page reflects: what kind, when, and where (`<page>/<path>`, or the page itself). */
export type PageEvent = {
    kind: string;
    at: string;
    ref: string;
};
/** A report as pages carry it: `id` is `<page>/<path>`; acked when an ack answering it is on any page. */
export type PageReport = {
    id: string;
    from: string;
    to: string;
    what: Report["what"];
    text: string;
    at: string;
    delivered: boolean;
    answers?: string;
    acked?: boolean;
};
/** One work item as its page shows it, its evidence by address (links, and evidence at a fixed version; newest first, at most five). */
export type PageItem = {
    item: string;
    ask: string;
    delivered: number;
    total: number;
    status: string;
    eta?: string;
    evidence: string[];
};
/** A child as its parent's page lists it: read from the child's page as it was at the parent's build. */
export type PageChild = {
    session: string;
    asOf: string;
    url?: string;
    last?: PageEvent;
    items: PageItem[];
};
export type Page = {
    session: string;
    parent?: string;
    asOf: string;
    last?: PageEvent;
    url?: string;
    published?: string;
    items: PageItem[];
    children: PageChild[];
    sent: PageReport[];
    received: PageReport[];
};
/** One work item of the session, with its records and the state derived from them. */
export type Own = {
    item: string;
    records: LkRecord[];
    state: State;
};
/**
 * The page of `session` now: its own items, every page in the folder whose parent is this session as a child (with its
 * as-of, link, last event and items, so the evidence stays on the child's page and the parent links to it), what it
 * sent and what was sent to it, each marked acknowledged when an ack answers it on any page. `last` is the newest of
 * its own events, when its working folder last moved (`worked`), its children's last events and the reports sent to it.
 */
export declare function pageOf(session: string, parent: string | undefined, own: Own[], folder: Page[], now: Date, worked?: string, kept?: Pick<Page, "url" | "published">): Page;
/**
 * Why the page of `session` is not whole or not current, one line each; none when it is. Whole: every page in the
 * folder whose parent is this session is among its children, and every child it lists has a page. Current: nothing it
 * reflects is newer than its as-of by more than `lagMs`: its own records and the last move of its work (`fresh`, the page as it would
 * be built now), a child page's last event, a report sent to it; and its published copy is no older than the page.
 */
export declare function pageCheck(session: string, page: Page | undefined, folder: Page[], fresh: Page, lagMs: number): string[];
/** The page name and parent of a work item's records: its session (else its id) and its parent. */
export declare const pageNameOf: (item: string, records: LkRecord[]) => {
    session: string;
    parent?: string | undefined;
};
