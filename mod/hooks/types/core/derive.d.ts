import type { Close, Decision, Iteration, Line, LkRecord, Outcome } from "./records";
export type Status = "clean" | "findings" | "stale" | "unchecked" | "not-yet";
export type LineState = {
    line: Line;
    status: "delivered" | "findings" | "stale" | "not-yet";
    by?: string;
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
    done: boolean;
    offCourse: {
        iteration: string;
        text: string;
    }[];
    needsYou: string[];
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
/** Done, composed bottom up from the records and what the artifacts hold now. Order is position in the store. */
export declare function derive(records: LkRecord[], now: Now): State;
/**
 * Top down: whether the item is done and why not; the ask; each line, the iterations and judgements that speak to it,
 * their evidence; then the used iterations that speak to no line, and what was closed not used.
 */
export declare function trace(state: State, records: LkRecord[]): string;
