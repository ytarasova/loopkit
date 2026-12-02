import type { Close, Iteration, LkRecord } from "./records";
/** Every iteration not closed not-used that is the root or has at least one used parent. A parent is always stored before its parts. */
export declare function used(records: LkRecord[]): Set<string>;
/** Every iteration, oldest first, with its close if it has one and whether it is used. */
export declare function listed(records: LkRecord[]): {
    iteration: Iteration;
    closed?: Close;
    used: boolean;
}[];
/**
 * The parents of a new iteration: the given ones, else an alternative's parents, else the focused iteration, else the root.
 * Each must be an open iteration of this work item.
 */
export declare function parentsFor(records: LkRecord[], opts: {
    parents?: string[];
    alternativeTo?: string;
}, focused?: string): string[];
/**
 * What closing `id` closes, refusing a close with no why, a second close, and a done close over open parts.
 * `chose` is the alternative kept when an alternative is closed not-used and only one of its alternatives is left.
 */
export declare function toClose(records: LkRecord[], as: Close["as"], why: string, id?: string): {
    iteration: Iteration;
    chose?: Iteration;
};
