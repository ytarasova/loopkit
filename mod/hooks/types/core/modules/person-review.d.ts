import type { Fired, Module } from "../module";
import type { LkRecord, Writer } from "../records";
type Answer = {
    findings: string[];
    delivered: string[];
    contradicted: string[];
};
/**
 * A person's judgement of the same evidence a review reads, and of the working state as it is now (recorded as a
 * check records it, so a check on the same state reuses that record). It delivers and contradicts the lines named.
 */
export declare const personReview: Module;
/**
 * What a person said, as the ask that answers the `review` row through this module. Throws when it cannot be
 * recorded: not a person, a line the outcome does not have, or one line both delivered and contradicted.
 */
export declare function answering(actor: Writer, records: LkRecord[], said: Answer): NonNullable<Fired["asked"]>;
export {};
