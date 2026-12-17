import { type LkRecord, type Report } from "./records";
import type { State } from "./derive";
/** What reading a page's HTML found (the adapter's word): scripts that do not parse (`n` from 1), sections it lacks, whether it has no marks at all, module scripts not checked. */
export type Render = {
    scripts: {
        n: number;
        id?: string;
        error: string;
    }[];
    missing: string[];
    unmarked: boolean;
    unchecked: number[];
    noHtml?: true;
    /** The HTML is blank. */ empty?: true; /** No marks, and loopkit's own title: built before the marks existed. */
    old?: true;
    /** Scripts passed over: of a type nothing here parses (`type`), or that could not be compiled here (no `type`). */ skipped?: {
        n: number;
        type?: string;
    }[];
};
/** An event a page reflects: what kind, when, and where (`<page>/<item>/<path>`, or the page itself). */
export type PageEvent = {
    kind: string;
    at: string;
    ref: string;
};
/** A report as pages carry it: `id` is `<page>/<item>/<path>`; acked when an ack its receiver sent answers it. */
export type PageReport = {
    id: string;
    from: string;
    to: string;
    what: Report["what"];
    text: string;
    at: string;
    delivered: boolean;
    answers?: string;
    change?: string;
    acked?: boolean;
    none?: boolean;
};
/** One merge of a work item, by the change it names: the finish (link, where it landed), its go-live and its signal reading. */
export type PageMerge = {
    change: string;
    merged?: string;
    live?: string;
    signal?: string;
};
/**
 * One work item as its page shows it: its evidence by address (links, and evidence at a fixed version; newest first, at
 * most five), and each merge with its go-live and signal, or their absence.
 */
export type PageItem = {
    item: string;
    ask: string;
    delivered: number;
    total: number;
    status: string;
    eta?: string;
    evidence: string[];
    merges: PageMerge[];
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
 * Every event the page of `session` reflects: its own records' events, when its working folder last moved (`worked`,
 * given only for the session this host works for), each child page's last event, and each report sent to it.
 */
export declare function eventsOf(session: string, own: Own[], folder: Page[], worked?: string): PageEvent[];
/**
 * The page of `session` now: its own items with their merges, every page in the folder whose parent is this session as
 * a child (with its as-of, link, last event and items, so the evidence stays on the child's page and the parent links
 * to it), what it sent and what was sent to it, each marked acknowledged once answered; `last`, the newest event.
 */
export declare function pageOf(session: string, parent: string | undefined, own: Own[], folder: Page[], now: Date, worked?: string, kept?: Pick<Page, "url" | "published">): Page;
/**
 * Why the page of `session` is not whole or not current, one line each; none when it is. Whole: every page in the
 * folder whose parent is this session is among its children, and every child it lists has a page. Current: no event it
 * reflects (`events`, as now) is newer than its as-of and older than `lagMs`; no child has an event past what it
 * lists for it that is older than `lagMs`; and its published copy has not trailed its last event for longer than `lagMs`.
 */
export declare function pageCheck(session: string, page: Page | undefined, folder: Page[], events: PageEvent[], now: Date, lagMs: number): string[];
/** What the status line counts of the pages: pages out of date, decisions waiting on the owner, finished worktrees not yet cleaned up. */
export type PageCounts = {
    outOfDate: number;
    decisions: number;
    handedOff: number;
};
/**
 * The counts of `session`'s page and its children's: `failing` names the sessions whose page check fails; decisions are
 * the received decisions on this page and the children's with no ack; handed off, the received finish, live and signal
 * reports on this page whose text hands the worktree to this session, with no ack.
 */
export declare function pageCounts(session: string, folder: Page[], failing: string[]): PageCounts;
/**
 * Why the step `iteration` may not close: each change with a delivered finish since the step was opened and no delivered
 * go-live or signal reading (or a `none`, which says why there is none), with what it lacks. An earlier step's finish never blocks it.
 */
export declare function chainOpen(records: LkRecord[], iteration: string): string[];
/** The page name and parent of a work item's records: its session (else its id) and its parent. */
export declare const pageNameOf: (item: string, records: LkRecord[]) => {
    session: string;
    parent?: string | undefined;
};
