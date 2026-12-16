import type { Here, Loopkit } from "../index";
export declare const outcome: import("../module").Module;
/** The work item's own records: its ask and lines version by version, its decisions, what its turns cost. */
/** The longest report loopkit sends. */
export declare const REPORT_MAX = 2000;
/** Why a report's text may not be sent, or undefined when it may: what is in it, never the value. */
export declare function unsafe(text: string): string | undefined;
export declare function outcomeOps(h: Here): Pick<Loopkit, "newItem" | "outcome" | "approve" | "changeOutcome" | "decide" | "noteUsage" | "send">;
