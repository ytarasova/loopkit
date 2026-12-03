import { agentLines, attention, decidedIds, feedbackLines, withdrew } from "./brief";
import { lineWord, trace, type State } from "./derive";
import type { LkRecord } from "./records";
import { numberRows, progress } from "./screen";
import { view } from "./view";
import { blank, inMarkdown, lines as linesOf, plain, quoted } from "./said";
import { approved, decisionLine, done, NOT_ACCEPTED, TITLE } from "./words";

type Item = { text: string; depth: number };
type Section = { title: string; quote?: string; items: Item[]; pre?: string };
export type ReportFormat = "md" | "summary" | "json";

const one = (text: string) => text.replace(/\s*\n\s*/g, " / ");
const flat = (xs: string[]): Item[] => xs.map(text => ({ text: one(text), depth: 0 }));
/** Items whose second line (a command, or text quoted from a record) goes on its own line, under the first. */
const nested = (xs: string[]): Item[] => xs.flatMap(text => text.split("\n").map((t, k) => ({ text: one(t), depth: k ? 1 : 0 })));
/**
 * At most 240 characters as the summary prints each line, its record text in code spans: a line cut inside record text
 * still closes its span (said.ts), so the cut is measured after the spans are drawn.
 */
const short = (t: string) => {
  let n = 239;
  if (inMarkdown(t).length <= 240) return t;
  while (n > 0 && inMarkdown(`${t.slice(0, n)}…`).length > 240) n--;
  return `${t.slice(0, n)}…`;
};

/** Every section, in full, in its fixed order. */
function sections(state: State, records: LkRecord[]): Section[] {
  const o = state.outcome, n = state.numbers, { findings, look } = attention(state, records);
  const pos = new Map(records.map((r, i) => [r.id, i])), listed = decidedIds(state);
  // One listed under Decided by agents shows there alone.
  const decided = [...state.decisions.map(d => ({ id: d.id, text: decisionLine(d) })),
    ...state.withdrawals.map(w => ({ id: w.id, text: withdrew(w) }))].filter(d => !listed.has(d.id)).sort((a, b) => pos.get(b.id)! - pos.get(a.id)!);
  return [
    { title: `Outcomes: ${done(n.delivered, n.total)}`, quote: linesOf(o.ask).map(l => blank(l) ? "" : quoted(l)).join("\n"),
      items: flat([`item ${o.item}, outcome version ${o.id}, ${approved(o.approved)}`,
        ...state.lines.map(l => `${l.line.id} ${quoted(l.line.text)}: ${lineWord(l.status, l.cause)}`)]) },
    { title: TITLE.needs, items: nested(state.needsYou) },
    { title: `${TITLE.agents}, newest first`, items: nested(agentLines(state)) },
    { title: `${TITLE.offCourse}, newest first`, items: flat(state.offCourse.map(x => x.text)) },
    { title: TITLE.progress, items: progress(state).map(r => ({ text: one(`${r.cols![0]} ${r.text}: ${r.note}`), depth: r.depth ?? 0 })) },
    // Each result down to its record and the addresses of its evidence; open findings, the feedback of a working
    // blueprint not yet accepted, and what to look at again first.
    { title: "Verification", items: flat([...findings.map(f => `open finding: ${f.text}`), ...feedbackLines(state, records).map(f => `${NOT_ACCEPTED}: ${f}`),
      ...look.map(l => `look again: ${l}`)]), pre: trace(state, records) },
    { title: `${TITLE.decisions}, newest first`, items: flat(decided.map(d => d.text)) },
    { title: TITLE.numbers, items: flat(numberRows(state).map(([name, text]) => `${name}: ${text}`)) },
  ];
}

function md(ss: Section[]): string {
  return ss.flatMap((s, i) => {
    // Record text in the block is in quotes (a fence shows no code span); the fence is one backtick longer than the
    // longest run in the text, so nothing in it closes the fence.
    const pre = s.pre === undefined ? undefined : plain(s.pre);
    const fence = pre === undefined ? "" : "`".repeat(Math.max(3, ...(pre.match(/`+/g) ?? []).map(r => r.length + 1)));
    return [
      ...(i ? [""] : []), `${i ? "##" : "#"} ${s.title}`,
      ...(s.quote !== undefined ? [...s.quote.split("\n").map(l => `> ${l}`), ""] : []),
      ...(s.items.length ? s.items.map(x => `${"  ".repeat(x.depth)}- ${x.text}`) : s.pre === undefined ? ["(none)"] : []),
      ...(pre !== undefined ? ["", fence, pre, fence] : []),
    ];
  }).join("\n");
}

/**
 * The first four sections (the outcome, Needs you, Decided by agents, Off course) and the numbers, each list capped and
 * each line at most 240 characters, so a summary stays under 60 lines.
 */
function summary(ss: Section[]): string {
  const cap = (s: Section, k: number): Section => ({ ...s, ...(s.quote !== undefined && { quote: s.quote.split("\n")[0] }),
    items: s.items.length > k ? [...s.items.slice(0, k), { text: `… ${s.items.length - k} more: loopkit report`, depth: 0 }] : s.items });
  return md([cap(ss[0]!, 16), cap(ss[1]!, 8), cap(ss[2]!, 5), cap(ss[3]!, 8), ss.at(-1)!]).split("\n").map(short).join("\n");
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
  return inMarkdown(format === "summary" ? summary(ss) : md(ss));   // record text in code spans: no link, image or markup from it
}
