import type { Finding, JudgeKind } from "./module";
import type { Ports } from "./ports";

export type Actor = { kind: "agent" | "person" | "loopkit"; name: string; model?: string; session?: string };
type Base = { id: string; at: string; by: Actor; why?: string; links: string[] };
// ids "d1", "d2", ...; set = id of the outcome record that last set this text; needs "person": only a person's
// judgement delivers it (spec §8 rule 8)
export type Line = { id: string; text: string; set: string; needs?: "person" };
export type Outcome = Base & { kind: "outcome"; item: string; ask: string; lines: Line[]; approved: boolean };
export type Iteration = Base & { kind: "iteration"; item: string; title: string; parents: string[]; alternativeTo?: string };  // parents is [] only for the root
export type Close = Base & { kind: "close"; iteration: string; as: "done" | "not-used" };
export type Evidence = Base & { kind: "evidence"; iteration: string; what: string; address: string; hash: string;
  version?: string; provenance?: { source: string; note: string; wrote?: "agent" | "human" } | "unchecked" };   // what, version, provenance are filled by the adapter; wrote is who the source says wrote it
export type Says = { id: string; says: "delivered" | "not-yet" | "contradicted" };
export type Judgement = Base & { kind: "judgement"; iteration: string;
  judge: { kind: JudgeKind; name: string };   // name: the blueprint row's (old person reviews say "person review": rowName reads it)
  status: "clean" | "findings" | "unchecked";
  findings: (string | Finding)[];             // read through findingsOf; a finding with only its text is stored as the text
  evidence: string[];                         // evidence record ids
  lines: Says[]; extras: string[];
  unpinned?: string;      // the adapter's words when the evidence was not at a fixed version, e.g. "uncommitted changes"
  blueprint?: string;   // hash of the blueprint at the run (old records say `floor`: blueprintOf reads either)
  floor?: string;          // the old name of `blueprint`; never written now
  startedBy?: "agent" | "person" | "loopkit";   // judgements loopkit records: the kind of actor who started the run
  trigger?: string;       // what started the run; absent reads as "ask"
  mode?: "observe";       // taken in observe; absent is enforce
  ms: number; costUsd?: number };
/** A judgement's findings, each as a Finding: an old one, stored as text, is `{ text }`. */
export const findingsOf = (j: Pick<Judgement, "findings">): Finding[] => j.findings.map(f => typeof f === "string" ? { text: f } : f);
/** The blueprint row a judgement answers: its judge's name; a person's review recorded as "person review" answers "review". */
export const rowName = (j: Pick<Judgement, "judge">) => j.judge.kind === "person" && j.judge.name === "person review" ? "review" : j.judge.name === "floor" ? "blueprint" : j.judge.name;
/** The hash of the blueprint a judgement ran under: new records say `blueprint`, old ones `floor`. */
export const blueprintOf = (j: Pick<Judgement, "blueprint" | "floor">) => j.blueprint ?? j.floor;
type Taken = Pick<Judgement, "mode" | "blueprint" | "floor">;
/**
 * Two judgements of one module's runs: both taken in observe under one blueprint, or neither in observe. A working
 * blueprint's module runs in observe beside the one in use of the same name; neither is the other's previous run.
 */
export const alike = (a: Taken, b: Taken) => (a.mode === "observe") === (b.mode === "observe") && (a.mode !== "observe" || blueprintOf(a) === blueprintOf(b));
/** A judgement of a working blueprint no person has accepted (§8.15): taken in observe under a blueprint not the one in use. */
export const unaccepted = (j: Taken, inUse?: string) => j.mode === "observe" && blueprintOf(j) !== inUse;
/** The subject of a decision as read: an old record about `floor` is about `blueprint`; records are never rewritten. */
export const subjectOf = (about: string) => about === "floor" ? "blueprint" : about;
/**
 * A judgement's status as it counts for status, the close and rework (spec §8 rule 6): findings of which none is
 * important count as clean. An old finding, with no severity, is important.
 */
export const counts = (j: Pick<Judgement, "status" | "findings">): Judgement["status"] =>
  j.status === "findings" && !findingsOf(j).some(f => (f.severity ?? "important") === "important") ? "clean" : j.status;
/** The address of the base tree: the evidence of a baseline run, a row run once on the base to tell a pre-existing finding. */
export const BASE = "base:";
/** The ids of the baseline runs among these records: judgements of the base tree. They judge no iteration and reach no one. */
export function baselines(records: LkRecord[]): Set<string> {
  const base = new Set(records.flatMap(r => r.kind === "evidence" && r.address === BASE ? [r.id] : []));
  return new Set(records.flatMap(r => r.kind === "judgement" && r.evidence.some(e => base.has(e)) ? [r.id] : []));
}
/**
 * The standing subjects (spec §8 rule 7): a decision about one by anyone but a person stays under Needs you until a
 * person's decision about the same subject follows it, whatever its iteration's state.
 */
export const STANDING = ["blueprint", "store", "identity", "approval"];
export type Decision = Base & { kind: "decision"; about: string; what: string };
// corrects: a usage record of the same item whose costUsd this one withdraws (records are only added, so a wrong one
// is never edited). A withdrawal says why: in its own `why`, or in a decision about either record.
export type Usage = Base & { kind: "usage"; item: string; tokens: number; costUsd: number; corrects?: string };
export type LkRecord = Outcome | Iteration | Close | Evidence | Judgement | Decision | Usage;

const kinds = ["outcome", "iteration", "close", "evidence", "judgement", "decision", "usage"];

/** Has id, at, by, links[] and a known kind; a usage record's tokens, costUsd, corrects and why are of their types. */
export function isRecord(x: unknown): x is LkRecord {
  const r = x as Record<string, unknown> | null;
  if (typeof r !== "object" || r === null) return false;
  const by = r.by as Record<string, unknown> | null;
  return typeof r.id === "string" && typeof r.at === "string" && Array.isArray(r.links)
    && typeof by === "object" && by !== null && typeof by.name === "string"
    && typeof r.kind === "string" && kinds.includes(r.kind)
    && (r.kind !== "usage" || (typeof r.tokens === "number" && typeof r.costUsd === "number"
      && ["undefined", "string"].includes(typeof r.corrects) && ["undefined", "string"].includes(typeof r.why)));
}

/**
 * `${kind[0]}-${base36 ms}-${n}-${two random base36}`; n = records already in the store + the record's index in its batch.
 * The random part keeps two writers in the same instant (two items, same n) from sharing an id.
 */
export function newId(kind: LkRecord["kind"], now: Date, n: number): string {
  const random = Math.floor(Math.random() * 36 ** 2).toString(36).padStart(2, "0");
  return `${kind[0]}-${now.getTime().toString(36)}-${n}-${random}`;
}

/** A record as written before it is stamped: no id, time or links yet; `by` only when not the batch's. */
export type Draft<R extends LkRecord> = R extends LkRecord ? Omit<R, "id" | "at" | "by" | "links"> & { links?: string[]; by?: Actor } : never;
/**
 * The one place records are stamped and appended: one batch, its ids numbered from the store as it is now, one time.
 * `make` gets the new ids first, for records that name each other. Each record is by `by`, unless its draft names one.
 */
export async function append<R extends LkRecord>(ports: Pick<Ports, "store" | "now" | "actor">, to: string, kinds: R["kind"][],
  make: (ids: string[]) => Draft<R>[], by: Actor = ports.actor): Promise<R[]> {
  const { records, skipped } = await ports.store.read(to);
  const now = ports.now();
  const ids = kinds.map((k, i) => newId(k, now, records.length + skipped + i));
  const out = make(ids).map((d, i) => ({ ...d, links: d.links ?? [], id: ids[i]!, at: now.toISOString(), by: d.by ?? by }) as unknown as R);
  await ports.store.append(to, out);
  return out;
}
