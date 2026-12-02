import { attention } from "./brief";
import { latest, unpinned, type State, type Status } from "./derive";
import { authorOf, type Author } from "./evidence";
import type { Actor, Evidence, Judgement, LkRecord, Says } from "./records";

type Who = { kind: Actor["kind"]; name: string };
export type ViewProvenance = { source: string; sessions: { id: string; tool?: string; model?: string }[];
  ranges: { file: string; session: string; ranges: string; count: number }[]; humans: number } | { source: string; note: string } | "unchecked";
export type ViewEvidence = { id: string; iteration: string; at: string; by: Who; what: string; address: string; hash: string;
  version?: string; note?: string; author: Author; unpinned: boolean; provenance?: ViewProvenance };
export type ViewJudgement = { id: string; iteration: string; at: string; by: Who; judge: { kind: Judgement["judge"]["kind"]; name: string };
  status: Judgement["status"]; findings: string[]; extras: string[]; lines: Says[]; evidence: string[]; ms: number;
  costUsd?: number; unpinned?: string; startedBy?: Judgement["startedBy"];
  counted: boolean;   // one its iteration's status is made of; the others are history
  stale: boolean };
export type ViewIteration = { id: string; title: string; at: string; by: Who; parents: string[]; alternativeTo?: string;
  alternatives: string[]; children: string[]; used: boolean; own: Status; status: Status;
  closed?: { as: "done" | "not-used"; why?: string; at: string; by: Who };
  judgements: string[]; evidence: string[] };   // every one recorded on it, oldest first
export type View = {
  outcome: { item: string; version: string; ask: string; approved: boolean; done: boolean; delivered: number; total: number };
  // per line, the latest model and person judgement per iteration that speak to it since its text was set; `by` decides
  lines: { id: string; text: string; status: State["lines"][number]["status"]; by?: string; judgements: string[] }[];
  iterations: ViewIteration[];          // oldest first; the first is the root
  judgements: ViewJudgement[];          // oldest first
  evidence: ViewEvidence[];             // oldest first
  decisions: { id: string; at: string; by: Who; about: string; what: string; why?: string; links: string[] }[];   // oldest first
  needsYou: string[]; offCourse: State["offCourse"]; findings: State["findings"];
  look: string[];                       // evidence to look at again: stale, judged unpinned, provenance in conflict
  numbers: {
    outcome: { delivered: number; total: number; label: string };
    time: { hours: number; from?: string; to?: string; label: string };
    cost: { usd: number; label: string };
    rework: { findings: number; notUsed: number; label: string } };
  timeline: { at: string; kind: LkRecord["kind"]; iteration?: string; costUsd: number; status?: string }[];   // per record; costUsd adds up
};

const who = (a: Actor): Who => ({ kind: a.kind, name: a.name });

/** Provenance facts as fields when the note is the facts shape; otherwise the note as written. */
function provenanceOf(p: Evidence["provenance"]): ViewProvenance | undefined {
  if (p === undefined || p === "unchecked") return p;
  let f: { sessions?: unknown; lines?: unknown; humans?: unknown };
  try { f = JSON.parse(p.note); } catch { return { source: p.source, note: p.note }; }
  if (typeof f !== "object" || f === null || !Array.isArray(f.sessions) || !Array.isArray(f.lines) || typeof f.humans !== "number")
    return { source: p.source, note: p.note };
  const count = (rs: string) => rs.split(",").reduce((n, r) => { const [a, b] = r.split("-").map(Number); return n + (b ?? a!) - a! + 1; }, 0);
  return { source: p.source, humans: f.humans,
    sessions: (f.sessions as { id?: string; tool?: string; model?: string }[]).map(s => ({ id: s.id ?? "?", ...(s.tool && { tool: s.tool }), ...(s.model && { model: s.model }) })),
    ranges: (f.lines as string[]).flatMap(l => {
      const m = /^(.*) (\S+)::\S+ (\S+)$/.exec(l);
      return m ? [{ file: m[1]!, session: m[2]!, ranges: m[3]!, count: count(m[3]!) || 0 }] : [];
    }) };
}

/**
 * Everything the report shows, as data: the outcome, each line and the judgements that decide it, the iteration graph,
 * every judgement and evidence with its provenance, decisions, what needs the owner, what went off course, open
 * findings, what to look at again, the four numbers with what each counts, and a timeline of the records.
 */
export function view(state: State, records: LkRecord[]): View {
  const pos = new Map(records.map((r, i) => [r.id, i]));
  const o = state.outcome, n = state.numbers;
  const counted = new Set(state.iterations.flatMap(i => i.judgements)), stale = new Set(state.stale);
  const judgements = records.filter((r): r is Judgement => r.kind === "judgement");
  const evidence = records.filter((r): r is Evidence => r.kind === "evidence");
  const { look } = attention(state, records);
  const speaking = (id: string, set: string) => latest(judgements.filter(j => j.judge.kind !== "check" && (pos.get(j.id) ?? -1) > (pos.get(set) ?? -1)
    && j.lines.some(s => s.id === id && s.says !== "not-yet")), pos).map(j => j.id);
  let cost = 0;
  return {
    outcome: { item: o.item, version: o.id, ask: o.ask, approved: o.approved, done: state.done, delivered: n.delivered, total: n.total },
    lines: state.lines.map(l => ({ id: l.line.id, text: l.line.text, status: l.status, ...(l.by && { by: l.by }), judgements: speaking(l.line.id, l.line.set) })),
    iterations: state.iterations.map(({ iteration: i, closed, used, own, status, children }) => ({
      id: i.id, title: i.title, at: i.at, by: who(i.by), parents: i.parents, ...(i.alternativeTo && { alternativeTo: i.alternativeTo }),
      alternatives: state.iterations.filter(x => x.iteration.alternativeTo === i.id).map(x => x.iteration.id),
      children, used, own, status,
      ...(closed && { closed: { as: closed.as, ...(closed.why !== undefined && { why: closed.why }), at: closed.at, by: who(closed.by) } }),
      judgements: judgements.filter(j => j.iteration === i.id).map(j => j.id),
      evidence: evidence.filter(e => e.iteration === i.id).map(e => e.id) })),
    judgements: judgements.map(j => ({ id: j.id, iteration: j.iteration, at: j.at, by: who(j.by), judge: { ...j.judge }, status: j.status,
      findings: j.findings, extras: j.extras, lines: j.lines, evidence: j.evidence, ms: j.ms,
      ...(j.costUsd !== undefined && { costUsd: j.costUsd }), ...(j.unpinned && { unpinned: j.unpinned }), ...(j.startedBy && { startedBy: j.startedBy }),
      counted: counted.has(j.id), stale: stale.has(j.id) })),
    evidence: evidence.map(e => {
      const p = provenanceOf(e.provenance);
      return { id: e.id, iteration: e.iteration, at: e.at, by: who(e.by), what: e.what, address: e.address, hash: e.hash,
        ...(e.version !== undefined && { version: e.version }), ...(e.why !== undefined && { note: e.why }),
        author: authorOf(records, e), unpinned: unpinned(e), ...(p !== undefined && { provenance: p }) };
    }),
    decisions: state.decisions.map(d => ({ id: d.id, at: d.at, by: who(d.by), about: d.about, what: d.what, ...(d.why !== undefined && { why: d.why }), links: d.links })),
    needsYou: state.needsYou, offCourse: state.offCourse, findings: state.findings, look,
    numbers: {
      outcome: { delivered: n.delivered, total: n.total, label: "done-when lines delivered" },
      time: { hours: n.hours, ...(records.length && { from: records[0]!.at, to: new Date(Date.parse(records[0]!.at) + n.hours * 3600000).toISOString() }),
        label: state.done ? "from the first record to done" : "since the first record" },
      cost: { usd: n.costUsd, label: "model cost recorded; work without a recorded cost is not in it" },
      rework: { findings: n.rework.findingRounds, notUsed: n.rework.notUsed, label: "judgements with findings" } },
    timeline: records.map(r => {
      cost += r.kind === "judgement" || r.kind === "usage" ? r.costUsd ?? 0 : 0;
      const iteration = r.kind === "iteration" ? r.id : "iteration" in r ? r.iteration : undefined;
      const status = r.kind === "judgement" ? r.status : r.kind === "close" ? r.as : undefined;
      return { at: r.at, kind: r.kind, ...(iteration && { iteration }), costUsd: cost, ...(status && { status }) };
    }),
  };
}
