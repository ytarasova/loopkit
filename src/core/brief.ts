import type { IterState, State } from "./derive";
import { authorOf } from "./evidence";
import type { Evidence, Judgement, LkRecord } from "./records";

const MAX_LINES = 150;
/** One line, at most 240 characters. */
const one = (s: string) => {
  const t = s.replace(/\s*\n\s*/g, " / ").trim();
  return t.length > 240 ? `${t.slice(0, 239)}…` : t;
};
/** The first n items as list lines, then how many more there are. */
const list = (items: string[], n: number) => !items.length ? ["(none)"]
  : [...items.slice(0, n).map(i => `- ${one(i)}`), ...(items.length > n ? [`- … ${items.length - n} more: loopkit trace`] : [])];
const name = (j: Judgement) => j.judge.name.startsWith(j.judge.kind) ? j.judge.name : `${j.judge.kind} ${j.judge.name}`;

const CONTINUE = ["## To continue",
  "loopkit evidence add <address>          the work, at a fixed version where it has one",
  "loopkit check                           the floor's checks on the work as it is",
  "loopkit review --model                  the model's review of the focused iteration's evidence",
  "loopkit iter close --done --why <text>  runs both; closes only when they are clean",
  "loopkit report                          the whole picture; loopkit trace for each line down to its evidence"];

/**
 * What a fresh agent needs to continue the work item, from its state alone: whether it is done, the ask as typed, each
 * done-when line, what needs the owner, where work is and what to work on next, open findings newest first, evidence to
 * look at again, decisions newest first, what was closed not used, and how to continue. At most 150 lines.
 */
export function brief(state: State, records: LkRecord[], focused?: string): string {
  const o = state.outcome, byId = new Map(records.map(r => [r.id, r]));
  const its = new Map(state.iterations.map(i => [i.iteration.id, i]));
  const open = state.iterations.filter(i => i.used && !i.closed);
  const label = (i: IterState) => `${i.iteration.id} ${i.iteration.title} (${i.status})`;
  const counted = open.flatMap(i => i.judgements.map(id => byId.get(id) as Judgement));

  // Where work is: the focused iteration, its open parents, and the next to work on: the focused one when it has no
  // open part, else its newest open part with none, else the newest open iteration with none.
  const f = focused ? its.get(focused) : undefined;
  const ancestors = (i: IterState): IterState[] => i.iteration.parents.map(p => its.get(p)!).filter(p => p.used && !p.closed)
    .flatMap(p => [p, ...ancestors(p)]);
  const under = (i: IterState): boolean => !!f && (i === f || i.iteration.parents.some(p => under(its.get(p)!)));
  const above = new Set(f ? ancestors(f) : []);
  const leaves = open.filter(i => !i.children.some(c => !its.get(c)!.closed)).reverse();
  const next = leaves.find(under) ?? leaves[0];
  const where = [
    ...(f ? [`Focused: ${label(f)}${f.closed ? `, closed ${f.closed.as}` : ""}`, ...[...above].slice(0, 5).map(p => `  under: ${label(p)}`)]
      : ["Focused: no iteration"]),
    next ? `Next: ${label(next)}` : "Next: every iteration is closed",
    ...open.filter(i => i !== f && i !== next && !above.has(i)).slice(0, 8).map(i => `Also open: ${label(i)}`),
  ];

  // The open findings and what is unchecked, newest judgement first.
  const pos = new Map(records.map((r, i) => [r.id, i]));
  const findings = [
    ...state.findings.map(x => ({ at: pos.get(x.judgement)!, text: `${x.iteration}: ${x.text}` })),
    ...counted.filter(j => j.status === "unchecked").flatMap(j => j.findings.map(t => ({ at: pos.get(j.id)!, text: `${j.iteration}: unchecked, ${name(j)}: ${t}` }))),
  ].sort((a, b) => b.at - a.at).map(x => x.text);
  // Evidence to look at again: stale judgements, work judged unpinned, and provenance that conflicts with the records.
  const latest = new Map<string, Evidence>();
  for (const r of records) if (r.kind === "evidence") latest.set(r.address, r);
  const look = [
    ...open.filter(i => i.own === "stale").map(i => `${i.iteration.id}: stale: evidence judged here changed since; add it again`),
    ...counted.filter(j => j.unpinned).map(j => `${j.iteration}: ${name(j)} judged unpinned work (${j.unpinned})`),
    ...[...latest.values()].filter(e => authorOf(records, e) === "conflict")
      .map(e => `${e.address}: provenance conflict: the source says a person wrote it; an agent made records here`),
  ];

  const body = [
    `# ${o.item}: ${state.done ? "done" : "not done"}`,
    `outcome version ${o.id}, ${o.approved ? "approved" : "not approved"}; ${state.numbers.delivered}/${state.numbers.total} delivered, ${state.findings.length} findings`,
    "", "## Ask", ...o.ask.split("\n").slice(0, 10).map(l => l.slice(0, 240)), ...(o.ask.split("\n").length > 10 ? ["… (loopkit item show)"] : []),
    "", "## Done when", ...list(state.lines.map(l => `${l.line.id} ${l.line.text}: ${l.status}`), 20),
    "", "## Needs the owner", ...list(state.needsYou, 8),
    "", "## Off course", ...list(state.offCourse, 5),
    "", "## Where work is", ...where,
    "", "## Open findings, newest first", ...list(findings, 15),
    "", "## Evidence to look at again", ...list(look, 8),
    "", "## Decisions, newest first", ...list([...state.decisions].reverse().map(d => `${d.about}: ${d.what}; why: ${d.why ?? "(none given)"} (by ${d.by.name})`), 10),
    "", "## Closed, not used", ...list(state.notUsed.map(n => `${n.iteration.id} ${n.iteration.title}: ${n.why}`), 8),
    "",
  ];
  // The caps above keep it short; this keeps the commands whatever the sections hold.
  const room = MAX_LINES - CONTINUE.length;
  return [...(body.length > room ? [...body.slice(0, room - 1), "… cut: loopkit trace for the whole"] : body), ...CONTINUE].join("\n");
}
