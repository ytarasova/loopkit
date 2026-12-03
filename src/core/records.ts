import type { Finding, JudgeKind } from "./module";
import type { Ports } from "./ports";
import { raw, type Said, type Unsaid } from "./said";
/** A path: 1, 1.12, 1.12.e20.k1, o1, o1.k1, d7, d7.k1 (paths.ts derives them; defined here, where records are checked). */
export const PATH = /^(?:\d+|[od]\d+)(?:\.(?:\d+|[ejcku]\d+))*$/;

// Every text a record supplies is `Said` once read (said.ts): it reaches a person only marked as theirs.
export type Actor = { kind: "agent" | "person" | "loopkit"; name: Said; model?: string; session?: string };
/** Who writes a record, as the CLI and the mod know them: an actor before it is read. */
export type Writer = Unsaid<Actor>;
type Base = { id: string; at: string; by: Actor; why?: Said; links: string[] };
// ids "d1", "d2", ...; set = id of the outcome record that last set this text; needs "person": only a person's
// judgement delivers it (spec §8 rule 8)
export type Line = { id: string; text: Said; set: string; needs?: "person" };
export type Outcome = Base & { kind: "outcome"; item: string; ask: Said; lines: Line[]; approved: boolean };
export type Iteration = Base & { kind: "iteration"; item: string; title: Said; parents: string[]; alternativeTo?: string };  // parents is [] only for the root
export type Close = Base & { kind: "close"; iteration: string; as: "done" | "not-used" };
export type Evidence = Base & { kind: "evidence"; iteration: string; what: Said; address: Said; hash: string;
  version?: Said; provenance?: { source: Said; note: Said; wrote?: "agent" | "human" } | "unchecked" };   // what, version, provenance are filled by the adapter; wrote is who the source says wrote it
export type Says = { id: string; says: "delivered" | "not-yet" | "contradicted" };
/** A finding as read: its text and tag are theirs. */
export type ReadFinding = Omit<Finding, "text" | "tag"> & { text: Said; tag?: Said };
export type Judgement = Base & { kind: "judgement"; iteration: string;
  judge: { kind: JudgeKind; name: string };   // name: the blueprint row's (old person reviews say "person review": rowName reads it)
  status: "clean" | "findings" | "unchecked";
  findings: (Said | ReadFinding)[];           // read through findingsOf; a finding with only its text is stored as the text
  evidence: string[];                         // evidence record ids
  lines: Says[]; extras: Said[];
  unpinned?: Said;      // the adapter's words when the evidence was not at a fixed version, e.g. "uncommitted changes"
  blueprint?: string;   // hash of the blueprint at the run (old records say `floor`: blueprintOf reads either)
  floor?: string;          // the old name of `blueprint`; never written now
  startedBy?: "agent" | "person" | "loopkit";   // judgements loopkit records: the kind of actor who started the run
  trigger?: string;       // what started the run; absent reads as "ask"
  mode?: "observe";       // taken in observe; absent is enforce
  ms: number; costUsd?: number };
/** A judgement's findings, each as a Finding: an old one, stored as text, is `{ text }`. */
export const findingsOf = (j: Pick<Judgement, "findings">): ReadFinding[] => j.findings.map(f => typeof f === "object" && f !== null && "text" in f ? f : { text: f as Said });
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
export const subjectOf = (about: Said | string) => raw(about as Said) === "floor" ? "blueprint" : raw(about as Said);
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
  const base = new Set(records.flatMap(r => r.kind === "evidence" && raw(r.address) === BASE ? [r.id] : []));
  return new Set(records.flatMap(r => r.kind === "judgement" && r.evidence.some(e => base.has(e)) ? [r.id] : []));
}
/**
 * The standing subjects (spec §8 rule 7): a decision about one by anyone but a person stays under Needs you until a
 * person's decision about the same subject follows it, whatever its iteration's state.
 */
export const STANDING = ["blueprint", "store", "identity", "approval"];
export type Decision = Base & { kind: "decision"; about: Said; what: Said };
// corrects: a usage record of the same item whose costUsd this one withdraws (records are only added, so a wrong one
// is never edited). A withdrawal says why: in its own `why`, or in a decision about either record.
export type Usage = Base & { kind: "usage"; item: string; tokens: number; costUsd: number; corrects?: string };
export type LkRecord = Outcome | Iteration | Close | Evidence | Judgement | Decision | Usage;

const kinds = ["outcome", "iteration", "close", "evidence", "judgement", "decision", "usage"];

/** A stored id as newId makes it, whole; the first records had no random part. */
export const ID = /^[oiecjdu]-[a-z0-9]+-\d+(?:-[a-z0-9]{2})?$/;
/** A done-when line's id, and a work item's id (slug(ask)-<4 base36>, or a slug given with --id). */
const LINE_ID = /^d\d+$/, ITEM = /^[\w-][\w.-]*$/;   // the same rule the store adapter keeps an item by
/** What a decision may be about besides a record or a line: a subject in words, with no shell or control character. */
const SUBJECT_WORDS = /^[A-Za-z0-9][A-Za-z0-9 ._'-]{0,79}$/;
/** A reference to a record: its stored id, a path, or a done-when line. */
const ref = (x: unknown) => typeof x === "string" && (ID.test(x) || PATH.test(x) || LINE_ID.test(x));
const refs = (x: unknown) => Array.isArray(x) && x.every(ref);
const opt = (x: unknown, ok: (y: unknown) => boolean) => x === undefined || ok(x);
const str = (x: unknown) => typeof x === "string";
const strs = (x: unknown) => Array.isArray(x) && x.every(str);
/**
 * Who a record is by, as the actor adapter writes it (Task 10d): an agent's name (agent, a host's name, an agent id) or a
 * person's from their login or LOOPKIT_NAME: letters of any script, digits, spaces and - ' . _, at most 64. No control,
 * bidi or format character, and none of ; | ` $ < > [ ] or any other mark a command or Markdown acts on.
 */
export const NAME = /^[\p{L}\p{N}][\p{L}\p{M}\p{N} '._-]{0,63}$/u;
const ACTORS = ["agent", "person", "loopkit"], JUDGE_KINDS = ["check", "model", "person"];
/** A judge's name: a blueprint module's (blueprint.ts refuses a module named otherwise), or an old "person review". */
export const MODULE_NAME = /^(?:person review|[\p{L}\p{N}][\p{L}\p{N}._-]{0,63})$/u;
/** A hash as an adapter writes it: no space and nothing a command or Markdown acts on. */
const HASH = /^[\w.:-]{0,128}$/;
const finding = (f: unknown) => str(f) || (typeof f === "object" && f !== null && str((f as ReadFinding).text) && opt((f as ReadFinding).tag, str));
/**
 * Why a record cannot be read, or undefined when it can. It has an id of newId's shape, at, links[], a known kind, and
 * an author of a known kind and a name of NAME's shape; every field that names another record names it by a known id
 * shape, a path or a line (a decision's `about` may also be a subject in words), so no text an agent forged into an id
 * reaches any surface (security review, Task 10c); and its text fields are text. A record that fails is unreadable:
 * skipped and counted, which Needs you shows. `append` refuses to write one.
 */
export function unreadable(x: unknown): string | undefined {
  const r = x as Record<string, unknown> | null;
  if (typeof r !== "object" || r === null) return "it is not a record";
  if (typeof r.kind !== "string" || !kinds.includes(r.kind)) return "its kind is not one loopkit knows";
  if (!str(r.id) || !ID.test(r.id as string) || !str(r.at) || !refs(r.links)) return "its id, time or links are not of their shape";
  const by = r.by as Record<string, unknown> | null;
  if (typeof by !== "object" || by === null || !str(by.kind) || !ACTORS.includes(by.kind as string)) return "who it is by is not an agent, a person or loopkit";
  if (!str(by.name) || !NAME.test(by.name as string))
    return "the name it is by is not a name: letters, digits, spaces and - ' . _, at most 64, with no control or bidi character";
  if (!opt(r.why, str)) return "its why is not text";
  const ok = (yes: boolean, what: string) => yes ? undefined : what;
  switch (r.kind) {
    case "outcome": return ok(str(r.item) && ITEM.test(r.item as string) && str(r.ask) && Array.isArray(r.lines) && r.lines.every(l => typeof l === "object" && l !== null
      && LINE_ID.test(String((l as Line).id)) && ref((l as Line).set) && str((l as Line).text)), "its item, ask or lines are not of their shape");
    case "iteration": return ok(str(r.item) && ITEM.test(r.item as string) && str(r.title) && refs(r.parents) && opt(r.alternativeTo, ref), "its item, title or parents are not of their shape");
    case "close": return ok(ref(r.iteration) && ["done", "not-used"].includes(r.as as string), "its iteration or how it closed is not of its shape");
    case "evidence": return ok(ref(r.iteration) && str(r.what) && str(r.address) && str(r.hash) && HASH.test(r.hash as string) && opt(r.version, str)
      && opt(r.provenance, p => p === "unchecked" || (typeof p === "object" && p !== null && str((p as { source: unknown }).source) && str((p as { note: unknown }).note))),
      "its iteration, address, hash or provenance is not of its shape");
    case "judgement": {
      const j = r.judge as Record<string, unknown> | null;
      return ok(ref(r.iteration) && refs(r.evidence) && typeof j === "object" && j !== null && JUDGE_KINDS.includes(j.kind as string) && str(j.name)
        && MODULE_NAME.test(j.name as string) && Array.isArray(r.findings) && r.findings.every(finding) && strs(r.extras) && opt(r.unpinned, str)
        && Array.isArray(r.lines) && r.lines.every(l => typeof l === "object" && l !== null && LINE_ID.test(String((l as Says).id))),
        "its iteration, judge, findings or lines are not of their shape");
    }
    case "decision": return ok(str(r.what) && str(r.about) && (ref(r.about) || SUBJECT_WORDS.test(r.about as string)),
      "what it is about is not a path, a done-when line or a subject in words (letters, digits, spaces and . _ ' -, at most 80)");
    default: return ok(typeof r.tokens === "number" && typeof r.costUsd === "number" && str(r.item) && ITEM.test(r.item as string) && opt(r.corrects, ref),
      "its item, tokens, cost or what it corrects is not of its shape");
  }
}
export const isRecord = (x: unknown): x is LkRecord => unreadable(x) === undefined;

/**
 * `${kind[0]}-${base36 ms}-${n}-${two random base36}`; n = records already in the store + the record's index in its batch.
 * The random part keeps two writers in the same instant (two items, same n) from sharing an id.
 */
export function newId(kind: LkRecord["kind"], now: Date, n: number): string {
  const random = Math.floor(Math.random() * 36 ** 2).toString(36).padStart(2, "0");
  return `${kind[0]}-${now.getTime().toString(36)}-${n}-${random}`;
}

/** A record as written before it is stamped: no id, time or links yet; `by` only when not the batch's. */
export type Draft<R extends LkRecord> = R extends LkRecord ? Unsaid<Omit<R, "id" | "at" | "by" | "links">> & { links?: string[]; by?: Writer } : never;
/**
 * The one place records are stamped and appended: one batch, its ids numbered from the store as it is now, one time.
 * `make` gets the new ids first, for records that name each other. Each record is by `by`, unless its draft names one.
 * A record the reader would refuse is never written: the batch is refused, saying why.
 */
export async function append<R extends LkRecord>(ports: Pick<Ports, "store" | "now" | "actor">, to: string, kinds: R["kind"][],
  make: (ids: string[]) => Draft<R>[], by: Writer = ports.actor): Promise<R[]> {
  const { records, skipped } = await ports.store.read(to);
  const now = ports.now();
  const ids = kinds.map((k, i) => newId(k, now, records.length + skipped + i));
  const out = make(ids).map((d, i) => ({ ...d, links: d.links ?? [], id: ids[i]!, at: now.toISOString(), by: d.by ?? by }) as unknown as R);
  for (const r of out) { const why = unreadable(r); if (why) throw new Error(`loopkit cannot record this ${r.kind}: ${why}`); }
  await ports.store.append(to, out);
  return out;
}
