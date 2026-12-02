export type Actor = {
    kind: "agent" | "person" | "loopkit";
    name: string;
    model?: string;
    session?: string;
};
type Base = {
    id: string;
    at: string;
    by: Actor;
    why?: string;
    links: string[];
};
export type Line = {
    id: string;
    text: string;
    set: string;
};
export type Outcome = Base & {
    kind: "outcome";
    item: string;
    ask: string;
    lines: Line[];
    approved: boolean;
};
export type Iteration = Base & {
    kind: "iteration";
    item: string;
    title: string;
    parents: string[];
    alternativeTo?: string;
};
export type Close = Base & {
    kind: "close";
    iteration: string;
    as: "done" | "not-used";
};
export type Evidence = Base & {
    kind: "evidence";
    iteration: string;
    what: string;
    address: string;
    hash: string;
    version?: string;
    provenance?: {
        source: string;
        note: string;
        wrote?: "agent" | "human";
    } | "unchecked";
};
export type Says = {
    id: string;
    says: "delivered" | "not-yet" | "contradicted";
};
export type Judgement = Base & {
    kind: "judgement";
    iteration: string;
    judge: {
        kind: "check" | "model" | "person";
        name: string;
    };
    status: "clean" | "findings" | "unchecked";
    findings: string[];
    evidence: string[];
    lines: Says[];
    extras: string[];
    unpinned?: string;
    floor?: string;
    startedBy?: "agent" | "person" | "loopkit";
    ms: number;
    costUsd?: number;
};
export type Decision = Base & {
    kind: "decision";
    about: string;
    what: string;
};
export type Usage = Base & {
    kind: "usage";
    item: string;
    tokens: number;
    costUsd: number;
    corrects?: string;
};
export type LkRecord = Outcome | Iteration | Close | Evidence | Judgement | Decision | Usage;
/** Has id, at, by, links[] and a known kind; a usage record's tokens, costUsd, corrects and why are of their types. */
export declare function isRecord(x: unknown): x is LkRecord;
/**
 * `${kind[0]}-${base36 ms}-${n}-${two random base36}`; n = records already in the store + the record's index in its batch.
 * The random part keeps two writers in the same instant (two items, same n) from sharing an id.
 */
export declare function newId(kind: LkRecord["kind"], now: Date, n: number): string;
export {};
