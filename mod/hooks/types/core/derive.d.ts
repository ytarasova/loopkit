import { type Close, type Decision, type Evidence, type Iteration, type Judgement, type Line, type LkRecord, type Outcome, type Report, type Usage } from "./records";
import { LOST_JUDGES, judgeName, type Need, type Spent } from "./words";
import { type Said } from "./said";
export type Status = "clean" | "findings" | "stale" | "unchecked" | "not-yet";
export type LineState = {
    line: Line;
    status: "delivered" | "findings" | "stale" | "not-yet";
    waits?: "person";
    by?: string;
    speak: string[];
    cause?: string;
};
export type IterState = {
    iteration: Iteration;
    closed?: Close;
    used: boolean;
    own: Status;
    status: Status;
    children: string[];
    judgements: string[];
    cause?: string;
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
        severity?: "nit" | "pre-existing";
    }[];
    notUsed: {
        iteration: Iteration;
        why?: Said;
    }[];
    withdrawals: Withdrawal[];
    overBound: {
        id: string;
        usd: number;
        bound: number;
    }[];
    done: boolean;
    offCourse: OffCourse[];
    needsYou: string[];
    needs: Need[];
    agents: Decided[];
    unaccepted: string[];
    pending?: string;
    parent?: Said;
    reported?: Report;
    stale: string[];
    outOfDate: Record<string, string>;
    numbers: {
        delivered: number;
        total: number;
        rework: {
            notUsed: number;
            findingRounds: number;
        };
        from: string;
        hours: number;
        costUsd: number;
    };
};
/**
 * One thing off course, on `iteration`, as one line (`text`). Unasked work also says what it was and who found it, in
 * words, with the finding judgement's path, so a page links it.
 */
export type OffCourse = {
    iteration: string;
    text: string;
    unasked?: {
        what: Said;
        found: string;
        judgement: string;
    };
};
/** A usage record's cost taken back: by the usage record `id`, of the record `corrects`, with who, why and when. */
export type Withdrawal = {
    id: string;
    corrects: string;
    usd: number;
    by: Said;
    byKind: Usage["by"]["kind"];
    why: Said;
    at: string;
};
/** What an agent decided, as Decided by agents lists it: the record (a decision, or a usage record taking a cost back), what it is about, what, why, who, when. */
export type Decided = {
    id: string;
    about: string;
    what: string;
    why?: string;
    by: string;
    at: string;
    effect: {
        charge: number;
    } | {
        unasked: number;
    } | "line" | "none";
};
export type Now = {
    hashes: Map<string, string | null>;
    blueprint?: string;
    skipped: number;
    at: Date;
    differs?: {
        hash: string;
        what: string;
    };
    lost?: {
        hash: string;
        judges: (typeof LOST_JUDGES)[keyof typeof LOST_JUDGES];
    };
    accepted?: {
        at: string;
        item: string;
        path: string;
    };
    rows?: string[];
    turnCostBoundUsd?: number;
};
/** The longest gap between two records of an item that counts as work; a longer one counts this much. */
export declare const ACTIVE_GAP_CAP_MS: number;
/**
 * Active time at each of these times (ms, in order): the gaps before it, each counted at most ACTIVE_GAP_CAP_MS, so a
 * night away is not work. The rule the time left (screen.ts eta) uses; the Timeline (spent) uses the same 30 minutes.
 */
export declare function activeClock(ts: number[]): number[];
/** Where the time went: blocks along the time axis (ISO times), and each bucket's total in milliseconds. */
export type Spending = {
    blocks: {
        kind: Spent;
        from: string;
        to: string;
    }[];
    totals: Record<Spent, number>;
};
/**
 * Where the time went, from the records alone (owner, Task 10d), from the earliest record to the latest when done, or to now, whatever the file order:
 * each span in this order (the owner's ruling: waiting means the work was held up on the owner, and work goes on while an
 * outcome waits for approval, Concepts §6):
 * 1. working: a gap between two records, or from the last one to now, of at most 30 minutes (the rule the time left
 *    uses): agents at work. It wins over everything else;
 * 2. blocked, inside a longer gap: a judge that gave no verdict (until that judge's next verdict on that iteration), a
 *    close refused (its judgement not clean, until the iteration closes or a close's judgement is clean), a blueprint
 *    not accepted (a judgement in observe, until a person's decision about the blueprint);
 * 3. waiting on you, inside a longer gap and not blocked, while a Needs you item waits on a person: an outcome version
 *    not approved (until the next version), an agent's decision about a standing subject (until a person's decision
 *    about it or its subject), a line a model says is delivered that only a person delivers (until a person's
 *    judgement of it), a turn charged over the limit and not withdrawn (until now);
 * 4. idle: the rest.
 * The blocks cover the time once, so the totals add up to the hours (numbers.hours).
 */
export declare function spent(state: State, records: LkRecord[]): Spending;
export declare const judge: typeof judgeName;
/** A line's status, a judgement's or an iteration's, as the plain text says it: its mark and its word. */
export declare const lineWord: (s: LineState["status"], cause?: string) => string;
export declare const verifiedWord: (s: Status, cause?: string) => string;
/** Why an iteration's status is out of date; none when its status is another. */
export declare const statusCause: (i: IterState) => string | undefined;
/** An iteration's status in words, with its cause when it is out of date. */
export declare const iterWord: (i: IterState) => string;
/** What a judgement says of a line, in the line's words: delivered, contradicted, not yet. */
export declare const saysWord: (s: "delivered" | "not-yet" | "contradicted") => string;
/** Done, composed bottom up from the records and what the artifacts hold now. Order is position in the store. */
export declare function derive(records: LkRecord[], now: Now): State;
/**
 * Why the iteration `id` may not close done, as the close says it; none when it may. It may when its derived status is
 * clean: its own counted judgements (a person's that stands over the model's), its parts, and the join judged after
 * they closed. The root also needs every line delivered: once closed it is not judged again, so a line left short
 * could never be delivered. A refusal while the working blueprint waits on a person names the acceptance: its modules
 * gave feedback only.
 */
export declare function refusal(s: State, records: LkRecord[], id: string): string[];
/** Provenance facts, one a line, when the note is the facts shape; otherwise the note as written, capped. Both traces list these. */
export declare function facts(note: Said): string[];
/**
 * Recorded under a moving name before addresses were resolved: fixed at capture, but the address does not name it,
 * whole or by a prefix after its last colon.
 */
export declare function unpinned(e: Evidence): boolean;
/** How many open findings count: the important ones (a nit or a pre-existing one is listed and counts for nothing). */
export declare const important: (s: Pick<State, "findings">) => number;
/** A judgement's nits and pre-existing findings, counted under their words: ", 2 pre-existing, 1 nit"; "" when none. */
export declare const minor: (j: Judgement) => string;
/**
 * Top down: whether the item is done and why not; the ask; each line, the iterations and judgements that speak to it,
 * their evidence; then the used iterations that speak to no line, and what was closed not used.
 */
export declare function trace(state: State, records: LkRecord[]): string;
