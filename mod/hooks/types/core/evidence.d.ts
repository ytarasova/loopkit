import type { Captured } from "./ports";
import type { Evidence, LkRecord } from "./records";
import { type Said, type Unsaid } from "./said";
/** The iteration evidence goes on: `id`, which must be an iteration of these records. */
export declare function iterationFor(records: LkRecord[], id: string | undefined): string;
/**
 * The evidence record for what the adapter captured at `address`, refused when nothing is there. The address stored is
 * the adapter's resolved one when it gives one. The note goes in `why`; what, version and provenance are the adapter's.
 */
export declare function evidenceFor(iteration: string, address: string, c: Captured | null, note?: string): Unsaid<Omit<Evidence, "id" | "at" | "by" | "links">>;
export type Author = "agent" | "human" | "conflict" | "none";
export type Facts = {
    sessions: {
        id: Said;
        tool?: Said;
        model?: Said;
    }[];
    ranges: {
        file: Said;
        session: Said;
        ranges: Said;
        count: number;
    }[];
    humans: number;
};
/** The provenance note parsed, when it is the facts shape (sessions, lines, humans); otherwise undefined. */
export declare function factsOf(note: Said): Facts | undefined;
/**
 * Who wrote this evidence, by its source and loopkit's own records. A source saying a human wrote it counts as human
 * only when its iteration's records were made by a person and no agent; otherwise it is a conflict.
 */
export declare function authorOf(records: LkRecord[], e: Evidence): Author;
/** Authorship over the evidence whose source can name an author, one count per version (or address), the latest record winning. */
export declare function attribution(records: LkRecord[]): Record<Author, number>;
/** The iteration and every used iteration under it. */
export declare function partsOf(records: LkRecord[], iteration: string): Set<string>;
/** The evidence a review reads: that of the iteration and of every used iteration under it, the latest record per address. */
export declare function evidenceUnder(records: LkRecord[], iteration: string): Evidence[];
