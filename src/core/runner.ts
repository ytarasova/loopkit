import { needs, once } from "./connectors";
import { iterationFor } from "./evidence";
import { CHECK_ON, floor, unread } from "./floor";
import { capped, matches, MAX_FINDINGS, same } from "./judge";
import { JUDGES, type Finding, type Fired, type JudgeKind, type Module, type Result, type Row, type Scope, type Seen } from "./module";
import type { Focus, Ports } from "./ports";
import { findingsOf, newId, rowName, type Actor, type Evidence, type Judgement, type LkRecord } from "./records";

// Judgements are recorded by loopkit, from what the module returned; a person's, in the person's name.
const LOOPKIT: Actor = { kind: "loopkit", name: "loopkit" };

/** A firing: each engaged row's judgement now (one standing from before, or new), those newly written, the records after. */
export type Fire = { judged: Judgement[]; fresh: Judgement[]; records: LkRecord[]; skipped: number; blind?: boolean };
type Picked = { row: Row; module?: Module; refused?: string };
type Run = { item: string; records: LkRecord[]; skipped: number; on: string; hash?: string; fired: Fired; changed: string[]; connectors: Ports["connectors"] };

/** A row a trigger engages: the trigger is one of the row's, or `ask` (any row can be asked for), and it is not off. */
const engages = (row: Row, fired: Fired) => row.mode !== "off" && (fired.on === "ask" || row.on.some(t => t.on === fired.on));
/** Findings as recorded: capped (judge.ts); a finding that is only its text is stored as the text. */
const stored = (fs: Finding[]): (string | Finding)[] => capped(fs.map(f => f.text)).map((text, i) => {
  const f = i < MAX_FINDINGS ? fs[i] : undefined;
  return f && Object.keys(f).some(k => k !== "text") ? { ...f, text } : text;
});
const unchecked = (text: string): Result => ({ status: "unchecked", findings: [{ text }], evidence: [] });

/**
 * Fires a trigger on the iteration `where` names: reads the effective floor, picks the rows the trigger engages that
 * `only` keeps and whose `when` matches a changed path, runs each by the same rules, and writes what they returned in
 * one append. It holds no policy. No work item: nothing is read or written.
 */
export async function fire(ports: Ports, where: Focus, fired: Fired, only: (row: Row) => boolean = () => true): Promise<Fire> {
  if (!where.item) return { judged: [], fresh: [], records: [], skipped: 0 };
  const { records, skipped } = await ports.store.read(where.item);
  const on = iterationFor(records, where.iteration);
  const connectors = once(ports.connectors);
  // The blueprint is read through vcs, so vcs is settled first: with it unmet, no row of it can be told apart.
  const vcs = await needs(connectors, ["vcs"]);
  const f = vcs ? unread(`cannot check: ${vcs}`) : floor(await ports.artifacts.config());
  const rows: Picked[] = [...f.rows.map(row => ({ row, module: ports.modules.find(m => m.name === row.uses) })),
    ...f.refused.map(r => ({ row: { name: r.name, uses: "check", on: CHECK_ON, mode: "enforce" as const }, refused: r.why }))]
    .filter(p => engages(p.row, fired) && only(p.row));
  const changed = rows.length && !vcs ? await ports.artifacts.changed() : [];
  const picked = rows.filter(({ row }) => !row.when || row.when.some(p => changed.some(c => matches(p, c))));
  const out = await run(ports, { item: where.item, records, skipped, on, ...(f.hash !== undefined && { hash: f.hash }), fired, changed, connectors }, picked);
  return { ...out, ...(vcs && { blind: true }) };
}

/** Runs one row the floor does not hold, a person's answer to a row, by the same rules; writes and gives its judgement. */
export async function answer(ports: Ports, where: Focus, row: Row, module: Module): Promise<Judgement> {
  const { records, skipped } = await ports.store.read(where.item!);
  const fired = { on: "ask", at: ports.now() };
  const r = await run(ports, { item: where.item!, records, skipped, on: iterationFor(records, where.iteration), fired, changed: [],
    connectors: once(ports.connectors) }, [{ row, module }]);
  return r.judged[0]!;
}

/**
 * The rules every row is run by, whatever its module. 1: an unknown module, a refused row, an unmet need or a throw is
 * unchecked with the reason, never clean. 2: a row whose latest judgement here saw what it would see now, under the
 * same floor, and was not unchecked, stands and is not run. 3: one judgement per row, recorded by loopkit (a person's
 * by the person), with the floor's hash, the trigger and the time taken. The module gets ports whose store refuses to
 * append: it returns a Result, and only this writes.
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
  const standing: Judgement[] = [], results: { row: Row; kind: JudgeKind; result: Result; ms: number }[] = [];
  for (const { row, module, refused } of picked) {
    const kind = module?.judge ?? "check", start = ports.now().getTime();
    const last = records.findLast((r): r is Judgement => r.kind === "judgement" && r.iteration === on && r.judge.kind === kind && rowName(r) === row.name);
    const done = (result: Result) => results.push({ row, kind, result, ms: ports.now().getTime() - start });
    if (refused !== undefined) {
      // A refusal is not written again while it stands: the row's latest judgement says the same, and no row ran since.
      const ran = last && records.some(r => r.kind === "judgement" && r.iteration === on && r.judge.kind === "check" && r.evidence.length > 0 && r.at > last.at);
      if (last?.status === "unchecked" && same(findingsOf(last).map(f => f.text), capped([refused])) && !ran) standing.push(last);
      else done(unchecked(refused));
      continue;
    }
    const no = !module ? `${row.name}: no module ${row.uses}` : module.refuse?.(row);
    const unmet = no ?? await needs(x.connectors, module!.needs(row)).then(w => w && `${row.name}: ${w}`);
    if (unmet) { done(unchecked(unmet)); continue; }
    try {
      const seen = await module!.sees(guarded, scope, row);
      if (seen.length && last && last.status !== "unchecked" && last.floor === hash && seen.every(s => last.evidence.includes(known(s) ?? ""))) {
        standing.push(last);
        continue;
      }
      done(await module!.run(guarded, scope, row));
    } catch (e) {
      done(unchecked(`${row.name}: ${(e as Error).message}`));
    }
  }
  if (!results.length) return { judged: standing, fresh: [], records, skipped: x.skipped };
  const now = ports.now(), at = now.toISOString(), out: LkRecord[] = [], made = new Map<string, string>();
  let n = records.length + x.skipped;
  for (const { row, kind, result: r, ms } of results) {
    const by = kind === "person" ? ports.actor : LOOPKIT;
    // Evidence it names that is not stored yet is stored once, before the judgement naming it.
    const ids = r.evidence.map(s => {
      if (typeof s === "string") return s;
      const id = known(s) ?? made.get(JSON.stringify(s));
      if (id !== undefined) return id;
      const e: Evidence = { kind: "evidence", iteration: on, what: s.what, address: s.address, hash: s.hash,
        ...(s.version !== undefined && { version: s.version }), id: newId("evidence", now, n++), at, by, links: [] };
      made.set(JSON.stringify(s), e.id);
      out.push(e);
      return e.id;
    });
    out.push({ kind: "judgement", iteration: on, judge: { kind, name: row.name }, status: r.status, findings: stored(r.findings),
      evidence: ids, lines: JUDGES[kind].delivers ? r.lines ?? [] : [], extras: r.extras ?? [],
      ...(r.unpinned !== undefined && { unpinned: r.unpinned }), ...(hash !== undefined && { floor: hash }),
      ...(by === LOOPKIT && { startedBy: ports.actor.kind }), ...(fired.on !== "ask" && { trigger: fired.on }),
      ...(row.mode === "observe" && { mode: "observe" as const }), ms, ...(r.costUsd !== undefined && { costUsd: r.costUsd }),
      id: newId("judgement", now, n++), at, by, links: ids });
  }
  await ports.store.append(x.item, out);
  const fresh = out.filter((r): r is Judgement => r.kind === "judgement");
  return { judged: [...standing, ...fresh], fresh, records: [...records, ...out], skipped: x.skipped };
}
