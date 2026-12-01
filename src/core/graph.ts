import type { Close, Iteration, LkRecord } from "./records";

const iterations = (records: LkRecord[]) => records.filter((r): r is Iteration => r.kind === "iteration");
/**
 * The first close of each iteration. Two writers at once can both close one (the store has no conditional append);
 * the later close is ignored.
 */
const closes = (records: LkRecord[]) => {
  const first = new Map<string, Close>();
  for (const r of records) if (r.kind === "close" && !first.has(r.iteration)) first.set(r.iteration, r);
  return [...first.values()];
};

/** Every iteration not closed not-used that is the root or has at least one used parent. A parent is always stored before its parts. */
export function used(records: LkRecord[]): Set<string> {
  const notUsed = new Set(closes(records).filter(c => c.as === "not-used").map(c => c.iteration));
  const out = new Set<string>();
  for (const it of iterations(records))
    if (!notUsed.has(it.id) && (!it.parents.length || it.parents.some(p => out.has(p)))) out.add(it.id);
  return out;
}

/** Every iteration, oldest first, with its close if it has one and whether it is used. */
export function listed(records: LkRecord[]): { iteration: Iteration; closed?: Close; used: boolean }[] {
  const u = used(records), cs = closes(records);
  return iterations(records).map(iteration => {
    const closed = cs.find(c => c.iteration === iteration.id);
    return { iteration, ...(closed && { closed }), used: u.has(iteration.id) };
  });
}

/**
 * The parents of a new iteration: the given ones, else an alternative's parents, else the focused iteration, else the root.
 * Each must be an open iteration of this work item.
 */
export function parentsFor(records: LkRecord[], opts: { parents?: string[]; alternativeTo?: string }, focused?: string): string[] {
  const its = iterations(records), closed = new Set(closes(records).map(c => c.iteration));
  const find = (id: string) => {
    const it = its.find(i => i.id === id);
    if (!it) throw new Error(`no iteration ${id}`);
    return it;
  };
  if (opts.parents?.length && opts.alternativeTo) throw new Error("give parents or an alternative, not both");
  let parents: string[];
  if (opts.alternativeTo) {
    parents = find(opts.alternativeTo).parents;
    if (!parents.length) throw new Error("the root has no alternative");
  } else parents = opts.parents?.length ? [...new Set(opts.parents)]
    : [its.some(i => i.id === focused) ? focused! : its.find(i => !i.parents.length)!.id];
  for (const p of parents) {
    find(p);
    if (closed.has(p)) throw new Error(`iteration ${p} is closed; start under an open one`);
  }
  return parents;
}

/**
 * What closing `id` closes, refusing a close with no why, a second close, and a done close over open parts.
 * `chose` is the alternative kept when an alternative is closed not-used and only one of its alternatives is left.
 */
export function toClose(records: LkRecord[], as: Close["as"], why: string, id?: string): { iteration: Iteration; chose?: Iteration } {
  if (!why.trim()) throw new Error("closing needs a why");
  const its = iterations(records), cs = closes(records);
  const it = its.find(i => i.id === id);
  if (!it) throw new Error(id ? `no iteration ${id}` : "no iteration focused");
  const closed = (i: Iteration) => cs.find(c => c.iteration === i.id);
  if (closed(it)) throw new Error(`iteration ${it.id} is already closed`);
  const open = its.filter(c => c.parents.includes(it.id) && !closed(c)).map(c => c.id);
  if (as === "done" && open.length) throw new Error(`close its open parts first: ${open.join(", ")}`);
  if (as === "done") return { iteration: it };
  // The alternatives to one another, linked either way; the one kept is the only one left not closed not-used.
  const group = new Set([it.id]);
  for (let grew = true; grew;) {
    grew = false;
    for (const i of its) if (!group.has(i.id) && ((i.alternativeTo && group.has(i.alternativeTo)) || its.some(j => group.has(j.id) && j.alternativeTo === i.id))) { group.add(i.id); grew = true; }
  }
  const left = its.filter(i => i.id !== it.id && group.has(i.id) && closed(i)?.as !== "not-used");
  return { iteration: it, ...(left.length === 1 && { chose: left[0] }) };
}
