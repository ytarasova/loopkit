import { type State } from "./derive";
import type { LkRecord } from "./records";
export type ReportFormat = "md" | "summary" | "json";
/**
 * The work item for the owner, from one state: the outcome status first, then what needs the owner, what went off
 * course, the iteration graph, the verification down to each result's record and evidence, the decisions and four
 * numbers. Nothing is capped but in the summary. md for a terminal, summary for a review request, json the view a page
 * is drawn from.
 */
export declare function report(state: State, records: LkRecord[], format: ReportFormat): string;
