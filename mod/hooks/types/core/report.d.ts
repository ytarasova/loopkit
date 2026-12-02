import { type State } from "./derive";
import type { LkRecord } from "./records";
export type ReportFormat = "md" | "html" | "summary";
/**
 * The work item for the owner, from one state: the outcome status first, then what needs the owner, what went off
 * course, the iteration graph, the verification down to each result's record and evidence, the decisions and four
 * numbers. Nothing is capped but in the summary. md for a terminal, html as one page, summary for a review request.
 */
export declare function report(state: State, records: LkRecord[], format: ReportFormat): string;
