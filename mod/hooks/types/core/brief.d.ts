import { type IterState, type State, type Withdrawal } from "./derive";
import type { LkRecord } from "./records";
/** A record's time as a person reads it, in UTC: "2 Dec 01:31". */
export declare const when: (at: string) => string;
/** A withdrawal in plain words, as the report, the brief and the terminal show it: the charge removed, why, by whom, when. */
export declare const withdrew: (w: Withdrawal) => string;
/**
 * What asks for attention on the open iterations: the open findings and what is unchecked, newest judgement first; and
 * evidence to look at again: stale judgements, work judged unpinned, and provenance that conflicts with the records.
 */
export declare function attention(state: State, records: LkRecord[]): {
    findings: string[];
    look: string[];
};
/** The brief's sections in order, and each list's cap: the brief and the brief's screen both read them. */
export declare const BRIEF_ORDER: readonly ["ask", "done", "needs", "offCourse", "where", "findings", "look", "decisions", "recent", "notUsed", "continue"];
export declare const BRIEF_CAPS: {
    ask: number;
    done: number;
    needs: number;
    offCourse: number;
    under: number;
    also: number;
    findings: number;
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
