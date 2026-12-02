import type { Here, Loopkit } from "../index";
export declare const evidence: import("../module").Module;
/** Evidence on the focused iteration, captured through the artifacts port. */
export declare const evidenceOps: ({ ports, where, item }: Here) => Pick<Loopkit, "addEvidence">;
