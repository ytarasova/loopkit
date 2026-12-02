import { brief } from "./brief";
import { briefScreen, iterationsScreen, outcomeScreen, pathScreen, plain, reportScreen, statusFacts, traceScreen, type StatusFacts, type Screen } from "./screen";
import { pathed, paths, resolve } from "./paths";
import { report, type ReportFormat } from "./report";
import { view } from "./view";
import { refusal, trace, type State } from "./derive";
import { doctor, type Doctor } from "./connectors";
import { evidenceFor, iterationFor } from "./evidence";
import { listed, parentsFor, toClose, used } from "./graph";
import { prompt } from "./judge";
import { answering, personReview } from "./modules/person-review";
import { stateOf } from "./now";
import { changed, current, firstLines, itemId, requirePerson, show, slug, type Change } from "./outcome";
import type { Focus, Ports } from "./ports";
import { newId, type Close, type Decision, type Evidence, type Iteration, type Judgement, type LkRecord, type Outcome, type Usage } from "./records";
import { answer, fire } from "./runner";
import { notAPath } from "./words";

type Draft<R extends LkRecord> = Omit<R, "id" | "at" | "by" | "links"> & { links?: string[] };

export type Loopkit = {
  // every method but newItem, focus and at acts on the focused work item; with none focused it throws "no work item".
  // Everything shown to a person speaks in paths (paths.ts); records and state() keep stored ids. Every input that names
  // a record takes either.
  newItem(ask: string, lines: string[], id?: string): Promise<Outcome>;   // also opens the root iteration and focuses both
  outcome(): Promise<Outcome>;                                            // the current version
  approve(version?: string): Promise<Outcome>;   // person only; version must be the current outcome id, the one the person read
  changeOutcome(change: Change, why: string, decision?: string): Promise<Outcome>;
  decide(about: string, what: string, why: string): Promise<Decision>;
  focus(f?: Focus): Promise<Focus>;                                       // reads, or sets when f is given
  at(f: Focus): Loopkit;                                                  // acts on the focus with f laid over it, without moving the focus
  // parents default to the focused iteration, else the root; an alternative takes the parents of the one it replaces. Takes the focus.
  startIteration(title: string, opts?: { parents?: string[]; alternativeTo?: string }): Promise<Iteration>;
  // id defaults to the focused iteration; the focus, if on it, moves to its first parent. Closing as done first fires
  // the close on it (its checks and its review); it stays open, with the findings saying why, unless its checks are
  // clean and its review is: a person's judgement that still stands, else the model's.
  closeIteration(as: "done" | "not-used", why: string, id?: string): Promise<{ closed?: Close; findings: string[] }>;
  iterations(): Promise<{ iteration: Iteration; closed?: Close; used: boolean }[]>;   // oldest first
  addEvidence(address: string, note?: string): Promise<Evidence>;   // on the focused iteration; the note is stored in the record's why
  doctor(): Promise<Doctor>;   // each connector, module and floor row's health, then the focused work item's authorship coverage
  // Each check row of the floor whose `when` matches a changed path, judged on the whole working state. A check delivers
  // no done-when line: it gates its iteration. No work item, no config, or no row to run gives [] and writes nothing.
  check(): Promise<Judgement[]>;
  // One floor row by its name, asked for (the trigger `ask`), through the same call as every trigger. [] when none ran.
  run(row: string): Promise<Judgement[]>;
  // fires the turn's end; ran: whether any row ran now (send holds its findings, none when clean); none focused: {}
  turnEnd(): Promise<{ send?: string; ran?: boolean; status?: StatusFacts }>;
  // What a turn of the agent cost, on the focused work item; or, with `corrects` and a `why`, the withdrawal of a usage
  // record's cost (records.ts). Nothing when it carries nothing.
  noteUsage(u: { tokens: number; costUsd: number; corrects?: string; why?: string }): Promise<void>;
  // The `review` row asked for (modules/review.ts). Nothing to review, no healthy model, a failed model or an answer not
  // as asked: unchecked.
  modelReview(): Promise<Judgement>;
  // Person only: a person's judgement of the same evidence, answering the `review` row, delivering and contradicting the lines named.
  personReview(findings: string[], delivered: string[], contradicted?: string[]): Promise<Judgement>;
  state(): Promise<State>;     // derived from the records and what the artifacts hold now
  trace(): Promise<string>;    // the ask, top down to each line's evidence
  brief(): Promise<string>;    // what a fresh agent needs to continue; none focused: "loopkit: no work item"
  // html is the page the page port draws from the view; with `to`, also written there through the artifacts port
  report(format: ReportFormat | "html", to?: string): Promise<string>;
  screen(of: "item" | "brief" | "trace" | "report" | "iterations"): Promise<Screen>;   // what the command shows a person, as data
  open(path: string): Promise<{ text: string; screen: Screen }>;   // one thing by its path or stored id: it, the path up, its parts
  shown<T>(x: T): Promise<T>;       // x with every stored id of the focused work item as its path: what a person is shown
  status(): Promise<StatusFacts>;   // the status line's facts
};

export function createLoopkit(ports: Ports, over: Focus = {}): Loopkit {
  const { store } = ports;
  // An input that names a record takes its path or its stored id (paths.ts); what is not a path is passed on as given.
  const named = (records: LkRecord[], x: string) => resolve(records, x) ?? x;
  const where = async (): Promise<Focus> => {
    const f = { ...(await store.focus()), ...over };
    if (f.item && over.iteration !== undefined) f.iteration = named((await store.read(f.item)).records, over.iteration);
    return f;
  };
  const item = async () => {
    const f = (await where()).item;
    if (!f) throw new Error("no work item");
    return f;
  };
  // Stamps and appends one batch. `ids` gives the new ids first, for records that name each other.
  const append = async <R extends LkRecord>(to: string, kinds: R["kind"][], make: (ids: string[]) => Draft<R>[], by = ports.actor): Promise<R[]> => {
    const { records, skipped } = await store.read(to);
    const now = ports.now();
    const ids = kinds.map((k, i) => newId(k, now, records.length + skipped + i));
    const out = make(ids).map((d, i) => ({ ...d, links: d.links ?? [], id: ids[i]!, at: now.toISOString(), by }) as R);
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
  // A trigger fired on the focus (or `f`), the rows `only` keeps among those it engages.
  const fired = async (on: string, only?: Parameters<typeof fire>[3], f?: Focus) => fire(ports, f ?? await where(), { on, at: ports.now() }, only);

  const snapshot = async () => {
    const { records, skipped } = await store.read(await item());
    return { records, state: await stateOf(ports, records, skipped) };
  };
  // What a person is shown: the records with each stored id replaced by its path, the state derived from them, and the
  // focused iteration's path.
  const shownSnapshot = async () => {
    const f = await where(), { records: stored, skipped } = await store.read(await item());
    const map = paths(stored), records = pathed(stored, map);
    return { records, state: await stateOf(ports, records, skipped), focused: f.iteration ? map.get(f.iteration) : undefined };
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
      about = named((await store.read(to)).records, about);
      const [d] = await append<Decision>(to, ["decision"], () => [{ kind: "decision", about, what, why }]);
      return d!;
    },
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
      const [it] = await append<Iteration>(to, ["iteration"], () =>
        [{ kind: "iteration", item: to, title, parents, ...(opts.alternativeTo && { alternativeTo: opts.alternativeTo }) }]);
      await store.setFocus({ item: to, iteration: it!.id });
      return it!;
    },
    async closeIteration(as, why, id) {
      const to = await item();
      const before = (await store.read(to)).records;
      let { iteration, chose } = toClose(before, as, why, id === undefined ? (await where()).iteration : named(before, id));
      if (as === "done") {
        // The gate: fire the close, derive, and refuse unless its status is clean.
        await fired("close", undefined, { item: to, iteration: iteration.id });
        const { records, skipped } = await store.read(to);
        const findings = refusal(await stateOf(ports, records, skipped), records, iteration.id);
        if (findings.length) return { findings };
        ({ iteration, chose } = toClose(records, as, why, iteration.id));   // still open, with no open part
      }
      // The close and its decision land together; the decision links the close it belongs to.
      const close: Draft<Close> = { kind: "close", iteration: iteration.id, as, why, links: [iteration.id] };
      const [closed] = await append<Close | Decision>(to, chose ? ["close", "decision"] : ["close"], ([cid]) => chose
        ? [close, { kind: "decision", about: iteration.id, what: `chose ${chose.title}`, why, links: [chose.id, iteration.id, cid!] } satisfies Draft<Decision>]
        : [close]);
      // A second writer closing it at the same time: the first close stands; this one, and a decision linking it, are ignored.
      // ponytail: the store has no conditional append, so a check made before an append can race a second writer (a
      // part started under an iteration being closed). A compare-and-append in Store closes this.
      const now = (await store.read(to)).records;
      if (listed(now).find(i => i.iteration.id === iteration.id)!.closed!.id !== closed!.id) throw new Error(`iteration ${iteration.id} is already closed`);
      // The focus leaves the closed iteration, and any part of it that the close leaves unused, for its first parent
      // still open and used, else the first open used iteration (the root while it is open), else none.
      const f = await store.focus(), after = used(now), open = listed(now).filter(i => !i.closed && after.has(i.iteration.id)).map(i => i.iteration.id);
      if (f.item === to && f.iteration && (f.iteration === iteration.id || (used(before).has(f.iteration) && !after.has(f.iteration))))
        await store.setFocus({ item: to, iteration: iteration.parents.find(p => open.includes(p)) ?? open[0] });
      return { closed: closed as Close, findings: [] };
    },
    iterations: async () => listed((await store.read(await item())).records),
    async addEvidence(address, note) {
      const to = await item();
      const { records } = await store.read(to);
      const on = iterationFor(records, (await where()).iteration);
      const draft = evidenceFor(on, address, await ports.artifacts.capture(address), note);
      const [e] = await append<Evidence>(to, ["evidence"], () => [draft]);
      return e!;
    },
    doctor: () => doctor(ports, async () => (await where()).item),
    check: async () => (await fired("ask", r => r.uses === "check")).judged,
    run: async name => (await fired("ask", r => r.name === name)).judged,
    async modelReview() {
      await item();
      const [j] = (await fired("ask", r => r.name === "review")).judged;
      if (!j) throw new Error("the review row did not run: it is off, or its when matches no changed path");
      return j;
    },
    async personReview(findings, delivered, contradicted = []) {
      const f = await where(), row = answering(ports.actor, (await store.read(await item())).records, { findings, delivered, contradicted });
      return answer(ports, f, row, personReview);
    },
    async turnEnd() {
      const f = await where();
      if (!f.item) return {};
      // A judgement that stood from an earlier run was sent then; only new ones are sent.
      const { fresh, records: stored, skipped, blind } = await fired("turn-end", undefined, f);
      const map = paths(stored), records = pathed(stored, map), send = prompt(pathed(fresh, map));
      const s = await stateOf(ports, records, skipped, !!blind);
      return { ...(send !== undefined && { send }), ran: fresh.length > 0, status: statusFacts(s, records, f.iteration ? map.get(f.iteration) : undefined) };
    },
    async noteUsage(u) {
      const to = await item();
      if (u.corrects !== undefined && !u.why?.trim()) throw new Error("a usage record that corrects another needs a why");
      if (!(u.tokens > 0) && !(u.costUsd > 0) && u.corrects === undefined) return;
      const corrects = u.corrects === undefined ? {} : { corrects: named((await store.read(to)).records, u.corrects) };
      await append<Usage>(to, ["usage"], () => [{ kind: "usage", item: to, ...u, ...corrects }]);
    },
    state: async () => (await snapshot()).state,
    async trace() {
      const { records, state } = await shownSnapshot();
      return trace(state, records);
    },
    async brief() {
      const f = await where();
      if (!f.item) return "loopkit: no work item";
      const { records, state, focused } = await shownSnapshot();
      return brief(state, records, focused);
    },
    async report(format, to) {
      const { records, state } = await shownSnapshot();
      if (format === "html" && !ports.page) throw new Error("report --html: no page renderer is wired here");
      const text = format === "html" ? ports.page!(view(state, records)) : report(state, records, format);
      if (to !== undefined) await ports.artifacts.write(to, text);
      return text;
    },
    async screen(of) {
      const { records, state, focused } = await shownSnapshot();
      const v = of === "item" ? outcomeScreen(state.outcome, state) : of === "brief" ? briefScreen(state, records, focused)
        : of === "trace" ? traceScreen(state, records) : of === "report" ? reportScreen(state, records, focused) : iterationsScreen(state);
      return { ...v, status: statusFacts(state, records, focused) };
    },
    async open(path) {
      const { records: stored } = await store.read(await item());
      const id = resolve(stored, path);
      if (id === undefined) throw new Error(notAPath(path));
      const { records, state, focused } = await shownSnapshot();
      const screen = pathScreen(state, records, paths(stored).get(id) ?? id);
      return { text: plain(screen), screen: { ...screen, status: statusFacts(state, records, focused) } };
    },
    async shown(x) {
      const f = await where();
      return f.item ? pathed(x, paths((await store.read(f.item)).records)) : x;
    },
    async status() {
      const { records, state, focused } = await shownSnapshot();
      return statusFacts(state, records, focused);
    },
    at: f => createLoopkit(ports, { ...over, ...Object.fromEntries(Object.entries(f).filter(([, v]) => v !== undefined)) }),
  };
}
