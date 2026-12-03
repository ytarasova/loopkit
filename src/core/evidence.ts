import { used } from "./graph";
import type { Captured } from "./ports";
import type { Evidence, LkRecord } from "./records";
import { heard, raw, type Said, type Unsaid } from "./said";

/** The iteration evidence goes on: `id`, which must be an iteration of these records. */
export function iterationFor(records: LkRecord[], id: string | undefined): string {
  if (!id) throw new Error("no iteration focused");
  if (!records.some(r => r.kind === "iteration" && r.id === id)) throw new Error(`no iteration ${id}`);
  return id;
}

/**
 * The evidence record for what the adapter captured at `address`, refused when nothing is there. The address stored is
 * the adapter's resolved one when it gives one. The note goes in `why`; what, version and provenance are the adapter's.
 */
export function evidenceFor(iteration: string, address: string, c: Captured | null, note?: string): Unsaid<Omit<Evidence, "id" | "at" | "by" | "links">> {
  if (!c) throw new Error(`nothing at ${address}`);
  return { kind: "evidence", iteration, what: c.what, address: c.address ?? address, hash: c.hash,
    ...(c.version !== undefined && { version: c.version }), ...(c.provenance !== undefined && { provenance: c.provenance }),
    ...(note !== undefined && { why: note }) };
}

export type Author = "agent" | "human" | "conflict" | "none";

// A file's ranges as the source gives them; count = how many lines they cover. A line not in the
// "<file> <session>::<turn> <ranges>" shape is kept whole in file, with no session or ranges.
export type Facts = { sessions: { id: Said; tool?: Said; model?: Said }[];
  ranges: { file: Said; session: Said; ranges: Said; count: number }[]; humans: number };

const text = (x: unknown): Said => heard(typeof x === "string" ? x : JSON.stringify(x));
/** The provenance note parsed, when it is the facts shape (sessions, lines, humans); otherwise undefined. */
export function factsOf(note: Said): Facts | undefined {
  let f: { sessions?: unknown; lines?: unknown; humans?: unknown };
  try { f = JSON.parse(raw(note)); } catch { return undefined; }
  if (typeof f !== "object" || f === null || !Array.isArray(f.sessions) || !Array.isArray(f.lines) || typeof f.humans !== "number") return undefined;
  const count = (rs: string) => rs.split(",").reduce((n, r) => { const [a, b] = r.split("-").map(Number); return n + ((b ?? a!) - a! + 1 || 0); }, 0);
  return { humans: f.humans,
    // Each value is the note's text, so theirs; one that is not text is read as its JSON.
    sessions: (f.sessions as { id?: unknown; tool?: unknown; model?: unknown }[])
      .map(x => ({ id: text(x?.id ?? "?"), ...(x?.tool ? { tool: text(x.tool) } : {}), ...(x?.model ? { model: text(x.model) } : {}) })),
    ranges: (f.lines as unknown[]).map(x => {
      const l = typeof x === "string" ? x : JSON.stringify(x), m = /^(.*) (\S+)::\S+ (\S+)$/.exec(l);
      return m ? { file: heard(m[1]!), session: heard(m[2]!), ranges: heard(m[3]!), count: count(m[3]!) } : { file: heard(l), session: heard(""), ranges: heard(""), count: 0 };
    }) };
}

/**
 * Who wrote this evidence, by its source and loopkit's own records. A source saying a human wrote it counts as human
 * only when its iteration's records were made by a person and no agent; otherwise it is a conflict.
 */
export function authorOf(records: LkRecord[], e: Evidence): Author {
  const p = e.provenance;
  if (p === undefined || p === "unchecked" || !p.wrote) return "none";
  if (p.wrote === "agent") return "agent";
  const kinds = new Set(records.filter(r => r.id === e.iteration || ("iteration" in r && r.iteration === e.iteration)).map(r => r.by.kind));
  return kinds.has("person") && !kinds.has("agent") ? "human" : "conflict";
}

/** Authorship over the evidence whose source can name an author, one count per version (or address), the latest record winning. */
export function attribution(records: LkRecord[]): Record<Author, number> {
  const latest = new Map<Said, Evidence>();
  for (const r of records) if (r.kind === "evidence" && r.provenance !== undefined) latest.set(r.version ?? r.address, r);
  const counts: Record<Author, number> = { agent: 0, human: 0, conflict: 0, none: 0 };
  for (const e of latest.values()) counts[authorOf(records, e)]++;
  return counts;
}

/** The iteration and every used iteration under it. */
export function partsOf(records: LkRecord[], iteration: string): Set<string> {
  const u = used(records), under = new Set([iteration]);
  for (const r of records) if (r.kind === "iteration" && u.has(r.id) && r.parents.some(p => under.has(p))) under.add(r.id);
  return under;
}

/** The evidence a review reads: that of the iteration and of every used iteration under it, the latest record per address. */
export function evidenceUnder(records: LkRecord[], iteration: string): Evidence[] {
  const under = partsOf(records, iteration);
  const latest = new Map<Said, Evidence>();
  for (const r of records) if (r.kind === "evidence" && under.has(r.iteration)) latest.set(r.address, r);
  return [...latest.values()];
}
