import { important, iterWord, judge, lineWord, type IterState, type State } from "./derive";
import { authorOf } from "./evidence";
import { blank, fit, inMarkdown, lines as linesOf, quoted, reword, type Said } from "./said";
import { counts, findingsOf, rowName, type Evidence, type Judgement, type LkRecord } from "./records";
import { PARENT, reportedAs, NO_VERDICT, iterStartCommand, said, approved, closedAs, decidedByAgent, decisionLine, done, findings as findingsWord, isDone, LINE, NEEDS_OWNER, plainReason, removedCharge, TITLE, VERIFIED, weight, withCause, judgedMoving, authorInDoubt } from "./words";

/** One line, at most 240 characters with its record text drawn (said.ts fit). */
const one = (s: string) => fit(s.replace(/\s*\n\s*/g, " / ").trim(), 240);
const REPORT = "loopkit report";
/** A withdrawal as the report, the brief and the terminal show it: a removed charge. */
export const withdrew = removedCharge;
/** The first n items as list lines, then how many more there are and the command that shows them. */
const list = (items: string[], n: number, more: string) => !items.length ? ["(none)"]
  : [...items.slice(0, n).map(i => `- ${one(i)}`), ...(items.length > n ? [`- … ${items.length - n} more: ${more}`] : [])];
/** The same, each item's second line (a command, or text quoted from a record) on its own line under it. */
const nestedList = (items: string[], n: number, more: string) => !items.length ? ["(none)"]
  : [...items.slice(0, n).flatMap(i => i.split("\n").map((s, k) => `${k ? "  " : "- "}${one(s)}`)), ...(items.length > n ? [`- … ${items.length - n} more: ${more}`] : [])];
/** One plain line for a judgement that gave no verdict: who, and why without the module's own name in front. */
const noVerdict = (j: Judgement, why: Said) => `${j.iteration}: ${NO_VERDICT} from ${j.judge.kind === "model" ? (rowName(j) === "review" ? "the model review" : `the model review ${rowName(j)}`) : j.judge.kind === "person" ? `your ${rowName(j)}` : `check ${rowName(j)}`}: ${quoted(reason(j, why))}`;
/** A judgement's finding as shown: in plain words, without the module's own name in front. */
const reason = (j: Judgement, why: Said) => plainReason(reword(why, w => w.startsWith(`${rowName(j)}: `) ? w.slice(rowName(j).length + 2) : w));

/**
 * Feedback before acceptance (§8.15): each judgement of the working blueprint no person has accepted, on the open
 * iterations, newest first: what its module says, its findings in one line. It counts for nothing.
 */
export function feedbackOf(state: State, records: LkRecord[]): { judgement: Judgement; text: string }[] {
  const byId = new Map(records.map(r => [r.id, r])), open = new Set(state.iterations.filter(i => i.used && !i.closed).map(i => i.iteration.id));
  return state.unaccepted.flatMap(id => { const j = byId.get(id); return j?.kind === "judgement" && open.has(j.iteration) ? [j] : []; }).reverse()
    .map(j => ({ judgement: j, text: `${j.iteration}: ${judge(j)}: ${VERIFIED[counts(j)].word}${j.findings.length ? `: ${findingsOf(j).map(f => `${weight(f.severity)}${quoted(reason(j, f.text))}`).join("; ")}` : ""}` }));
}
export const feedbackLines = (state: State, records: LkRecord[]) => feedbackOf(state, records).map(f => f.text);
/** Decided by agents, as the brief and the report list it: each decision with the one command that overturns it. */
export const agentLines = (state: State) => state.agents.map(decidedByAgent);
/** The ids listed under Decided by agents: the decisions section leaves them out, so each shows once. */
export const decidedIds = (state: State) => new Set(state.agents.map(d => d.id));

/** One open finding as shown, and whether it is a judgement that gave no verdict (a screen marks it so, never by its text). */
export type Attention = { text: string; noVerdict: boolean };
/**
 * What asks for attention on the open iterations: the open findings and what is unchecked, newest judgement first; and
 * evidence to look at again: stale judgements, work judged unpinned, and provenance that conflicts with the records.
 */
export function attention(state: State, records: LkRecord[]): { findings: Attention[]; look: string[] } {
  const byId = new Map(records.map(r => [r.id, r])), pos = new Map(records.map((r, i) => [r.id, i]));
  const open = state.iterations.filter(i => i.used && !i.closed);
  // A judgement id these records do not hold is left out.
  const counted = open.flatMap(i => i.judgements.flatMap(id => { const j = byId.get(id); return j?.kind === "judgement" ? [j] : []; }));
  const findings = [
    ...state.findings.map(x => ({ at: pos.get(x.judgement) ?? -1, text: `${x.iteration}: ${x.text}`, noVerdict: false })),
    ...counted.filter(j => j.status === "unchecked").flatMap(j => findingsOf(j).map(f => ({ at: pos.get(j.id) ?? -1, text: noVerdict(j, f.text), noVerdict: true }))),
  ].sort((a, b) => b.at - a.at).map(({ text, noVerdict }) => ({ text, noVerdict }));
  const latest = new Map<Said, Evidence>();
  for (const r of records) if (r.kind === "evidence") latest.set(r.address, r);
  const look = [
    ...open.filter(i => i.own === "stale").map(i => `${i.iteration.id}: ${withCause(VERIFIED.stale.word, i.cause)}; add the evidence again`),
    ...counted.filter(j => j.unpinned).map(j => `${j.iteration}: ${judgedMoving(judge(j), j.unpinned!)}`),
    ...[...latest.values()].filter(e => authorOf(records, e) === "conflict")
      .map(e => authorInDoubt(e.address)),
  ];
  return { findings, look };
}

/**
 * The parent and the last report, one line each: the brief, the report and their screens show these. A work item that
 * never had a parent and never reported shows none.
 */
export const parentLines = (state: State): string[] => state.parent === undefined && !state.reported ? [] : [
  state.parent === undefined ? PARENT.none : `${PARENT.parent}: ${quoted(state.parent)}`,
  `${PARENT.last}: ${state.reported ? `${state.reported.id} ${reportedAs(state.reported)}, at ${state.reported.at}, by ${quoted(state.reported.by.name)}` : PARENT.never}`];

/** The brief's sections in order, and each list's cap: the brief and the brief's screen both read them. */
export const BRIEF_ORDER = ["ask", "done", "needs", "agents", "offCourse", "where", "reports", "findings", "unaccepted", "look", "decisions", "recent", "notUsed", "continue"] as const;
export const BRIEF_CAPS = { ask: 10, done: 20, needs: 8, agents: 8, offCourse: 5, under: 5, also: 8, findings: 15, unaccepted: 8, look: 8, decisions: 10, recent: 5, notUsed: 8 };
/** How to continue: each command and what it does. */
export const CONTINUE: [string, string][] = [
  ["loopkit evidence add <address>", "the work, at a fixed version where it has one"],
  ["loopkit check", "the blueprint's checks on the work as it is"],
  ["loopkit review --model", "the model's review of the focused iteration's evidence"],
  ["loopkit iter close --done --why <text>", "runs both; closes only when they are clean"],
  ["loopkit report", "the whole picture; loopkit trace for each line down to its evidence"]];

/**
 * Where work is: the focused iteration, its open parents, and the next to work on: the focused one when it has no
 * open part, else its newest open part with none, else the newest open iteration with none. The root is the whole
 * item, not a next step: with only the root left, nothing is planned (next is undefined). `also` is every other open one.
 */
export function placeOf(state: State, focused?: string) {
  const its = new Map(state.iterations.map(i => [i.iteration.id, i]));
  const open = state.iterations.filter(i => i.used && !i.closed);
  const f = focused ? its.get(focused) : undefined;
  const root = state.iterations[0]!.iteration.id;
  // Every ancestor, closed or not (a closed parent's parents may be open), each walked once.
  const all = new Map<string, Set<string>>();
  const ancestors = (id: string): Set<string> => all.get(id) ?? all.set(id, new Set(
    (its.get(id)?.iteration.parents ?? []).flatMap(p => [p, ...ancestors(p)]))).get(id)!;
  const above = f ? [...ancestors(f.iteration.id)].map(id => its.get(id)!).filter(p => p.used && !p.closed) : [];
  const leaves = open.filter(i => !i.children.some(c => !its.get(c)!.closed)).reverse();
  const n = leaves.find(i => f && (i === f || ancestors(i.iteration.id).has(f.iteration.id))) ?? leaves[0];
  const next = n && n.iteration.id !== root ? n : undefined;
  return { focused: f, above, next, root, also: open.filter(i => i !== f && i !== n && !above.includes(i)),
    short: state.lines.filter(l => l.status !== "delivered").map(l => l.line.id) };
}

/**
 * What a fresh agent needs to continue the work item, from its state alone: whether it is done, the ask as typed, each
 * done-when line, what needs the owner, where work is and what to work on next, open findings newest first, evidence to
 * look at again, decisions newest first (recent withdrawals of cost before them), what closed done lately and what closed not used, and how to continue. Every
 * section is capped, every item one line, so the whole is at most 150 lines.
 */
export function brief(state: State, records: LkRecord[], focused?: string): string {
  const o = state.outcome, pos = new Map(records.map((r, i) => [r.id, i]));
  const label = (i: IterState) => `${i.iteration.id} ${quoted(i.iteration.title)} (${iterWord(i)})`;
  const { focused: f, above, next, root, also, short } = placeOf(state, focused);
  const C = BRIEF_CAPS;
  const where = [
    ...(f ? [`Focused: ${label(f)}${f.closed ? `, ${closedAs(f.closed.as)}` : ""}`, ...above.slice(0, C.under).map(p => `  under: ${label(p)}`)]
      : ["Focused: no iteration"]),
    next ? `Next: ${label(next)}`
      : `Next: nothing planned in the records. Lines ${LINE["not-yet"].word}: ${short.join(", ") || "none"}. Start one with \`${said(iterStartCommand(root))}\`.`,
    ...also.slice(0, C.also).map(i => `Also open: ${label(i)}`),
  ];

  const { findings, look } = attention(state, records);

  const recent = state.iterations.filter(i => i.closed?.as === "done").sort((a, b) => (pos.get(b.closed!.id) ?? -1) - (pos.get(a.closed!.id) ?? -1));
  // A withdrawal is shown while recent: until a person records anything after it.
  const seen = records.findLastIndex(r => r.by.kind === "person"), listed = decidedIds(state);
  const withdrawn = state.withdrawals.filter(w => (pos.get(w.id) ?? -1) > seen && !listed.has(w.id)).reverse().map(withdrew);
  const offIts = new Set(state.offCourse.slice(C.offCourse).map(x => x.iteration)).size;
  const asked = linesOf(o.ask);
  const sections: Record<typeof BRIEF_ORDER[number], string[]> = {
    ask: [`## ${TITLE.ask}`, ...asked.slice(0, C.ask).map(l => blank(l) ? "" : one(quoted(l))), ...(asked.length > C.ask ? ["… (loopkit item show)"] : [])],
    done: [`## ${TITLE.done}`, ...list(state.lines.map(l => `${l.line.id} ${quoted(l.line.text)}: ${lineWord(l.status, l.cause)}`), C.done, "loopkit trace")],
    needs: [`## ${NEEDS_OWNER}`, ...nestedList(state.needsYou, C.needs, REPORT)],
    agents: [`## ${TITLE.agents}, newest first`, ...nestedList(agentLines(state), C.agents, REPORT)],
    offCourse: [`## ${TITLE.offCourse}, newest first`, ...list(state.offCourse.slice(0, C.offCourse).map(x => x.text), C.offCourse, REPORT),
      ...(offIts ? [`- … ${state.offCourse.length - C.offCourse} more across ${offIts} iterations: ${REPORT}`] : [])],
    where: [`## ${TITLE.where}`, ...where],
    reports: parentLines(state).length ? [`## ${TITLE.reports}`, ...parentLines(state).map(l => `- ${one(l)}`)] : [],
    findings: [`## ${TITLE.findings}, newest first`, ...list(findings.map(f => f.text), C.findings, REPORT)],
    unaccepted: [`## ${TITLE.unaccepted}, newest first`, ...list(feedbackLines(state, records), C.unaccepted, REPORT)],
    look: ["## Evidence to look at again", ...list(look, C.look, REPORT)],
    decisions: [`## ${TITLE.decisions}, newest first`, ...list([...withdrawn, ...[...state.decisions].reverse().filter(d => !listed.has(d.id)).map(decisionLine)], C.decisions, REPORT)],
    recent: [`## ${TITLE.recent}, done`, ...list(recent.map(i => `${i.iteration.id} ${quoted(i.iteration.title)}: ${i.closed!.why === undefined ? "" : quoted(i.closed!.why)}`), C.recent, "loopkit iter list")],
    notUsed: [`## ${TITLE.notUsed}`, ...list(state.notUsed.map(n => `${n.iteration.id} ${quoted(n.iteration.title)}: ${n.why === undefined ? "" : quoted(n.why)}`), C.notUsed, "loopkit trace")],
    continue: [`## ${TITLE.continue}`, ...CONTINUE.map(([c, t]) => `${c.padEnd(40)}${t}`)],
  };
  return inMarkdown([
    `# ${one(quoted(asked[0]!))}: ${isDone(state.done)}`,
    `item ${o.item}, outcome version ${o.id}, ${approved(o.approved)}; ${done(state.numbers.delivered, state.numbers.total)}, ${findingsWord(important(state))}`,
    ...BRIEF_ORDER.flatMap(k => sections[k].length ? ["", ...sections[k]] : []),
  ].join("\n"));
}
