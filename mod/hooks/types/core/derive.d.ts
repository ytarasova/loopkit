import type { Close, Decision, Evidence, Iteration, Line, LkRecord, Outcome } from "./records";
import { judgeName } from "./words";
export type Status = "clean" | "findings" | "stale" | "unchecked" | "not-yet";
export type LineState = {
    line: Line;
    status: "delivered" | "findings" | "stale" | "not-yet";
    by?: string;
    speak: string[];
};
export type IterState = {
    iteration: Iteration;
    closed?: Close;
    used: boolean;
    own: Status;
    status: Status;
    children: string[];
    judgements: string[];
};
export type State = {
    outcome: Outcome;
    lines: LineState[];
    iterations: IterState[];
    decisions: Decision[];
    findings: {
        iteration: string;
        judgement: string;
        text: string;
    }[];
    notUsed: {
        iteration: Iteration;
        why: string;
    }[];
    withdrawals: Withdrawal[];
    overBound: {
        id: string;
        usd: number;
        bound: number;
    }[];
    done: boolean;
    offCourse: {
        iteration: string;
        text: string;
    }[];
    needsYou: string[];
    stale: string[];
    numbers: {
        delivered: number;
        total: number;
        rework: {
            notUsed: number;
            findingRounds: number;
        };
        hours: number;
        costUsd: number;
    };
};
/** A usage record's cost taken back: by the usage record `id`, of the record `corrects`, with who, why and when. */
export type Withdrawal = {
    id: string;
    corrects: string;
    usd: number;
    by: string;
    why: string;
    at: string;
};
export type Now = {
    hashes: Map<string, string | null>;
    floor?: string;
    skipped: number;
    at: Date;
    turnCostBoundUsd?: number;
};
export declare const judge: typeof judgeName;
/** A line's status, a judgement's or an iteration's, as the plain text says it: its mark and its word. */
export declare const lineWord: (s: LineState["status"]) => string;
export declare const verifiedWord: (s: Status) => string;
/** What a judgement says of a line, in the line's words: delivered, contradicted, not yet. */
export declare const saysWord: (s: "delivered" | "not-yet" | "contradicted") => string;
/** Done, composed bottom up from the records and what the artifacts hold now. Order is position in the store. */
export declare function derive(records: LkRecord[], now: Now): State;
/** Provenance facts, one a line, when the note is the facts shape; otherwise the note as written, capped. Both traces list these. */
export declare function facts(note: string): string[];
/**
 * Recorded under a moving name before addresses were resolved: fixed at capture, but the address does not name it,
 * whole or by a prefix after its last colon.
 */
export declare function unpinned(e: Evidence): boolean;
/**
 * Top down: whether the item is done and why not; the ask; each line, the iterations and judgements that speak to it,
 * their evidence; then the used iterations that speak to no line, and what was closed not used.
 */
export declare function trace(state: State, records: LkRecord[]): string;
