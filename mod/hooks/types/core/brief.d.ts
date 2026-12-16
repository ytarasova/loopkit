import { type IterState, type State } from "./derive";
import { type Judgement, type LkRecord } from "./records";
import { removedCharge } from "./words";
/** A withdrawal as the report, the brief and the terminal show it: a removed charge. */
export declare const withdrew: typeof removedCharge;
/**
 * Feedback before acceptance (§8.15): each judgement of the working blueprint no person has accepted, on the open
 * iterations, newest first: what its module says, its findings in one line. It counts for nothing.
 */
export declare function feedbackOf(state: State, records: LkRecord[]): {
    judgement: Judgement;
    text: string;
}[];
export declare const feedbackLines: (state: State, records: LkRecord[]) => string[];
/** Decided by agents, as the brief and the report list it: each decision with the one command that overturns it. */
export declare const agentLines: (state: State) => string[];
/** The ids listed under Decided by agents: the decisions section leaves them out, so each shows once. */
export declare const decidedIds: (state: State) => Set<string>;
/** One open finding as shown, and whether it is a judgement that gave no verdict (a screen marks it so, never by its text). */
export type Attention = {
    text: string;
    noVerdict: boolean;
};
/**
 * What asks for attention on the open iterations: the open findings and what is unchecked, newest judgement first; and
 * evidence to look at again: stale judgements, work judged unpinned, and provenance that conflicts with the records.
 */
export declare function attention(state: State, records: LkRecord[]): {
    findings: Attention[];
    look: string[];
};
/**
 * The parent and the last report, one line each: the brief, the report and their screens show these. A work item that
 * never had a parent and never reported shows none.
 */
export declare const parentLines: (state: State) => string[];
/** The brief's sections in order, and each list's cap: the brief and the brief's screen both read them. */
export declare const BRIEF_ORDER: readonly ["ask", "done", "needs", "agents", "offCourse", "where", "reports", "findings", "unaccepted", "look", "decisions", "recent", "notUsed", "continue"];
export declare const BRIEF_CAPS: {
    ask: number;
    done: number;
    needs: number;
    agents: number;
    offCourse: number;
    under: number;
    also: number;
    findings: number;
    unaccepted: number;
    look: number;
    decisions: number;
    recent: number;
    notUsed: number;
};
/** How to continue: each command and what it does. */
export declare const CONTINUE: [string, string][];
/**
 * Where work is: the focused iteration, its open parents, and the next to work on: the focused one when it has no
 * open part, else its newest open part with none, else the newest open iteration with none. The root is the whole
 * item, not a next step: with only the root left, nothing is planned (next is undefined). `also` is every other open one.
 */
export declare function placeOf(state: State, focused?: string): {
    focused: IterState | undefined;
    above: IterState[];
    next: IterState | undefined;
    root: string;
    also: IterState[];
    short: string[];
};
/**
 * What a fresh agent needs to continue the work item, from its state alone: whether it is done, the ask as typed, each
 * done-when line, what needs the owner, where work is and what to work on next, open findings newest first, evidence to
 * look at again, decisions newest first (recent withdrawals of cost before them), what closed done lately and what closed not used, and how to continue. Every
 * section is capped, every item one line, so the whole is at most 150 lines.
 */
export declare function brief(state: State, records: LkRecord[], focused?: string): string;
