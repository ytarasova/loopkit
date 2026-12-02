import { type Judgement, type LkRecord } from "./records";
/**
 * One thing to carry, by role. worker: whoever works the iteration judged, in that working folder; orchestrator:
 * whoever works its parent iteration, when that is someone else; person: the owner. `judgement` is the judgement's id.
 */
export type Delivery = {
    to: "worker" | "orchestrator" | "person";
    text: string;
    row: string;
    judgement: string;
};
/**
 * Each new judgement against the same row's previous one on its iteration (spec §6): findings that differ go to the
 * worker; findings, then clean, to the worker and the orchestrator; clean after clean or after unchecked, to nobody; a finding addressed
 * to the person, new since the previous judgement, to the person (never a check's); unchecked for a reason not given
 * last time, to the worker. "Once, when it changes" needs no memory in a host: the previous judgement is in the
 * records. `judged` holds only judgements new now; one that stood from before was delivered then.
 */
export declare function deliveries(records: LkRecord[], judged: Judgement[]): Delivery[];
