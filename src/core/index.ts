import { brief } from "./brief";
import { briefScreen, iterationsScreen, outcomeScreen, pathScreen, plain, reportScreen, statusFacts, traceScreen, type StatusFacts, type Screen } from "./screen";
import { pathed, paths, resolve } from "./paths";
import { report, type ReportFormat } from "./report";
import { view } from "./view";
import { refusal, trace, type State } from "./derive";
import { doctor, type Doctor } from "./connectors";
import { forOrchestrator, type Delivery } from "./deliver";
import type { Fired } from "./module";
import { evidenceOps } from "./modules/evidence";
import { graphOps } from "./modules/graph";
import { outcomeOps } from "./modules/outcome";
import { answering } from "./modules/person-review";
import { stateOf } from "./now";
import type { Change } from "./outcome";
import { chainOpen, type Page, type PageCounts } from "./page";
import { gateFailures, pagesOps } from "./modules/pages";
import type { Focus, Ports } from "./ports";
import type { Close, Decision, Evidence, Iteration, Judgement, LkRecord, Outcome, Report } from "./records";
import { fire } from "./runner";
import { notAPath } from "./words";
import { asData } from "./said";

export type Loopkit = {
  // every method but newItem, focus and at acts on the focused work item; with none focused it throws "no work item".
  // Everything shown to a person speaks in paths (paths.ts); records and state() keep stored ids. Every input that names
  // a record takes either.
  // also opens the root iteration and focuses both; parent: the session it reports to (a NAME)
  newItem(ask: string, lines: string[], id?: string, parent?: string, session?: string): Promise<Outcome>;
  outcome(): Promise<Outcome>;                                            // the current version
  approve(version?: string): Promise<Outcome>;   // person only; version must be the current outcome id, the one the person read
  changeOutcome(change: Change, why: string, decision?: string): Promise<Outcome>;
  decide(about: string, what: string, why: string): Promise<Decision>;   // about "parent": what is the new parent, a NAME
  // A report to the parent (blocker, decision, finish, live, signal), through the host's transport, recorded delivered or not. `to`,
  // when given, must be the parent; a finish, live and signal need `merged`, the change the code host calls merged.
  // A correction goes to a child, feedback to anyone (`to`), an ack to the sender of the report it `answers`.
  send(what: string, text: string, opts?: { to?: string; merged?: string; answers?: string; none?: boolean }): Promise<Report & { unpaged?: string }>;
  // none (a live or a signal only): the text is the reason the merge never went live, or has no signal to read; it counts for the step's close.
  // A session's page (default: the focused work item's session), built and kept in the pages folder, then checked;
  // `published`: the link its copy was just published at.
  page(opts?: { session?: string; published?: string }): Promise<{ page: Page; failures: string[] }>;
  // why the page is not whole, not current or does not render; none when it is. `html`: a saved copy's file, read in place of the session's own HTML.
  pageCheck(session?: string, html?: string): Promise<string[]>;
  pageNotes(session?: string, html?: string): Promise<string[]>;   // what that check passed over without failing (no marks, module scripts not parsed)
  // The status line's page counts for this session and its children (page.ts pageCounts); none with no pages folder wired, or none page of its own yet.
  pageCounts(): Promise<PageCounts | undefined>;
  // The page failures that would refuse a step's close (or, with `finish`, a finish) on the focused work item: none for a root item or with no pages.
  pageGate(finish: boolean): Promise<string[]>;
  focus(f?: Focus): Promise<Focus>;                                    // reads, or sets when f is given
  at(f: Focus): Loopkit;                                                  // acts on the focus with f laid over it, without moving the focus
  // parents default to the focused iteration, else the root; an alternative takes the parents of the one it replaces. Takes the focus.
  startIteration(title: string, opts?: { parents?: string[]; alternativeTo?: string }): Promise<Iteration>;
  // id defaults to the focused iteration; the focus, if on it, moves to its first parent. Closing as done first fires
  // the close on it (its checks and its review); it stays open, with the findings saying why, unless its checks are
  // clean and its review is: a person's judgement that still stands, else the model's.
  closeIteration(as: "done" | "not-used", why: string, id?: string): Promise<{ closed?: Close; findings: string[] }>;
  iterations(): Promise<{ iteration: Iteration; closed?: Close; used: boolean }[]>;   // oldest first
  addEvidence(address: string, note?: string): Promise<Evidence>;   // on the focused iteration; the note is stored in the record's why
  doctor(): Promise<Doctor>;   // each connector, module and blueprint row's health, then the focused work item's authorship coverage
  // Each check row of the blueprint whose `when` matches a changed path, judged on the whole working state. A check delivers
  // no done-when line: it gates its iteration. No work item, no config, or no row to run gives [] and writes nothing.
  check(): Promise<Judgement[]>;
  // One blueprint row by its name, asked for (the trigger `ask`), through the same call as every trigger. [] when none ran.
  run(row: string): Promise<Judgement[]>;
  // A trigger a host reports (turn-end, change, steps, or any name), on the focus: each engaged row's judgement now,
  // what goes to whom (deliver.ts), and whether any row ran now. None focused: nothing judged.
  // unread: work items whose blueprint acceptances could not be read (each with why), for the host to log.
  fire(f: Omit<Fired, "at" | "asked">): Promise<{ judged: Judgement[]; deliver: Delivery[]; ran: boolean; unread?: string[] }>;
  // The orchestrator's lines when they are carried: of the orchestrator deliveries `told` (as fire gave them, in paths),
  // the latest state per (iteration, row), from the records now (deliver.ts forOrchestrator). [] with none focused.
  orchestrate(told: Pick<Delivery, "iteration" | "row">[]): Promise<string[]>;
  // fires the turn's end; ran: whether any row ran now; deliver, what goes to whom, when anything does; none focused: {}
  turnEnd(): Promise<{ deliver?: Delivery[]; ran?: boolean; status?: StatusFacts }>;
  // What a turn of the agent cost, on the focused work item; or, with `corrects` and a `why`, the withdrawal of a usage
  // record's cost (records.ts). Nothing when it carries nothing.
  noteUsage(u: { tokens: number; costUsd: number; corrects?: string; why?: string }): Promise<void>;
  // The `review` row asked for (modules/review.ts). Nothing to review, no healthy model, a failed model or an answer not
  // as asked: unchecked.
  modelReview(): Promise<Judgement>;
  // Person only: a person's judgement of the same evidence, answering the `review` row, delivering and contradicting the lines named.
  personReview(findings: string[], delivered: string[], contradicted?: string[]): Promise<Judgement>;
  state(): Promise<State>;     // derived from the records and what the artifacts hold now; as data: record text in quotes, no mark
  // (a screen keeps its marks: it is the terminal renderer's input, which draws record text dim and quoted)
  trace(): Promise<string>;    // the ask, top down to each line's evidence
  brief(): Promise<string>;    // what a fresh agent needs to continue; none focused: "loopkit: no work item"
  // html is the page the page port draws from the view; with `to`, also written there through the artifacts port
  report(format: ReportFormat | "html", to?: string): Promise<string>;
  screen(of: "item" | "brief" | "trace" | "report" | "iterations"): Promise<Screen>;   // what the command shows a person, as data
  open(path: string): Promise<{ text: string; screen: Screen }>;   // one thing by its path or stored id: it, the path up, its parts
  shown<T>(x: T): Promise<T>;       // x with every stored id of the focused work item as its path: what a person is shown
  status(): Promise<StatusFacts>;   // the status line's facts
};

/** What the facade's parts (modules/outcome.ts, graph.ts, evidence.ts) share: the ports, the focus, the focused item, and an input read as a path or a stored id. */
export type Here = { ports: Ports; where(): Promise<Focus>; item(): Promise<string>; named(records: LkRecord[], x: string): string };

/** The facade: orchestration only. Each module's operations live with the module; checks and reviews go through the runner. */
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
  const here: Here = { ports, where, item, named };
  // A trigger fired on the focus (or `f`): through the runner's one entry.
  const fired = async (on: string, asked?: Fired["asked"], f?: Focus) => fire(ports, f ?? await where(), { on, at: ports.now(), ...(asked && { asked }) });
  // The close gate: fire the close, derive, and give why it may not close (none when it may).
  // A work item in a hierarchy (one with a parent) closes a step only while its own page is whole and current.
  const gate = async (to: string, iteration: string) => {
    await fired("close", undefined, { item: to, iteration });
    const { records, skipped } = await store.read(to);
    const page = await gateFailures(ports, to, records);
    return [...refusal(await stateOf(ports, records, skipped), records, iteration), ...chainOpen(records, iteration), ...page];
  };
  // A host's trigger on the focus, shown in paths, and the status after it when asked (it is derived: not on every
  // tool call); undefined with no work item focused.
  const hosted = async (t: Omit<Fired, "at" | "asked">, status = false) => {
    const f = await where();
    if (!f.item) return undefined;
    const r = await fire(ports, f, { ...t, at: ports.now() });
    // No row ran: nothing to show in paths; the store is read only for a status asked for.
    const unread = r.used?.unread ? { unread: r.used.unread } : {};
    if (r.unread && !status) return { judged: [], deliver: [], ran: false, ...unread };
    const { records: stored, skipped } = r.unread ? await store.read(f.item) : r;
    const map = paths(stored), records = pathed(stored, map);
    return { judged: pathed(r.judged, map), deliver: pathed(r.deliver, map), ran: r.fresh.length > 0, ...unread,
      ...(status && { status: statusFacts(await stateOf(ports, records, skipped, !!r.blind, r.used), records, f.iteration ? map.get(f.iteration) : undefined) }) };
  };
  // What a person is shown: the records with each stored id replaced by its path, the state derived from them, and the
  // focused iteration's path.
  const shownSnapshot = async () => {
    const f = await where(), { records: stored, skipped } = await store.read(await item());
    const map = paths(stored), records = pathed(stored, map);
    return { records, state: await stateOf(ports, records, skipped), focused: f.iteration ? map.get(f.iteration) : undefined };
  };

  return {
    ...outcomeOps(here),
    ...graphOps(here, gate),
    ...evidenceOps(here),
    ...pagesOps(here),
    doctor: () => doctor(ports, async () => (await where()).item),
    check: async () => (await fired("ask", { uses: "check" })).judged,
    run: async name => (await fired("ask", { row: name })).judged,
    async modelReview() {
      await item();
      const [j] = (await fired("ask", { row: "review" })).judged;
      if (!j) throw new Error("the review module did not run: there is none, it is off, or its when matches no changed path");
      return j;
    },
    async personReview(findings, delivered, contradicted = []) {
      const [j] = (await fired("ask", answering(ports.actor, (await store.read(await item())).records, { findings, delivered, contradicted }))).judged;
      if (!j) throw new Error("no review module to answer: it is off, or its when matches no changed path");
      return j;
    },
    fire: async t => (await hosted(t)) ?? { judged: [], deliver: [], ran: false },
    async orchestrate(told) {
      const f = await where();
      if (!f.item || !told.length) return [];
      const { records } = await store.read(f.item);
      return pathed(forOrchestrator(records, told.map(t => ({ ...t, iteration: named(records, t.iteration) }))), paths(records)).map(d => d.text);
    },
    async turnEnd() {
      const r = await hosted({ on: "turn-end" }, true);
      return r ? { ...(r.deliver.length && { deliver: r.deliver }), ran: r.ran, status: r.status } : {};
    },
    async state() {
      const { records, skipped } = await store.read(await item());
      return asData(await stateOf(ports, records, skipped));   // data a host reads: record text in quotes, no mark (said.ts)
    },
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
      return asData(statusFacts(state, records, focused));
    },
    at: f => createLoopkit(ports, { ...over, ...Object.fromEntries(Object.entries(f).filter(([, v]) => v !== undefined)) }),
  };
}
