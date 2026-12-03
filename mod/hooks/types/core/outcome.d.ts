import type { LkRecord, Line, Outcome, Writer } from "./records";
import { type Unsaid } from "./said";
export type Change = {
    add?: string[];
    remove?: string[];
    reword?: Record<string, string>;
    needs?: Record<string, "person" | "any">;
};
type Fields = Unsaid<Pick<Outcome, "lines" | "approved" | "links" | "why">>;
/** The ask reduced to [a-z0-9-], at most 40 characters; "item" when nothing is left. */
export declare function slug(text: string): string;
/** slug(ask) plus 4 base36 characters of the time, moved on while `taken` has it. */
export declare function itemId(ask: string, now: Date, taken: string[]): string;
/** The latest outcome is the current one. */
export declare function current(records: LkRecord[]): Outcome;
/** The outcome as a person reads it before approving: the version id, the ask, every line, approval. */
export declare function show(o: Outcome): string;
export declare function requirePerson(actor: Writer): void;
/** Lines d1..dn for a new outcome, each set by `id`. */
export declare function firstLines(texts: string[], id: string): Unsaid<Line>[];
/**
 * The next outcome version's fields. New line ids continue past every id the item ever had. A removal, a reword, or
 * clearing a line's need of a person needs `decision` to name a recorded decision whose `about` names each such line,
 * since a tightening cannot be told from a weakening; each clears approval. Setting a need of a person is a tightening:
 * a why is enough, and the line keeps its `set`, so the judgements of its text stand.
 */
export declare function changed(records: LkRecord[], change: Change, why: string, id: string, decision?: string): Fields;
export {};
