import { attention } from "./brief";
import { important, unpinned, type State, type Status } from "./derive";
import { authorOf, factsOf, type Author, type Facts } from "./evidence";
import { baselines, counts, findingsOf, type Actor, type Evidence, type Judgement, type LkRecord, type Says } from "./records";
import { COST_COUNTS, done, findings, judgeName, MARK, overturnCommand, overturnDoes, plainReason, RECORDED, reworkRounds, sinceFirst, usd, VOCABULARY, weight } from "./words";

type Who = { kind: Actor["kind"]; name: string };
export type ViewProvenance = ({ source: string } & Facts) | { source: string; note: string } | "unchecked";
export type ViewEvidence = { id: string; iteration: string; at: string; by: Who; what: string; address: string; hash: string;
  version?: string; note?: string; author: Author; unpinned: boolean; provenance?: ViewProvenance };
export type ViewJudgement = { id: string; iteration: string; at: string; by: Who; judge: { kind: Judgement["judge"]["kind"]; name: string };
  name: string;       // the judge as a person reads it (words.ts judgeName)
  status: Judgement["status"]; findings: string[]; extras: string[]; lines: Says[]; evidence: string[]; ms: number;
  costUsd?: number; unpinned?: string; startedBy?: Judgement["startedBy"];
  counted: boolean;   // one its iteration's status is made of; the others are history
  unaccepted: boolean;   // feedback of a working blueprint not yet accepted: it counts for nothing
  stale: boolean };
export type ViewIteration = { id: string; title: string; at: string; by: Who; parents: string[]; alternativeTo?: string;
  alternatives: string[]; children: string[]; used: boolean; own: Status; status: Status;
  closed?: { id: string; as: "done" | "not-used"; why?: string; at: string; by: Who };
  judgements: string[]; evidence: string[] };   // every one recorded on it, oldest first
export type View = {
  outcome: { item: string; version: string; ask: string; approved: boolean; done: boolean; delivered: number; total: number;
    versions: { id: string; at: string; by: Who; approved: boolean; why?: string }[] };   // every version, oldest first
  // per line, the latest model and person judgement per iteration that speak to it since its text was set; `by` decides
  lines: { id: string; text: string; status: State["lines"][number]["status"]; by?: string; judgements: string[] }[];
  iterations: ViewIteration[];          // oldest first; the first is the root
  judgements: ViewJudgement[];          // oldest first
  evidence: ViewEvidence[];             // oldest first
  decisions: { id: string; at: string; by: Who; about: string; what: string; why?: string; links: string[] }[];   // oldest first
  withdrawals: State["withdrawals"];    // usage cost taken back, oldest first: by whom, how much, why, when
  usage: { id: string; at: string; by: Who; tokens: number; costUsd: number; corrects?: string; why?: string; withdrawn: boolean }[];   // oldest first
  needsYou: string[]; offCourse: State["offCourse"]; findings: State["findings"];
  agents: (State["agents"][number] & { overturn: string; does: string })[];   // Decided by agents, newest first, each with the command that overturns it and what that undoes
  look: string[];                      // evidence to look at again: stale, judged unpinned, provenance in conflict
  numbers: {
    outcome: { delivered: number; total: number; label: string };
    time: { hours: number; from?: string; to?: string; label: string };
    cost: { usd: number; withdrawnUsd: number; overBound: State["overBound"]; label: string };
    rework: { findings: number; notUsed: number; label: string } };
  timeline: { at: string; kind: LkRecord["kind"]; iteration?: string; costUsd: number; status?: string }[];   // per record; costUsd adds up, withdrawn usage left out
  words: typeof VOCABULARY;             // the status words the page draws its labels from (words.ts)
};

const who = (a: Actor): Who => ({ kind: a.kind, name: a.name });

/**
 * The four numbers as named rows, each saying what it counts: the md report, the summary and the terminal draw these;
 * the page draws `numbers` below, labelled from the same words.
 */
export function numberRows(state: State): [string, string][] {
  const n = state.numbers;
  return [
    ["Outcome", `${done(n.delivered, n.total)}, ${findings(important(state))}`],
    ["Rework", `${reworkRounds(n.rework.findingRounds)}, ${n.rework.notUsed} ${MARK["not-used"].word}`],
    ["Time", `${n.hours.toFixed(1)} hours ${sinceFirst(state.done)}`],
    ["Cost", `${usd(n.costUsd)} ${RECORDED}`],
  ];
}

/** Provenance as the page shows it: the facts parsed, else the note as written, else unchecked. */
function provenanceOf(p: Evidence["provenance"]): ViewProvenance | undefined {
  if (p === undefined || p === "unchecked") return p;
  const f = factsOf(p.note);
  return f ? { source: p.source, ...f } : { source: p.source, note: p.note };
}

/**
 * Everything the report shows, as data: the outcome, each line and the judgements that decide it, the iteration graph,
 * every judgement and evidence with its provenance, decisions, what needs the owner, what went off course, open
 * findings, what to look at again, the four numbers with what each counts, and a timeline of the records.
 */
export function view(state: State, records: LkRecord[]): View {
  const o = state.outcome, n = state.numbers;
  const counted = new Set(state.iterations.flatMap(i => i.judgements)), stale = new Set(state.stale), fed = new Set(state.unaccepted);
  const base = baselines(records);   // a base run judged the base, not the work: left out
  const judgements = records.filter((r): r is Judgement => r.kind === "judgement" && !base.has(r.id));
  const evidence = records.filter((r): r is Evidence => r.kind === "evidence");
  const { look } = attention(state, records);
  let cost = 0;
  const withdrawn = new Set(state.withdrawals.map(w => w.corrects));
  return {
    outcome: { item: o.item, version: o.id, ask: o.ask, approved: o.approved, done: state.done, delivered: n.delivered, total: n.total,
      versions: records.flatMap(r => r.kind === "outcome" ? [{ id: r.id, at: r.at, by: who(r.by), approved: r.approved, ...(r.why !== undefined && { why: r.why }) }] : []) },
    lines: state.lines.map(l => ({ id: l.line.id, text: l.line.text, status: l.status, ...(l.by && { by: l.by }), judgements: l.speak })),
    iterations: state.iterations.map(({ iteration: i, closed, used, own, status, children }) => ({
      id: i.id, title: i.title, at: i.at, by: who(i.by), parents: i.parents, ...(i.alternativeTo && { alternativeTo: i.alternativeTo }),
      alternatives: state.iterations.filter(x => x.iteration.alternativeTo === i.id).map(x => x.iteration.id),
      children, used, own, status,
      ...(closed && { closed: { id: closed.id, as: closed.as, ...(closed.why !== undefined && { why: closed.why }), at: closed.at, by: who(closed.by) } }),
      judgements: judgements.filter(j => j.iteration === i.id).map(j => j.id),
      evidence: evidence.filter(e => e.iteration === i.id).map(e => e.id) })),
    judgements: judgements.map(j => ({ id: j.id, iteration: j.iteration, at: j.at, by: who(j.by), judge: { ...j.judge }, name: judgeName(j), status: counts(j),
      findings: findingsOf(j).map(f => `${weight(f.severity)}${plainReason(f.text)}`), extras: j.extras, lines: j.lines, evidence: j.evidence, ms: j.ms,
      ...(j.costUsd !== undefined && { costUsd: j.costUsd }), ...(j.unpinned && { unpinned: j.unpinned }), ...(j.startedBy && { startedBy: j.startedBy }),
      counted: counted.has(j.id), unaccepted: fed.has(j.id), stale: stale.has(j.id) })),
    evidence: evidence.map(e => {
      const p = provenanceOf(e.provenance);
      return { id: e.id, iteration: e.iteration, at: e.at, by: who(e.by), what: e.what, address: e.address, hash: e.hash,
        ...(e.version !== undefined && { version: e.version }), ...(e.why !== undefined && { note: e.why }),
        author: authorOf(records, e), unpinned: unpinned(e), ...(p !== undefined && { provenance: p }) };
    }),
    decisions: state.decisions.map(d => ({ id: d.id, at: d.at, by: who(d.by), about: d.about, what: d.what, ...(d.why !== undefined && { why: d.why }), links: d.links })),
    withdrawals: state.withdrawals,
    usage: records.flatMap(r => r.kind === "usage" ? [{ id: r.id, at: r.at, by: who(r.by), tokens: r.tokens, costUsd: r.costUsd,
      ...(r.corrects !== undefined && { corrects: r.corrects }), ...(r.why !== undefined && { why: r.why }), withdrawn: withdrawn.has(r.id) }] : []),
    needsYou: state.needsYou, offCourse: state.offCourse, findings: state.findings, look,
    agents: state.agents.map(d => ({ ...d, overturn: overturnCommand(d.id), does: overturnDoes(d.effect) })),
    numbers: {
      outcome: { delivered: n.delivered, total: n.total, label: done(n.delivered, n.total) },
      time: { hours: n.hours, ...(records.length && { from: records[0]!.at, to: new Date(Date.parse(records[0]!.at) + n.hours * 3600000).toISOString() }),
        label: sinceFirst(state.done) },
      cost: { usd: n.costUsd, withdrawnUsd: state.withdrawals.reduce((x, w) => x + w.usd, 0), overBound: state.overBound,
        label: COST_COUNTS },
      rework: { findings: n.rework.findingRounds, notUsed: n.rework.notUsed, label: reworkRounds(n.rework.findingRounds) } },
    timeline: records.filter(r => !base.has(r.id)).map(r => {
      cost += r.kind === "judgement" || (r.kind === "usage" && !withdrawn.has(r.id)) ? r.costUsd ?? 0 : 0;
      const iteration = r.kind === "iteration" ? r.id : "iteration" in r ? r.iteration : undefined;
      const status = r.kind === "judgement" ? counts(r) : r.kind === "close" ? r.as : undefined;
      return { at: r.at, kind: r.kind, ...(iteration && { iteration }), costUsd: cost, ...(status && { status }) };
    }),
    words: VOCABULARY,
  };
}
