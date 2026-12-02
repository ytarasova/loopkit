import { used } from "./graph";
import type { Captured } from "./ports";
import type { Evidence, LkRecord } from "./records";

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
export function evidenceFor(iteration: string, address: string, c: Captured | null, note?: string): Omit<Evidence, "id" | "at" | "by" | "links"> {
  if (!c) throw new Error(`nothing at ${address}`);
  return { kind: "evidence", iteration, what: c.what, address: c.address ?? address, hash: c.hash,
    ...(c.version !== undefined && { version: c.version }), ...(c.provenance !== undefined && { provenance: c.provenance }),
    ...(note !== undefined && { why: note }) };
}

export type Author = "agent" | "human" | "conflict" | "none";

// A file's ranges as the source gives them; count = how many lines they cover. A line not in the
// "<file> <session>::<turn> <ranges>" shape is kept whole in file, with no session or ranges.
export type Facts = { sessions: { id: string; tool?: string; model?: string }[];
  ranges: { file: string; session: string; ranges: string; count: number }[]; humans: number };

/** The provenance note parsed, when it is the facts shape (sessions, lines, humans); otherwise undefined. */
export function factsOf(note: string): Facts | undefined {
  let f: { sessions?: unknown; lines?: unknown; humans?: unknown };
  try { f = JSON.parse(note); } catch { return undefined; }
  if (typeof f !== "object" || f === null || !Array.isArray(f.sessions) || !Array.isArray(f.lines) || typeof f.humans !== "number") return undefined;
  const count = (rs: string) => rs.split(",").reduce((n, r) => { const [a, b] = r.split("-").map(Number); return n + ((b ?? a!) - a! + 1 || 0); }, 0);
  return { humans: f.humans,
    sessions: (f.sessions as { id?: string; tool?: string; model?: string }[])
      .map(x => ({ id: x.id ?? "?", ...(x.tool && { tool: x.tool }), ...(x.model && { model: x.model }) })),
    ranges: (f.lines as string[]).map(l => {
      const m = /^(.*) (\S+)::\S+ (\S+)$/.exec(l);
      return m ? { file: m[1]!, session: m[2]!, ranges: m[3]!, count: count(m[3]!) } : { file: l, session: "", ranges: "", count: 0 };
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
  const latest = new Map<string, Evidence>();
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
  const latest = new Map<string, Evidence>();
  for (const r of records) if (r.kind === "evidence" && under.has(r.iteration)) latest.set(r.address, r);
  return [...latest.values()];
}
