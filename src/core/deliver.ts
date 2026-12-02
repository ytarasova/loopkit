// What goes to whom after a firing, worked out from the records alone (spec §6). A host only carries it.
import type { Finding } from "./module";
import { findingsOf, rowName, type Judgement, type LkRecord } from "./records";
import { cleanAgain, deliverFindings, deliverToPerson, deliverUnchecked } from "./words";

/**
 * One thing to carry, by role. worker: whoever works the iteration judged, in that working folder; orchestrator:
 * whoever works its parent iteration, when that is someone else; person: the owner. `judgement` is the judgement's id.
 */
export type Delivery = { to: "worker" | "orchestrator" | "person"; text: string; row: string; judgement: string };

const key = (fs: Finding[]) => JSON.stringify(fs.map(f => [f.text, f.severity ?? "important"]));

/**
 * Each new judgement against the same row's previous one on its iteration (spec §6): findings that differ go to the
 * worker; findings, then clean, to the worker and the orchestrator; clean after clean or after unchecked, to nobody; a finding addressed
 * to the person, new since the previous judgement, to the person (never a check's); unchecked for a reason not given
 * last time, to the worker. "Once, when it changes" needs no memory in a host: the previous judgement is in the
 * records. `judged` holds only judgements new now; one that stood from before was delivered then.
 */
export function deliveries(records: LkRecord[], judged: Judgement[]): Delivery[] {
  return judged.flatMap(j => {
    const at = records.findIndex(r => r.id === j.id), row = rowName(j);
    const prev = (at < 0 ? records : records.slice(0, at)).findLast((r): r is Judgement => r.kind === "judgement"
      && r.iteration === j.iteration && r.judge.kind === j.judge.kind && rowName(r) === row);
    const say = (to: Delivery["to"], text: string): Delivery => ({ to, text, row, judgement: j.id });
    const fs = findingsOf(j), was = prev ? findingsOf(prev) : [];
    if (j.status === "unchecked") return prev?.status === "unchecked" && key(was) === key(fs) ? [] : [say("worker", deliverUnchecked(row, fs.map(f => f.text)))];
    // Clean again only after findings: after an unchecked run nobody heard of a failure.
    if (j.status === "clean") return prev?.status === "findings" ? [say("worker", cleanAgain(row)), say("orchestrator", cleanAgain(row))] : [];
    // Check failures never go to the person: a check's findings are all the worker's.
    const forPerson = (f: Finding) => f.to === "person" && j.judge.kind !== "check";
    const mine = fs.filter(f => !forPerson(f)), wasMine = prev?.status === "findings" ? was.filter(f => !forPerson(f)) : undefined;
    return [
      ...mine.length && (!wasMine || key(wasMine) !== key(mine)) ? [say("worker", deliverFindings(row, mine))] : [],
      ...fs.filter(f => forPerson(f) && !(prev?.status === "findings" && was.some(w => forPerson(w) && w.text === f.text)))
        .map(f => say("person", deliverToPerson(row, f))),
    ];
  });
}
