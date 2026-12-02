import { attention, withdrew } from "./brief";
import { trace, type IterState, type State } from "./derive";
import type { LkRecord } from "./records";

type Item = { text: string; depth: number };
type Section = { title: string; quote?: string; items: Item[]; pre?: string };
export type ReportFormat = "md" | "html" | "summary";

const flat = (xs: string[]): Item[] => xs.map(text => ({ text: text.replace(/\s*\n\s*/g, " / "), depth: 0 }));
const plural = (n: number, s: string) => `${n} ${s}${n === 1 ? "" : "s"}`;
const ESC: Record<string, string> = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
const esc = (s: string) => s.replace(/[&<>"']/g, c => ESC[c]!);

/** The iteration graph from the root down, each under its first parent; the others it is under named. */
function progress(state: State): Item[] {
  const under = (id?: string) => state.iterations.filter(i => i.iteration.parents[0] === id);
  const where = (i: IterState) => i.closed?.as === "not-used" ? `not used: ${i.closed.why ?? ""}`
    : `${i.closed?.as ?? "open"}, ${i.status}${i.used ? "" : ", not used"}`;
  const walk = (i: IterState, depth: number): Item[] => [
    { text: `${i.iteration.id} ${i.iteration.title}: ${where(i)}${i.iteration.parents.length > 1 ? ` (also under ${i.iteration.parents.slice(1).join(", ")})` : ""}`, depth },
    ...under(i.iteration.id).flatMap(c => walk(c, depth + 1)),
  ];
  return state.iterations.filter(i => !i.iteration.parents.length).flatMap(i => walk(i, 0));
}

/** Every section, in full, in its fixed order. */
function sections(state: State, records: LkRecord[]): Section[] {
  const o = state.outcome, n = state.numbers, { findings, look } = attention(state, records);
  const pos = new Map(records.map((r, i) => [r.id, i])), back = state.withdrawals.reduce((s, w) => s + w.usd, 0);
  const decided = [...state.decisions.map(d => ({ id: d.id, text: `${d.about}: ${d.what}; why: ${d.why ?? "(none given)"} (by ${d.by.name}, ${d.id})` })),
    ...state.withdrawals.map(w => ({ id: w.id, text: withdrew(w) }))].sort((a, b) => pos.get(b.id)! - pos.get(a.id)!);
  return [
    { title: `Outcomes: ${n.delivered} of ${n.total} delivered, ${state.done ? "done" : "not done"}`, quote: o.ask,
      items: flat([`item ${o.item}, outcome version ${o.id}, ${o.approved ? "approved" : "not approved"}`,
        ...state.lines.map(l => `${l.line.id} ${l.line.text}: ${l.status}`)]) },
    { title: "Needs you", items: flat(state.needsYou) },
    { title: "Off course, newest first", items: flat(state.offCourse.map(x => x.text)) },
    { title: "Progress", items: progress(state) },
    // Each result down to its record and the addresses of its evidence; open findings and what to look at again first.
    { title: "Verification", items: flat([...findings.map(f => `open finding: ${f}`), ...look.map(l => `look again: ${l}`)]),
      pre: trace(state, records) },
    { title: "Decisions, newest first", items: flat(decided.map(d => d.text)) },
    { title: "Numbers", items: flat([
      `Outcome: ${n.delivered} of ${n.total} lines delivered, ${plural(state.findings.length, "open finding")}`,
      `Rework: ${n.rework.notUsed} not used, ${plural(n.rework.findingRounds, "finding round")}`,
      `Time: ${n.hours.toFixed(1)} hours ${state.done ? "to done" : "so far"}`,
      `Cost: $${n.costUsd.toFixed(2)}${back ? `; $${back.toFixed(2)} withdrawn by ${plural(state.withdrawals.length, "correction")} (see Decisions)` : ""}`]) },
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

const STYLE = `body{font:16px/1.5 system-ui,sans-serif;max-width:60rem;margin:0 auto;padding:1rem;color:#222;background:#fff}
summary{font-weight:600;font-size:1.15rem;padding:.4rem 0}details{border-bottom:1px solid #ddd;padding:.3rem 0}
ul{padding-left:1.2rem}li{margin:.15rem 0;overflow-wrap:anywhere}blockquote{margin:.5rem 0;padding-left:.8rem;border-left:3px solid #ccc;white-space:pre-wrap}
pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:.85rem;background:#f6f6f6;padding:.6rem}
@media (prefers-color-scheme:dark){body{color:#ddd;background:#161616}pre{background:#222}details{border-color:#333}}`;

/** One self-contained page: no script, nothing fetched; every piece of recorded text escaped. */
function html(ss: Section[], title: string): string {
  return ["<!doctype html>", '<html lang="en">', "<head>", '<meta charset="utf-8">',
    '<meta name="viewport" content="width=device-width, initial-scale=1">', `<title>${esc(title)}</title>`, `<style>${STYLE}</style>`, "</head>", "<body>",
    ...ss.map((s, i) => [`<details${i < 2 ? " open" : ""}><summary>${esc(s.title)}</summary>`,
      ...(s.quote !== undefined ? [`<blockquote>${esc(s.quote)}</blockquote>`] : []),
      ...(s.items.length ? ["<ul>", ...s.items.map(x => `<li${x.depth ? ` style="margin-left:${x.depth * 1.2}rem"` : ""}>${esc(x.text)}</li>`), "</ul>"]
        : s.pre === undefined ? ["<p>(none)</p>"] : []),
      ...(s.pre !== undefined ? [`<pre>${esc(s.pre)}</pre>`] : []),
      "</details>"].join("\n")),
    "</body>", "</html>", ""].join("\n");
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
 * numbers. Nothing is capped but in the summary. md for a terminal, html as one page, summary for a review request.
 */
export function report(state: State, records: LkRecord[], format: ReportFormat): string {
  const ss = sections(state, records);
  return format === "html" ? html(ss, state.outcome.ask.split("\n")[0]!) : format === "summary" ? summary(ss) : md(ss);
}
