import { brief } from "./brief";
import { briefScreen, iterationsScreen, outcomeScreen, pathScreen, plain, reportScreen, statusFacts, traceScreen, type StatusFacts, type Screen } from "./screen";
import { pathed, paths, resolve } from "./paths";
import { report, type ReportFormat } from "./report";
import { view } from "./view";
import { derive, trace, type State } from "./derive";
import { doctorRows, MODULES, needs, once, type Doctor } from "./connectors";
import { attribution, evidenceFor, evidenceUnder, iterationFor, partsOf } from "./evidence";
import { listed, parentsFor, toClose, used } from "./graph";
import { capped, matches, parseConfig, prompt, readReview, REVIEW_CHARS, reviewPrompt, same, TIMEOUT_MS, verdict } from "./judge";
import { changed, current, firstLines, itemId, requirePerson, show, slug, type Change } from "./outcome";
import type { Focus, Ports } from "./ports";
import { newId, type Actor, type Close, type Decision, type Evidence, type Iteration, type Judgement, type LkRecord, type Outcome, type Usage } from "./records";
import { judgeName, LINE, VERIFIED } from "./words";

type Draft<R extends LkRecord> = Omit<R, "id" | "at" | "by" | "links"> & { links?: string[] };
// Check and model judgements are recorded by loopkit, from what the judge returned.
const LOOPKIT: Actor = { kind: "loopkit", name: "loopkit" };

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
  // id defaults to the focused iteration; the focus, if on it, moves to its first parent. Closing as done first runs
  // check() and modelReview() on it; it stays open, with the findings saying why, unless its checks are clean and
  // its review is: a person's judgement that still stands, else the model's.
  closeIteration(as: "done" | "not-used", why: string, id?: string): Promise<{ closed?: Close; findings: string[] }>;
  iterations(): Promise<{ iteration: Iteration; closed?: Close; used: boolean }[]>;   // oldest first
  addEvidence(address: string, note?: string): Promise<Evidence>;   // on the focused iteration; the note is stored in the record's why
  doctor(): Promise<Doctor>;   // each connector and module's health, then the focused work item's authorship coverage
  // Each floor row whose `when` matches a changed path, judged on the whole working state. A check delivers no
  // done-when line: it gates its iteration. No work item, no config, or no row to run gives [] and writes nothing.
  check(): Promise<Judgement[]>;
  // runs check(); ran: whether any check ran now (send holds its findings, none when clean); none focused: {}
  turnEnd(): Promise<{ send?: string; ran?: boolean; status?: StatusFacts }>;
  // What a turn of the agent cost, on the focused work item; or, with `corrects` and a `why`, the withdrawal of a usage
  // record's cost (records.ts). Nothing when it carries nothing.
  noteUsage(u: { tokens: number; costUsd: number; corrects?: string; why?: string }): Promise<void>;
  // The model's review of the evidence of the iteration and of every used iteration under it, judged against the ask
  // and the done-when lines. Nothing to review, no healthy model, a failed model or an answer not as asked: unchecked.
  modelReview(): Promise<Judgement>;
  // Person only: a person's judgement of the same evidence, delivering and contradicting the lines named.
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

  // The whole working state now, and the iteration's evidence record of it at that hash, if one is already written.
  const wholeState = async (records: LkRecord[], on: string) => {
    const whole = await ports.artifacts.whole();
    const seen = records.find((r): r is Evidence => r.kind === "evidence" && r.iteration === on
      && r.what === "tree" && r.address === whole.address && r.hash === whole.hash);
    return { whole, seen };
  };

  // One run of the floor's checks: the judgements it gives, those of them newly written, and the records after it.
  type Run = { judged: Judgement[]; fresh: Judgement[]; records: LkRecord[]; skipped: number; blind?: boolean };
  const run = async (): Promise<Run> => {
    const to = (await where()).item;
    if (!to) return { judged: [], fresh: [], records: [], skipped: 0 };   // no work item: nothing to judge
    const { records, skipped } = await store.read(to);
    const on = iterationFor(records, (await where()).iteration);
    const none: Run = { judged: [], fresh: [], records, skipped };
    // A judgement on the floor itself, when no row can be told apart: a need unmet or the config unreadable. When the
    // iteration's latest check judgement already says the same, that one stands and nothing new is written.
    const floor = async (finding: string, hash?: string): Promise<Run> => {
      const findings = capped([finding]);
      const last = records.findLast((r): r is Judgement => r.kind === "judgement" && r.iteration === on && r.judge.kind === "check");
      if (last?.judge.name === "floor" && last.status === "unchecked" && same(last.findings, findings)) return { ...none, judged: [last] };
      const out = await append<Judgement>(to, ["judgement"], () => [{ kind: "judgement", iteration: on, judge: { kind: "check", name: "floor" },
        status: "unchecked", findings, evidence: [], lines: [], extras: [], ...(hash !== undefined && { floor: hash }),
        startedBy: ports.actor.kind, ms: 0 }], LOOPKIT);
      return { ...none, judged: out, fresh: out, records: [...records, ...out] };
    };
    // Each connector is checked once per run. The config is read through vcs, so vcs is settled first; with it
    // unmet, whether there is a config cannot be known. The other needs, but the row's own tool, come before any row.
    const connectors = once(ports.connectors);
    const vcs = await needs(connectors, ["vcs"]);
    if (vcs) return { ...await floor(`cannot check: ${vcs}`), blind: true };
    const config = await ports.artifacts.config();
    if (!config) return none;
    const unmet = await needs(connectors, MODULES.check!.filter(k => k !== "tool" && k !== "vcs"));
    if (unmet) return floor(`cannot check: ${unmet}`, config.hash);
    const parsed = parseConfig(config.text);
    if (parsed.unreadable !== undefined) return floor(`config unreadable: ${parsed.unreadable}`, config.hash);
    const changed = await ports.artifacts.changed();
    const rows = parsed.checks.filter(r => r.when.some(p => changed.some(c => matches(p, c))));
    if (!rows.length) return none;
    const { whole, seen } = await wholeState(records, on);
    // A row already judged on this same working state under this same floor stands: it is not run again and nothing
    // is written. An unchecked one runs again, since a tool installed or a timeout passed since can change it.
    const standing: Judgement[] = [], toRun: typeof rows = [];
    for (const row of rows) {
      const last = seen && records.findLast((r): r is Judgement => r.kind === "judgement" && r.iteration === on
        && r.judge.kind === "check" && r.judge.name === row.name);
      if (last && last.evidence.includes(seen.id) && last.floor === config.hash && last.status !== "unchecked") standing.push(last);
      else toRun.push(row);
    }
    if (!toRun.length) return { ...none, judged: standing };
    const judged: Omit<Draft<Judgement>, "evidence">[] = [];
    for (const row of toRun) {
      const start = ports.now().getTime();
      const read = ports.readers[row.tool];
      // The tool connector is the one named as the row's tool.
      const why = read ? await needs(connectors.filter(c => c.kind === "tool" && c.name === row.tool), ["tool"]) : undefined;
      let v: Pick<Judgement, "status" | "findings">;
      if (!read) v = { status: "unchecked", findings: [`${row.name}: no reader for the tool ${row.tool}`] };
      else if (why) v = { status: "unchecked", findings: [`${row.name}: ${why}`] };
      else {
        try {
          v = verdict(row, await ports.proc.run(row.run, { timeoutMs: row.timeoutMs ?? TIMEOUT_MS }), read);
        } catch (e) {
          v = { status: "unchecked", findings: [`${row.name}: ${(e as Error).message}`] };
        }
      }
      judged.push({ kind: "judgement", iteration: on, judge: { kind: "check", name: row.name }, status: v.status, findings: capped(v.findings),
        lines: [], extras: [], ...(whole.unpinned !== undefined && { unpinned: whole.unpinned }), floor: config.hash,
        startedBy: ports.actor.kind, ms: ports.now().getTime() - start });
    }
    const kinds = [...(seen ? [] : ["evidence" as const]), ...toRun.map(() => "judgement" as const)];
    const out = await append<Evidence | Judgement>(to, kinds, ids => {
      const evidence = seen?.id ?? ids[0]!;
      const js = judged.map(j => ({ ...j, evidence: [evidence], links: [evidence] }));
      return seen ? js : [{ kind: "evidence", iteration: on, what: "tree", address: whole.address, hash: whole.hash }, ...js];
    }, LOOPKIT);
    const fresh = out.filter((r): r is Judgement => r.kind === "judgement");
    return { ...none, judged: [...standing, ...fresh], fresh, records: [...records, ...out] };
  };

  // The iteration acted on, the records, and the evidence a review of it reads.
  const reviewing = async () => {
    const to = await item();
    const { records } = await store.read(to);
    const on = iterationFor(records, (await where()).iteration);
    return { to, records, on, evidence: evidenceUnder(records, on) };
  };
  // The state of these records now: each evidence a judgement of an open iteration names is hashed again, once per
  // address; evidence at a fixed version does not move and is not. A hash that cannot be taken is gone. With the vcs
  // need unmet (`blind`, else asked here) nothing is read: no hash is current, and the floor, unreadable, is taken
  // as the one last checked rather than claimed changed.
  const stateOf = async (records: LkRecord[], skipped: number, blind?: boolean): Promise<State> => {
    if (blind ?? !!(await needs(ports.connectors, ["vcs"]))) {
      const floor = records.findLast((r): r is Judgement => r.kind === "judgement" && r.judge.kind === "check" && r.floor !== undefined)?.floor;
      return derive(records, { hashes: new Map(), ...(floor !== undefined && { floor }), skipped, at: ports.now() });
    }
    const open = new Set(listed(records).filter(i => !i.closed).map(i => i.iteration.id));
    const named = new Set(records.flatMap(r => r.kind === "judgement" && open.has(r.iteration) ? r.evidence : []));
    const byAddress = new Map<string, Promise<string | null>>(), hashes = new Map<string, string | null>();
    for (const r of records) if (r.kind === "evidence" && named.has(r.id) && r.version === undefined) {
      if (!byAddress.has(r.address)) byAddress.set(r.address, ports.artifacts.hash(r.address).catch(() => null));
      hashes.set(r.id, await byAddress.get(r.address)!);
    }
    const config = await ports.artifacts.config().catch(() => null), floor = config?.hash;
    const bound = parseConfig(config?.text ?? null).turnCostBoundUsd;
    return derive(records, { hashes, ...(floor !== undefined && { floor }), ...(bound !== undefined && { turnCostBoundUsd: bound }), skipped, at: ports.now() });
  };
  const snapshot = async () => {
    const { records, skipped } = await store.read(await item());
    return { records, state: await stateOf(records, skipped) };
  };
  // What a person is shown: the records with each stored id replaced by its path, the state derived from them, and the
  // focused iteration's path.
  const shownSnapshot = async () => {
    const f = await where(), { records: stored, skipped } = await store.read(await item());
    const map = paths(stored), records = pathed(stored, map);
    return { records, state: await stateOf(records, skipped), focused: f.iteration ? map.get(f.iteration) : undefined };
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
        const here = createLoopkit(ports, { item: to, iteration: iteration.id });
        await here.check();
        await here.modelReview();
        const { records, skipped } = await store.read(to);
        // It closes when its derived status is clean: its own counted judgements (a person's that stands over the
        // model's), its parts, and the join judged after they closed.
        const s = await stateOf(records, skipped), it = s.iterations.find(i => i.iteration.id === iteration.id)!;
        // The root closes done only with every line delivered: once closed it is not judged again, so a line left
        // short could never be delivered.
        const short = iteration.parents.length ? [] : s.lines.filter(l => l.status !== "delivered").map(l => `${l.line.id}: ${LINE[l.status].word}`);
        if (it.status !== "clean" || short.length) {
          const counted = records.filter((r): r is Judgement => r.kind === "judgement" && it.judgements.includes(r.id));
          const findings = counted.filter(j => j.status !== "clean").flatMap(j => j.findings.map(f => `${judgeName(j)} (${VERIFIED[j.status].word}): ${f}`));
          if (it.own === "stale") findings.push("stale: evidence judged here has changed since it was added; add it again");
          for (const c of s.iterations.filter(c => it.children.includes(c.iteration.id) && c.status !== "clean"))
            findings.push(`part ${c.iteration.id} ${c.iteration.title}: ${VERIFIED[c.status].word}`);
          if (it.status !== "clean" && !findings.length) findings.push(`the iteration is ${VERIFIED[it.status].word}`);
          return { findings: [...findings, ...short] };
        }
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
    async doctor() {
      const { connectors, modules, once } = await doctorRows(ports.connectors);
      const authorship = async () => {
        const f = await where();
        if (!f.item) return "authorship: no work item";
        const why = await needs(once, ["provenance"]);
        const c = attribution((await store.read(f.item)).records);
        return why ? `authorship: unchecked: ${why}` : `authorship: agent ${c.agent}, human ${c.human}, conflict ${c.conflict}, none ${c.none}`;
      };
      return { connectors, modules, authorship: await authorship().catch((e: Error) => `authorship: unchecked: ${e.message}`) };
    },
    check: async () => (await run()).judged,
    async modelReview() {
      const { to, records, on } = await reviewing();
      const o = current(records), start = ports.now().getTime();
      // The whole working state is left out: the parts' own evidence is what is judged. Evidence at a fixed version
      // comes first, then the rest, newest first in each, until the shared budget is spent.
      const pos = new Map(records.map((r, i) => [r.id, i]));
      const evidence = evidenceUnder(records, on).filter(e => e.what !== "tree")
        .sort((a, b) => Number(b.version !== undefined) - Number(a.version !== undefined) || pos.get(b.id)! - pos.get(a.id)!);
      const sent: string[] = [];
      const unchecked = (f: string) => ({ status: "unchecked" as const, findings: capped([f]), lines: [], extras: [] });
      let v: Pick<Judgement, "status" | "findings" | "lines" | "extras">, costUsd: number | undefined;
      const unmet = evidence.length ? await needs(ports.connectors, MODULES.review!) : undefined;
      if (!evidence.length) v = unchecked("nothing to review");
      else if (unmet) v = unchecked(`cannot review: ${unmet}`);
      else {
        try {
          const texts: { e: Evidence; text: string }[] = [];
          let left = REVIEW_CHARS;
          for (const e of evidence) {
            if (left <= 0) { texts.push({ e, text: `(not sent: the evidence budget of ${REVIEW_CHARS} characters is spent)` }); continue; }
            const text = await ports.artifacts.read(e.address, left).catch((x: Error) => `(cannot be read: ${x.message})`);
            texts.push({ e, text });
            sent.push(e.id);
            left -= text.length;
          }
          const title = records.find((r): r is Iteration => r.kind === "iteration" && r.id === on)!.title;
          const parts = partsOf(records, on);
          const decisions = records.filter((r): r is Decision => r.kind === "decision" && [r.about, ...r.links].some(x => parts.has(x)));
          const a = await ports.model.ask(reviewPrompt(o, title, decisions, texts));
          costUsd = a.costUsd;
          v = readReview(a.text, o);
        } catch (e) {
          v = unchecked((e as Error).message);
        }
      }
      const whole = await ports.artifacts.whole();
      const [j] = await append<Judgement>(to, ["judgement"], () => [{ kind: "judgement", iteration: on, judge: { kind: "model", name: "review" },
        ...v, evidence: sent, links: sent, ...(whole.unpinned !== undefined && { unpinned: whole.unpinned }),
        ms: ports.now().getTime() - start, ...(costUsd !== undefined && { costUsd }) }], LOOPKIT);
      return j!;
    },
    async personReview(findings, delivered, contradicted = []) {
      requirePerson(ports.actor);
      const { to, records, on, evidence } = await reviewing();
      const o = current(records);
      for (const l of [...delivered, ...contradicted]) if (!o.lines.some(x => x.id === l)) throw new Error(`no done-when line ${l}`);
      const both = delivered.find(l => contradicted.includes(l));
      if (both) throw new Error(`${both} cannot be both delivered and contradicted`);
      const found = capped([...findings.filter(f => f.trim()), ...contradicted.map(l => `${l} contradicted`)]);
      // The person saw the working state as it is now: recorded as the check records it, so a check on the same
      // state reuses that record and the judgement keeps standing.
      const { whole, seen } = await wholeState(records, on);
      const out = await append<Evidence | Judgement>(to, seen ? ["judgement"] : ["evidence", "judgement"], ([first]) => {
        const ids = [...evidence.filter(e => e.what !== "tree").map(e => e.id), seen?.id ?? first!];
        const j: Draft<Judgement> = { kind: "judgement", iteration: on, judge: { kind: "person", name: "person review" },
          status: found.length ? "findings" : "clean", findings: found, evidence: ids, links: ids, extras: [],
          lines: [...delivered.map(id => ({ id, says: "delivered" as const })), ...contradicted.map(id => ({ id, says: "contradicted" as const }))],
          ...(whole.unpinned !== undefined && { unpinned: whole.unpinned }), ms: 0 };
        return seen ? [j] : [{ kind: "evidence", iteration: on, what: "tree", address: whole.address, hash: whole.hash }, j];
      });
      return out.at(-1) as Judgement;
    },
    async turnEnd() {
      const f = await where();
      if (!f.item) return {};
      // A judgement that stood from an earlier run was sent then; only new ones are sent.
      const { fresh, records: stored, skipped, blind } = await run();
      const map = paths(stored), records = pathed(stored, map), send = prompt(pathed(fresh, map));
      const s = await stateOf(records, skipped, !!blind);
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
      if (id === undefined) throw new Error(`${path} is not a path: try 1, 1.2, 1.2.e1, o1 or d1`);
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
