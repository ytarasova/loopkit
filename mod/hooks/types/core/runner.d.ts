import { type Delivery } from "./deliver";
import { type Used } from "./blueprint";
import { type Fired } from "./module";
import type { Focus, Ports } from "./ports";
import { type Judgement, type LkRecord } from "./records";
export type { Delivery };
/**
 * A firing: spec §5's `{ judged, deliver }`, and what a caller needs to go on without reading the store again. judged:
 * each engaged row's judgement now, one standing from before or new; fresh: those newly written; records: the item's
 * records after it; skipped: unreadable records; blind: the blueprint could not be read (vcs unmet); unread: no row was
 * engaged, so the item's records were not read and `records` is empty (finding the blueprint in use reads the repo's records).
 */
export type Fire = {
    judged: Judgement[];
    deliver: Delivery[];
    fresh: Judgement[];
    records: LkRecord[];
    skipped: number;
    blind?: boolean;
    unread?: true;
    used?: Used;
};
/**
 * The one entry: fires a trigger on the iteration `where` names. It reads the effective blueprint, picks the rows the
 * trigger engages whose `when` matches a changed path (for `change`, a path it names), waits each row's turn
 * (debounce, coalescing), runs each by the same rules, writes what they returned in one append, and works out what
 * goes to whom (deliver.ts). It holds no policy. No work item: nothing is read or written.
 */
export declare function fire(ports: Ports, where: Focus, fired: Fired): Promise<Fire>;
