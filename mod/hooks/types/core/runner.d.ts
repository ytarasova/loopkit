import { type Fired, type Module, type Row } from "./module";
import type { Focus, Ports } from "./ports";
import { type Judgement, type LkRecord } from "./records";
/** A firing: each engaged row's judgement now (one standing from before, or new), those newly written, the records after. */
export type Fire = {
    judged: Judgement[];
    fresh: Judgement[];
    records: LkRecord[];
    skipped: number;
    blind?: boolean;
};
/**
 * Fires a trigger on the iteration `where` names: reads the effective floor, picks the rows the trigger engages that
 * `only` keeps and whose `when` matches a changed path, runs each by the same rules, and writes what they returned in
 * one append. It holds no policy. No work item: nothing is read or written.
 */
export declare function fire(ports: Ports, where: Focus, fired: Fired, only?: (row: Row) => boolean): Promise<Fire>;
/** Runs one row the floor does not hold, a person's answer to a row, by the same rules; writes and gives its judgement. */
export declare function answer(ports: Ports, where: Focus, row: Row, module: Module): Promise<Judgement>;
