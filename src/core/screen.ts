import { parentLines, attention, BRIEF_CAPS, BRIEF_ORDER, CONTINUE, decidedIds, feedbackOf, placeOf } from "./brief";
import { reportedAs, approveCommand, iterStartCommand, quoted, said, subject, NO_VERDICT, NOT_ACCEPTED, KINDS, aboutPart, asFeedback, overturnCommand, overturnDoes, ago, hostSays, approved, closedAs, done, isDone, KIND, noPath, PLACE, plural, SHOW, TITLE, UNUSED, findings as findingsWord, LINE, MARK, needYou, NOT_VERIFIED, removedCharge, usd, VERIFIED, verified, VERIFYING, weight, when, withCause, reworkSaid, dur, spentSaid } from "./words";
import type { Doctor } from "./connectors";
import { alone, blank, lines as linesOf, type Said } from "./said";
import { activeClock, facts, important, spent, iterWord, judge, minor, saysWord, unpinned, type IterState, type LineState, type State, type Status } from "./derive";
export { ACTIVE_GAP_CAP_MS } from "./derive";
import { JUDGES } from "./module";
import { authorOf } from "./evidence";
import { counts, findingsOf, type Evidence, type Judgement, type LkRecord, type Outcome } from "./records";

/**
 * The four numbers as named rows, each saying what it counts: the md report, the summary and the terminal draw these;
 * the page draws the view's `numbers`, labelled from the same words.
 */
export function numberRows(state: State, records: LkRecord[]): [string, string][] {
  const n = state.numbers;
  return [
    ["Outcome", `${done(n.delivered, n.total)}, ${findingsWord(important(state))}`],
    ["Rework", reworkSaid(n.rework.findingRounds, n.rework.notUsed)],
    ["Time", dur(n.hours * 3600000)],
    ["Timeline", spentSaid(spent(state, records).totals)],
    ["Cost", usd(n.costUsd)],   // the number alone: a charge taken back is under Decided by agents, never beside it
  ];
}

/**
 * What a command shows a person, as data: no styling, no width. A renderer turns a mark into its glyph and color, lines
 * up `cols` within a block, wraps `text` and draws a tree block's guides from each row's depth.
 */
export type Mark = "delivered" | "not-yet" | "findings" | "stale" | "unchecked" | "needs-you" | "not-used" | "ok" | "info";
export type Chip = { mark?: Mark; text: string };
export type Row = { mark?: Mark; cols?: string[]; text: string; note?: string; depth?: number };
export type Block = { title: string; rows: Row[]; tree?: boolean };
// status, where a work item is focused: the status line's facts, drawn as the header.
export type Screen = { title: string; meta: Chip[]; counts: Chip[]; blocks: Block[]; status?: StatusFacts };
/**
 * The status line's facts, from the state. `check`: the focused work's verification, from the check judgements counted
 * on it (none: undefined); "running" is the host's word while a check runs; accepted false: none counts there, and
 * these are a working blueprint's not yet accepted. etaMs is undefined with too little data; times are in milliseconds.
 */
export type StatusFacts = { delivered: number; total: number; needsYou: number;
  focus?: { id: string; title: string }; check?: { status: "clean" | "findings" | "unchecked" | "running"; at: string; accepted?: false };
  etaMs?: number; done: boolean;
  pages?: { outOfDate: number; decisions: number; handedOff: number };   // the host adds these (Loopkit.pageCounts); each is drawn only when not zero
};

const STATUS: Record<Status | "delivered", Mark> = { clean: "delivered", delivered: "delivered", findings: "findings", stale: "stale", unchecked: "unchecked", "not-yet": "not-yet" };
const one = (s: string) => s.replace(/\s*\n\s*/g, " / ").trim();
/** An iteration's mark: closed not used, else its derived status. */
const iterMark = (i: IterState): Mark => i.closed?.as === "not-used" || !i.used ? "not-used" : STATUS[i.status];
const where = (i: IterState) => i.closed?.as === "not-used" ? MARK["not-used"].word : `${i.closed?.as === "done" ? "closed" : "open"}, ${iterWord(i)}`;
/** At most n rows, then one saying how many more and the command that shows them. */
const cap = (rows: Row[], n: number | undefined, more: string): Row[] => n === undefined || rows.length <= n ? rows
  : [...rows.slice(0, n), { mark: "info", text: `… ${rows.length - n} more`, note: more }];
/** "<iteration>: text" as a row with the iteration in its own column. */
const split = (s: string, mark: Mark): Row => {
  const at = s.indexOf(": ");
  return at > 0 && /^[\w.-]+$/.test(s.slice(0, at)) ? { mark, cols: [s.slice(0, at)], text: one(s.slice(at + 2)) } : { mark, text: one(s) };   // a path, never record text
};

/** The outcome's chips: its item, its version, whether it is approved. */
const meta = (o: Outcome): Chip[] =>
  [{ text: o.item }, { text: `version ${o.id}` }, o.approved ? { mark: "delivered", text: approved(true) } : { mark: "needs-you", text: approved(false) }];

function head(state: State): Pick<Screen, "title" | "meta" | "counts"> {
  const o = state.outcome, n = state.numbers;
  return {
    title: quoted(linesOf(o.ask)[0]!),
    meta: meta(o),
    counts: [
      { mark: n.delivered === n.total ? "delivered" : "not-yet", text: done(n.delivered, n.total) },
      { mark: important(state) ? "findings" : "info", text: findingsWord(important(state)) },
      { mark: state.needsYou.length ? "needs-you" : "info", text: needYou(state.needsYou.length) },
      state.done ? { mark: "delivered", text: isDone(true) } : { mark: "not-yet", text: isDone(false) },
    ],
  };
}

const askRest = (o: Outcome): Block[] => { const rest = linesOf(o.ask).slice(1).filter(l => !blank(l)); return rest.length ? [{ title: TITLE.ask, rows: rest.map(l => ({ text: quoted(l) })) }] : []; };
const doneWhen = (state: State): Block => ({ title: TITLE.done, rows: state.lines.map(l => ({ mark: STATUS[l.status], cols: [l.line.id], text: quoted(l.line.text) })) });

/**
 * The outcome as a person reads it before approving. With a state, each line's status too, and what needs the owner
 * is the state's list, the one the status line counts; without one, only the approval.
 */
export function outcomeScreen(o: Outcome, state?: State): Screen {
  const approve = said(approveCommand(o.id));
  const needs: Block[] = state ? [needsBlock(state, undefined)]
    : o.approved ? [] : [{ title: TITLE.needs, rows: [{ mark: "needs-you", text: "the owner approves this version from their own terminal", note: approve }] }];
  return {
    ...(state ? head(state) : { title: quoted(linesOf(o.ask)[0]!), counts: [], meta: meta(o) }),
    blocks: [...needs, ...askRest(o), state ? doneWhen(state) : { title: TITLE.done, rows: o.lines.map(l => ({ cols: [l.id], text: quoted(l.text) })) }],
  };
}
/** What needs the owner: the state's list, every Needs you shows, capped at `n`. */
const needsBlock = (state: State, n: number | undefined): Block =>
  ({ title: TITLE.needs, rows: cap(state.needsYou.flatMap(text => text.split("\n").map((t, k): Row => k ? { mark: "info", text: one(t), depth: 1 } : { mark: "needs-you", text: one(t) })), n, "loopkit report") });

/**
 * The iteration graph from the root down, each under its first parent; the others it is under named. The one walk: the
 * terminal draws these rows, the md report prints them.
 */
export function progress(state: State): Row[] {
  const under = (id?: string) => state.iterations.filter(i => i.iteration.parents[0] === id);
  const walk = (i: IterState, depth: number): Row[] => [
    { mark: iterMark(i), cols: [i.iteration.id], text: quoted(i.iteration.title), depth,
      note: [i.closed?.as === "not-used" ? `${MARK["not-used"].word}: ${i.closed.why === undefined ? "" : quoted(i.closed.why)}` : where(i), ...(i.used || i.closed?.as === "not-used" ? [] : [UNUSED]),
        ...(i.iteration.parents.length > 1 ? [`also under ${i.iteration.parents.slice(1).join(", ")}`] : [])].join(" · ") },
    ...under(i.iteration.id).flatMap(c => walk(c, depth + 1)),
  ];
  return state.iterations.filter(i => !i.iteration.parents.length).flatMap(i => walk(i, 0));
}

type Key = typeof BRIEF_ORDER[number];
/**
 * The brief's sections as blocks, keyed as the brief keys them; `capped` caps each list as the brief does, else none
 * is. The ask's first line is the title, so its block holds the rest.
 */
function sections(state: State, records: LkRecord[], focused: string | undefined, capped: boolean): Record<Key, Block[]> {
  const { findings, look } = attention(state, records), more = "loopkit report", C = BRIEF_CAPS;
  const n = (k: keyof typeof BRIEF_CAPS) => capped ? C[k] : undefined;
  const pos = new Map(records.map((r, i) => [r.id, i])), seen = records.findLastIndex(r => r.by.kind === "person"), listed = decidedIds(state);
  const place = placeOf(state, focused);
  const iter = (i: IterState, label: string): Row => ({ mark: iterMark(i), cols: [i.iteration.id], text: quoted(i.iteration.title), note: `${label} · ${where(i)}` });
  const recent = state.iterations.filter(i => i.closed?.as === "done").sort((a, b) => (pos.get(b.closed!.id) ?? -1) - (pos.get(a.closed!.id) ?? -1));
  const asked = linesOf(state.outcome.ask).slice(1).filter(l => !blank(l));
  return {
    ask: asked.length ? [{ title: TITLE.ask, rows: cap(asked.map(l => ({ text: quoted(l) })), n("ask"), "loopkit item show") }] : [],
    done: [{ title: TITLE.done, rows: cap(doneWhen(state).rows, n("done"), "loopkit trace") }],
    needs: [needsBlock(state, n("needs"))],
    agents: [{ title: TITLE.agents, rows: cap(state.agents.flatMap((d): Row[] => [{ mark: "info", cols: [d.id], text: one(`by ${d.by}: ${d.what}; why: ${d.why ?? "(none given)"}`),
      note: [when(d.at), aboutPart(d.id, d.about).trim()].filter(Boolean).join(" · ") }, { mark: "info", text: `${said(overturnCommand(d.id))}: ${overturnDoes(d.effect)}`, depth: 1 }]), n("agents"), more) }],   // the command alone on its own row
    offCourse: [{ title: TITLE.offCourse, rows: cap(state.offCourse.map(x => ({ mark: "findings", cols: [x.iteration],
      text: one(x.text.startsWith(`${x.iteration} `) ? x.text.slice(x.iteration.length + 1) : x.text) })), n("offCourse"), more) }],
    where: [{ title: TITLE.where, rows: [
      place.focused ? iter(place.focused, place.next === place.focused ? PLACE.focusedNext : PLACE.focused) : { mark: "info", text: "no iteration focused" },
      ...place.above.slice(0, n("under")).map(p => iter(p, PLACE.under)),
      ...(place.next === place.focused && place.next ? [] : [place.next ? iter(place.next, PLACE.next)
        : { mark: "info" as const, text: `nothing planned; ${LINE["not-yet"].word}: ${place.short.join(", ") || "none"}`, note: said(iterStartCommand(place.root)) }]),
      ...cap(place.also.map(i => iter(i, PLACE.also)), n("also"), more)] }],
    reports: parentLines(state).length === 0 ? [] : [{ title: TITLE.reports, rows: parentLines(state).map((text, k) => ({ mark: !k && state.parent === undefined || k && state.reported?.delivered === false ? "findings" as const : "info" as const, text: one(text) })) }],
    findings: [{ title: TITLE.findings, rows: cap(findings.map(f => split(f.text, f.noVerdict ? "unchecked" : "findings")), n("findings"), more) }],
    unaccepted: [{ title: TITLE.unaccepted, rows: cap(feedbackOf(state, records).map(f => split(f.text, judgementMark(f.judgement))), n("unaccepted"), more) }],
    look: [{ title: TITLE.look, rows: cap(look.map(l => split(l, "stale")), n("look"), more) }],
    decisions: [{ title: TITLE.decisions, rows: cap([
      // The brief shows a withdrawal while recent, until a person records anything after it; the report, every one. One
      // listed under Decided by agents shows there alone.
      ...state.withdrawals.filter(w => (!capped || (pos.get(w.id) ?? -1) > seen) && !listed.has(w.id)).map(w => ({ at: pos.get(w.id) ?? -1,
        row: { mark: "info" as const, text: one(removedCharge(w)) } })),
      // The decision's path names what it is about when that is a record or a line; else the note says (aboutPart).
      ...state.decisions.filter(d => !listed.has(d.id)).map(d => ({ at: pos.get(d.id) ?? -1, row: { mark: "info" as const, cols: [d.id], text: one(`${quoted(d.what)}; why: ${d.why === undefined ? "(none given)" : quoted(d.why)}`),
        note: [quoted(d.by.name), aboutPart(d.id, subject(d.about)).trim()].filter(Boolean).join(" · ") } })),
    ].sort((a, b) => b.at - a.at).map(x => x.row), n("decisions"), more) }],
    recent: [{ title: TITLE.recent, rows: cap(recent.map(i => ({ mark: "delivered", cols: [i.iteration.id], text: quoted(i.iteration.title), note: i.closed!.why === undefined ? "" : quoted(i.closed!.why) })), n("recent"), "loopkit iter list") }],
    notUsed: [{ title: TITLE.notUsed, rows: cap(state.notUsed.map(x => ({ mark: "not-used", cols: [x.iteration.id], text: quoted(x.iteration.title), note: x.why === undefined ? "" : quoted(x.why) })), n("notUsed"), "loopkit trace") }],
    continue: capped ? [{ title: TITLE.continue, rows: CONTINUE.map(([c, t]) => ({ cols: [c], text: t })) }] : [],
  };
}
/** The brief's order, but what needs the owner first: a person reads the screen top down. */
const ORDER: Key[] = ["needs", ...BRIEF_ORDER.filter(k => k !== "needs")];

/** The brief, as the person reads it at a terminal: the brief's sections, each capped as the brief caps them. */
export function briefScreen(state: State, records: LkRecord[], focused?: string): Screen {
  const ss = sections(state, records, focused, true);
  return { ...head(state), blocks: ORDER.flatMap(k => ss[k]) };
}

/** One evidence as a row of the trace: address, short hash, what and version, provenance; its facts under it. */
function evidenceRows(records: LkRecord[], e: Evidence, depth: number): Row[] {
  const p = e.provenance, who = authorOf(records, e);
  const from = p === undefined ? [] : p === "unchecked" ? ["provenance unchecked"]
    : [`${quoted(p.source)}${who === "conflict" ? " conflict: the source says a person wrote it; an agent made records here" : who === "none" ? "" : ` (wrote: ${who})`}`];
  const moving = unpinned(e), lines = typeof p === "object" ? facts(p.note) : [];
  return [{ mark: who === "conflict" || moving ? "stale" : "info", text: quoted(e.address), depth,
    note: [e.hash.slice(0, 7), quoted(e.what), ...from, ...(moving ? ["unpinned evidence"] : [])].join(" · ") },
  ...cap(lines.map(text => ({ text, depth: depth + 1 })), 3, "loopkit trace | cat prints all").map(r => ({ ...r, depth: depth + 1 }))];
}

const judgementMark = (j: Judgement): Mark => counts(j) === "clean" ? "delivered" : counts(j) === "findings" ? "findings" : "unchecked";

/** Top down, as a tree: each line, the iterations and judgements that speak to it, their evidence; then the rest. */
export function traceScreen(state: State, records: LkRecord[]): Screen {
  const pos = new Map(records.map((r, i) => [r.id, i])), byId = new Map(records.map(r => [r.id, r]));
  const why = [
    ...(state.outcome.approved ? [] : [{ mark: "needs-you" as const, text: `the outcome is ${approved(false)}` }]),
    ...state.lines.filter(l => l.status !== "delivered").map(l => ({ mark: STATUS[l.status], cols: [l.line.id], text: withCause(LINE[l.status].word, l.cause) })),
    ...state.iterations.filter(i => i.used && !(i.closed?.as === "done" && i.status === "clean")).map(i => ({ mark: iterMark(i), cols: [i.iteration.id], text: where(i) })),
  ];
  const rows: Row[] = [], spoke = new Set<string>();
  for (const { line, status } of state.lines) {
    rows.push({ mark: STATUS[status], cols: [line.id], text: quoted(line.text), depth: 0 });
    const speak = state.lines.find(l => l.line === line)!.speak.map(id => byId.get(id) as Judgement);
    for (const it of state.iterations.filter(i => i.used && speak.some(j => j.iteration === i.iteration.id))) {
      spoke.add(it.iteration.id);
      rows.push({ mark: iterMark(it), cols: [it.iteration.id], text: quoted(it.iteration.title), note: where(it), depth: 1 });
      // Its counted judgements with nits or pre-existing findings, under their words (a check speaks to no line).
      for (const j of it.judgements.map(id => byId.get(id) as Judgement).filter(j => minor(j) && !speak.includes(j)))
        rows.push({ mark: judgementMark(j), cols: [j.id], text: judge(j), depth: 2, note: `${VERIFIED[counts(j)].word}${minor(j)}` });
      for (const j of speak.filter(j => j.iteration === it.iteration.id)) {
        const says = j.lines.find(s => s.id === line.id)!.says;
        rows.push({ mark: says === "contradicted" ? "findings" : judgementMark(j), cols: [j.id], text: judge(j), depth: 2,
          note: [`${VERIFIED[counts(j)].word}${minor(j)}`, `says ${LINE[says === "contradicted" ? "findings" : says].word}`, ...(j.unpinned ? [`unpinned: ${quoted(j.unpinned)}`] : [])].join(" · ") });
        for (const id of j.evidence) {
          const e = byId.get(id);
          rows.push(...(e?.kind === "evidence" ? evidenceRows(records, e, 3) : [{ mark: "unchecked" as const, text: `${id}: not readable`, depth: 3 }]));
        }
      }
    }
  }
  const other = state.iterations.filter(i => i.used && !spoke.has(i.iteration.id));
  return { ...head(state), blocks: [
    ...(state.done ? [] : [{ title: "Not done because", rows: why }]),
    { title: `${TITLE.done}, down to the evidence`, rows, tree: true },
    { title: "Other iterations", tree: true, rows: other.flatMap(i => [{ mark: iterMark(i), cols: [i.iteration.id], text: quoted(i.iteration.title), note: where(i), depth: 0 },
      ...i.judgements.map(id => byId.get(id) as Judgement).map(j => ({ mark: judgementMark(j), cols: [j.id], text: judge(j), note: `${VERIFIED[counts(j)].word}${minor(j)}`, depth: 1 }))]) },
    { title: TITLE.notUsed, rows: state.notUsed.map(x => ({ mark: "not-used" as const, cols: [x.iteration.id], text: quoted(x.iteration.title), note: x.why === undefined ? "" : quoted(x.why) })) },
  ] };
}

/** The iterations as a tree from the root down. */
export function iterationsScreen(state: State): Screen {
  return { ...head(state), blocks: [{ title: "Iterations", rows: progress(state), tree: true }] };
}

/** The whole picture, nothing capped: the brief's sections, the iteration tree, the walk to the evidence, the numbers. */
export function reportScreen(state: State, records: LkRecord[], focused?: string): Screen {
  const trace = traceScreen(state, records), ss = sections(state, records, focused, false);
  return { ...head(state), blocks: [...ORDER.flatMap(k => ss[k]),
    { title: TITLE.progress, rows: progress(state), tree: true },
    ...trace.blocks.filter(b => b.tree && b.title !== "Other iterations"),
    { title: TITLE.numbers, rows: numberRows(state, records).map(([name, text]) => ({ mark: "info" as const, cols: [name], text })) },
  ] };
}

/**
 * One thing by its path, from records whose ids are paths: what it is, the path up to its parent, its details, and its
 * parts (whatever sits directly under its path, and a join of which it is a later parent, by the join's one path),
 * each part's path in its own column so the person can walk down. Every word is the vocabulary's (words.ts).
 */
export function pathScreen(state: State, records: LkRecord[], path: string): Screen {
  const its = new Map(state.iterations.map(i => [i.iteration.id, i])), byId = new Map(records.map(r => [r.id, r]));
  const line = (id: string) => state.lines.find(l => l.line.id === id);
  const W = SHOW;
  // A thing as one row: its path, what it says, and its status in words where it has one (else who and when).
  const row = (id: string): Row => {
    const r = byId.get(id), l = line(id);
    if (!r) return l ? { mark: STATUS[l.status], cols: [id], text: quoted(l.line.text), note: withCause(LINE[l.status].word, l.cause) } : { cols: [id], text: "" };
    switch (r.kind) {
      case "iteration": { const i = its.get(id)!; return { mark: iterMark(i), cols: [id], text: quoted(r.title), note: where(i) }; }
      case "judgement": return { mark: judgementMark(r), cols: [id], text: judge(r), note: VERIFIED[r.status].word };
      case "close": return { mark: r.as === "done" ? "delivered" : "not-used", cols: [id], text: r.why === undefined ? "" : quoted(r.why), note: closedAs(r.as) };
      case "outcome": return { mark: r.approved ? "delivered" : "needs-you", cols: [id], text: KIND.outcome, note: approved(r.approved) };
      case "evidence": return { mark: "info", cols: [id], text: `${quoted(r.what)} ${quoted(r.address)}`, note: `${quoted(r.by.name)} · ${when(r.at)}` };
      case "decision": return { mark: "info", cols: [id], text: quoted(r.what), note: `${quoted(r.by.name)} · ${when(r.at)}` };
      case "usage": return { mark: "info", cols: [id], text: `${plural(r.tokens, W.token)}, ${usd(r.costUsd)}`, note: `${quoted(r.by.name)} · ${when(r.at)}` };
      case "report": return { mark: r.delivered ? "info" : "findings", cols: [id], text: reportedAs(r), note: `${quoted(r.by.name)} · ${when(r.at)}` };
    }
  };
  const r = byId.get(path), l = line(path);
  const up = path.includes(".") ? path.slice(0, path.lastIndexOf(".")) : undefined;
  if (!r && !l) throw new Error(noPath(path, up, records.find(x => x.kind === "iteration" && !x.parents.length)?.id));
  const parts = records.filter(x => (x.id.startsWith(`${path}.`) && !x.id.slice(path.length + 1).includes("."))
    || (x.kind === "iteration" && x.parents.slice(1).includes(path))).map(x => row(x.id));
  const kv = (k: string, v: string | undefined): Row[] => v ? [{ cols: [k], text: one(v) }] : [];
  const ids = (k: string, xs: string[]): Row[] => xs.length ? [{ cols: [k], text: xs.join(", ") }] : [];
  const theirs = (k: string, v: Said | undefined): Row[] => blank(v) ? [] : [{ cols: [k], text: quoted(v!) }];
  const details: Row[] = !r ? kv(W.setBy, l!.line.set) : r.kind === "iteration" ? [
    ...ids(W.under, r.parents), ...kv(W.alternativeTo, r.alternativeTo), ...kv(W.started, `${when(r.at)}, ${quoted(r.by.name)}`)]
    : r.kind === "evidence" ? [...theirs(W.address, r.address), ...kv(W.hash, r.hash), ...theirs(W.version, r.version), ...theirs(W.note, r.why),
      ...r.provenance === "unchecked" ? kv(W.provenance, W.unchecked) : theirs(W.provenance, r.provenance?.source)]
    : r.kind === "judgement" ? [...findingsOf(r).map(f => ({ mark: r.status === "unchecked" ? "unchecked" as const : weight(f.severity) ? "info" as const : "findings" as const, text: `${weight(f.severity)}${quoted(f.text)}` })),
      ...r.lines.map(s => ({ cols: [s.id], text: saysWord(s.says) })), ...r.extras.map(x => ({ mark: "stale" as const, cols: [W.extra], text: quoted(x) })),
      ...ids(W.evidence, r.evidence), ...kv(W.by, `${quoted(r.by.name)}, ${when(r.at)}`)]
    : r.kind === "decision" ? [...kv(W.about, subject(r.about)), ...theirs(W.why, r.why), ...ids(W.links, r.links)]
    : r.kind === "close" ? [...theirs(W.why, r.why), ...kv(W.by, `${quoted(r.by.name)}, ${when(r.at)}`)]
    : r.kind === "usage" ? [...kv(W.corrects, r.corrects), ...theirs(W.why, r.why), ...kv(W.by, quoted(r.by.name))]
    : r.kind === "report" ? [...theirs(W.note, r.text), ...kv(W.by, `${quoted(r.by.name)}, ${when(r.at)}`)]
    : [...theirs(W.ask, r.ask), ...r.lines.map(x => ({ cols: [x.id], text: quoted(x.text) }))];
  const self = row(path), mark = self.mark === "info" ? undefined : self.mark;
  return { title: `${path} ${self.text}`.trim(), meta: [{ text: KIND[r?.kind ?? "line"] }, { ...(mark && { mark }), text: self.note ?? "" }], counts: [],
    blocks: [{ title: W.up, rows: up ? [row(up)] : [] }, { title: W.details, rows: details }, { title: W.parts, rows: parts }] };
}

/** A screen as plain text, for a pipe: the title, the meta, each block with its rows; marks as their words are already in the text. */
export function plain(s: Screen): string {
  return [s.title, s.meta.map(c => c.text).join(" · "), ...s.blocks.filter(b => b.rows.length).flatMap(b =>
    ["", b.title, ...b.rows.map(r => `  ${[...r.cols ?? [], r.text].join(" ")}${r.note ? `  (${r.note})` : ""}`)])].filter((x, i) => i || x).join("\n");
}

/** Each connector as a table row, each module, then authorship. */
export function doctorScreen(d: Doctor): Screen {
  const bad = d.connectors.filter(c => !c.ok).length, blocked = d.modules.filter(m => m.why).length;
  return { title: "loopkit doctor", meta: [],
    counts: [{ mark: bad ? "findings" : "delivered", text: `${d.connectors.length - bad}/${d.connectors.length} connectors ok` },
      { mark: blocked ? "unchecked" : "delivered", text: `${d.modules.length - blocked}/${d.modules.length} ${KINDS} ready` }],
    blocks: [
      { title: "Connectors", rows: d.connectors.map(c => ({ mark: c.ok ? "ok" : "findings", cols: [c.kind, c.name, c.version ?? ""], text: c.detail, note: `used by ${c.users.join(", ") || "none"}` })) },
      { title: "Kinds of module", rows: d.modules.map(m => ({ mark: m.why ? "unchecked" : "ok", cols: [m.name], text: m.why ? `${NO_VERDICT}: ${m.why}` : "ok" })) },
      ...d.hosts.length ? [{ title: "Hosts", rows: d.hosts.map(h => ({ mark: "info" as const, cols: [h.name], text: hostSays(h) })) }] : [],
      ...d.styles.length ? [{ title: "Styles", rows: d.styles.map(s => ({ mark: "info" as const, text: s })) }] : [],
      { title: "Blueprint", rows: [{ mark: "info", text: d.blueprint }] },
      { title: "Modules of the blueprint", rows: d.rows.map(r => ({ mark: r.why ? "unchecked" : "ok", cols: [r.name], text: r.engaged ?? "refused",
        note: r.why ? `${r.engaged ? NO_VERDICT : "refused"}: ${r.why}` : "ok" })) },
      { title: "Lines written", rows: [{ mark: "info", text: d.authorship.replace(/^lines written: /, "") }] },
    ] };
}

/** Judgements as a check or a review prints them: one block each, its findings, what it says of each line, extras. */
export function judgementsScreen(js: Judgement[], fed: Set<string> = new Set()): Screen {
  return { title: "", meta: [], counts: [], blocks: js.map(j => ({ title: `${fed.has(j.id) ? asFeedback(judge(j)) : judge(j)}: ${VERIFIED[counts(j)].word}${j.unpinned ? ` (on ${quoted(j.unpinned)})` : ""}`, rows: [
    ...findingsOf(j).map(f => ({ mark: j.status === "unchecked" ? "unchecked" as const : weight(f.severity) ? "info" as const : "findings" as const, text: `${weight(f.severity)}${quoted(f.text)}` })),
    ...j.lines.map(l => ({ mark: l.says === "delivered" ? "delivered" as const : l.says === "contradicted" ? "findings" as const : "not-yet" as const, cols: [l.id],
      text: LINE[l.says === "contradicted" ? "findings" : l.says].word })),
    ...j.extras.map(x => ({ mark: "stale" as const, cols: ["extra"], text: quoted(x) })),
    ...(!j.findings.length && !j.lines.length && !j.extras.length ? [{ mark: judgementMark(j), text: VERIFIED[j.status].word }] : []),
  ] })) };
}

const median = (xs: number[]) => { const s = [...xs].sort((a, b) => a - b), m = s.length >> 1; return s.length % 2 ? s[m]! : (s[m - 1]! + s[m]!) / 2; };

/**
 * Time left: only the work an agent can do now, priced from this item's own records.
 * - A line that waits on a person (derive's `waits`) costs nothing: it waits on the owner, not on the work. An outcome
 *   not approved is its own Needs you item; work goes on under it, so its lines count as any others.
 * - A line delivered before and not now (stale) costs one judging run: the median time a model's run took on this item
 *   (an unchecked one is not a run). With fewer than two runs, the median wait, in active time, from the evidence a
 *   model's judgement saw to it: a person's review is a person's time, not the agent's.
 * - A line never delivered, or contradicted (it needs rework before it can be judged again), costs the median gap
 *   between deliveries, the item's start counted as the first (lines delivered together are one delivery), in active
 *   time: each gap between two records counts at most 30 minutes, so a night away is not work.
 * - Only judgements that count: one taken in observe delivers nothing.
 * Undefined when nothing is left, when every line left waits on a person, or with fewer than two deliveries: never 0.
 */
export function eta(state: State, records: LkRecord[]): number | undefined {
  const pos = new Map(records.map((r, i) => [r.id, i]));
  // The active clock at each record: the gaps before it, each capped (derive.ts activeClock).
  const clocked = activeClock(records.map(r => Date.parse(r.at))), active = new Map(records.map((r, i) => [r.id, clocked[i]!]));
  const judgements = records.filter((r): r is Judgement => r.kind === "judgement" && !!JUDGES[r.judge.kind]?.delivers && r.mode !== "observe");
  // A line's deliveries: clean judgements that said it is delivered since its text was set.
  const deliveries = (l: LineState) => judgements.filter(j => pos.get(j.id)! > (pos.get(l.line.set) ?? -1) && counts(j) === "clean"
    && j.lines.some(s => s.id === l.line.id && s.says === "delivered"));
  const firsts = [...new Set(state.lines.flatMap(l => deliveries(l).slice(0, 1).map(j => j.id)))].sort((a, b) => pos.get(a)! - pos.get(b)!);
  const left = state.lines.filter(l => l.status !== "delivered" && l.waits !== "person");
  if (!left.length || firsts.length < 2) return undefined;
  const clock = [0, ...firsts.map(id => active.get(id)!)];
  const between = median(clock.slice(1).map((t, i) => t - clock[i]!));
  const runs = judgements.filter(j => j.judge.kind !== "person" && j.status !== "unchecked").map(j => j.ms);
  const waits = judgements.filter(j => j.judge.kind !== "person").flatMap(j => {
    const seen = j.evidence.flatMap(id => active.get(id) ?? []);
    return seen.length ? [active.get(j.id)! - Math.max(...seen)] : []; });
  const judging = runs.length >= 2 ? median(runs) : waits.length ? median(waits) : 0;
  const again = left.filter(l => l.status !== "findings" && deliveries(l).length).length;
  const total = again * judging + (left.length - again) * between;
  return total > 0 ? total : undefined;
}

/**
 * The status line's facts: lines delivered, what needs the owner, the time left, the focused iteration and its
 * verification. Evidence identity: a check counts for the focused work (else the root) only as derive counts it there,
 * on that work's evidence now. A check whose evidence moved since, or one taken in another working copy (whose whole
 * state hashes differently here), is stale: unchecked for this work. A finding on the work, a check's or a review's,
 * is not verified. With no check counted there, the checks of a working blueprint not yet accepted say it, marked so.
 */
export function statusFacts(state: State, records: LkRecord[], focused: string | undefined): StatusFacts {
  const f = state.iterations.find(i => i.iteration.id === focused), on = f ?? state.iterations[0];
  const byId = new Map(records.map(r => [r.id, r]));
  const of = (ids: string[]) => ids.map(id => byId.get(id)).filter((j): j is Judgement => j?.kind === "judgement" && j.judge.kind === "check" && j.iteration === on?.iteration.id);
  const counted = of(on?.judgements ?? []), checks = counted.length ? counted : of(state.unaccepted);
  const status = on?.own === "findings" || checks.some(j => counts(j) === "findings") ? "findings"
    : checks.some(j => j.status === "unchecked" || state.stale.includes(j.id)) ? "unchecked" : "clean";
  const n = state.numbers, left = eta(state, records);
  return {
    delivered: n.delivered, total: n.total, needsYou: state.needsYou.length,
    ...(f && { focus: { id: f.iteration.id, title: alone(f.iteration.title) } }),
    ...(checks.length && { check: { status, at: checks.map(j => j.at).sort().at(-1)!, ...(!counted.length && { accepted: false as const }) } }),
    ...(left !== undefined && { etaMs: left }), done: state.done,
  };
}

/**
 * The focused work's verification as the status line says it: verified 2m ago, verifying…, or not verified; from the
 * checks of a working blueprint not yet accepted, marked so ("verified 2m ago, not yet accepted").
 */
export function verification(s: StatusFacts, now: number): { text: string; state: "verified" | "verifying" | "not-verified" } {
  const k = s.check, mark = k?.accepted === false ? `, ${NOT_ACCEPTED}` : "";
  if (k?.status === "running") return { text: VERIFYING, state: "verifying" };
  if (k?.status === "clean") return { text: `${verified(ago(now - Date.parse(k.at)))}${mark}`, state: "verified" };
  return { text: `${NOT_VERIFIED}${mark}`, state: "not-verified" };   // why (stale, unchecked, a finding) is the report's to say
}
