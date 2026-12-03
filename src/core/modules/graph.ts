import { listed as iterationsOf, parentsFor, toClose, used } from "../graph";
import type { Here, Loopkit } from "../index";
import { append, type Close, type Decision, type Draft, type Iteration } from "../records";
import { listed } from "./listed";
import { raw } from "../said";

export const graph = listed("graph", "keeps the iterations: what is part of what, what replaced what, how each closed", ["store"]);

/**
 * The iterations and the focus. A close as done first asks `gate` (the close trigger, then derive): it stays open,
 * with gate's findings saying why, unless gate finds nothing.
 */
export function graphOps({ ports, where, item, named }: Here, gate: (item: string, iteration: string) => Promise<string[]>)
  : Pick<Loopkit, "focus" | "startIteration" | "closeIteration" | "iterations"> {
  const { store } = ports;
  return {
    async focus(f) {
      if (!f) return where();
      if (f.item && !(await store.items()).includes(f.item)) throw new Error(`no work item ${f.item}`);
      const on = f.item ?? (await store.focus()).item;
      if (f.iteration !== undefined && on) f = { ...f, iteration: named((await store.read(on)).records, f.iteration) };
      await store.setFocus(f);
      return f;
    },
    async startIteration(title, opts = {}) {
      if (!title.trim()) throw new Error("an iteration needs a title");
      const to = await item();
      const records = (await store.read(to)).records;
      opts = { ...(opts.parents && { parents: opts.parents.map(p => named(records, p)) }),
        ...(opts.alternativeTo !== undefined && { alternativeTo: named(records, opts.alternativeTo) }) };
      const parents = parentsFor(records, opts, (await where()).iteration);
      const [it] = await append<Iteration>(ports, to, ["iteration"], () =>
        [{ kind: "iteration", item: to, title, parents, ...(opts.alternativeTo && { alternativeTo: opts.alternativeTo }) }]);
      await store.setFocus({ item: to, iteration: it!.id });
      return it!;
    },
    async closeIteration(as, why, id) {
      const to = await item();
      const before = (await store.read(to)).records;
      let { iteration, chose } = toClose(before, as, why, id === undefined ? (await where()).iteration : named(before, id));
      if (as === "done") {
        const findings = await gate(to, iteration.id);
        if (findings.length) return { findings };
        ({ iteration, chose } = toClose((await store.read(to)).records, as, why, iteration.id));   // still open, with no open part
      }
      // The close and its decision land together; the decision links the close it belongs to.
      const close: Draft<Close> = { kind: "close", iteration: iteration.id, as, why, links: [iteration.id] };
      const [closed] = await append<Close | Decision>(ports, to, chose ? ["close", "decision"] : ["close"], ([cid]) => chose
        ? [close, { kind: "decision", about: iteration.id, what: `chose ${raw(chose.title)}`, why, links: [chose.id, iteration.id, cid!] }]
        : [close]);
      // A second writer closing it at the same time: the first close stands; this one, and a decision linking it, are ignored.
      // ponytail: the store has no conditional append, so a check made before an append can race a second writer (a
      // part started under an iteration being closed). A compare-and-append in Store closes this.
      const now = (await store.read(to)).records;
      if (iterationsOf(now).find(i => i.iteration.id === iteration.id)!.closed!.id !== closed!.id) throw new Error(`iteration ${iteration.id} is already closed`);
      // The focus leaves the closed iteration, and any part of it that the close leaves unused, for its first parent
      // still open and used, else the first open used iteration (the root while it is open), else none.
      const f = await store.focus(), after = used(now), open = iterationsOf(now).filter(i => !i.closed && after.has(i.iteration.id)).map(i => i.iteration.id);
      if (f.item === to && f.iteration && (f.iteration === iteration.id || (used(before).has(f.iteration) && !after.has(f.iteration))))
        await store.setFocus({ item: to, iteration: iteration.parents.find(p => open.includes(p)) ?? open[0] });
      return { closed: closed as Close, findings: [] };
    },
    iterations: async () => iterationsOf((await store.read(await item())).records),
  };
}
