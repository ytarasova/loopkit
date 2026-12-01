import { changed, current, firstLines, itemId, requirePerson, slug, type Change } from "./outcome";
import type { Focus, Ports } from "./ports";
import { newId, type Decision, type Iteration, type LkRecord, type Outcome } from "./records";

type Draft<R extends LkRecord> = Omit<R, "id" | "at" | "by" | "links"> & { links?: string[] };

export type Loopkit = {
  // every method but newItem, focus and at acts on the focused work item; with none focused it throws "no work item"
  newItem(ask: string, lines: string[], id?: string): Promise<Outcome>;   // also opens the root iteration and focuses both
  approve(): Promise<Outcome>;                                            // person only
  changeOutcome(change: Change, why: string, decision?: string): Promise<Outcome>;
  decide(about: string, what: string, why: string): Promise<Decision>;
  focus(f?: Focus): Promise<Focus>;                                       // reads, or sets when f is given
  at(f: Focus): Loopkit;                                                  // acts on the focus with f laid over it, without moving the focus
};

export function createLoopkit(ports: Ports, over: Focus = {}): Loopkit {
  const { store } = ports;
  const where = async (): Promise<Focus> => ({ ...(await store.focus()), ...over });
  const item = async () => {
    const f = (await where()).item;
    if (!f) throw new Error("no work item");
    return f;
  };
  // Stamps and appends one batch. `ids` gives the new ids first, for records that name each other.
  const append = async <R extends LkRecord>(to: string, kinds: R["kind"][], make: (ids: string[]) => Draft<R>[]): Promise<R[]> => {
    const { records, skipped } = await store.read(to);
    const now = ports.now();
    const ids = kinds.map((k, i) => newId(k, now, records.length + skipped + i));
    const out = make(ids).map((d, i) => ({ ...d, links: d.links ?? [], id: ids[i]!, at: now.toISOString(), by: ports.actor }) as R);
    await store.append(to, out);
    return out;
  };
  const outcome = async (fields: (records: LkRecord[], id: string) => Partial<Outcome>) => {
    const to = await item();
    const { records } = await store.read(to);
    const prev = current(records);
    const [o] = await append<Outcome>(to, ["outcome"], ([id]) =>
      [{ kind: "outcome", item: to, ask: prev.ask, lines: prev.lines, approved: prev.approved, ...fields(records, id!) }]);
    return o!;
  };

  return {
    async newItem(ask, lines, id) {
      if (!ask.trim()) throw new Error("a work item needs an ask");
      const taken = await store.items();
      const to = id === undefined ? itemId(ask, ports.now(), taken) : slug(id);
      if (taken.includes(to)) throw new Error(`work item ${to} already exists`);
      const [o, root] = await append<Outcome | Iteration>(to, ["outcome", "iteration"], ([oid]) => [
        { kind: "outcome", item: to, ask, lines: firstLines(lines, oid!), approved: false },
        { kind: "iteration", item: to, title: ask.slice(0, 60), parents: [] },
      ]);
      await store.setFocus({ item: to, iteration: root!.id });
      return o as Outcome;
    },
    async approve() {
      requirePerson(ports.actor);
      return outcome(records => ({ approved: true, links: [current(records).id] }));
    },
    changeOutcome: (change, why, decision) => outcome((records, id) => changed(records, change, why, id, decision)),
    async decide(about, what, why) {
      const [d] = await append<Decision>(await item(), ["decision"], () => [{ kind: "decision", about, what, why }]);
      return d!;
    },
    async focus(f) {
      if (!f) return where();
      if (f.item && !(await store.items()).includes(f.item)) throw new Error(`no work item ${f.item}`);
      await store.setFocus(f);
      return f;
    },
    at: f => createLoopkit(ports, { ...over, ...f }),
  };
}
