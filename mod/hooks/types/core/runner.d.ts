import { type Fired } from "./module";
import type { Focus, Ports } from "./ports";
import { type Judgement, type LkRecord } from "./records";
/** What a firing hands a host to carry (spec §5). deliveries() works these out from the records in Task 16b; none yet. */
export type Delivery = {
    to: "worker" | "orchestrator" | "person";
    text: string;
    row: string;
    judgement: string;
};
/**
 * A firing: spec §5's `{ judged, deliver }`, and what a caller needs to go on without reading the store again. judged:
 * each engaged row's judgement now, one standing from before or new; fresh: those newly written; records: the item's
 * records after it; skipped: unreadable records; blind: the floor could not be read (vcs unmet).
 */
export type Fire = {
    judged: Judgement[];
    deliver: Delivery[];
    fresh: Judgement[];
    records: LkRecord[];
    skipped: number;
    blind?: boolean;
};
/**
 * The one entry: fires a trigger on the iteration `where` names. It reads the effective floor, picks the rows the
 * trigger engages whose `when` matches a changed path, runs each by the same rules, and writes what they returned in
 * one append. It holds no policy. No work item: nothing is read or written.
 */
export declare function fire(ports: Ports, where: Focus, fired: Fired): Promise<Fire>;
