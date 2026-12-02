import type { Judgement } from "./records";
/** A status as shown: its word and its mark (with an ascii mark for terminals without the glyphs). */
export type Shown = {
    word: string;
    mark: string;
    ascii: string;
};
/** A done-when line's status. */
export declare const LINE: {
    readonly delivered: Shown;
    readonly "not-yet": Shown;
    readonly findings: Shown;
    readonly stale: Shown;
};
/** A judgement's, or an iteration's, verification. */
export declare const VERIFIED: {
    readonly clean: Shown;
    readonly findings: Shown;
    readonly stale: Shown;
    readonly unchecked: Shown;
    readonly "not-yet": Shown;
};
/** Other marks a screen draws beside a word. */
export declare const MARK: {
    readonly "needs-you": Shown;
    readonly "not-used": Shown;
    readonly ok: Shown;
    readonly info: Shown;
};
/** loopkit's own mark and name: a loop. */
export declare const BRAND: {
    readonly mark: "↻";
    readonly ascii: "@";
    readonly name: "loopkit";
};
export declare const plural: (n: number, one: string, many?: string) => string;
export declare const approved: (yes: boolean) => "approved" | "not approved";
export declare const done: (delivered: number, total: number) => string;
export declare const needYou: (n: number) => string;
export declare const findings: (n: number) => string;
export declare const NOT_VERIFIED = "not verified";
export declare const notVerified: (what: string) => string;
export declare const verified: (when: string) => string;
export declare const VERIFYING = "verifying\u2026";
export declare const reworkRounds: (n: number) => string;
/** What the time counts: from the first record, to done or to now. */
export declare const sinceFirst: (isDone: boolean) => "from the first record to done" | "since the first record";
/** Said beside the cost: it is what was recorded; COST_COUNTS says so in full where there is room. */
export declare const RECORDED = "recorded";
export declare const COST_COUNTS = "model cost recorded; work without a recorded cost is not in it";
export declare const ERROR = "error (see /loopkit report)";
/** A judge's name: a check by its row's name, a model review as "review", a person's as "your review". */
export declare const judgeName: (j: Pick<Judgement, "judge">) => string;
/** A duration, coarse: "<1m", "12m", "1h40m", "3d4h". */
export declare const dur: (ms: number) => string;
export declare const ago: (ms: number) => string;
/** Time left, never more precise than it is: to 5 minutes under an hour, 10 under two days, else the hour. */
export declare const left: (ms: number) => string;
/** Dollars as a person reads them: "$1,302.32". */
export declare const usd: (n: number) => string;
/** A record's time as a person reads it, in UTC: "2 Dec 01:31". */
export declare const when: (at: string) => string;
/** A removed charge in plain words: the charge, why, by whom, when. */
export declare const removedCharge: (w: {
    usd: number;
    why: string;
    by: string;
    at: string;
}) => string;
/** A turn charged over the limit, for Needs you. */
export declare const overLimit: (charged: number, limit: number) => string;
/** Unasked work a review found on an iteration, for Needs you: one question an iteration, answered by the owner's decision. */
export declare const unasked: (where: string, id: string, n: number) => string;
/** The same findings three judgements running, as off course says it. */
export declare const sameFailure: (where: string, judge: string) => string;
/** The status words the page draws its labels from, through the view. */
export declare const VOCABULARY: {
    readonly line: {
        readonly delivered: Shown;
        readonly "not-yet": Shown;
        readonly findings: Shown;
        readonly stale: Shown;
    };
    readonly verified: {
        readonly clean: Shown;
        readonly findings: Shown;
        readonly stale: Shown;
        readonly unchecked: Shown;
        readonly "not-yet": Shown;
    };
    readonly mark: {
        readonly "needs-you": Shown;
        readonly "not-used": Shown;
        readonly ok: Shown;
        readonly info: Shown;
    };
    readonly judge: {
        readonly model: "review";
        readonly person: "your review";
    };
};
