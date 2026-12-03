import type { LkRecord, Line, Outcome, Writer } from "./records";
import { again, blank, lines as linesOf, quoted, raw, type Unsaid } from "./said";
import { NEEDS_PERSON } from "./words";

// needs: per line, "person" (only a person's judgement delivers it) or "any" (clears that)
export type Change = { add?: string[]; remove?: string[]; reword?: Record<string, string>; needs?: Record<string, "person" | "any"> };
type Fields = Unsaid<Pick<Outcome, "lines" | "approved" | "links" | "why">>;

/** The ask reduced to [a-z0-9-], at most 40 characters; "item" when nothing is left. */
export function slug(text: string): string {
  return text.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+/, "").slice(0, 40).replace(/-+$/, "") || "item";
}

/** slug(ask) plus 4 base36 characters of the time, moved on while `taken` has it. */
export function itemId(ask: string, now: Date, taken: string[]): string {
  for (let t = now.getTime(); ; t++) {
    const id = `${slug(ask)}-${t.toString(36).slice(-4)}`;
    if (!taken.includes(id)) return id;
  }
}

/** The latest outcome is the current one. */
export function current(records: LkRecord[]): Outcome {
  const o = records.filter((r): r is Outcome => r.kind === "outcome").at(-1);
  if (!o) throw new Error("no outcome for this work item");
  return o;
}

/** The outcome as a person reads it before approving: the version id, the ask, every line, approval. */
export function show(o: Outcome): string {
  return [`${o.item} version ${o.id}`, ...linesOf(o.ask).map(l => blank(l) ? "" : `  ${quoted(l)}`), ...o.lines.map(l => `${l.id} ${quoted(l.text)}${l.needs ? ` (${NEEDS_PERSON})` : ""}`),
    o.approved ? "approved" : "not approved"].join("\n");
}

export function requirePerson(actor: Writer) {
  if (actor.kind !== "person") throw new Error("only a person can do this");
}

/** Lines d1..dn for a new outcome, each set by `id`. */
export function firstLines(texts: string[], id: string): Unsaid<Line>[] {
  if (!texts.length) throw new Error("a work item needs at least one done-when line");
  if (texts.some(t => !t.trim())) throw new Error("a done-when line cannot be empty");
  return texts.map((text, i) => ({ id: `d${i + 1}`, text, set: id }));
}

/**
 * The next outcome version's fields. New line ids continue past every id the item ever had. A removal, a reword, or
 * clearing a line's need of a person needs `decision` to name a recorded decision whose `about` names each such line,
 * since a tightening cannot be told from a weakening; each clears approval. Setting a need of a person is a tightening:
 * a why is enough, and the line keeps its `set`, so the judgements of its text stand.
 */
export function changed(records: LkRecord[], change: Change, why: string, id: string, decision?: string): Fields {
  const prev = current(records);
  const remove = change.remove ?? [], reword = Object.entries(change.reword ?? {}), add = change.add ?? [], needs = Object.entries(change.needs ?? {});
  if (!why.trim()) throw new Error("a change needs a why");
  if (!remove.length && !reword.length && !add.length && !needs.length) throw new Error("nothing to change");
  if ([...add, ...reword.map(([, t]) => t)].some(t => !t.trim())) throw new Error("a done-when line cannot be empty");
  for (const [l] of reword) if (remove.includes(l)) throw new Error(`${l} cannot be both removed and reworded`);
  for (const [, n] of needs) if (n !== "person" && n !== "any") throw new Error(`--needs takes person or any, not ${n}`);
  for (const l of [...remove, ...reword.map(([l]) => l), ...needs.map(([l]) => l)])
    if (!prev.lines.some(x => x.id === l)) throw new Error(`no done-when line ${l}`);
  // A need a line has already (person on a line that needs a person, any on one that does not) changes nothing.
  if (!remove.length && !reword.length && !add.length && needs.every(([l, n]) => (prev.lines.find(x => x.id === l)!.needs === "person") === (n === "person")))
    throw new Error("nothing to change");
  // Setting what a line needs tightens it; clearing it is a weakening, decided as a removal or a reword is.
  const cleared = needs.filter(([l, n]) => n === "any" && prev.lines.find(x => x.id === l)?.needs).map(([l]) => l);
  const touched = [...remove, ...reword.map(([l]) => l), ...cleared];
  const weakens = touched.length > 0;
  const d = records.find(r => r.kind === "decision" && r.id === decision);
  const unnamed = touched.filter(l => !(d?.kind === "decision" && raw(d.about).split(/[^a-z0-9]+/i).includes(l)));
  if (unnamed.length)
    throw new Error(`changing or removing a done-when line needs a recorded decision about ${unnamed.join(", ")}`);
  let n = Math.max(0, ...records.flatMap(r => r.kind === "outcome" ? r.lines.map(l => Number(l.id.slice(1))) : []));
  const words = new Map(reword), want = new Map(needs);
  const lines = again(prev.lines).filter(l => !remove.includes(l.id))
    .map(l => words.has(l.id) ? { ...l, text: words.get(l.id)!, set: id } : l)
    .map(l => { if (!want.has(l.id)) return l; const { needs: _, ...bare } = l; return want.get(l.id) === "person" ? { ...bare, needs: "person" as const } : bare; })
    .concat(add.map(text => ({ id: `d${++n}`, text, set: id })));
  return { lines, approved: weakens ? false : prev.approved, why, links: weakens ? [prev.id, decision!] : [prev.id] };
}
