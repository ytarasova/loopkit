import type { State, Withdrawal } from "./derive";
import type { LkRecord } from "./records";
/** A withdrawal as the report and the brief show it: the amount, the record it was taken from, why, who, its record, when. */
export declare const withdrew: (w: Withdrawal) => string;
/**
 * What asks for attention on the open iterations: the open findings and what is unchecked, newest judgement first; and
 * evidence to look at again: stale judgements, work judged unpinned, and provenance that conflicts with the records.
 */
export declare function attention(state: State, records: LkRecord[]): {
    findings: string[];
    look: string[];
};
/**
 * What a fresh agent needs to continue the work item, from its state alone: whether it is done, the ask as typed, each
 * done-when line, what needs the owner, where work is and what to work on next, open findings newest first, evidence to
 * look at again, decisions newest first (recent withdrawals of cost before them), what closed done lately and what closed not used, and how to continue. Every
 * section is capped, every item one line, so the whole is at most 150 lines.
 */
export declare function brief(state: State, records: LkRecord[], focused?: string): string;
