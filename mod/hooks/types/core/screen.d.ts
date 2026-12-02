import type { Doctor } from "./connectors";
import { type State } from "./derive";
import { type Judgement, type LkRecord, type Outcome } from "./records";
/**
 * What a command shows a person, as data: no styling, no width. A renderer turns a mark into its glyph and color, lines
 * up `cols` within a block, wraps `text` and draws a tree block's guides from each row's depth.
 */
export type Mark = "delivered" | "not-yet" | "findings" | "stale" | "unchecked" | "needs-you" | "not-used" | "ok" | "info";
export type Chip = {
    mark?: Mark;
    text: string;
};
export type Row = {
    mark?: Mark;
    cols?: string[];
    text: string;
    note?: string;
    depth?: number;
};
export type Block = {
    title: string;
    rows: Row[];
    tree?: boolean;
};
export type Screen = {
    title: string;
    meta: Chip[];
    counts: Chip[];
    blocks: Block[];
    status?: StatusFacts;
};
/**
 * The status line's facts, from the state. `check`: the focused work's verification, from the check judgements counted
 * on it (none: undefined); "running" is the host's word while a check runs. etaMs is undefined with too little data;
 * times are in milliseconds.
 */
export type StatusFacts = {
    delivered: number;
    total: number;
    needsYou: number;
    focus?: {
        id: string;
        title: string;
    };
    check?: {
        status: "clean" | "findings" | "unchecked" | "running";
        at: string;
    };
    etaMs?: number;
    done: boolean;
};
/**
 * The outcome as a person reads it before approving. With a state, each line's status too, and what needs the owner
 * is the state's list, the one the status line counts; without one, only the approval.
 */
export declare function outcomeScreen(o: Outcome, state?: State): Screen;
/**
 * The iteration graph from the root down, each under its first parent; the others it is under named. The one walk: the
 * terminal draws these rows, the md report prints them.
 */
export declare function progress(state: State): Row[];
/** The brief, as the person reads it at a terminal: the brief's sections, each capped as the brief caps them. */
export declare function briefScreen(state: State, records: LkRecord[], focused?: string): Screen;
/** Top down, as a tree: each line, the iterations and judgements that speak to it, their evidence; then the rest. */
export declare function traceScreen(state: State, records: LkRecord[]): Screen;
/** The iterations as a tree from the root down. */
export declare function iterationsScreen(state: State): Screen;
/** The whole picture, nothing capped: the brief's sections, the iteration tree, the walk to the evidence, the numbers. */
export declare function reportScreen(state: State, records: LkRecord[], focused?: string): Screen;
/**
 * One thing by its path, from records whose ids are paths: what it is, the path up to its parent, its details, and its
 * parts (whatever sits directly under its path, and a join of which it is a later parent, by the join's one path),
 * each part's path in its own column so the person can walk down. Every word is the vocabulary's (words.ts).
 */
export declare function pathScreen(state: State, records: LkRecord[], path: string): Screen;
/** A screen as plain text, for a pipe: the title, the meta, each block with its rows; marks as their words are already in the text. */
export declare function plain(s: Screen): string;
/** Each connector as a table row, each module, then authorship. */
export declare function doctorScreen(d: Doctor): Screen;
/** Judgements as a check or a review prints them: one block each, its findings, what it says of each line, extras. */
export declare function judgementsScreen(js: Judgement[]): Screen;
/**
 * Time left, roughly: the lines not yet delivered times the median time between deliveries, the work item's start
 * counted as the first (lines delivered together are one delivery). Undefined with fewer than two delivered lines,
 * or none left.
 */
export declare function eta(state: State, records: LkRecord[]): number | undefined;
/**
 * The status line's facts: lines delivered, what needs the owner, the time left, the focused iteration and its
 * verification. Evidence identity: a check counts for the focused work (else the root) only as derive counts it there,
 * on that work's evidence now. A check whose evidence moved since, or one taken in another working copy (whose whole
 * state hashes differently here), is stale: unchecked for this work. A finding on the work, a check's or a review's,
 * is not verified.
 */
export declare function statusFacts(state: State, records: LkRecord[], focused: string | undefined): StatusFacts;
/** The focused work's verification as the status line says it: verified 2m ago, verifying…, or not verified. */
export declare function verification(s: StatusFacts, now: number): {
    text: string;
    state: "verified" | "verifying" | "not-verified";
};
