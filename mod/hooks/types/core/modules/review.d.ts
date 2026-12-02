import type { Module } from "../module";
/**
 * How much of each text fits a shared budget of `budget` characters. Each first gets its head: for a change shown as a
 * diff, everything before its first line starting `diff ` (its header and the files it changes, with their counts); for
 * any other text, nothing. What is left of the budget is then shared equally among the rest of each text, a short one
 * giving back what it does not need, so no piece gets more of its diff before every piece has had an equal share. The
 * heads are sent even past the budget.
 */
export declare function shares(texts: string[], budget: number): number[];
/**
 * The model's review of the evidence of the iteration and of every used iteration under it, judged against the ask and
 * the done-when lines. Nothing to review, a failed model or an answer not as asked: unchecked.
 */
export declare const review: Module;
