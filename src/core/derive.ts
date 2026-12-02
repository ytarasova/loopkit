import { authorOf, evidenceUnder } from "./evidence";
import { listed } from "./graph";
import { capped } from "./judge";
import { current } from "./outcome";
import type { Close, Decision, Evidence, Iteration, Judgement, Line, LkRecord, Outcome } from "./records";

export type Status = "clean" | "findings" | "stale" | "unchecked" | "not-yet";
export type LineState = { line: Line; status: "delivered" | "findings" | "stale" | "not-yet"; by?: string };   // by = the deciding judgement's id
// judgements: the counted ones its own status is made of (a model's left out while a person's stands)
export type IterState = { iteration: Iteration; closed?: Close; used: boolean; own: Status; status: Status; children: string[]; judgements: string[] };
export type State = { outcome: Outcome; lines: LineState[]; iterations: IterState[];      // oldest first; iterations[0] is the root
  decisions: Decision[];                                                  // oldest first, the author in `by`
  findings: { iteration: string; judgement: string; text: string }[];     // open findings of counted judgements, newest first
  notUsed: { iteration: Iteration; why: string }[];                       // closed not-used, with the close's why
  done: boolean; offCourse: string[]; needsYou: string[];
  numbers: { delivered: number; total: number; rework: { notUsed: number; findingRounds: number }; hours: number; costUsd: number } };
export type Now = { hashes: Map<string, string | null>;   // keyed by evidence record id: that evidence's hash now
  floor?: string; skipped: number; at: Date };

const ORDER: Status[] = ["findings", "stale", "unchecked", "not-yet", "clean"];
const worst = (ss: Status[]): Status => ORDER.find(s => ss.includes(s)) ?? "clean";
const judge = (j: Judgement) => j.judge.name.startsWith(j.judge.kind) ? j.judge.name : `${j.judge.kind} ${j.judge.name}`;

/** Per iteration and judge, the latest of `js`, in store order. */
function latest(js: Judgement[], pos: Map<string, number>): Judgement[] {
  const m = new Map<string, Judgement>();
  for (const j of js) m.set(`${j.iteration}\n${j.judge.kind}\n${j.judge.name}`, j);
  return [...m.values()].sort((a, b) => pos.get(a.id)! - pos.get(b.id)!);
}

/** Done, composed bottom up from the records and what the artifacts hold now. Order is position in the store. */
export function derive(records: LkRecord[], now: Now): State {
  const pos = new Map(records.map((r, i) => [r.id, i])), byId = new Map(records.map(r => [r.id, r]));
  const at = (id: string) => pos.get(id) ?? -1;
  const o = current(records), its = listed(records);
  const used = new Set(its.filter(i => i.used).map(i => i.iteration.id));
  const open = new Set(its.filter(i => !i.closed).map(i => i.iteration.id));
  const evidence = new Map(records.filter((r): r is Evidence => r.kind === "evidence").map(e => [e.id, e]));
  const judgements = records.filter((r): r is Judgement => r.kind === "judgement" && used.has(r.iteration));
  // Of the checks, only the iteration's latest run counts: a row dropped from the floor, or a judgement on the floor
  // itself once its cause is fixed, is history. One run's judgements are written together and share their time.
  // ponytail: two runs stamped in the same millisecond read as one; a run id on the record tells them apart.
  const run = new Map(judgements.filter(j => j.judge.kind === "check").map(j => [j.iteration, j.at]));
  const counted = latest(judgements.filter(j => j.judge.kind !== "check" || j.at === run.get(j.iteration)), pos);
  // A decision linking a close counts only when that close is the first of its iteration; a later close is ignored.
  const first = new Set(its.flatMap(i => i.closed ? [i.closed.id] : []));
  const decisions = records.filter((r): r is Decision => r.kind === "decision"
    && !r.links.some(l => byId.get(l)?.kind === "close" && !first.has(l)));

  // A person judged the version they saw: their judgement covers the evidence a review of its iteration reads now
  // when they saw each at the same hash. The whole working state alone is nothing judged.
  const covers = (j: Judgement) => {
    const pair = (e: Evidence) => `${e.address}\n${e.hash}`;
    const saw = new Set(j.evidence.flatMap(id => evidence.has(id) ? [pair(evidence.get(id)!)] : []));
    const read = evidenceUnder(records, j.iteration).filter(e => e.what !== "tree");
    return read.length > 0 && read.every(e => saw.has(pair(e)));
  };
  // Stale: on an open iteration, an evidence it names has another hash now, or is gone. Evidence at a fixed version
  // does not move, so it is never stale. A closed iteration closed on a version and is not looked at again. A person's
  // judgement is also stale once it no longer covers its iteration's evidence.
  const stale = (j: Judgement) => (j.judge.kind === "person" && !covers(j)) || (open.has(j.iteration) && j.evidence.some(id => {
    const e = evidence.get(id);
    return !e || (e.version === undefined && now.hashes.get(id) !== e.hash);
  }));
  const effective = (j: Judgement): Status => j.status === "findings" ? "findings" : stale(j) ? "stale" : j.status;

  // Bottom up: a part is stored after its parents, so walking backwards meets every part first.
  const states = new Map<string, IterState>();
  for (const { iteration, closed, used: u } of [...its].reverse()) {
    const mine = counted.filter(j => j.iteration === iteration.id);
    const person = mine.find(j => j.judge.kind === "person");
    // A person's that is not stale outranks the model's; one that is stale gives way to a model's review made after it.
    const feed = !person ? mine : !stale(person) ? mine.filter(j => j.judge.kind !== "model")
      : mine.some(j => j.judge.kind === "model" && at(j.id) > at(person.id)) ? mine.filter(j => j !== person) : mine;
    const own: Status = feed.length ? worst(feed.map(effective)) : "not-yet";
    const kids = its.filter(c => c.used && c.iteration.parents.includes(iteration.id));
    let status = own;
    if (kids.length) {
      // The join: a review of its own, by a model or a person, made after the last part closed. A check judges no join.
      const last = kids.every(c => c.closed) ? Math.max(...kids.map(c => at(c.closed!.id))) : Infinity;
      status = worst([own, ...kids.map(c => states.get(c.iteration.id)!.status), ...(mine.some(j => j.judge.kind !== "check" && at(j.id) > last) ? [] : ["not-yet" as const])]);
    }
    states.set(iteration.id, { iteration, ...(closed && { closed }), used: u, own, status,
      children: kids.map(c => c.iteration.id), judgements: feed.map(j => j.id) });
  }
  const iterations = its.map(i => states.get(i.iteration.id)!);

  // Per line, of the model and person judgements that speak to it since its text was set: the latest person's, unless
  // it is stale and a model's not stale was made after it; else the latest.
  const lines: LineState[] = o.lines.map(line => {
    const speak = latest(judgements.filter(j => j.judge.kind !== "check" && at(j.id) > at(line.set)
      && j.lines.some(s => s.id === line.id && s.says !== "not-yet")), pos);
    const p = speak.filter(j => j.judge.kind === "person").at(-1), m = speak.filter(j => j.judge.kind === "model").at(-1);
    const d = p && !(stale(p) && m && at(m.id) > at(p.id) && !stale(m)) ? p : speak.at(-1);
    if (!d) return { line, status: "not-yet" };
    const says = d.lines.find(s => s.id === line.id)!.says;
    const status = says === "contradicted" ? "findings" : stale(d) ? "stale" : d.status === "clean" ? "delivered" : "not-yet";
    return { line, status, by: d.id };
  });

  const title = (id: string) => `${id} ${states.get(id)?.iteration.title ?? ""}`;
  const offCourse = [
    ...counted.filter(j => j.judge.kind === "model").flatMap(j => j.extras.map(x => `${title(j.iteration)}: unasked: ${x}`)),
    ...counted.flatMap(j => j.lines.filter(s => s.says === "contradicted").map(s => `${s.id} contradicted by ${judge(j)} on ${title(j.iteration)}`)),
    ...[...used].flatMap(id => {
      const by = new Map<string, Judgement[]>();
      for (const j of judgements) if (j.iteration === id) by.set(`${j.judge.kind}\n${j.judge.name}`, [...by.get(`${j.judge.kind}\n${j.judge.name}`) ?? [], j]);
      return [...by.values()].flatMap(js => {
        const three = js.slice(-3);
        const same = three.length === 3 && three[0]!.findings.length > 0 && three.every(j => j.findings.join("\n") === three[0]!.findings.join("\n"));
        return same ? [`${title(id)}: ${judge(three[0]!)} gave the same findings three times running`] : [];
      });
    }),
  ];

  const lastPerson = records.findLastIndex(r => r.by.kind === "person");
  const floorRun = records.findLast((r): r is Judgement => r.kind === "judgement" && r.judge.kind === "check" && r.floor !== undefined);
  const needsYou = [
    ...(o.approved ? [] : [`the outcome is not approved (version ${o.id})`]),
    ...decisions.filter(d => at(d.id) > lastPerson && d.by.kind === "agent")
      .map(d => `decision ${d.id} by ${d.by.name} about ${d.about}: ${d.what}`),
    ...(floorRun && floorRun.floor !== now.floor
      && !decisions.some(d => at(d.id) > at(floorRun.id) && d.about === "floor") ? ["the floor changed"] : []),
    ...(now.skipped ? [`${now.skipped} unreadable records`] : []),
  ];

  const done = o.approved && lines.every(l => l.status === "delivered")
    && iterations.every(i => !i.used || (i.closed?.as === "done" && i.status === "clean"));
  const findings = iterations.filter(i => i.used).flatMap(i => i.judgements)
    .map(id => records[at(id)] as Judgement).filter(j => j.status === "findings")
    .sort((a, b) => at(b.id) - at(a.id))
    .flatMap(j => j.findings.map(text => ({ iteration: j.iteration, judgement: j.id, text })));
  const time = (r?: LkRecord) => r ? Date.parse(r.at) : now.at.getTime();
  return {
    outcome: o, lines, iterations, findings, done, offCourse, needsYou,
    decisions,
    notUsed: iterations.filter(i => i.closed?.as === "not-used").map(i => ({ iteration: i.iteration, why: i.closed!.why ?? "" })),
    numbers: {
      delivered: lines.filter(l => l.status === "delivered").length, total: lines.length,
      rework: { notUsed: iterations.filter(i => i.closed?.as === "not-used").length,
        findingRounds: records.filter(r => r.kind === "judgement" && r.status === "findings").length },
      hours: (time(done ? records.at(-1) : undefined) - time(records[0])) / 3600000,
      costUsd: records.reduce((n, r) => n + (r.kind === "judgement" || r.kind === "usage" ? r.costUsd ?? 0 : 0), 0),
    },
  };
}

/** One evidence as the trace shows it: address, short hash, what and version, provenance. */
function shown(records: LkRecord[], e: Evidence): string {
  const p = e.provenance, who = authorOf(records, e);
  const from = p === undefined ? "" : p === "unchecked" ? "; provenance unchecked"
    : `; ${p.source}: ${capped([p.note])[0]}${who === "conflict" ? " (conflict: the source says a person wrote it; an agent made records here)" : who === "none" ? "" : ` (wrote: ${who})`}`;
  // Recorded under a moving name before addresses were resolved: fixed at capture, but the address does not name it,
  // whole or by a prefix after its last colon.
  const tail = e.address.slice(e.address.lastIndexOf(":") + 1);
  const moving = e.version !== undefined && !e.address.includes(e.version) && !(tail && e.version.startsWith(tail)) ? "; unpinned evidence" : "";
  return `${e.address} ${e.hash.slice(0, 7)} ${e.what}${e.version !== undefined ? ` at ${e.version}` : ""}${from}${moving}`;
}

/** Top down: the ask, each line, the iterations and judgements that speak to it, their evidence; then what was closed not used. */
export function trace(state: State, records: LkRecord[]): string {
  const pos = new Map(records.map((r, i) => [r.id, i]));
  const byId = new Map(records.map(r => [r.id, r]));
  const out = [state.outcome.ask, `  version ${state.outcome.id}, ${state.outcome.approved ? "approved" : "not approved"}${state.done ? ", done" : ""}`];
  for (const { line, status } of state.lines) {
    out.push(`  ${line.id} ${line.text}: ${status}`);
    const speak = latest(records.filter((r): r is Judgement => r.kind === "judgement" && r.judge.kind !== "check"
      && (pos.get(r.id) ?? -1) > (pos.get(line.set) ?? -1) && r.lines.some(s => s.id === line.id && s.says !== "not-yet")), pos);
    for (const it of state.iterations.filter(i => i.used && speak.some(j => j.iteration === i.iteration.id))) {
      out.push(`    ${it.iteration.id} ${it.iteration.title}: ${it.closed?.as ?? "open"}, ${it.status}`);
      for (const j of speak.filter(j => j.iteration === it.iteration.id)) {
        out.push(`      ${judge(j)}: ${j.status}, says ${j.lines.find(s => s.id === line.id)!.says}${j.unpinned ? `, unpinned: ${j.unpinned}` : ""}`);
        for (const id of j.evidence) {
          const e = byId.get(id);
          out.push(`        ${e?.kind === "evidence" ? shown(records, e) : `${id}: not readable`}`);
        }
      }
    }
  }
  out.push("Closed, not used", ...(state.notUsed.length ? state.notUsed.map(n => `  ${n.iteration.id} ${n.iteration.title}: ${n.why}`) : ["  (none)"]));
  return out.join("\n");
}
