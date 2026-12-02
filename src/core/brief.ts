import type { IterState, State, Withdrawal } from "./derive";
import { authorOf } from "./evidence";
import type { Evidence, Judgement, LkRecord } from "./records";

/** One line, at most 240 characters. */
const one = (s: string) => {
  const t = s.replace(/\s*\n\s*/g, " / ").trim();
  return t.length > 240 ? `${t.slice(0, 239)}…` : t;
};
const REPORT = "loopkit report";
/** A withdrawal as the report and the brief show it: the amount, the record it was taken from, why, who, its record, when. */
export const withdrew = (w: Withdrawal) => `withdrew $${w.usd.toFixed(2)} of usage ${w.corrects}; why: ${w.why} (by ${w.by}, ${w.id}, ${w.at})`;
/** The first n items as list lines, then how many more there are and the command that shows them. */
const list = (items: string[], n: number, more: string) => !items.length ? ["(none)"]
  : [...items.slice(0, n).map(i => `- ${one(i)}`), ...(items.length > n ? [`- … ${items.length - n} more: ${more}`] : [])];
const name = (j: Judgement) => j.judge.name.startsWith(j.judge.kind) ? j.judge.name : `${j.judge.kind} ${j.judge.name}`;

/**
 * What asks for attention on the open iterations: the open findings and what is unchecked, newest judgement first; and
 * evidence to look at again: stale judgements, work judged unpinned, and provenance that conflicts with the records.
 */
export function attention(state: State, records: LkRecord[]): { findings: string[]; look: string[] } {
  const byId = new Map(records.map(r => [r.id, r])), pos = new Map(records.map((r, i) => [r.id, i]));
  const open = state.iterations.filter(i => i.used && !i.closed);
  // A judgement id these records do not hold is left out.
  const counted = open.flatMap(i => i.judgements.flatMap(id => { const j = byId.get(id); return j?.kind === "judgement" ? [j] : []; }));
  const findings = [
    ...state.findings.map(x => ({ at: pos.get(x.judgement) ?? -1, text: `${x.iteration}: ${x.text}` })),
    ...counted.filter(j => j.status === "unchecked").flatMap(j => j.findings.map(t => ({ at: pos.get(j.id) ?? -1, text: `${j.iteration}: unchecked, ${name(j)}: ${t}` }))),
  ].sort((a, b) => b.at - a.at).map(x => x.text);
  const latest = new Map<string, Evidence>();
  for (const r of records) if (r.kind === "evidence") latest.set(r.address, r);
  const look = [
    ...open.filter(i => i.own === "stale").map(i => `${i.iteration.id}: stale: evidence judged here changed since; add it again`),
    ...counted.filter(j => j.unpinned).map(j => `${j.iteration}: ${name(j)} judged unpinned work (${j.unpinned})`),
    ...[...latest.values()].filter(e => authorOf(records, e) === "conflict")
      .map(e => `${e.address}: provenance conflict: the source says a person wrote it; an agent made records here`),
  ];
  return { findings, look };
}

const CONTINUE = ["## To continue",
  "loopkit evidence add <address>          the work, at a fixed version where it has one",
  "loopkit check                           the floor's checks on the work as it is",
  "loopkit review --model                  the model's review of the focused iteration's evidence",
  "loopkit iter close --done --why <text>  runs both; closes only when they are clean",
  "loopkit report                          the whole picture; loopkit trace for each line down to its evidence"];

/**
 * What a fresh agent needs to continue the work item, from its state alone: whether it is done, the ask as typed, each
 * done-when line, what needs the owner, where work is and what to work on next, open findings newest first, evidence to
 * look at again, decisions newest first (recent withdrawals of cost before them), what closed done lately and what closed not used, and how to continue. Every
 * section is capped, every item one line, so the whole is at most 150 lines.
 */
export function brief(state: State, records: LkRecord[], focused?: string): string {
  const o = state.outcome, pos = new Map(records.map((r, i) => [r.id, i]));
  const its = new Map(state.iterations.map(i => [i.iteration.id, i]));
  const open = state.iterations.filter(i => i.used && !i.closed);
  const label = (i: IterState) => `${i.iteration.id} ${i.iteration.title} (${i.status})`;

  // Where work is: the focused iteration, its open parents, and the next to work on: the focused one when it has no
  // open part, else its newest open part with none, else the newest open iteration with none. The root is the whole
  // item, not a next step: with only the root left, nothing is planned.
  const f = focused ? its.get(focused) : undefined;
  const root = state.iterations[0]!.iteration.id;
  // Every ancestor, closed or not (a closed parent's parents may be open), each walked once.
  const all = new Map<string, Set<string>>();
  const ancestors = (id: string): Set<string> => all.get(id) ?? all.set(id, new Set(
    (its.get(id)?.iteration.parents ?? []).flatMap(p => [p, ...ancestors(p)]))).get(id)!;
  const above = f ? [...ancestors(f.iteration.id)].map(id => its.get(id)!).filter(p => p.used && !p.closed) : [];
  const leaves = open.filter(i => !i.children.some(c => !its.get(c)!.closed)).reverse();
  const next = leaves.find(i => f && (i === f || ancestors(i.iteration.id).has(f.iteration.id))) ?? leaves[0];
  const short = state.lines.filter(l => l.status !== "delivered").map(l => l.line.id);
  const where = [
    ...(f ? [`Focused: ${label(f)}${f.closed ? `, closed ${f.closed.as}` : ""}`, ...above.slice(0, 5).map(p => `  under: ${label(p)}`)]
      : ["Focused: no iteration"]),
    next && next.iteration.id !== root ? `Next: ${label(next)}`
      : `Next: nothing planned in the records. Not-yet lines: ${short.join(", ") || "none"}. Start one with \`loopkit iter start <title> --parent ${root}\`.`,
    ...open.filter(i => i !== f && i !== next && !above.includes(i)).slice(0, 8).map(i => `Also open: ${label(i)}`),
  ];

  const { findings, look } = attention(state, records);

  const recent = state.iterations.filter(i => i.closed?.as === "done").sort((a, b) => (pos.get(b.closed!.id) ?? -1) - (pos.get(a.closed!.id) ?? -1));
  // A withdrawal is shown while recent: until a person records anything after it.
  const seen = records.findLastIndex(r => r.by.kind === "person");
  const withdrawn = state.withdrawals.filter(w => (pos.get(w.id) ?? -1) > seen).reverse().map(withdrew);
  const offIts = new Set(state.offCourse.slice(5).map(x => x.iteration)).size;
  return [
    `# ${one(o.ask.split("\n")[0]!)}: ${state.done ? "done" : "not done"}`,
    `item ${o.item}, outcome version ${o.id}, ${o.approved ? "approved" : "not approved"}; ${state.numbers.delivered}/${state.numbers.total} delivered, ${state.findings.length} findings`,
    "", "## Ask", ...o.ask.split("\n").slice(0, 10).map(l => l.slice(0, 240)), ...(o.ask.split("\n").length > 10 ? ["… (loopkit item show)"] : []),
    "", "## Done when", ...list(state.lines.map(l => `${l.line.id} ${l.line.text}: ${l.status}`), 20, "loopkit trace"),
    "", "## Needs the owner", ...list(state.needsYou, 8, REPORT),
    "", "## Off course, newest first", ...list(state.offCourse.slice(0, 5).map(x => x.text), 5, REPORT),
    ...(offIts ? [`- … ${state.offCourse.length - 5} more across ${offIts} iterations: ${REPORT}`] : []),
    "", "## Where work is", ...where,
    "", "## Open findings, newest first", ...list(findings, 15, REPORT),
    "", "## Evidence to look at again", ...list(look, 8, REPORT),
    "", "## Decisions, newest first", ...list([...withdrawn, ...[...state.decisions].reverse().map(d => `${d.about}: ${d.what}; why: ${d.why ?? "(none given)"} (by ${d.by.name})`)], 10, REPORT),
    "", "## Recently closed, done", ...list(recent.map(i => `${i.iteration.id} ${i.iteration.title}: ${i.closed!.why ?? ""}`), 5, "loopkit iter list"),
    "", "## Closed, not used", ...list(state.notUsed.map(n => `${n.iteration.id} ${n.iteration.title}: ${n.why}`), 8, "loopkit trace"),
    "", ...CONTINUE,
  ].join("\n");
}
