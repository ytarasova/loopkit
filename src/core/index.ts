import { doctorLines, needs } from "./connectors";
import { attribution, evidenceFor, iterationFor } from "./evidence";
import { listed, parentsFor, toClose } from "./graph";
import { changed, current, firstLines, itemId, requirePerson, show, slug, type Change } from "./outcome";
import type { Focus, Ports } from "./ports";
import { newId, type Close, type Decision, type Evidence, type Iteration, type LkRecord, type Outcome } from "./records";

type Draft<R extends LkRecord> = Omit<R, "id" | "at" | "by" | "links"> & { links?: string[] };

export type Loopkit = {
  // every method but newItem, focus and at acts on the focused work item; with none focused it throws "no work item"
  newItem(ask: string, lines: string[], id?: string): Promise<Outcome>;   // also opens the root iteration and focuses both
  outcome(): Promise<Outcome>;                                            // the current version
  approve(version?: string): Promise<Outcome>;   // person only; version must be the current outcome id, the one the person read
  changeOutcome(change: Change, why: string, decision?: string): Promise<Outcome>;
  decide(about: string, what: string, why: string): Promise<Decision>;
  focus(f?: Focus): Promise<Focus>;                                       // reads, or sets when f is given
  at(f: Focus): Loopkit;                                                  // acts on the focus with f laid over it, without moving the focus
  // parents default to the focused iteration, else the root; an alternative takes the parents of the one it replaces. Takes the focus.
  startIteration(title: string, opts?: { parents?: string[]; alternativeTo?: string }): Promise<Iteration>;
  // id defaults to the focused iteration; the focus, if on it, moves to its first parent
  closeIteration(as: "done" | "not-used", why: string, id?: string): Promise<{ closed?: Close; findings: string[] }>;
  iterations(): Promise<{ iteration: Iteration; closed?: Close; used: boolean }[]>;   // oldest first
  addEvidence(address: string, note?: string): Promise<Evidence>;   // on the focused iteration; the note is stored in the record's why
  doctor(): Promise<string>;   // each connector and module's health, then the focused work item's authorship coverage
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
  const latest = async () => current((await store.read(await item())).records);
  const nextVersion = async (fields: (records: LkRecord[], id: string) => Partial<Outcome>) => {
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
    outcome: latest,
    async approve(version) {
      requirePerson(ports.actor);
      const o = await latest();
      if (version === undefined) throw new Error(`${show(o)}\nread it, then approve this version: loopkit item approve --version ${o.id}`);
      if (version !== o.id) throw new Error(`the outcome changed: the current version is ${o.id}, not ${version}; read it with loopkit item show`);
      return o.approved ? o : nextVersion(records => {
        if (current(records).id !== o.id) throw new Error(`the outcome changed while approving; read it again with loopkit item show`);
        return { approved: true, links: [o.id] };
      });
    },
    changeOutcome: (change, why, decision) => nextVersion((records, id) => changed(records, change, why, id, decision)),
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
    async startIteration(title, opts = {}) {
      if (!title.trim()) throw new Error("an iteration needs a title");
      const to = await item();
      const parents = parentsFor((await store.read(to)).records, opts, (await where()).iteration);
      const [it] = await append<Iteration>(to, ["iteration"], () =>
        [{ kind: "iteration", item: to, title, parents, ...(opts.alternativeTo && { alternativeTo: opts.alternativeTo }) }]);
      await store.setFocus({ item: to, iteration: it!.id });
      return it!;
    },
    async closeIteration(as, why, id) {
      const to = await item();
      const { iteration, chose } = toClose((await store.read(to)).records, as, why, id ?? (await where()).iteration);
      const close: Draft<Close> = { kind: "close", iteration: iteration.id, as, why, links: [iteration.id] };
      const [closed] = await append<Close | Decision>(to, chose ? ["close", "decision"] : ["close"], () => chose
        ? [close, { kind: "decision", about: iteration.id, what: `chose ${chose.title}`, why, links: [chose.id, iteration.id] } satisfies Draft<Decision>]
        : [close]);
      const f = await store.focus();
      if (f.item === to && f.iteration === iteration.id) await store.setFocus({ item: to, iteration: iteration.parents[0] });
      return { closed: closed as Close, findings: [] };
    },
    iterations: async () => listed((await store.read(await item())).records),
    async addEvidence(address, note) {
      const to = await item();
      const on = iterationFor((await store.read(to)).records, (await where()).iteration);
      const draft = evidenceFor(on, address, await ports.artifacts.capture(address), note);
      const [e] = await append<Evidence>(to, ["evidence"], () => [draft]);
      return e!;
    },
    async doctor() {
      const { lines, once } = await doctorLines(ports.connectors);
      const authorship = async () => {
        const f = await where();
        if (!f.item) return "authorship: no work item";
        const why = await needs(once, ["provenance"]);
        const c = attribution((await store.read(f.item)).records);
        return why ? `authorship: unchecked: ${why}` : `authorship: agent ${c.agent}, human ${c.human}, conflict ${c.conflict}, none ${c.none}`;
      };
      return [...lines, await authorship().catch((e: Error) => `authorship: unchecked: ${e.message}`)].join("\n");
    },
    at: f => createLoopkit(ports, { ...over, ...Object.fromEntries(Object.entries(f).filter(([, v]) => v !== undefined)) }),
  };
}
