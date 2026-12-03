import type { Here, Loopkit } from "../index";
import { changed, current, firstLines, itemId, requirePerson, show, slug } from "../outcome";
import { append, SCHEMA, subjectOf, USD_MAX, type Decision, type Iteration, type LkRecord, type Outcome, type Usage } from "../records";
import { acceptBlueprint, approveCommand, said, SUBJECT } from "../words";
import { listed } from "./listed";
import { again, type Unsaid } from "../said";

export const outcome = listed("outcome", "keeps the ask and its done-when lines, version by version", ["store"]);

/** The work item's own records: its ask and lines version by version, its decisions, what its turns cost. */
export function outcomeOps(h: Here): Pick<Loopkit, "newItem" | "outcome" | "approve" | "changeOutcome" | "decide" | "noteUsage"> {
  const { ports, item, named } = h, { store } = ports;
  const latest = async () => current((await store.read(await item())).records);
  const nextVersion = async (fields: (records: LkRecord[], id: string) => Partial<Unsaid<Outcome>>) => {
    const to = await item();
    const { records } = await store.read(to);
    const prev = current(records);
    const [o] = await append<Outcome>(ports, to, ["outcome"], ([id]) =>
      [{ kind: "outcome", item: to, ask: again(prev.ask), lines: again(prev.lines), approved: prev.approved, ...fields(records, id!) }]);
    return o!;
  };
  return {
    async newItem(ask, lines, id) {
      if (!ask.trim()) throw new Error("a work item needs an ask");
      const taken = await store.items();
      const to = id === undefined ? itemId(ask, ports.now(), taken) : slug(id);
      if (taken.includes(to)) throw new Error(`work item ${to} already exists`);
      const [o, root] = await append<Outcome | Iteration>(ports, to, ["outcome", "iteration"], ([oid]) => [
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
      if (version === undefined) throw new Error(`${show(o)}\nread it, then approve this version: ${said(approveCommand(o.id))}`);
      version = named((await store.read(o.item)).records, version);
      if (version !== o.id) throw new Error(`the outcome changed: the current version is ${o.id}, not ${version}; read it with loopkit item show`);
      return o.approved ? o : nextVersion(records => {
        if (current(records).id !== o.id) throw new Error(`the outcome changed while approving; read it again with loopkit item show`);
        return { approved: true, links: [o.id] };
      });
    },
    changeOutcome: (change, why, decision) =>
      nextVersion((records, id) => changed(records, change, why, id, decision === undefined ? undefined : named(records, decision))),
    async decide(about, what, why) {
      const to = await item();
      about = subjectOf(named((await store.read(to)).records, about));   // `floor`, as a person may still type it, is `blueprint`
      // Accepting a blueprint reads it by its hash now: the adapter keeps it from then on, and a hash no blueprint
      // here has (a typo) is refused rather than recorded to be passed over later.
      const hash = about === SUBJECT && what.startsWith(acceptBlueprint("")) ? what.slice(acceptBlueprint("").length) : undefined;
      if (hash !== undefined && hash !== "none" && !(await ports.artifacts.config({ hash }).catch(() => undefined)))
        throw new Error(`no blueprint here has the hash ${hash}: loopkit doctor and Needs you name the working one's`);
      const [d] = await append<Decision>(ports, to, ["decision"], () => [{ kind: "decision", about, what, why }]);
      return d!;
    },
    async noteUsage(u) {
      const to = await item();
      if (u.corrects !== undefined && !u.why?.trim()) throw new Error("a usage record that corrects another needs a why");
      if (!SCHEMA.usage.tokens!.ok(u.tokens) || !SCHEMA.usage.costUsd!.ok(u.costUsd))
        throw new Error(`a turn's tokens are a whole number from 0, and its cost is from $0 to $${USD_MAX.toLocaleString("en-US")}; a cost is taken back only by withdrawing its record (corrects, with a why)`);
      if (!(u.tokens > 0) && !(u.costUsd > 0) && u.corrects === undefined) return;
      const corrects = u.corrects === undefined ? {} : { corrects: named((await store.read(to)).records, u.corrects) };
      await append<Usage>(ports, to, ["usage"], () => [{ kind: "usage", item: to, ...u, ...corrects }]);
    },
  };
}
