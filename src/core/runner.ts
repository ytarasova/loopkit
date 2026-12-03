import { boundTo, needs, once } from "./connectors";
import { deliveries, type Delivery } from "./deliver";
import { iterationFor } from "./evidence";
import { acceptancesIn, applies, CHECK_ON, activeBlueprint, BLUEPRINT_ROW, feedback, unread, used, type Blueprint, type Used } from "./blueprint";
import { CORE_FIRES } from "./host";
import { capped, MAX_FINDINGS, same, TIMEOUT_MS } from "./judge";
import { JUDGES, type Finding, type Fired, type JudgeKind, type Module, type Result, type Row, type Scope, type Seen, type Trigger } from "./module";
import type { Focus, Ports } from "./ports";
import { NO_ACCEPTED_MODEL, noKind, wouldRun } from "./words";
import { raw } from "./said";
import { alike, append, BASE, baselines, findingsOf, MODULE_NAME, rowName, blueprintOf, type Writer, type Draft, type Evidence, type Judgement, type LkRecord } from "./records";

// Judgements are recorded by loopkit, from what the module returned; a person's, in the person's name.
const LOOPKIT: Writer = { kind: "loopkit", name: "loopkit" };

export type { Delivery };
/**
 * A firing: spec §5's `{ judged, deliver }`, and what a caller needs to go on without reading the store again. judged:
 * each engaged row's judgement now, one standing from before or new; fresh: those newly written; records: the item's
 * records after it; skipped: unreadable records; blind: the blueprint could not be read (vcs unmet); unread: no row was
 * engaged, so the item's records were not read and `records` is empty (finding the blueprint in use reads the repo's records).
 */
export type Fire = { judged: Judgement[]; deliver: Delivery[]; fresh: Judgement[]; records: LkRecord[]; skipped: number; blind?: boolean; unread?: true;
  used?: Used };   // the blueprint in use, as read for this firing
// observe: a module of the working blueprint no person has accepted, run beside the blueprint in use (blueprint.ts feedback)
type Picked = { row: Row; module?: Module; refused?: string; observe?: true };

/** Whether a row's trigger answers a fired one: the same name; for `steps` with an `every`, a count that is a multiple of it. */
const answers = (t: Trigger, fired: Fired) => t.on === fired.on
  && (fired.on !== "steps" || typeof t.every !== "number" || (fired.steps !== undefined && fired.steps > 0 && fired.steps % t.every === 0));
/**
 * Whether a fired trigger engages a row: it is not off; a row judged as a person runs only when a person asks for it;
 * `ask` takes the rows asked for (all, when it names none); any other trigger, the rows whose triggers answer it.
 */
function engages({ row, module }: Picked, fired: Fired, actor: Writer): boolean {
  if (row.mode === "off" || (module?.judge === "person" && !(fired.on === "ask" && actor.kind === "person"))) return false;
  if (fired.on !== "ask") return row.on.some(t => answers(t, fired));
  const a = fired.asked;
  return (!a?.row || a.row === row.name) && (!a?.uses || a.uses === row.uses);
}

// Coalescing (spec §4): at most one run in flight per working folder and row; a host's triggers that arrive meanwhile
// collapse into one more run after it. One worker works one iteration in one working folder, so the item, the iteration
// and the row name the folder's row. ponytail: in this process only; two processes (the mod and a shell's `loopkit
// fire`) can still run one row at once; a lock in the store closes it if it bites.
const flights = new Map<string, { done: Promise<void>; queued: boolean }>();
/**
 * The row's turn to run: resolves with its release once no run of it is in flight. A host's trigger that finds one in
 * flight queues one more run, or, with one queued already, collapses into it (undefined). Asked for and the close
 * are never dropped: they wait their turn.
 */
async function turn(key: string, drops: boolean): Promise<(() => void) | undefined> {
  let queued = false;
  for (let f = flights.get(key); f; f = flights.get(key)) {
    if (drops && !queued) { if (f.queued) return undefined; f.queued = queued = true; }
    await f.done;
  }
  let release!: () => void;
  flights.set(key, { done: new Promise<void>(r => { release = r; }), queued: false });
  return () => { flights.delete(key); release(); };
}
// Debounce on `change`: a row runs once the changes have stopped for its debounceMs; each change starts the wait again.
const settling = new Map<string, number>();
/** Waits `ms` on the ports' timer; false when another change of the row came meanwhile (that one runs instead). */
async function settled(ports: Ports, key: string, ms: number): Promise<boolean> {
  const n = (settling.get(key) ?? 0) + 1, d = ports.deadline?.(ms);
  settling.set(key, n);
  if (!d) return true;
  await d.expired;
  if (settling.get(key) !== n) return false;
  settling.delete(key);
  return true;
}
/** Findings as recorded: capped (judge.ts); a finding that is only its text is stored as the text. */
const stored = (fs: Finding[]): (string | Finding)[] => capped(fs.map(f => f.text)).map((text, i) => {
  const f = i < MAX_FINDINGS ? fs[i] : undefined;
  return f && Object.keys(f).some(k => k !== "text") ? { ...f, text } : text;
});
const unchecked = (text: string): Result => ({ status: "unchecked", findings: [{ text }], evidence: [] });

/**
 * The one entry: fires a trigger on the iteration `where` names. It reads the effective blueprint, picks the rows the
 * trigger engages whose `when` matches a changed path (for `change`, a path it names), waits each row's turn
 * (debounce, coalescing), runs each by the same rules, writes what they returned in one append, and works out what
 * goes to whom (deliver.ts). It holds no policy. No work item: nothing is read or written.
 */
export async function fire(ports: Ports, where: Focus, fired: Fired): Promise<Fire> {
  if (!where.item) return { judged: [], deliver: [], fresh: [], records: [], skipped: 0 };
  const connectors = once(ports.connectors);
  // The blueprint is read through vcs, so vcs is settled first: with it unmet, no row of it can be told apart. It is the
  // blueprint in use (blueprint.ts used): the last one a person accepted, in any work item of the repo; the base's when none
  // was ever accepted.
  const vcs = await needs(connectors, ["vcs"]);
  const a = fired.asked;
  // A working blueprint's module (observe) is never one a person answers: a person's review answers the blueprint in use.
  // Refusals, one a name: a name a judgement cannot carry (records.ts MODULE_NAME) is refused under the blueprint's own, and
  // two refusals of one name are one, their reasons joined: one run of a name a firing (`turn`).
  const refusals = (f: Blueprint) => [...f.refused.reduce((m, r) => { const n = MODULE_NAME.test(r.name) ? r.name : BLUEPRINT_ROW;
    return m.set(n, m.has(n) ? `${m.get(n)}; ${r.why}` : r.why); }, new Map<string, string>())];
  const picked = (f: Blueprint, observe?: true): Picked[] => [
    ...f.rows.map((row): Picked => ({ row: a?.with ? { ...row, with: { ...row.with, ...a.with } } : row, module: ports.modules.find(m => m.name === (a?.as ?? row.uses)) })),
    ...refusals(f).map(([name, why]): Picked => ({ row: { name, uses: "check", on: CHECK_ON, mode: observe ? "observe" : "enforce" }, refused: why })),
  ].map(p => observe ? { ...p, observe } : p).filter(p => engages(p, fired, ports.actor) && !(p.observe && p.module?.judge === "person"));
  const u = vcs ? undefined : await used(ports.artifacts, acceptancesIn(ports.store), ports.styles);
  const f = u ? activeBlueprint(u.config, ports.styles) : unread(`cannot check: ${vcs}`);
  // A change cannot bend what judges it. Feedback before acceptance (§8.15): a working blueprint no person has accepted
  // runs its own modules beside, in observe. One that runs a program runs it only where a person drives this host, or
  // where the accepted blueprint runs the same program with the same settings; else it is listed as what it would run.
  const accepted = u?.from === "accepted" ? f : undefined;
  const w = u?.working && feedback(f, u.working);
  const held = (p: Picked) => p.refused === undefined && !!p.module?.needs(p.row).includes("process")
    && !accepted?.rows.some(o => o.uses === p.row.uses && JSON.stringify(o.with) === JSON.stringify(p.row.with));
  const fed = w ? picked(w, true) : [];
  const person = fed.some(held) && await ports.interactive?.().catch(() => false);   // asked only when it matters
  const rows = [...picked(f), ...fed.map((p): Picked => person || !held(p) ? p
    : { ...p, refused: wouldRun(p.row.name, [p.row.with?.run ?? []].flat().join(" ")) })];
  const changed = !rows.length || vcs ? [] : fired.on === "change" && fired.paths ? fired.paths : await ports.artifacts.changed();
  // Each row waits its turn before the records are read, so it compares with what the run before it wrote. The
  // debounces wait side by side; the turns are taken one row after another in the order of their names, so two
  // firings that want the same rows never each hold one the other waits for.
  const drops = !CORE_FIRES.includes(fired.on), keyOf = (p: Picked) => `${where.item}\n${where.iteration ?? ""}\n${p.row.name}${p.observe ? "\nobserve" : ""}`;
  const quiet = await Promise.all(rows.filter(p => applies(p.row, changed)).map(async p => {
    const ms = fired.on === "change" ? p.row.on.find(t => answers(t, fired))?.debounceMs : undefined;
    return !ms || await settled(ports, keyOf(p), ms) ? p : undefined;
  }));
  const going: { p: Picked; release: () => void }[] = [];
  for (const p of quiet.filter(q => q !== undefined).sort((a, b) => a.row.name < b.row.name ? -1 : a.row.name > b.row.name ? 1 : 0)) {
    const release = await turn(keyOf(p), drops);
    if (release) going.push({ p, release });
  }
  going.sort((a, b) => quiet.indexOf(a.p) - quiet.indexOf(b.p));   // run and recorded in the blueprint's order
  if (!going.length) return { judged: [], deliver: [], fresh: [], records: [], skipped: 0, unread: true, ...(vcs && { blind: true }), ...(u && { used: u }) };
  try {
    const { records, skipped } = await ports.store.read(where.item);
    const on = iterationFor(records, where.iteration);
    // Each blueprint's modules run under its hash and a model (connectors.ts boundTo): the blueprint in use's own (accepted,
    // or the base's: never a working file), for its modules; for the working blueprint's feedback, the accepted blueprint's
    // alone, never the working file's, whose argv could give the model tools or a budget no person granted. None until a
    // person accepts one. The other connectors as checked above.
    const under = (b: Blueprint, m: Pick<Blueprint, "model">, why?: string) => ({ ...(b.hash !== undefined && { hash: b.hash }), ...(m.model && { model: m.model }),
      connectors: connectors.map((c, i) => c.kind === "model" ? once(boundTo([ports.connectors[i]!], m, why))[0]! : c) });
    const x = { item: where.item, skipped, on, fired, changed };
    let out = await run(ports, { ...x, records, ...under(f, f) }, going.filter(t => !t.p.observe).map(t => t.p));
    const theirs = going.filter(t => t.p.observe).map(t => t.p);
    if (w && theirs.length) {
      const o = await run(ports, { ...x, records: out.records, ...under(w, accepted ?? {}, accepted ? undefined : NO_ACCEPTED_MODEL) }, theirs);
      out = { ...o, judged: [...out.judged, ...o.judged], fresh: [...out.fresh, ...o.fresh] };
    }
    return { ...out, deliver: deliveries(out.records, out.fresh, f.hash), ...(vcs && { blind: true }), ...(u && { used: u }) };
  } finally {
    for (const t of going) t.release();
  }
}

type Run = { item: string; records: LkRecord[]; skipped: number; on: string; hash?: string; model?: { argv: string[] }; fired: Fired; changed: string[]; connectors: Ports["connectors"] };
/**
 * The rules every row is run by, whatever its module. 1: an unknown module, a refused row, an unmet need, a throw or
 * a run past its time is unchecked with the reason, never clean. 2: a row whose latest judgement here saw what it
 * would see now (something: an empty `sees` compares nothing), under the same blueprint, and was not unchecked, stands and
 * is not run (unless the ask gave it settings of its own: a person's answer is taken each time). 3: one judgement per row, recorded by loopkit (a person's by the
 * person), with the blueprint's hash, the trigger and the time taken. The module gets ports whose store refuses to append.
 */
async function run(ports: Ports, x: Run, picked: Picked[]): Promise<Fire> {
  const { records, on, hash, fired } = x;
  let whole: ReturnType<Ports["artifacts"]["whole"]> | undefined;
  const guarded: Ports = { ...ports, connectors: x.connectors,
    artifacts: { ...ports.artifacts, whole: () => whole ??= ports.artifacts.whole() },   // one working state per firing
    store: { ...ports.store, append: async () => { throw new Error("a module returns a result; loopkit writes the record"); } },
    model: { ask: p => ports.model.ask(p, x.model ?? { argv: [] }) } };   // the model the firing gave (`under`), none when it names none
  const scope: Scope = { item: x.item, iteration: on, records, changed: x.changed, fired };
  const known = (s: Seen) => typeof s === "string" ? s : records.find((r): r is Evidence => r.kind === "evidence" && r.iteration === on
    && raw(r.what) === s.what && raw(r.address) === s.address && r.hash === s.hash)?.id;
  // A module's sees and run, together, bounded by the row's timeoutMs (else TIMEOUT_MS) when the ports give a timer.
  const bounded = async <T>(row: Row, work: () => Promise<T>): Promise<T> => {
    const ms = typeof row.with?.timeoutMs === "number" ? row.with.timeoutMs : TIMEOUT_MS, d = ports.deadline?.(ms);
    if (!d) return work();
    try { return await Promise.race([work(), d.expired.then((): never => { throw new Error(`timed out after ${ms} ms`); })]); } finally { d.cancel(); }
  };
  const standing: Judgement[] = [], results: { row: Row; kind: JudgeKind; result: Result; ms: number; base?: true }[] = [];
  const base = baselines(records);
  // A check row with findings is run once on the base, and a finding the base run has too is pre-existing (spec §8
  // rule 6): the same failure, by its text. The base run is recorded before the row's judgement, with the base tree as
  // its evidence; it stands for that base and blueprint, unchecked too (then nothing is pre-existing), and is not run again.
  // A result whose findings speak of the run as a whole (`unnamed`: an exit code and its last lines) has no failure to
  // compare: it stays important, and no base run is made. The base is opened at most once a firing.
  let opened: ReturnType<Ports["artifacts"]["baseline"]> | undefined;
  const onBase = async (row: Row, module: Module, r: Result): Promise<Result> => {
    if (r.unnamed) return r;
    const b = await (opened ??= ports.artifacts.baseline().catch(() => null));
    if (!b) return r;
    const tree = records.flatMap(e => e.kind === "evidence" && raw(e.address) === BASE && e.hash === b.hash ? [e.id] : []);
    const stood = records.findLast((j): j is Judgement => j.kind === "judgement" && base.has(j.id) && rowName(j) === row.name
      && blueprintOf(j) === hash && j.evidence.some(e => tree.includes(e)));
    let was = stood?.status === "findings" ? findingsOf(stood).map(f => raw(f.text)) : [];
    if (!stood) {
      const start = ports.now().getTime();
      const there: Ports = { ...guarded, proc: b.proc, artifacts: { ...guarded.artifacts, whole: async () => ({ address: BASE, hash: b.hash }) } };
      const br = await bounded(row, () => module.run(there, scope, row)).catch((e: Error) => unchecked(`${row.name}: on the base: ${e.message}`));
      results.push({ row, kind: "check", result: { ...br, evidence: [{ what: "tree", address: BASE, hash: b.hash, version: b.hash }] },
        ms: ports.now().getTime() - start, base: true });
      was = br.status === "findings" ? br.findings.map(f => f.text) : [];
    }
    const texts = new Set(capped(was));
    return { ...r, findings: r.findings.map(f => texts.has(capped([f.text])[0]!) ? { ...f, severity: "pre-existing" as const } : f) };
  };
  for (const { row, module, refused } of picked) {
    const kind = module?.judge ?? "check", start = ports.now().getTime();
    const taken = { ...(row.mode === "observe" && { mode: "observe" as const }), ...(hash !== undefined && { blueprint: hash }) };
    const last = records.findLast((r): r is Judgement => r.kind === "judgement" && r.iteration === on && r.judge.kind === kind && rowName(r) === row.name
      && !base.has(r.id) && alike(r, taken));
    const done = (result: Result, ms = ports.now().getTime() - start) => results.push({ row, kind, result, ms });
    if (refused !== undefined) {
      // A refusal stands while the row's latest judgement says the same. The whole blueprint's (BLUEPRINT_ROW) is written again
      // after a row has run since, so it is again the iteration's latest word on the blueprint.
      const ran = row.name === BLUEPRINT_ROW && last && records.some(r => r.kind === "judgement" && r.iteration === on && r.judge.kind === "check"
        && r.evidence.length > 0 && r.at > last.at);
      if (last?.status === "unchecked" && same(findingsOf(last).map(f => raw(f.text)), capped([refused])) && !ran) standing.push(last);
      else done(unchecked(refused));
      continue;
    }
    const no = !module ? `${row.name}: ${noKind(row.uses)}` : module.refuse?.(row);
    const unmet = no ?? await needs(x.connectors, module!.needs(row)).then(w => w && `${row.name}: ${w}`);
    if (unmet) { done(unchecked(unmet)); continue; }
    try {
      const r = await bounded(row, async () => {
        const seen = await module!.sees(guarded, scope, row);
        // A module that names nothing it sees gives nothing to compare: it runs each time (a clock row, an outside service).
        const stands = !fired.asked?.with && seen.length > 0 && last && last.status !== "unchecked" && blueprintOf(last) === hash
          && seen.every(s => last.evidence.includes(known(s) ?? ""));
        return stands ? last : module!.run(guarded, scope, row);
      });
      if ("kind" in r) standing.push(r);
      else if (kind === "check" && r.status === "findings") { const ms = ports.now().getTime() - start; done(await onBase(row, module!, r), ms); }
      else done(r);
    } catch (e) {
      done(unchecked(`${row.name}: ${(e as Error).message}`));
    }
  }
  await (await opened)?.done().catch(() => undefined);   // each row's run is caught above, so this is reached
  if (!results.length) return { judged: standing, deliver: [], fresh: [], records, skipped: x.skipped };
  // Evidence a result names that is not stored yet is stored once, before the judgements; a judgement names it by its
  // index among the new ones until the ids are given.
  const byOf = (kind: JudgeKind) => kind === "person" ? ports.actor : LOOPKIT;
  const news: { key: string; seen: Exclude<Seen, string>; by: Writer }[] = [];
  const refs = results.map(({ kind, result }) => result.evidence.map(s => {
    if (typeof s === "string") return s;
    const id = known(s), key = JSON.stringify(s);
    if (id !== undefined) return id;
    const i = news.findIndex(n => n.key === key);
    return i >= 0 ? i : news.push({ key, seen: s, by: byOf(kind) }) - 1;
  }));
  const kinds = [...news.map(() => "evidence" as const), ...results.map(() => "judgement" as const)];
  const out = await append<Evidence | Judgement>(ports, x.item, kinds, ids => [
    ...news.map(({ seen: s, by }): Draft<Evidence> => ({ kind: "evidence", iteration: on, what: s.what, address: s.address, hash: s.hash,
      ...(s.version !== undefined && { version: s.version }), by })),
    ...results.map(({ row, kind, result: r, ms }, k): Draft<Judgement> => {
      const evidence = refs[k]!.map(e => typeof e === "number" ? ids[e]! : e), by = byOf(kind);
      return { kind: "judgement", iteration: on, judge: { kind, name: row.name }, status: r.status, findings: stored(r.findings),
        evidence, links: evidence, lines: JUDGES[kind].delivers ? r.lines ?? [] : [], extras: r.extras ?? [],
        ...(r.unpinned !== undefined && { unpinned: r.unpinned }), ...(hash !== undefined && { blueprint: hash }),
        ...(by === LOOPKIT && { startedBy: ports.actor.kind }), ...(fired.on !== "ask" && { trigger: fired.on }),
        ...(row.mode === "observe" && { mode: "observe" as const }), ms, ...(r.costUsd !== undefined && { costUsd: r.costUsd }), by };
    }),
  ], LOOPKIT);
  // A base run is in the records only: it judges no iteration, so it is neither judged here nor delivered.
  const fresh = out.filter((r): r is Judgement => r.kind === "judgement").filter((_, k) => !results[k]!.base);
  return { judged: [...standing, ...fresh], deliver: [], fresh, records: [...records, ...out], skipped: x.skipped };
}
