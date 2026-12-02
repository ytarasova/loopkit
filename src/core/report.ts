import { attention, withdrew } from "./brief";
import { lineWord, trace, verifiedWord, type IterState, type State } from "./derive";
import type { LkRecord } from "./records";
import { view } from "./view";
import { approved, done, findings as findingsWord, MARK, reworkRounds, usd } from "./words";

type Item = { text: string; depth: number };
type Section = { title: string; quote?: string; items: Item[]; pre?: string };
export type ReportFormat = "md" | "summary" | "json";

const flat = (xs: string[]): Item[] => xs.map(text => ({ text: text.replace(/\s*\n\s*/g, " / "), depth: 0 }));
const plural = (n: number, s: string) => `${n} ${s}${n === 1 ? "" : "s"}`;

/** The iteration graph from the root down, each under its first parent; the others it is under named. */
function progress(state: State): Item[] {
  const under = (id?: string) => state.iterations.filter(i => i.iteration.parents[0] === id);
  const where = (i: IterState) => i.closed?.as === "not-used" ? `${MARK["not-used"].word}: ${i.closed.why ?? ""}`
    : `${i.closed?.as === "done" ? "closed" : "open"}, ${verifiedWord(i.status)}${i.used ? "" : `, ${MARK["not-used"].word}`}`;
  const walk = (i: IterState, depth: number): Item[] => [
    { text: `${i.iteration.id} ${i.iteration.title}: ${where(i)}${i.iteration.parents.length > 1 ? ` (also under ${i.iteration.parents.slice(1).join(", ")})` : ""}`, depth },
    ...under(i.iteration.id).flatMap(c => walk(c, depth + 1)),
  ];
  return state.iterations.filter(i => !i.iteration.parents.length).flatMap(i => walk(i, 0));
}

/** Every section, in full, in its fixed order. */
function sections(state: State, records: LkRecord[]): Section[] {
  const o = state.outcome, n = state.numbers, { findings, look } = attention(state, records);
  const pos = new Map(records.map((r, i) => [r.id, i]));
  const decided = [...state.decisions.map(d => ({ id: d.id, text: `${d.about}: ${d.what}; why: ${d.why ?? "(none given)"} (by ${d.by.name}, ${d.id})` })),
    ...state.withdrawals.map(w => ({ id: w.id, text: withdrew(w) }))].sort((a, b) => pos.get(b.id)! - pos.get(a.id)!);
  return [
    { title: `Outcomes: ${done(n.delivered, n.total)}`, quote: o.ask,
      items: flat([`item ${o.item}, outcome version ${o.id}, ${approved(o.approved)}`,
        ...state.lines.map(l => `${l.line.id} ${l.line.text}: ${lineWord(l.status)}`)]) },
    { title: "Needs you", items: flat(state.needsYou) },
    { title: "Off course, newest first", items: flat(state.offCourse.map(x => x.text)) },
    { title: "Progress", items: progress(state) },
    // Each result down to its record and the addresses of its evidence; open findings and what to look at again first.
    { title: "Verification", items: flat([...findings.map(f => `open finding: ${f}`), ...look.map(l => `look again: ${l}`)]),
      pre: trace(state, records) },
    { title: "Decisions, newest first", items: flat(decided.map(d => d.text)) },
    { title: "Numbers", items: flat([
      `Outcome: ${done(n.delivered, n.total)}, ${findingsWord(state.findings.length)}`,
      `Rework: ${reworkRounds(n.rework.findingRounds)}, ${n.rework.notUsed} ${MARK["not-used"].word}`,
      `Time: ${n.hours.toFixed(1)} hours ${state.done ? "to done" : "so far"}`,
      `Cost: ${usd(n.costUsd)}`]) },
  ];
}

function md(ss: Section[]): string {
  return ss.flatMap((s, i) => [
    ...(i ? [""] : []), `${i ? "##" : "#"} ${s.title}`,
    ...(s.quote !== undefined ? [...s.quote.split("\n").map(l => `> ${l}`), ""] : []),
    ...(s.items.length ? s.items.map(x => `${"  ".repeat(x.depth)}- ${x.text}`) : s.pre === undefined ? ["(none)"] : []),
    ...(s.pre !== undefined ? ["", "```", s.pre, "```"] : []),
  ]).join("\n");
}

/** The first three sections and the numbers, each list capped, so a summary stays under 60 lines. */
function summary(ss: Section[]): string {
  const cap = (s: Section, k: number): Section => ({ ...s, ...(s.quote !== undefined && { quote: s.quote.split("\n")[0] }),
    items: s.items.length > k ? [...s.items.slice(0, k), { text: `… ${s.items.length - k} more: loopkit report`, depth: 0 }] : s.items });
  return md([cap(ss[0]!, 16), cap(ss[1]!, 8), cap(ss[2]!, 8), ss.at(-1)!]);
}

/**
 * The work item for the owner, from one state: the outcome status first, then what needs the owner, what went off
 * course, the iteration graph, the verification down to each result's record and evidence, the decisions and four
 * numbers. Nothing is capped but in the summary. md for a terminal, summary for a review request, json the view a page
 * is drawn from.
 */
export function report(state: State, records: LkRecord[], format: ReportFormat): string {
  if (format === "json") return JSON.stringify(view(state, records));
  const ss = sections(state, records);
  return format === "summary" ? summary(ss) : md(ss);
}
