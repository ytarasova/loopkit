import { type Judgement, type LkRecord } from "./records";
/**
 * One thing to carry, by role. worker: whoever works the iteration judged, in that working folder; orchestrator:
 * whoever works its parent iteration, when that is someone else; person: the owner. `iteration` is the iteration
 * judged, `judgement` the judgement (ids; paths once shown).
 */
export type Delivery = {
    to: "worker" | "orchestrator" | "person";
    text: string;
    row: string;
    iteration: string;
    judgement: string;
};
/**
 * Each new judgement against the same row's previous one on its iteration (spec §6): findings that differ go to the
 * worker; findings, then clean, to the worker and the orchestrator; clean after clean or after unchecked, to nobody; a
 * finding addressed to the person, new since the previous judgement, to the person (never a check's); unchecked for a
 * reason not given last time, to the worker. "Once, when it changes" needs no memory in a host: the previous judgement
 * is in the records. `judged` holds only judgements new now; one that stood from before was delivered then.
 * A judgement of a working blueprint not accepted (its hash is not `inUse`) is feedback: to the worker only, its module
 * named "not yet accepted"; its previous judgement is the same module's run in observe under that blueprint.
 */
export declare function deliveries(records: LkRecord[], judged: Judgement[], inUse?: string): Delivery[];
/**
 * What the orchestrator hears when its line is carried (its turn end), from the records as they are then. `told` are
 * the orchestrator deliveries made since its line was last carried; however many red-then-clean cycles they hold, it
 * gets the latest state per (worker's iteration, row): one line where that row's latest judgement there is still
 * clean, none where it has failed again since (the worker hears that; the orchestrator hears only green after red).
 */
export declare function forOrchestrator(records: LkRecord[], told: Pick<Delivery, "iteration" | "row">[]): Delivery[];
