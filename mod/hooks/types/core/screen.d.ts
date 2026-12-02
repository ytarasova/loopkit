import type { Doctor } from "./connectors";
import { type State } from "./derive";
import type { Judgement, LkRecord, Outcome } from "./records";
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
 * The status line's facts, from the records alone. `check.status` "running" is the host's word while a check runs.
 * etaMs is undefined with too little data; times are in milliseconds. Whether it is stuck is `stuck(facts, now)`, so a
 * drawing an hour later says so without new facts.
 */
export type StatusFacts = {
    delivered: number;
    total: number;
    needsYou: number;
    findings: number;
    costUsd: number;
    focus?: {
        id: string;
        title: string;
    };
    check?: {
        status: "clean" | "findings" | "unchecked" | "running";
        at: string;
    };
    etaMs?: number;
    progressAt: string;
    done: boolean;
    linesPerHour?: number;
    costPerHour?: number;
    rework: {
        rounds: number;
        repeating: boolean;
    };
};
/** The outcome as a person reads it before approving; with a state, each line's status too. */
export declare function outcomeScreen(o: Outcome, state?: State): Screen;
/** The brief, as the person reads it at a terminal: the brief's sections, each capped as the brief caps them. */
export declare function briefScreen(state: State, records: LkRecord[], focused?: string): Screen;
/** Top down, as a tree: each line, the iterations and judgements that speak to it, their evidence; then the rest. */
export declare function traceScreen(state: State, records: LkRecord[]): Screen;
/** The iterations as a tree from the root down. */
export declare function iterationsScreen(state: State): Screen;
/** The whole picture, nothing capped: the brief's sections, the iteration tree, the walk to the evidence, the numbers. */
export declare function reportScreen(state: State, records: LkRecord[], focused?: string): Screen;
/** Each connector as a table row, each module, then authorship. */
export declare function doctorScreen(d: Doctor): Screen;
/** Judgements as a check or a review prints them: one block each, its findings, what it says of each line, extras. */
export declare function judgementsScreen(js: Judgement[]): Screen;
/** No delivered line and no iteration closed done for this long: stuck. */
export declare const STUCK_MS: number;
/**
 * Time left, roughly: the lines not yet delivered times the median time between deliveries, the work item's start
 * counted as the first (lines delivered together are one delivery). Undefined with fewer than two delivered lines,
 * or none left.
 */
export declare function eta(state: State, records: LkRecord[]): number | undefined;
/** The latest delivered line or iteration closed done, else the work item's start, in milliseconds. */
export declare function progressAt(state: State, records: LkRecord[]): number;
/** Stuck: not done, and no progress for STUCK_MS by `now`. */
export declare const stuck: (f: StatusFacts, now: number) => boolean;
/**
 * The status line's facts: lines delivered, what needs the owner, open findings and the work item's finding rounds,
 * the time left and the last progress, the focused iteration, the last check run, the cost and the pace.
 */
export declare function statusFacts(state: State, records: LkRecord[], focused: string | undefined): StatusFacts;
