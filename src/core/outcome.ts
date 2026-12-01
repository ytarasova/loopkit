import type { Actor, LkRecord, Line, Outcome } from "./records";

export type Change = { add?: string[]; remove?: string[]; reword?: Record<string, string> };
type Fields = Pick<Outcome, "lines" | "approved" | "links" | "why">;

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

export function requirePerson(actor: Actor) {
  if (actor.kind !== "person") throw new Error("only a person can do this");
}

/** Lines d1..dn for a new outcome, each set by `id`. */
export function firstLines(texts: string[], id: string): Line[] {
  if (!texts.length) throw new Error("a work item needs at least one done-when line");
  if (texts.some(t => !t.trim())) throw new Error("a done-when line cannot be empty");
  return texts.map((text, i) => ({ id: `d${i + 1}`, text, set: id }));
}

/**
 * The next outcome version's fields. New line ids continue past every id the item ever had. A removal or reword needs
 * `decision` to name a recorded decision, since a tightening cannot be told from a weakening; either clears approval.
 */
export function changed(records: LkRecord[], change: Change, why: string, id: string, decision?: string): Fields {
  const prev = current(records);
  const remove = change.remove ?? [], reword = Object.entries(change.reword ?? {}), add = change.add ?? [];
  if (!why.trim()) throw new Error("a change needs a why");
  if (!remove.length && !reword.length && !add.length) throw new Error("nothing to change");
  if ([...add, ...reword.map(([, t]) => t)].some(t => !t.trim())) throw new Error("a done-when line cannot be empty");
  for (const l of [...remove, ...reword.map(([l]) => l)])
    if (!prev.lines.some(x => x.id === l)) throw new Error(`no done-when line ${l}`);
  const weakens = remove.length > 0 || reword.length > 0;
  if (weakens && !records.some(r => r.kind === "decision" && r.id === decision))
    throw new Error("changing or removing a done-when line needs a recorded decision");
  let n = Math.max(0, ...records.flatMap(r => r.kind === "outcome" ? r.lines.map(l => Number(l.id.slice(1))) : []));
  const words = new Map(reword);
  const lines = prev.lines.filter(l => !remove.includes(l.id))
    .map(l => words.has(l.id) ? { id: l.id, text: words.get(l.id)!, set: id } : l)
    .concat(add.map(text => ({ id: `d${++n}`, text, set: id })));
  return { lines, approved: weakens ? false : prev.approved, why, links: weakens ? [prev.id, decision!] : [prev.id] };
}
