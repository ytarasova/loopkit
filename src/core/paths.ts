// Paths: where a record sits in its work item, and how to open it. Records keep their stored ids; a path is derived on
// read, from the records alone. The root iteration is 1, a part is <parent>.<n>, a record on a thing is
// <thing>.<letter><n>, an outcome version o<n>, a done-when line d<n>; n counts in record order, so an existing
// record's path never changes as records are added.
import type { LkRecord } from "./records";
import { noPath } from "./words";
import { raw } from "./said";

/** A stored id: `${kind[0]}-${base36 ms}-${n}-${two random base36}` (records.ts); the first records had no random part. */
export const STORED = /\b[oiecjdur]-[a-z0-9]+-\d+(?:-[a-z0-9]{2})?\b/g;
/** A path: 1, 1.12, 1.12.e20.k1, o1, o1.k1, d7, d7.k1 (defined in records.ts, which checks references by it). */
export { PATH } from "./records";
import { PATH } from "./records";
const LETTER = { evidence: "e", judgement: "j", close: "c", decision: "k", usage: "u", report: "r" } as const;
const LINE = /^d\d+$/;

/**
 * Each record's path, by its stored id. A join is numbered under its first parent; a decision under what its `about`
 * names (a record or a done-when line), else under the root; usage under the root. A record whose parent has no path
 * has none.
 */
export function paths(records: LkRecord[]): Map<string, string> {
  const out = new Map<string, string>(), count = new Map<string, number>();
  const next = (key: string) => { const n = (count.get(key) ?? 0) + 1; count.set(key, n); return n; };
  const rootId = records.find(r => r.kind === "iteration" && !r.parents.length)?.id;
  for (const r of records) {
    if (r.kind === "outcome") { out.set(r.id, `o${next("o")}`); continue; }
    if (r.kind === "iteration" && !r.parents.length) { out.set(r.id, String(next(""))); continue; }
    const up = r.kind === "iteration" ? out.get(r.parents[0]!)
      : r.kind === "decision" ? out.get(raw(r.about)) ?? (LINE.test(raw(r.about)) ? raw(r.about) : out.get(rootId ?? ""))
      : r.kind === "usage" || r.kind === "report" ? out.get(rootId ?? "") : out.get(r.iteration);
    if (up === undefined) continue;
    const letter = r.kind === "iteration" ? "" : LETTER[r.kind];
    out.set(r.id, `${up}.${letter}${next(`${up}.${letter}`)}`);
  }
  return out;
}

/**
 * The stored id an input names: a stored id, a path, or a done-when line's id. Undefined when the input is not a path at
 * all (the caller decides: a decision may be about "blueprint"); a path that names nothing throws, naming the nearest
 * prefix that exists.
 */
export function resolve(records: LkRecord[], input: string): string | undefined {
  if (records.some(r => r.id === input)) return input;
  const map = paths(records);
  for (const [id, path] of map) if (path === input) return id;
  if (!PATH.test(input)) return undefined;
  const lines = new Set(records.flatMap(r => r.kind === "outcome" ? r.lines.map(l => l.id) : []));
  if (lines.has(input)) return input;
  const known = new Set([...map.values(), ...lines]), parts = input.split(".");
  let near: string | undefined;
  for (let n = parts.length - 1; n > 0 && !near; n--) if (known.has(parts.slice(0, n).join("."))) near = parts.slice(0, n).join(".");
  const root = records.find(r => r.kind === "iteration" && !r.parents.length);
  throw new Error(noPath(input, near, root && map.get(root.id)));
}

/** `x` (plain data) with every stored id these paths know replaced by its path, in any string value: a field or a text. */
export function pathed<T>(x: T, map: Map<string, string>): T {
  const text = JSON.stringify(x, (_, v) => typeof v === "string" ? v.replace(STORED, id => map.get(id) ?? id) : v);
  return text === undefined ? x : JSON.parse(text);
}
