import type { Here, Loopkit } from "../index";
export declare const graph: import("../module").Module;
/**
 * The iterations and the focus. A close as done first asks `gate` (the close trigger, then derive): it stays open,
 * with gate's findings saying why, unless gate finds nothing.
 */
export declare function graphOps({ ports, where, item, named }: Here, gate: (item: string, iteration: string) => Promise<string[]>): Pick<Loopkit, "focus" | "startIteration" | "closeIteration" | "iterations">;
