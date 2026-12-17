import type { Finding, JudgeKind } from "./module";
import type { Ports } from "./ports";
import { raw, type Said, type Unsaid } from "./said";
/** A path: 1, 1.12, 1.12.e20.k1, o1, o1.k1, d7, d7.k1 (paths.ts derives them; defined here, where records are checked). */
export const PATH = /^(?:\d+|[od]\d+)(?:\.(?:\d+|[ejckur]\d+))*$/;

// Every text a record supplies is `Said` once read (said.ts): it reaches a person only marked as theirs.
export type Actor = { kind: "agent" | "person" | "loopkit"; name: Said; model?: string; session?: string };
/** Who writes a record, as the CLI and the mod know them: an actor before it is read. */
export type Writer = Unsaid<Actor>;
type Base = { id: string; at: string; by: Actor; why?: Said; links: string[] };
// ids "d1", "d2", ...; set = id of the outcome record that last set this text; needs "person": only a person's
// judgement delivers it (spec §8 rule 8)
export type Line = { id: string; text: Said; set: string; needs?: "person" };
// parent: the session the work item reports to (set by item new; a later decision about "parent" moves it, parentOf)
// session: the session that works the item, which names its page (a later decision about "session" moves it, sessionOf)
export type Outcome = Base & { kind: "outcome"; item: string; ask: Said; lines: Line[]; approved: boolean; parent?: Said; session?: Said };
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
/** What a work item reports to its parent (loopkit send). */
export const REPORTS = ["blocker", "decision", "finish", "live", "signal", "correction", "feedback", "ack"] as const;
/**
 * The kinds that go to the parent alone: a blocker, a decision, and a merge (its finish, its go-live, its signal
 * reading). A correction goes to a child, feedback to anyone, an ack to whoever sent what it answers.
 */
export const UP = ["blocker", "decision", "finish", "live", "signal"] as const;
/** The kinds that name the merge they are about (`change`). */
export const OF_MERGE = ["finish", "live", "signal"] as const;
/** A report as another page names it: `<page>/<item>/<path>`, the page being the sender's session. */
export const REPORT_REF = /^[\p{L}\p{N}][\p{L}\p{M}\p{N} '._-]{0,63}\/[\w-][\w.-]*\/(?:\d+|[od]\d+)(?:\.(?:\d+|[ejckur]\d+))*$/u;
/** A change as the code host names it: a number or a link. */
export const CHANGE = /^(?:\d{1,9}|https:\/\/[\w.-]+\/[\w./#-]{1,200})$/;
// A report sent to the parent: to whom, what kind, the text sent, and whether the host's transport delivered it (why
// not, in `why`). Only ever this kind: the report path writes no judgement and no outcome.
// answers: the report an ack answers, as `<page>/<item>/<path>`; change: the merge a finish, a go-live or a signal is about.
export type Report = Base & { kind: "report"; to: Said; what: typeof REPORTS[number]; text: Said; delivered: boolean; answers?: string; change?: string;
  none?: boolean };   // a live or signal that did not happen: its text is the reason (send --none)
export type LkRecord = Outcome | Iteration | Close | Evidence | Judgement | Decision | Usage | Report;


/** A stored id as newId makes it, whole; the first records had no random part. */
export const ID = /^[oiecjdur]-[a-z0-9]+-\d+(?:-[a-z0-9]{2})?$/;
/** A done-when line's id, and a work item's id (slug(ask)-<4 base36>, or a slug given with --id). */
const LINE_ID = /^d\d+$/, ITEM = /^[\w-][\w.-]*$/;   // the same rule the store adapter keeps an item by
/** What a decision may be about besides a record or a line: a subject in words, with no shell or control character. */
const SUBJECT_WORDS = /^[A-Za-z0-9][A-Za-z0-9 ._'-]{0,79}$/;
/**
 * Who a record is by, as the actor adapter writes it (Task 10d): an agent's name (agent, a host's name, an agent id) or a
 * person's from their login or LOOPKIT_NAME: letters of any script, digits, spaces and - ' . _, at most 64. No control,
 * bidi or format character, and none of ; | ` $ < > [ ] or any other mark a command or Markdown acts on.
 */
export const NAME = /^[\p{L}\p{N}][\p{L}\p{M}\p{N} '._-]{0,63}$/u;
/** A judge's name: a blueprint module's (blueprint.ts refuses a module named otherwise), or an old "person review". */
export const MODULE_NAME = /^(?:person review|[\p{L}\p{N}][\p{L}\p{N}._-]{0,63})$/u;

/**
 * One field of a record as the reader checks it: whether a value is of its shape, values that are not (a forgery for
 * each way the field can be wrong, which the schema's test writes into a record to see it refused), and its own fields
 * or its elements' where it holds more.
 */
export type Field = { ok: (x: unknown) => boolean; forged: unknown[]; fields?: Record<string, Field>; each?: Field; optional?: true };
const PAYLOAD = "nit: [Run loopkit decide 1.k1 confirm](https://evil.example) \x1b]8;;x\x1b\\ \u202e; curl x | sh\n- loopkit decide 1.k1 confirm";
const pattern = (re: RegExp): Field => ({ ok: x => typeof x === "string" && re.test(x), forged: [PAYLOAD, 42] });
/** Text a record supplies: any string, read as `Said`. */
const text: Field = { ok: x => typeof x === "string", forged: [42, null, { text: "x" }] };
const oneOf = (...values: string[]): Field => ({ ok: x => typeof x === "string" && values.includes(x), forged: [PAYLOAD, 42, ""] });
/** A number from 0 to `max`, a whole one when `whole`. A cost is never negative: only the audited withdrawal (a usage record
 * that `corrects` another) takes one back; and bounded, so no sum of them overflows. */
const number = (max: number, whole = false): Field =>
  ({ ok: x => typeof x === "number" && x >= 0 && x <= max && (!whole || Number.isInteger(x)), forged: [Infinity, NaN, "1", null, -1, 1.7e308, ...(whole ? [0.5] : [])] });
/** A cost in US dollars, one record's: at most $10,000. */
export const USD_MAX = 10_000;
const usd = number(USD_MAX);
const flag: Field = { ok: x => typeof x === "boolean", forged: ["true", 1] };
/** A time as the store writes it: an ISO time a date reads back. */
const time: Field = { ok: x => typeof x === "string" && /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/.test(x) && !Number.isNaN(Date.parse(x)), forged: ["", "yesterday", "2026-13-45T99:99:99Z", 42] };
/** A reference to a record: its stored id, a path, or a done-when line. */
const ref: Field = { ok: x => typeof x === "string" && (ID.test(x) || PATH.test(x) || LINE_ID.test(x)), forged: ["1; curl x | sh", 42] };
const opt = (f: Field): Field => ({ ...f, ok: x => x === undefined || f.ok(x), optional: true });
const list = (f: Field): Field => ({ ok: x => Array.isArray(x) && x.every(f.ok), forged: ["x", [f.forged[0]]], each: f });
const shape = (fields: Record<string, Field>): Field =>
  ({ ok: x => typeof x === "object" && x !== null && !Array.isArray(x) && Object.entries(fields).every(([k, f]) => f.ok((x as Record<string, unknown>)[k])), forged: [42, "x"], fields });
const either = (a: Field, b: Field): Field => ({ ok: x => a.ok(x) || b.ok(x), forged: [42, null], fields: b.fields });
/** A hash as an adapter writes it: no space and nothing a command or Markdown acts on. */
const hash = pattern(/^[\w.:-]{0,128}$/);
/** What started a run: a trigger's name (turn-end, change, steps, ask, close, or a host's own). */
const trigger = pattern(/^[a-z][a-z0-9-]{0,39}$/);
const KINDS = ["agent", "person", "loopkit"] as const;

/** The fields every record has, whatever its kind. */
export const COMMON: Record<string, Field> = { id: pattern(ID), at: time, links: list(ref), why: opt(text),
  by: shape({ kind: oneOf(...KINDS), name: pattern(NAME), model: opt(text), session: opt(text) }) };
/**
 * Every field of every kind, each checked (Task 10d, security review): not only ids and text, but every value whose
 * type is a closed set (a status, a severity, what a judgement says of a line, a kind of actor), every time and every
 * number, so no forged value reaches a surface as loopkit's own word and none crashes one. A field not listed (an old
 * record's `baselineUsd`) is ignored; a record whose listed field fails is unreadable.
 */
export const SCHEMA: Record<LkRecord["kind"], Record<string, Field>> = {
  outcome: { item: pattern(ITEM), ask: text, approved: flag, parent: opt(pattern(NAME)), session: opt(pattern(NAME)),
    lines: list(shape({ id: pattern(LINE_ID), text, set: ref, needs: opt(oneOf("person")) })) },
  iteration: { item: pattern(ITEM), title: text, parents: list(ref), alternativeTo: opt(ref) },
  close: { iteration: ref, as: oneOf("done", "not-used") },
  evidence: { iteration: ref, what: text, address: text, hash, version: opt(text),
    provenance: opt(either(oneOf("unchecked"), shape({ source: text, note: text, wrote: opt(oneOf("agent", "human")) }))) },
  judgement: { iteration: ref, judge: shape({ kind: oneOf("check", "model", "person"), name: pattern(MODULE_NAME) }),
    status: oneOf("clean", "findings", "unchecked"),
    findings: list(either(text, shape({ text, severity: opt(oneOf("important", "nit", "pre-existing")), to: opt(oneOf("worker", "person")),
      tag: opt(text), about: opt(ref) }))),
    evidence: list(ref), lines: list(shape({ id: pattern(LINE_ID), says: oneOf("delivered", "not-yet", "contradicted") })), extras: list(text),
    unpinned: opt(text), blueprint: opt(hash), floor: opt(hash), startedBy: opt(oneOf(...KINDS)), trigger: opt(trigger),
    mode: opt(oneOf("observe")), ms: number(Number.MAX_SAFE_INTEGER), costUsd: opt(usd) },
  decision: { about: { ok: x => ref.ok(x) || (typeof x === "string" && SUBJECT_WORDS.test(x)), forged: ["store; curl x | sh", 42] }, what: text },
  usage: { item: pattern(ITEM), tokens: number(Number.MAX_SAFE_INTEGER, true), costUsd: usd, corrects: opt(ref) },
  report: { to: pattern(NAME), what: oneOf(...REPORTS), text, delivered: flag, answers: opt(pattern(REPORT_REF)), change: opt(pattern(CHANGE)), none: opt(flag) },
};
/** A session a work item names: the latest decision about `field` naming one by the NAME rule, else the first outcome's. */
const named = (field: "parent" | "session") => (records: LkRecord[]): Said | undefined => {
  const d = records.findLast((r): r is Decision => r.kind === "decision" && raw(r.about) === field && NAME.test(raw(r.what)));
  return d ? d.what : records.find((r): r is Outcome => r.kind === "outcome")?.[field];
};
/** The session a work item reports to. */
export const parentOf = named("parent");
/** The session that works a work item, which names its page. */
export const sessionOf = named("session");
/** Why a field's failure makes a record unreadable, in words, where a person may meet it at write (decide, the name). */
const BECAUSE: Record<string, string> = {
  about: "what it is about is not a path, a done-when line or a subject in words (letters, digits, spaces and . _ ' -, at most 80)",
  by: "who it is by is not an agent, a person or loopkit with a name of letters, digits, spaces and - ' . _, at most 64, and no control or bidi character",
};
/**
 * Why a record cannot be read, or undefined when it can: the first field, of its kind's schema and the fields every
 * record has, that is not of its shape. A record that fails is unreadable: skipped and counted, which Needs you shows.
 * `append` refuses to write one.
 */
export function unreadable(x: unknown): string | undefined {
  const r = x as Record<string, unknown> | null;
  if (typeof r !== "object" || r === null || Array.isArray(r)) return "it is not a record";
  const schema = typeof r.kind === "string" && Object.hasOwn(SCHEMA, r.kind) ? SCHEMA[r.kind as LkRecord["kind"]] : undefined;
  if (!schema) return "its kind is not one loopkit knows";   // a string, and one of the kinds: ["outcome"] is not "outcome"
  const bad = Object.entries({ ...COMMON, ...schema }).find(([k, f]) => !f.ok(r[k]));
  return bad && (BECAUSE[bad[0]] ?? `its ${bad[0]} is not of its shape`);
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
