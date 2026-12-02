import type { Here, Loopkit } from "../index";
export declare const outcome: import("../module").Module;
/** The work item's own records: its ask and lines version by version, its decisions, what its turns cost. */
export declare function outcomeOps(h: Here): Pick<Loopkit, "newItem" | "outcome" | "approve" | "changeOutcome" | "decide" | "noteUsage">;
