import { needs, once } from "./connectors";
import { iterationFor } from "./evidence";
import { applies, CHECK_ON, floor, FLOOR_ROW, unread } from "./floor";
import { capped, MAX_FINDINGS, same, TIMEOUT_MS } from "./judge";
import { JUDGES, type Finding, type Fired, type JudgeKind, type Module, type Result, type Row, type Scope, type Seen } from "./module";
import type { Focus, Ports } from "./ports";
import { append, findingsOf, rowName, type Actor, type Draft, type Evidence, type Judgement, type LkRecord } from "./records";

// Judgements are recorded by loopkit, from what the module returned; a person's, in the person's name.
const LOOPKIT: Actor = { kind: "loopkit", name: "loopkit" };

/** What a firing hands a host to carry (spec §5). deliveries() works these out from the records in Task 16b; none yet. */
export type Delivery = { to: "worker" | "orchestrator" | "person"; text: string; row: string; judgement: string };
/**
 * A firing: spec §5's `{ judged, deliver }`, and what a caller needs to go on without reading the store again. judged:
 * each engaged row's judgement now, one standing from before or new; fresh: those newly written; records: the item's
 * records after it; skipped: unreadable records; blind: the floor could not be read (vcs unmet).
 */
export type Fire = { judged: Judgement[]; deliver: Delivery[]; fresh: Judgement[]; records: LkRecord[]; skipped: number; blind?: boolean };
type Picked = { row: Row; module?: Module; refused?: string };

/**
 * Whether a fired trigger engages a row: it is not off; a row judged as a person runs only when a person asks for it;
 * `ask` takes the rows asked for (all, when it names none); any other trigger, the rows that list it.
 */
function engages({ row, module }: Picked, fired: Fired, actor: Actor): boolean {
  if (row.mode === "off" || (module?.judge === "person" && !(fired.on === "ask" && actor.kind === "person"))) return false;
  if (fired.on !== "ask") return row.on.some(t => t.on === fired.on);
  const a = fired.asked;
  return (!a?.row || a.row === row.name) && (!a?.uses || a.uses === row.uses);
}
/** Findings as recorded: capped (judge.ts); a finding that is only its text is stored as the text. */
const stored = (fs: Finding[]): (string | Finding)[] => capped(fs.map(f => f.text)).map((text, i) => {
  const f = i < MAX_FINDINGS ? fs[i] : undefined;
  return f && Object.keys(f).some(k => k !== "text") ? { ...f, text } : text;
});
const unchecked = (text: string): Result => ({ status: "unchecked", findings: [{ text }], evidence: [] });

/**
 * The one entry: fires a trigger on the iteration `where` names. It reads the effective floor, picks the rows the
 * trigger engages whose `when` matches a changed path, runs each by the same rules, and writes what they returned in
 * one append. It holds no policy. No work item: nothing is read or written.
 */
export async function fire(ports: Ports, where: Focus, fired: Fired): Promise<Fire> {
  if (!where.item) return { judged: [], deliver: [], fresh: [], records: [], skipped: 0 };
  const { records, skipped } = await ports.store.read(where.item);
  const on = iterationFor(records, where.iteration);
  const connectors = once(ports.connectors);
  // The blueprint is read through vcs, so vcs is settled first: with it unmet, no row of it can be told apart.
  const vcs = await needs(connectors, ["vcs"]);
  const f = vcs ? unread(`cannot check: ${vcs}`) : floor(await ports.artifacts.config());
  const a = fired.asked;
  const rows: Picked[] = [
    ...f.rows.map(row => ({ row: a?.with ? { ...row, with: { ...row.with, ...a.with } } : row, module: ports.modules.find(m => m.name === (a?.as ?? row.uses)) })),
    ...f.refused.map(r => ({ row: { name: r.name, uses: "check", on: CHECK_ON, mode: "enforce" as const }, refused: r.why })),
  ].filter(p => engages(p, fired, ports.actor));
  const changed = rows.length && !vcs ? await ports.artifacts.changed() : [];
  const out = await run(ports, { item: where.item, records, skipped, on, ...(f.hash !== undefined && { hash: f.hash }), fired, changed, connectors },
    rows.filter(p => applies(p.row, changed)));
  return { ...out, ...(vcs && { blind: true }) };
}

type Run = { item: string; records: LkRecord[]; skipped: number; on: string; hash?: string; fired: Fired; changed: string[]; connectors: Ports["connectors"] };
/**
 * The rules every row is run by, whatever its module. 1: an unknown module, a refused row, an unmet need, a throw or
 * a run past its time is unchecked with the reason, never clean. 2: a row whose latest judgement here saw what it
 * would see now (something: an empty `sees` compares nothing), under the same floor, and was not unchecked, stands and
 * is not run (unless the ask gave it settings of its own: a person's answer is taken each time). 3: one judgement per row, recorded by loopkit (a person's by the
 * person), with the floor's hash, the trigger and the time taken. The module gets ports whose store refuses to append.
 */
async function run(ports: Ports, x: Run, picked: Picked[]): Promise<Fire> {
  const { records, on, hash, fired } = x;
  let whole: ReturnType<Ports["artifacts"]["whole"]> | undefined;
  const guarded: Ports = { ...ports, connectors: x.connectors,
    artifacts: { ...ports.artifacts, whole: () => whole ??= ports.artifacts.whole() },   // one working state per firing
    store: { ...ports.store, append: async () => { throw new Error("a module returns a result; loopkit writes the record"); } } };
  const scope: Scope = { item: x.item, iteration: on, records, changed: x.changed, fired };
  const known = (s: Seen) => typeof s === "string" ? s : records.find((r): r is Evidence => r.kind === "evidence" && r.iteration === on
    && r.what === s.what && r.address === s.address && r.hash === s.hash)?.id;
  // A module's sees and run, together, bounded by the row's timeoutMs (else TIMEOUT_MS) when the ports give a timer.
  const bounded = async <T>(row: Row, work: () => Promise<T>): Promise<T> => {
    const ms = typeof row.with?.timeoutMs === "number" ? row.with.timeoutMs : TIMEOUT_MS, d = ports.deadline?.(ms);
    if (!d) return work();
    try { return await Promise.race([work(), d.expired.then((): never => { throw new Error(`timed out after ${ms} ms`); })]); } finally { d.cancel(); }
  };
  const standing: Judgement[] = [], results: { row: Row; kind: JudgeKind; result: Result; ms: number }[] = [];
  for (const { row, module, refused } of picked) {
    const kind = module?.judge ?? "check", start = ports.now().getTime();
    const last = records.findLast((r): r is Judgement => r.kind === "judgement" && r.iteration === on && r.judge.kind === kind && rowName(r) === row.name);
    const done = (result: Result) => results.push({ row, kind, result, ms: ports.now().getTime() - start });
    if (refused !== undefined) {
      // A refusal stands while the row's latest judgement says the same. The whole floor's (FLOOR_ROW) is written again
      // after a row has run since, so it is again the iteration's latest word on the floor.
      const ran = row.name === FLOOR_ROW && last && records.some(r => r.kind === "judgement" && r.iteration === on && r.judge.kind === "check"
        && r.evidence.length > 0 && r.at > last.at);
      if (last?.status === "unchecked" && same(findingsOf(last).map(f => f.text), capped([refused])) && !ran) standing.push(last);
      else done(unchecked(refused));
      continue;
    }
    const no = !module ? `${row.name}: no module ${row.uses}` : module.refuse?.(row);
    const unmet = no ?? await needs(x.connectors, module!.needs(row)).then(w => w && `${row.name}: ${w}`);
    if (unmet) { done(unchecked(unmet)); continue; }
    try {
      const r = await bounded(row, async () => {
        const seen = await module!.sees(guarded, scope, row);
        // A module that names nothing it sees gives nothing to compare: it runs each time (a clock row, an outside service).
        const stands = !fired.asked?.with && seen.length > 0 && last && last.status !== "unchecked" && last.floor === hash
          && seen.every(s => last.evidence.includes(known(s) ?? ""));
        return stands ? last : module!.run(guarded, scope, row);
      });
      if ("kind" in r) standing.push(r);
      else done(r);
    } catch (e) {
      done(unchecked(`${row.name}: ${(e as Error).message}`));
    }
  }
  if (!results.length) return { judged: standing, deliver: [], fresh: [], records, skipped: x.skipped };
  // Evidence a result names that is not stored yet is stored once, before the judgements; a judgement names it by its
  // index among the new ones until the ids are given.
  const byOf = (kind: JudgeKind) => kind === "person" ? ports.actor : LOOPKIT;
  const news: { key: string; seen: Exclude<Seen, string>; by: Actor }[] = [];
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
        ...(r.unpinned !== undefined && { unpinned: r.unpinned }), ...(hash !== undefined && { floor: hash }),
        ...(by === LOOPKIT && { startedBy: ports.actor.kind }), ...(fired.on !== "ask" && { trigger: fired.on }),
        ...(row.mode === "observe" && { mode: "observe" as const }), ms, ...(r.costUsd !== undefined && { costUsd: r.costUsd }), by };
    }),
  ], LOOPKIT);
  const fresh = out.filter((r): r is Judgement => r.kind === "judgement");
  return { judged: [...standing, ...fresh], deliver: [], fresh, records: [...records, ...out], skipped: x.skipped };
}
