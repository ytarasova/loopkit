import type { Finding } from "./module";
import type { ProcResult, Reader } from "./ports";
import { type Decision, type Evidence, type Judgement, type Outcome } from "./records";
export type CheckRow = {
    name: string;
    tool: string;
    run: string[];
    when: string[];
    timeoutMs?: number;
};
export type Config = {
    checks: CheckRow[];
    model: {
        argv: string[];
    };
    turnCostBoundUsd?: number;
    modules?: unknown[];
    styles?: string[];
    refused?: {
        name: string;
        why: string;
    }[];
};
export declare const TURN_COST_BOUND_USD = 25;
export declare const TIMEOUT_MS = 600000;
export declare const strings: (x: unknown, nonEmpty?: boolean) => x is string[];
/**
 * The one reader of the blueprint file. Null (no config) gives no checks and no model. Empty or unparseable text, or a
 * part that is not of its type, gives no checks, no model and `unreadable`, the reason, so the caller can judge it
 * unchecked. A malformed check row is refused alone: it is left out of `checks` and named in `refused`.
 */
export declare function parseConfig(text: string | null): Config & {
    unreadable?: string;
};
export declare const MAX_FINDINGS = 50, MAX_CHARS = 300;
/** Findings as recorded: the first MAX_FINDINGS, then "and N more"; each cut at MAX_CHARS. */
export declare function capped(findings: string[]): string[];
/** Whether `path` matches a `when` pattern: `**` is any path, `*` any run without `/`; every other character is itself. */
export declare function matches(pattern: string, path: string): boolean;
/**
 * What a row's run says. Decided here before any reader: a timed-out run and a program not found (exit 127) are
 * unchecked with the reason. The tool's reader reads every other run.
 */
export declare function verdict(row: Pick<CheckRow, "name" | "run" | "timeoutMs">, r: ProcResult, read: Reader): ReturnType<Reader>;
/**
 * A review as the evidence allows it: with no live run among the evidence (every piece either at a fixed version, a
 * change and not a run of it, or a test run, as `testRun` tells) and a test run among it, no line is delivered: tests
 * are assurance, not proof. Each line the model said delivered is not-yet, with an important finding.
 */
export declare function onEvidence<R extends {
    status: Judgement["status"];
    lines: Judgement["lines"];
    findings: Finding[];
}>(r: R, evidence: {
    e: Evidence;
    text: string;
}[], testRun: (text: string) => boolean, lines?: {
    id: string;
    text: string;
}[]): R;
/** What a piece of evidence that could not be read is sent as. */
export declare const UNREAD = "(cannot be read: ";
export declare const same: (a: string[], b: string[]) => boolean;
export declare const REVIEW_CHARS = 120000;
/**
 * What the model reviewer is asked: the ask, the done-when lines, the decisions recorded on this part, each evidence's
 * text, and the one JSON shape to answer in, given again after the evidence.
 */
export declare function reviewPrompt(o: Outcome, title: string, decisions: Decision[], evidence: {
    e: Evidence;
    text: string;
    cut?: boolean;
}[]): string;
/**
 * The model's answer read as the review asked for it, or the reason it cannot be: not that JSON, or a line id the
 * outcome does not have. One surrounding code fence is allowed. A finding given as text alone is important.
 */
export declare function readReview(text: string, o: Outcome): Pick<Judgement, "status" | "lines"> & {
    extras: string[];
    findings: Finding[];
};
