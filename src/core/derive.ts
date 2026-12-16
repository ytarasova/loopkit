import { authorOf, evidenceUnder, factsOf } from "./evidence";
import { listed } from "./graph";
import { capped, TURN_COST_BOUND_USD } from "./judge";
import { current } from "./outcome";
import { parentOf, baselines, counts, findingsOf, rowName, STANDING, subjectOf, blueprintOf, unaccepted, type Close, type Decision, type Evidence, type Iteration, type Judgement, type Line, type LkRecord, type Outcome, type Report, type Usage } from "./records";
import { approved, LOST_JUDGES, blueprintToAccept, foundBy, subject, judgeName, LINE, NEED, OVERTURN, outOfDateBecause, plainReason, removesCharge, sameFailure, usd, VERIFIED, weight, withCause, type Need, type Spent } from "./words";
import { blank, quoted, raw, reword, type Said } from "./said";

export type Status = "clean" | "findings" | "stale" | "unchecked" | "not-yet";
// by = the deciding judgement's id; speak = the model and person judgements that speak to it since its text was set,
// the latest per iteration and judge, in store order; waits "person": a line that needs a person, which another judge
// says is delivered (rule 8), so only a person's judgement is left to do; cause: why it is out of date, in words
export type LineState = { line: Line; status: "delivered" | "findings" | "stale" | "not-yet"; waits?: "person"; by?: string; speak: string[]; cause?: string };
// judgements: the counted ones its own status is made of (a model's left out while a person's stands); cause: why its
// status is out of date, in words (its own judgement's, else a part's)
export type IterState = { iteration: Iteration; closed?: Close; used: boolean; own: Status; status: Status; children: string[]; judgements: string[]; cause?: string };
export type State = { outcome: Outcome; lines: LineState[]; iterations: IterState[];      // oldest first; iterations[0] is the root
  decisions: Decision[];                                                  // oldest first, the author in `by`
  findings: { iteration: string; judgement: string; text: string; severity?: "nit" | "pre-existing" }[];   // open findings of counted judgements, newest first; a nit or pre-existing one says its word in text
  notUsed: { iteration: Iteration; why?: Said }[];                       // closed not-used, with the close's why
  withdrawals: Withdrawal[];                                              // oldest first; one a person overturned is not one
  overBound: { id: string; usd: number; bound: number }[];                // usage over the turn-cost bound, not withdrawn
  done: boolean; offCourse: OffCourse[];                                  // newest first, by the judgement's position
  needsYou: string[];          // what only a person can do: approve the outcome, accept the blueprint, answer what cannot be undone
  needs: Need[];               // the same rows as fields (kind, what, command, why, path): the page draws these
  agents: Decided[];           // Decided by agents, newest first: each counts already; a person may confirm or overturn it
  unaccepted: string[];        // judgements of a working blueprint not accepted: the latest per iteration, judge and module, in store order; they count for nothing
  pending?: string;            // the working blueprint's hash, when a person has not accepted it
  parent?: Said;               // the session the work item reports to (records.ts parentOf)
  reported?: Report;           // the last report sent to a parent
  stale: string[];                                                        // judgements stale now: on an open iteration, evidence moved or went unseen
  outOfDate: Record<string, string>;                                      // each of those, by id: why, in words
  numbers: { delivered: number; total: number; rework: { notUsed: number; findingRounds: number };
    from: string; hours: number; costUsd: number } };   // hours on the wall clock, from the earliest record (from) to done or now
/**
 * One thing off course, on `iteration`, as one line (`text`). Unasked work also says what it was and who found it, in
 * words, with the finding judgement's path, so a page links it.
 */
export type OffCourse = { iteration: string; text: string; unasked?: { what: Said; found: string; judgement: string } };
/** A usage record's cost taken back: by the usage record `id`, of the record `corrects`, with who, why and when. */
export type Withdrawal = { id: string; corrects: string; usd: number; by: Said; byKind: Usage["by"]["kind"]; why: Said; at: string };
/** What an agent decided, as Decided by agents lists it: the record (a decision, or a usage record taking a cost back), what it is about, what, why, who, when. */
// effect: what a person's overturn undoes: a charge (charged again), unasked work kept (back under Off course), or nothing:
// "line" when it is about a done-when line (the person changes the line back), "none" otherwise.
// about, what, why and by are as shown: record text quoted (said.ts), a cost taken back in loopkit's own words.
export type Decided = { id: string; about: string; what: string; why?: string; by: string; at: string;
  effect: { charge: number } | { unasked: number } | "line" | "none" };
export type Now = { hashes: Map<string, string | null>;   // keyed by evidence record id: that evidence's hash now
  blueprint?: string; skipped: number; at: Date;
  differs?: { hash: string; what: string };   // the working blueprint, when it is not the blueprint in use (blueprint.ts used)
  lost?: { hash: string; judges: (typeof LOST_JUDGES)[keyof typeof LOST_JUDGES] };   // the newest accepted blueprint that cannot be read
  accepted?: { at: string; item: string; path: string };   // when and where the blueprint in use was accepted (blueprint.ts used)
  rows?: string[];               // the effective blueprint's row names: a judgement of a row not among them is history; absent: the blueprint is unread
  turnCostBoundUsd?: number };   // from the blueprint file; TURN_COST_BOUND_USD when it sets none

/** The longest gap between two records of an item that counts as work; a longer one counts this much. */
// ponytail: one cap for every gap, so a 2h build with no record counts 30m; a host's own measure of time at work if that bites.
export const ACTIVE_GAP_CAP_MS = 30 * 60000;
/**
 * Active time at each of these times (ms, in order): the gaps before it, each counted at most ACTIVE_GAP_CAP_MS, so a
 * night away is not work. The rule the time left (screen.ts eta) uses; the Timeline (spent) uses the same 30 minutes.
 */
export function activeClock(ts: number[]): number[] {
  const out: number[] = [];
  ts.forEach((t, i) => out.push(i ? out[i - 1]! + Math.min(ACTIVE_GAP_CAP_MS, Math.max(0, t - ts[i - 1]!)) : 0));
  return out;
}

/** Where the time went: blocks along the time axis (ISO times), and each bucket's total in milliseconds. */
export type Spending = { blocks: { kind: Spent; from: string; to: string }[]; totals: Record<Spent, number> };
/**
 * Where the time went, from the records alone (owner, Task 10d), from the earliest record to the latest when done, or to now, whatever the file order:
 * each span in this order (the owner's ruling: waiting means the work was held up on the owner, and work goes on while an
 * outcome waits for approval, Concepts §6):
 * 1. working: a gap between two records, or from the last one to now, of at most 30 minutes (the rule the time left
 *    uses): agents at work. It wins over everything else;
 * 2. blocked, inside a longer gap: a judge that gave no verdict (until that judge's next verdict on that iteration), a
 *    close refused (its judgement not clean, until the iteration closes or a close's judgement is clean), a blueprint
 *    not accepted (a judgement in observe, until a person's decision about the blueprint);
 * 3. waiting on you, inside a longer gap and not blocked, while a Needs you item waits on a person: an outcome version
 *    not approved (until the next version), an agent's decision about a standing subject (until a person's decision
 *    about it or its subject), a line a model says is delivered that only a person delivers (until a person's
 *    judgement of it), a turn charged over the limit and not withdrawn (until now);
 * 4. idle: the rest.
 * The blocks cover the time once, so the totals add up to the hours (numbers.hours).
 */
export function spent(state: State, records: LkRecord[]): Spending {
  const totals: Record<Spent, number> = { working: 0, waiting: 0, blocked: 0, idle: 0 };
  if (!records.length) return { blocks: [], totals };
  const at = (r: LkRecord) => Date.parse(r.at), start = Date.parse(state.numbers.from), end = start + state.numbers.hours * 3600000;
  const waiting: [number, number][] = [], blocked: [number, number][] = [];
  const person = new Set(state.outcome.lines.filter(l => l.needs === "person").map(l => l.id)), over = new Set(state.overBound.map(u => u.id));
  // Each wait ends at the first later record in the file that answers it. One pass from the end keeps, for each kind
  // of answer, the index of the first one after the record at hand, so the pass is linear (re-review: it was O(n²)).
  let outcome: number | undefined;
  const byAbout = new Map<string, number>(), bySubject = new Map<string, number>(), byLine = new Map<string, number>();
  const verdict = new Map<string, number>(), cleanClose = new Map<string, number>(), closed = new Map<string, number>();
  const until = (...xs: (number | undefined)[]) => { const i = Math.min(...xs.map(x => x ?? Infinity)); return i === Infinity ? end : at(records[i]!); };
  for (let i = records.length - 1; i >= 0; i--) {
    const r = records[i]!, from = at(r);
    if (r.kind === "outcome") { if (!r.approved) waiting.push([from, until(outcome)]); outcome = i; }
    if (r.kind === "decision" && r.by.kind !== "person" && STANDING.includes(subjectOf(r.about)))
      waiting.push([from, until(byAbout.get(r.id), bySubject.get(subjectOf(r.about)))]);
    if (r.kind === "decision" && r.by.kind === "person") { byAbout.set(raw(r.about), i); bySubject.set(subjectOf(r.about), i); }
    if (r.kind === "usage" && over.has(r.id)) waiting.push([from, end]);
    if (r.kind === "close") closed.set(r.iteration, i);
    if (r.kind !== "judgement") continue;
    const lines = r.lines.filter(s => s.says === "delivered" && person.has(s.id)).map(s => s.id);
    if (r.judge.kind === "model" && counts(r) === "clean" && lines.length) waiting.push([from, until(...lines.map(l => byLine.get(l)))]);
    const same = `${r.iteration}\n${r.judge.kind}\n${rowName(r)}`;   // the same judge on the same iteration
    if (r.status === "unchecked") blocked.push([from, until(verdict.get(same))]);
    if (r.trigger === "close" && counts(r) !== "clean") blocked.push([from, until(closed.get(r.iteration), cleanClose.get(same))]);
    if (r.mode === "observe") blocked.push([from, until(bySubject.get("blueprint"))]);
    if (r.status !== "unchecked") verdict.set(same, i);
    if (r.trigger === "close" && counts(r) === "clean") cleanClose.set(same, i);
    if (r.judge.kind === "person") for (const s of r.lines) byLine.set(s.id, i);
  }
  // One sweep along the time axis: the edges of every wait cut the long gaps, and a count of the waits and blocks open
  // at each piece's middle gives its kind.
  const events = [...waiting.map(w => [w, 0] as const), ...blocked.map(w => [w, 1] as const)].filter(([[a, b]]) => b > a)
    .flatMap(([[a, b], k]) => [{ t: a, k, d: 1 }, { t: b, k, d: -1 }]).sort((x, y) => x.t - y.t);
  const open: [number, number] = [0, 0];
  let e = 0, c = 0;
  const pieces: { kind: Spent; from: number; to: number }[] = [];
  const ts = [...records.map(r => Math.min(end, Math.max(start, at(r)))).sort((a, b) => a - b), end];
  ts.slice(1).forEach((b, k) => {
    const a = ts[k]!;
    if (b <= a) return;
    if (b - a <= ACTIVE_GAP_CAP_MS) { pieces.push({ kind: "working", from: a, to: b }); return; }
    while (c < events.length && events[c]!.t <= a) c++;
    const cuts = [a];
    for (; c < events.length && events[c]!.t < b; c++) if (events[c]!.t !== cuts.at(-1)) cuts.push(events[c]!.t);
    cuts.push(b);
    cuts.slice(1).forEach((d, j) => {
      const from = cuts[j]!, mid = (from + d) / 2;
      for (; e < events.length && events[e]!.t <= mid; e++) open[events[e]!.k] += events[e]!.d;
      pieces.push({ kind: open[1] ? "blocked" : open[0] ? "waiting" : "idle", from, to: d });
    });
  });
  const merged: typeof pieces = [];
  for (const p of pieces) {
    totals[p.kind] += p.to - p.from;
    const last = merged.at(-1);
    if (last && last.kind === p.kind && last.to === p.from) last.to = p.to; else merged.push({ ...p });
  }
  return { blocks: merged.map(p => ({ kind: p.kind, from: new Date(p.from).toISOString(), to: new Date(p.to).toISOString() })), totals };
}

const ORDER: Status[] = ["findings", "stale", "unchecked", "not-yet", "clean"];
const worst = (ss: Status[]): Status => ORDER.find(s => ss.includes(s)) ?? "clean";
export const judge = judgeName;
/** A line's status, a judgement's or an iteration's, as the plain text says it: its mark and its word. */
export const lineWord = (s: LineState["status"], cause?: string) => `${LINE[s].mark} ${withCause(LINE[s].word, cause)}`;
export const verifiedWord = (s: Status, cause?: string) => `${VERIFIED[s].mark} ${withCause(VERIFIED[s].word, cause)}`;
/** Why an iteration's status is out of date; none when its status is another. */
export const statusCause = (i: IterState) => i.status === "stale" ? i.cause : undefined;
/** An iteration's status in words, with its cause when it is out of date. */
export const iterWord = (i: IterState) => withCause(VERIFIED[i.status].word, statusCause(i));
/** What a judgement says of a line, in the line's words: delivered, contradicted, not yet. */
export const saysWord = (s: "delivered" | "not-yet" | "contradicted") => LINE[s === "contradicted" ? "findings" : s].word;

/** Per iteration, judge kind and row, the latest of `js`, in store order. */
function latest(js: Judgement[], pos: Map<string, number>): Judgement[] {
  const m = new Map<string, Judgement>();
  for (const j of js) m.set(`${j.iteration}\n${j.judge.kind}\n${rowName(j)}`, j);
  return [...m.values()].sort((a, b) => pos.get(a.id)! - pos.get(b.id)!);
}

/** The parent and the last report, where there are. */
const withParent = (records: LkRecord[]) => {
  const parent = parentOf(records), reported = records.findLast((r): r is Report => r.kind === "report");
  return { ...(parent !== undefined && { parent }), ...(reported && { reported }) };
};

/** Done, composed bottom up from the records and what the artifacts hold now. Order is position in the store. */
export function derive(records: LkRecord[], now: Now): State {
  const pos = new Map(records.map((r, i) => [r.id, i])), byId = new Map(records.map(r => [r.id, r]));
  const at = (id: string) => pos.get(id) ?? -1;
  const o = current(records), its = listed(records);
  const used = new Set(its.filter(i => i.used).map(i => i.iteration.id));
  const open = new Set(its.filter(i => !i.closed).map(i => i.iteration.id));
  const evidence = new Map(records.filter((r): r is Evidence => r.kind === "evidence").map(e => [e.id, e]));
  // A baseline run judges the base, not the iteration it is recorded on: it is left out.
  const base = baselines(records);
  // A judgement taken in observe reports only (§8.15): it counts toward nothing. Those of a working blueprint no person
  // has accepted are listed as feedback, the latest of each module.
  const all = records.filter((r): r is Judgement => r.kind === "judgement" && used.has(r.iteration) && !base.has(r.id));
  const judgements = all.filter(j => j.mode !== "observe");
  const fed = latest(all.filter(j => unaccepted(j, now.blueprint)), pos);
  // Counted: the latest judgement per iteration, judge kind and row, of the rows in the effective blueprint now. A row
  // dropped from the blueprint, or a judgement on the blueprint itself once the blueprint reads again, is history; one row's run
  // leaves another row's judgement standing.
  const counted = latest(judgements.filter(j => !now.rows || now.rows.includes(rowName(j))), pos);
  // A decision linking a close counts only when that close is the first of its iteration; a later close is ignored.
  const first = new Set(its.flatMap(i => i.closed ? [i.closed.id] : []));
  const decisions = records.filter((r): r is Decision => r.kind === "decision"
    && !r.links.some(l => byId.get(l)?.kind === "close" && !first.has(l))).map(d => ({ ...d, about: reword(d.about, subjectOf) }));

  // Stale, on an open iteration only (a closed one closed on a version and is not looked at again): an evidence it
  // names has another hash now or is gone, or a review did not see what is under its iteration now. Evidence at a
  // fixed version does not move. A review saw an evidence when it named one at the same address and hash; one recorded
  // after it and not seen is new to it: only a judgement of the iteration's evidence is stale by new evidence. One of
  // the working state (a check, or a row whose module saw that state alone) is stale only when what it saw moved. A
  // person who judged only the whole working state judged nothing.
  const pair = (e: Evidence) => `${raw(e.address)}\n${e.hash}`;
  const under = new Map<string, Evidence[]>();
  const underOf = (it: string) => under.get(it) ?? under.set(it, evidenceUnder(records, it).filter(e => raw(e.what) !== "tree")).get(it)!;
  // Why a judgement is stale, in words; undefined when it is not.
  const why = new Map<string, string | undefined>();
  const staleWhy = (j: Judgement): string | undefined => {
    if (why.has(j.id)) return why.get(j.id);
    const because = (w?: Parameters<typeof outOfDateBecause>[0]) => { const c = w && outOfDateBecause(w, j.judge.kind === "check"); why.set(j.id, c); return c; };
    if (!open.has(j.iteration)) return because();
    const named = j.evidence.map(id => evidence.get(id));
    if (named.some(e => !e || (e.version === undefined && now.hashes.get(e.id) === null))) return because("gone");
    if (named.some(e => e!.version === undefined && now.hashes.get(e!.id) !== e!.hash)) return because("changed");
    const saw = new Set(named.map(e => pair(e!))), under = underOf(j.iteration);
    const unseen = under.some(e => at(e.id) > at(j.id) && !saw.has(pair(e)));
    if (j.judge.kind === "person") return because(!under.length ? "nothing" : unseen ? "added" : undefined);
    const ofState = j.judge.kind === "check" || (named.length > 0 && named.every(e => raw(e!.what) === "tree"));
    return because(!ofState && unseen ? "added" : undefined);
  };
  const stale = (j: Judgement) => staleWhy(j) !== undefined;
  // Only important findings count (rule 6): a judgement with nits or pre-existing findings alone counts as clean.
  const effective = (j: Judgement): Status => counts(j) === "findings" ? "findings" : stale(j) ? "stale" : counts(j);

  // Bottom up: a part is stored after its parents, so walking backwards meets every part first.
  const states = new Map<string, IterState>();
  for (const { iteration, closed, used: u } of [...its].reverse()) {
    const mine = counted.filter(j => j.iteration === iteration.id);
    // A person's that is not stale outranks a model's of the same row; one that is stale gives way to a model's of that
    // row made after it. A model's of another row stands.
    const of = (kind: Judgement["judge"]["kind"], j: Judgement) => mine.filter(x => x.judge.kind === kind && rowName(x) === rowName(j));
    const feed = mine.filter(j => j.judge.kind === "model" ? !of("person", j).some(p => !stale(p))
      : j.judge.kind !== "person" || !stale(j) || !of("model", j).some(m => at(m.id) > at(j.id)));
    const own: Status = feed.length ? worst(feed.map(effective)) : "not-yet";
    const kids = its.filter(c => c.used && c.iteration.parents.includes(iteration.id));
    let status = own;
    if (kids.length) {
      // The join: a judgement of the `review` row of its own, by a model or a person, made after the last part closed.
      // A check, or a model's of another row, judges no join.
      const last = kids.every(c => c.closed) ? Math.max(...kids.map(c => at(c.closed!.id))) : Infinity;
      const joined = mine.some(j => j.judge.kind !== "check" && rowName(j) === "review" && at(j.id) > last);
      status = worst([own, ...kids.map(c => states.get(c.iteration.id)!.status), joined ? "clean" : "not-yet"]);
    }
    // Why it is out of date: its own stale judgement's cause, else the first stale part's.
    const cause = own === "stale" ? feed.map(staleWhy).find(Boolean)
      : status === "stale" ? kids.map(c => states.get(c.iteration.id)!).find(c => c.status === "stale")?.cause : undefined;
    states.set(iteration.id, { iteration, ...(closed && { closed }), used: u, own, status,
      children: kids.map(c => c.iteration.id), judgements: feed.map(j => j.id), ...(cause && { cause }) });
  }
  const iterations = its.map(i => states.get(i.iteration.id)!);

  // Per line, of the model and person judgements that speak to it since its text was set: the latest person's, unless
  // it is stale and a model's not stale was made after it; else the latest.
  const lines: LineState[] = o.lines.map(line => {
    const speak = latest(judgements.filter(j => j.judge.kind !== "check" && at(j.id) > at(line.set)
      && j.lines.some(s => s.id === line.id && s.says !== "not-yet")), pos);
    const p = speak.filter(j => j.judge.kind === "person").at(-1), m = speak.filter(j => j.judge.kind === "model").at(-1);
    const d = p && !(stale(p) && m && at(m.id) > at(p.id) && !stale(m)) ? p : speak.at(-1);
    const ids = speak.map(j => j.id);
    if (!d) return { line, status: "not-yet", speak: ids };
    const says = d.lines.find(s => s.id === line.id)!.says;
    const status = says === "contradicted" ? "findings" : stale(d) ? "stale" : counts(d) === "clean" ? "delivered" : "not-yet";
    // Rule 8: a line that needs a person is not delivered by anyone else's judgement; it waits on the person.
    if (status === "delivered" && line.needs === "person" && d.judge.kind !== "person") return { line, status: "not-yet", waits: "person", by: d.id, speak: ids };
    return { line, status, by: d.id, speak: ids, ...(status === "stale" && { cause: staleWhy(d)! }) };
  });

  const title = (id: string) => { const t = states.get(id)?.iteration.title; return t === undefined ? id : `${id} ${quoted(t)}`; };
  const off = (j: Judgement, text: string, unasked?: OffCourse["unasked"]) => ({ at: at(j.id), iteration: j.iteration, text, ...(unasked && { unasked }) });
  // Unasked work names the review that found it in words, then its path (owner, Task 19 leftovers).
  const unasked = (j: Judgement, x: Said) => { const found = foundBy(j, states.get(j.iteration)?.iteration.title);
    return off(j, `${title(j.iteration)}: unasked: ${quoted(x)}; ${found} (${j.id})`, { what: x, found, judgement: j.id }); };
  // A record is answered by a person's decision after it about that record, or about `also` when given (a standing
  // subject; the record a withdrawal corrects): never by any other later record of a person's. Overturned: such a
  // decision says overturn, which undoes it; a confirm leaves it as it is.
  const answered = (id: string, also?: string) => decisions.some(p => p.by.kind === "person" && at(p.id) > at(id) && (raw(p.about) === id || raw(p.about) === also));
  const overturned = (id: string, also?: string) => decisions.some(p => p.by.kind === "person" && at(p.id) > at(id) && (raw(p.about) === id || raw(p.about) === also) && raw(p.what) === OVERTURN);
  // A usage record that corrects another withdraws its cost, when it names a usage record of this item not yet
  // withdrawn and says why (its own why, else a decision about either record), unless a person overturned it: then the
  // charge stands again. Any other is ignored and shown.
  const withdrawals: Withdrawal[] = [], ignored: (OffCourse & { at: number })[] = [];
  for (const r of records) {
    if (r.kind !== "usage" || r.corrects === undefined || overturned(r.id, r.corrects)) continue;
    const target = byId.get(r.corrects);
    const why = [r.why, ...decisions.filter(d => raw(d.about) === r.corrects || raw(d.about) === r.id).slice(0, 1).map(d => d.why)].find(w => !blank(w));
    const bad = target?.kind !== "usage" || target.item !== r.item ? "names no usage record of this item"
      : withdrawals.some(w => w.corrects === target.id) ? "is already withdrawn" : !why ? "has no why" : undefined;
    if (bad) ignored.push({ at: at(r.id), iteration: its[0]?.iteration.id ?? "", text: `usage ${r.id} by ${quoted(r.by.name)} corrects ${r.corrects}, which ${bad}: ignored` });
    else withdrawals.push({ id: r.id, corrects: r.corrects, usd: (target as Usage).costUsd, by: r.by.name, byKind: r.by.kind, why: why!, at: r.at });
  }
  // Promise 3 (owner, 2026-12-02): an agent's decision counts once recorded, its author shown, and waits on no one; until a
  // person confirms or overturns it, it is listed under Decided by agents. Not a decision about a standing subject: that
  // one waits under Needs you. A cost an agent took back is decided the same way. Each says what its overturn undoes:
  // a charge, unasked work kept, or nothing (it only records that the person disagrees).
  // Unasked work is kept by an agent's decision about the review that found it (that judgement's path), until a person
  // overturns that decision: then it is back under Off course. A confirm keeps it kept. No other decision hides it.
  const keeps = (d: Decision) => { const j = byId.get(raw(d.about)); return d.by.kind === "agent" && j?.kind === "judgement" && j.extras.length > 0 ? j : undefined; };
  const kept = (j: Judgement) => decisions.some(d => raw(d.about) === j.id && keeps(d) && !overturned(d.id));
  const effect = (d: Decision): Decided["effect"] => keeps(d) ? { unasked: keeps(d)!.extras.length } : o.lines.some(l => l.id === raw(d.about)) ? "line" : "none";
  const agents: Decided[] = [
    ...decisions.filter(d => d.by.kind === "agent" && !STANDING.includes(raw(d.about)) && !answered(d.id))
      .map(d => ({ id: d.id, about: subject(d.about), what: quoted(d.what), ...(d.why !== undefined && { why: quoted(d.why) }), by: quoted(d.by.name), at: d.at, effect: effect(d) })),
    ...withdrawals.filter(w => (byId.get(w.id) as Usage).by.kind !== "person" && !answered(w.id, w.corrects))
      .map(w => ({ id: w.id, about: w.corrects, what: removesCharge(usd(w.usd)), why: quoted(w.why), by: quoted(w.by), at: w.at, effect: { charge: w.usd } })),
  ].sort((a, b) => at(b.id) - at(a.id));
  const offCourse = [
    ...ignored,
    ...counted.filter(j => j.judge.kind === "model" && !kept(j)).flatMap(j => j.extras.map(x => unasked(j, x))),
    ...counted.flatMap(j => j.lines.filter(s => s.says === "contradicted").map(s => off(j, `${s.id} contradicted by ${judge(j)} on ${title(j.iteration)}`))),
    ...[...used].flatMap(id => {
      const by = new Map<string, Judgement[]>();
      for (const j of judgements) if (j.iteration === id) { const k = `${j.judge.kind}\n${rowName(j)}`; by.set(k, [...by.get(k) ?? [], j]); }
      return [...by.values()].flatMap(js => {
        const three = js.slice(-3), text = (j: Judgement) => findingsOf(j).map(f => raw(f.text)).join("\n");
        // Only findings that count: three judgements of nits or pre-existing findings alone are not a failure.
        const same = three.length === 3 && three[0]!.findings.length > 0 && three.every(j => counts(j) !== "clean" && text(j) === text(three[0]!));
        return same ? [off(three[2]!, sameFailure(title(id), judge(three[0]!)))] : [];
      });
    }),
  ].sort((a, b) => b.at - a.at).map(({ at: _, ...x }): OffCourse => x);

  // Withdrawn usage counts for nothing; one turn above the bound is counted but shown, not trusted.
  const withdrawn = new Set(withdrawals.map(w => w.corrects));
  const bound = now.turnCostBoundUsd ?? TURN_COST_BOUND_USD;
  const suspect = records.filter((r): r is Usage => r.kind === "usage" && !withdrawn.has(r.id) && r.costUsd > bound);
  // The blueprint changed: from the history, not the last run, since the next run records the new blueprint. The last change
  // is where a check judgement's blueprint differs from the one before it, or the blueprint now from the last; it stands until
  // a person's decision about the blueprint recorded after the last judgement on the old blueprint (which settles every earlier
  // change). An agent's decision about the blueprint settles nothing. A run in observe is not the blueprint in use's.
  const blueprints = records.filter((r): r is Judgement => r.kind === "judgement" && r.judge.kind === "check" && blueprintOf(r) !== undefined
    && !base.has(r.id) && r.mode !== "observe");
  const before = blueprints.at(-1) && blueprintOf(blueprints.at(-1)!) !== now.blueprint ? blueprints.at(-1) : blueprints.findLast((j, i) => i + 1 < blueprints.length && blueprintOf(blueprints[i + 1]!) !== blueprintOf(j));
  // Needs you holds only what a person alone can do (owner, 2026-12-02): approve the outcome, deliver a line that needs a
  // person, accept an edit to the blueprint, and answer a decision about a standing subject (the store's history cannot
  // be undone); then what loopkit cannot trust: records it cannot read, a turn charged over the limit.
  const needs: Need[] = [
    ...(o.approved ? [] : [NEED.approve(o.id)]),
    // A line that waits on a person (rule 8): one row each, with the command that delivers it.
    ...lines.filter(l => l.waits === "person").map(l => NEED.person(l.line.id, l.line.text)),
    // A decision about a standing subject by anyone but a person, whatever its iteration's state (rule 7), until a
    // person answers it: a decision about it, or about that subject.
    ...decisions.filter(d => STANDING.includes(raw(d.about)) && d.by.kind !== "person" && !answered(d.id, raw(d.about)))
      .map(d => NEED.decision(d.id, d.by.name, d.about, d.what)),
    // One blueprint change is one row: a working blueprint that differs says it (with its hash); else the history's flag.
    ...(now.lost ? [NEED.lost(now.lost.hash, now.lost.judges)] : []),
    ...(now.differs ? [NEED.differs(now.differs.what, now.differs.hash, now.accepted)]
      // The history flag clears on a person's decision about the blueprint here, or an acceptance in any item, after the change.
      : before && !decisions.some(d => d.by.kind === "person" && at(d.id) > at(before.id) && raw(d.about) === "blueprint")
        && !(now.accepted && Date.parse(now.accepted.at) > Date.parse(before.at)) ? [NEED.changed(now.blueprint)] : []),
    ...(now.skipped ? [NEED.unreadable(now.skipped)] : []),
    ...suspect.map(u => NEED.charge(u.id, u.costUsd, bound)),
  ];
  const needsYou = needs.map(n => n.text);

  const done = o.approved && lines.every(l => l.status === "delivered")
    && iterations.every(i => !i.used || (i.closed?.as === "done" && i.status === "clean"));
  // A nit or a pre-existing finding is listed under its word and counts for nothing.
  const findings = iterations.filter(i => i.used).flatMap(i => i.judgements)
    .map(id => records[at(id)] as Judgement).filter(j => j.status === "findings")
    .sort((a, b) => at(b.id) - at(a.id))
    .flatMap(j => findingsOf(j).map(f => ({ iteration: j.iteration, judgement: j.id, text: `${weight(f.severity)}${quoted(plainReason(f.text))}`,
      ...(f.severity && f.severity !== "important" && { severity: f.severity }) })));
  // The wall clock runs from the earliest record to the latest when done, else to now, whatever the order of the file;
  // a record dated after now counts at now, so the time is never negative.
  const clock = records.map(r => Math.min(Date.parse(r.at), now.at.getTime()));
  const from = clock.reduce((a, b) => Math.min(a, b), now.at.getTime()), to = done ? clock.reduce((a, b) => Math.max(a, b), from) : now.at.getTime();
  return {
    outcome: o, lines, iterations, findings, done, offCourse, needsYou, needs, agents, unaccepted: fed.map(j => j.id), ...(now.differs && { pending: now.differs.hash }),
    ...withParent(records),
    decisions, withdrawals, overBound: suspect.map(u => ({ id: u.id, usd: u.costUsd, bound })), stale: judgements.filter(stale).map(j => j.id),
    outOfDate: Object.fromEntries(judgements.flatMap(j => { const c = staleWhy(j); return c ? [[j.id, c]] : []; })),
    notUsed: iterations.filter(i => i.closed?.as === "not-used").map(i => ({ iteration: i.iteration, ...(i.closed!.why !== undefined && { why: i.closed!.why }) })),
    numbers: {
      delivered: lines.filter(l => l.status === "delivered").length, total: lines.length,
      rework: { notUsed: iterations.filter(i => i.closed?.as === "not-used").length,
        findingRounds: records.filter(r => r.kind === "judgement" && !base.has(r.id) && r.mode !== "observe" && counts(r) === "findings").length },
      from: new Date(from).toISOString(), hours: (to - from) / 3600000,
      costUsd: records.reduce((n, r) => n + (r.kind === "judgement" || (r.kind === "usage" && !withdrawn.has(r.id)) ? r.costUsd ?? 0 : 0), 0),
    },
  };
}

/**
 * Why the iteration `id` may not close done, as the close says it; none when it may. It may when its derived status is
 * clean: its own counted judgements (a person's that stands over the model's), its parts, and the join judged after
 * they closed. The root also needs every line delivered: once closed it is not judged again, so a line left short
 * could never be delivered. A refusal while the working blueprint waits on a person names the acceptance: its modules
 * gave feedback only.
 */
export function refusal(s: State, records: LkRecord[], id: string): string[] {
  const it = s.iterations.find(i => i.iteration.id === id)!;
  const short = it.iteration.parents.length ? [] : s.lines.filter(l => l.status !== "delivered").map(l => `${l.line.id}: ${withCause(LINE[l.status].word, l.cause)}`);
  if (it.status === "clean" && !short.length) return [];
  const counted = records.filter((r): r is Judgement => r.kind === "judgement" && it.judgements.includes(r.id));
  const findings = counted.filter(j => counts(j) !== "clean").flatMap(j => findingsOf(j).map(f => `${judge(j)} (${VERIFIED[counts(j)].word}): ${weight(f.severity)}${quoted(plainReason(f.text))}`));
  if (it.own === "stale") findings.push(`${withCause(VERIFIED.stale.word, it.cause)}; add the evidence again`);
  for (const c of s.iterations.filter(c => it.children.includes(c.iteration.id) && c.status !== "clean"))
    findings.push(`part ${c.iteration.id} ${quoted(c.iteration.title)}: ${withCause(VERIFIED[c.status].word, statusCause(c))}`);
  if (it.status !== "clean" && !findings.length) findings.push(`the iteration is ${withCause(VERIFIED[it.status].word, statusCause(it))}`);
  return [...findings, ...short, ...(s.pending !== undefined ? [blueprintToAccept(s.pending)] : [])];
}

/** Provenance facts, one a line, when the note is the facts shape; otherwise the note as written, capped. Both traces list these. */
export function facts(note: Said): string[] {
  const f = factsOf(note);
  if (!f) return [quoted(reword(note, n => capped([n])[0]!))];
  const sessions = f.sessions.map(x => `${quoted(x.id)} (${[x.tool, x.model].flatMap(t => t === undefined ? [] : [quoted(t)]).join(" ")})`);
  return [`sessions: ${sessions.join(", ") || "none"}`, ...f.ranges.map(r => blank(r.ranges) ? quoted(r.file) : `${quoted(r.file)} ${quoted(r.ranges)}`), `humans: ${f.humans}`];
}

/**
 * Recorded under a moving name before addresses were resolved: fixed at capture, but the address does not name it,
 * whole or by a prefix after its last colon.
 */
export function unpinned(e: Evidence): boolean {
  const address = raw(e.address), version = e.version === undefined ? undefined : raw(e.version), tail = address.slice(address.lastIndexOf(":") + 1);
  return version !== undefined && !address.includes(version) && !(tail && version.startsWith(tail));
}

/** One evidence as the trace shows it: address, short hash, what and version, provenance; then its facts, one a line. */
function shown(records: LkRecord[], e: Evidence): string[] {
  const p = e.provenance, who = authorOf(records, e);
  const from = p === undefined ? "" : p === "unchecked" ? "; provenance unchecked"
    : `; ${quoted(p.source)}${who === "conflict" ? " (conflict: the source says a person wrote it; an agent made records here)" : who === "none" ? "" : ` (wrote: ${who})`}`;
  const moving = unpinned(e) ? "; unpinned evidence" : "";
  return [`${quoted(e.address)} ${e.hash.slice(0, 7)} ${quoted(e.what)}${e.version !== undefined ? ` at ${quoted(e.version)}` : ""}${from}${moving}`,
    ...(typeof p === "object" ? facts(p.note).map(f => `  ${f}`) : [])];
}

/** How many open findings count: the important ones (a nit or a pre-existing one is listed and counts for nothing). */
export const important = (s: Pick<State, "findings">) => s.findings.filter(f => !f.severity).length;
/** A judgement's nits and pre-existing findings, counted under their words: ", 2 pre-existing, 1 nit"; "" when none. */
export const minor = (j: Judgement) => (["pre-existing", "nit"] as const).map(w => [w, findingsOf(j).filter(f => f.severity === w).length] as const)
  .filter(([, n]) => n).map(([w, n]) => `, ${n} ${w}`).join("");

/**
 * Top down: whether the item is done and why not; the ask; each line, the iterations and judgements that speak to it,
 * their evidence; then the used iterations that speak to no line, and what was closed not used.
 */
export function trace(state: State, records: LkRecord[]): string {
  const byId = new Map(records.map(r => [r.id, r]));
  const where = (i: IterState) => `${i.closed?.as === "done" ? "closed" : "open"}, ${verifiedWord(i.status, statusCause(i))}`;
  const why = [
    ...(state.outcome.approved ? [] : [`the outcome is ${approved(false)}`]),
    ...state.lines.filter(l => l.status !== "delivered").map(l => `${l.line.id} ${lineWord(l.status, l.cause)}`),
    ...state.iterations.filter(i => i.used && !(i.closed?.as === "done" && i.status === "clean")).map(i => `${i.iteration.id} ${where(i)}`),
  ];
  const out = [state.done ? "Done" : `Not done: ${why.join("; ")}`, quoted(state.outcome.ask),
    `  version ${state.outcome.id}, ${approved(state.outcome.approved)}`];
  const spoke = new Set<string>();
  for (const { line, status, cause } of state.lines) {
    out.push(`  ${line.id} ${quoted(line.text)}: ${lineWord(status, cause)}`);
    const speak = state.lines.find(l => l.line === line)!.speak.map(id => byId.get(id) as Judgement);
    for (const it of state.iterations.filter(i => i.used && speak.some(j => j.iteration === i.iteration.id))) {
      spoke.add(it.iteration.id);
      out.push(`    ${it.iteration.id} ${quoted(it.iteration.title)}: ${where(it)}`);
      // Its counted judgements with nits or pre-existing findings, under their words (a check speaks to no line).
      for (const j of it.judgements.map(id => byId.get(id) as Judgement).filter(j => minor(j) && !speak.includes(j)))
        out.push(`      ${judge(j)} ${j.id}: ${verifiedWord(counts(j))}${minor(j)}`);
      for (const j of speak.filter(j => j.iteration === it.iteration.id)) {
        out.push(`      ${judge(j)} ${j.id}: ${verifiedWord(counts(j))}${minor(j)}, says ${saysWord(j.lines.find(s => s.id === line.id)!.says)}${j.unpinned ? `, unpinned: ${quoted(j.unpinned)}` : ""}`);
        for (const id of j.evidence) {
          const e = byId.get(id);
          out.push(...(e?.kind === "evidence" ? shown(records, e) : [`${id}: not readable`]).map(l => `        ${l}`));
        }
      }
    }
  }
  const other = state.iterations.filter(i => i.used && !spoke.has(i.iteration.id));
  out.push("Other iterations", ...(other.length ? other.flatMap(i => [`  ${i.iteration.id} ${quoted(i.iteration.title)}: ${where(i)}`,
    ...i.judgements.map(id => byId.get(id) as Judgement).map(j => `    ${judge(j)} ${j.id}: ${verifiedWord(counts(j))}${minor(j)}`)]) : ["  (none)"]));
  out.push("Closed, not used", ...(state.notUsed.length ? state.notUsed.map(n => `  ${n.iteration.id} ${quoted(n.iteration.title)}: ${n.why === undefined ? "" : quoted(n.why)}`) : ["  (none)"]));
  return out.join("\n");
}
