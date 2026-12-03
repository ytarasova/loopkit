// What goes to whom after a firing, worked out from the records alone (spec §6). A host only carries it.
import type { ReadFinding } from "./records";
import { alike, baselines, findingsOf, rowName, unaccepted, type Iteration, type Judgement, type LkRecord } from "./records";
import { forAgent, raw } from "./said";
import { cleanAgain, cleanAgainAt, deliverFindings, deliverToPerson, deliverUnchecked, NOT_ACCEPTED } from "./words";

/**
 * One thing to carry, by role. worker: whoever works the iteration judged, in that working folder; orchestrator:
 * whoever works its parent iteration, when that is someone else; person: the owner. `iteration` is the iteration
 * judged, `judgement` the judgement (ids; paths once shown).
 */
export type Delivery = { to: "worker" | "orchestrator" | "person"; text: string; row: string;   // text: record text in it in ASCII quotes (said.ts forAgent)
  iteration: string; judgement: string };

const key = (fs: ReadFinding[]) => JSON.stringify(fs.map(f => [raw(f.text), f.severity ?? "important"]));   // compared, never shown
const latestOf = (records: LkRecord[], iteration: string, row: string) => {
  const base = baselines(records);
  return records.findLast((r): r is Judgement => r.kind === "judgement" && r.iteration === iteration && rowName(r) === row && !base.has(r.id));
};
/** The orchestrator's line: whose work (the iteration's id and title) and which row is clean again. */
const toOrchestrator = (records: LkRecord[], iteration: string, row: string) =>
  cleanAgainAt(iteration, records.find((r): r is Iteration => r.kind === "iteration" && r.id === iteration)?.title, row);

/**
 * Each new judgement against the same row's previous one on its iteration (spec §6): findings that differ go to the
 * worker; findings, then clean, to the worker and the orchestrator; clean after clean or after unchecked, to nobody; a
 * finding addressed to the person, new since the previous judgement, to the person (never a check's); unchecked for a
 * reason not given last time, to the worker. "Once, when it changes" needs no memory in a host: the previous judgement
 * is in the records. `judged` holds only judgements new now; one that stood from before was delivered then.
 * A judgement of a working blueprint not accepted (its hash is not `inUse`) is feedback: to the worker only, its module
 * named "not yet accepted"; its previous judgement is the same module's run in observe under that blueprint.
 */
export function deliveries(records: LkRecord[], judged: Judgement[], inUse?: string): Delivery[] {
  const base = baselines(records);   // a base run is no previous judgement: it judged the base
  return judged.flatMap(j => {
    const at = records.findIndex(r => r.id === j.id), row = rowName(j), feedback = unaccepted(j, inUse);
    const prev = (at < 0 ? records : records.slice(0, at)).findLast((r): r is Judgement => r.kind === "judgement"
      && r.iteration === j.iteration && r.judge.kind === j.judge.kind && rowName(r) === row && !base.has(r.id) && alike(r, j));
    // name: the module as the worker is told it
    const name = feedback ? `${row} (${NOT_ACCEPTED})` : row, say = (to: Delivery["to"], text: string): Delivery[] =>
      feedback && to !== "worker" ? [] : [{ to, text: forAgent(text), row, iteration: j.iteration, judgement: j.id }];
    const fs = findingsOf(j), was = prev ? findingsOf(prev) : [];
    if (j.status === "unchecked") return prev?.status === "unchecked" && key(was) === key(fs) ? [] : say("worker", deliverUnchecked(name, fs.map(f => f.text)));
    // Clean again only after findings: after an unchecked run nobody heard of a failure.
    if (j.status === "clean") return prev?.status === "findings"
      ? [...say("worker", cleanAgain(name)), ...say("orchestrator", toOrchestrator(records, j.iteration, row))] : [];
    // Check failures never go to the person: a check's findings are all the worker's.
    const forPerson = (f: ReadFinding) => f.to === "person" && j.judge.kind !== "check";
    const mine = fs.filter(f => !forPerson(f)), wasMine = prev?.status === "findings" ? was.filter(f => !forPerson(f)) : undefined;
    return [
      ...mine.length && (!wasMine || key(wasMine) !== key(mine)) ? say("worker", deliverFindings(name, mine)) : [],
      ...fs.filter(f => forPerson(f) && !(prev?.status === "findings" && was.some(w => forPerson(w) && raw(w.text) === raw(f.text))))
        .flatMap(f => say("person", deliverToPerson(row, f))),
    ];
  });
}

/**
 * What the orchestrator hears when its line is carried (its turn end), from the records as they are then. `told` are
 * the orchestrator deliveries made since its line was last carried; however many red-then-clean cycles they hold, it
 * gets the latest state per (worker's iteration, row): one line where that row's latest judgement there is still
 * clean, none where it has failed again since (the worker hears that; the orchestrator hears only green after red).
 */
export function forOrchestrator(records: LkRecord[], told: Pick<Delivery, "iteration" | "row">[]): Delivery[] {
  const seen = new Set<string>();
  return told.flatMap(({ iteration, row }) => {
    const k = JSON.stringify([iteration, row]), j = latestOf(records, iteration, row);
    if (seen.has(k) || j?.status !== "clean") return [];
    seen.add(k);
    return [{ to: "orchestrator" as const, text: forAgent(toOrchestrator(records, iteration, row)), row, iteration, judgement: j.id }];
  });
}
