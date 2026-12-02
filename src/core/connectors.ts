import { attribution } from "./evidence";
import { acceptancesIn, activeBlueprint, unread, used, type Blueprint } from "./blueprint";
import { CORE_FIRES, type Host } from "./host";
import type { Module, Trigger } from "./module";
import type { Connector, ConnectorCheck, Ports } from "./ports";
import { authorship as written, blueprintFrom, engagedAs, hostSays, KINDS, NO_HOST, NO_VERDICT, noKind, sameKind } from "./words";

/** A connector's check; a check that throws is unhealthy, with its message as the detail. */
export async function checked(c: Connector): Promise<ConnectorCheck> {
  try { return await c.check(); } catch (e) { return { ok: false, detail: (e as Error).message }; }
}

/**
 * Why a module needing these connectors cannot run: the first need with no healthy connector. A need is a kind, or a
 * kind and the one connector of it by name. Undefined when all have one. The connector a detail belongs to is named,
 * "model (cli): not installed", when several of the kind are unhealthy, or when `named` (doctor, which lists the
 * connectors by kind and name, so the reader can find the one to fix); a lone detail otherwise speaks for itself.
 */
export async function needs(connectors: Connector[], kinds: ReturnType<Module["needs"]>, named = false): Promise<string | undefined> {
  for (const k of kinds) {
    const kind = typeof k === "string" ? k : k.kind;
    const of = connectors.filter(c => c.kind === kind && (typeof k === "string" || c.name === k.name));
    if (!of.length) return typeof k === "string" ? `no ${kind} is set up` : `no ${kind} named ${k.name} is set up`;
    const results = await Promise.all(of.map(checked));
    if (!results.some(r => r.ok)) return of.map((c, i) => named || of.length > 1 ? `${kind} (${c.name}): ${results[i]!.detail}` : results[i]!.detail).join("; ");
  }
  return undefined;
}

/**
 * The connectors as a blueprint uses them: a model connector checks the model that blueprint names (none: no model).
 * With `why` (no blueprint accepted, so no model is set), a model connector is unhealthy for it and checks nothing.
 */
export const boundTo = (connectors: Connector[], f: Pick<Blueprint, "model">, why?: string): Connector[] =>
  connectors.map(c => c.kind !== "model" ? c : { ...c, check: () => why ? Promise.resolve({ ok: false, detail: why }) : c.check(f.model ?? { argv: [] }) });

/** The connectors with each check run at most once, however many times it is asked. */
export const once = (connectors: Connector[]): Connector[] =>
  connectors.map(c => { let r: Promise<ConnectorCheck> | undefined; return { ...c, check: () => r ??= checked(c) }; });

export type Doctor = {
  connectors: { kind: string; name: string; ok: boolean; version?: string; detail: string; users: string[] }[];
  modules: { name: string; why?: string }[];   // the kinds of module (check, review, …); why: the unmet need, when one cannot run
  hosts: Host[];                               // the hosts in use here
  styles: string[];                            // what a style opted into found nothing to apply to
  // each module of the blueprint: engaged says its kind, triggers and mode (absent: it is refused); why: why it cannot run
  rows: { name: string; engaged?: string; why?: string }[];
  blueprint: string;                               // where the blueprint in use comes from (blueprint.ts used)
  authorship: string;
};

/** The connector kinds a module needs whatever its row's settings. */
const kindsOf = (m: Module) => m.needs({ name: m.name, uses: m.name, on: [], mode: "enforce" }).map(k => typeof k === "string" ? k : k.kind);

/**
 * Each connector (its kind, health and the modules using it), each module with its status, the hosts in use, then each
 * row of the blueprint with its module, triggers, mode and health. With the hosts in use given, a trigger none of them
 * fires, nor the core, is marked. Each check runs once.
 */
export async function doctorRows(connectors: Connector[], modules: Module[], blueprint: Blueprint, hosts?: Host[]): Promise<Omit<Doctor, "authorship" | "blueprint"> & { once: Connector[] }> {
  const fired = hosts && new Set([...CORE_FIRES, ...hosts.flatMap(h => h.fires)]);
  const on = (t: Trigger) => fired && !fired.has(t.on) ? `${t.on} (${NO_HOST})` : t.on;
  const each = once(boundTo(connectors, blueprint));   // the model the blueprint names
  await Promise.all(each.map(c => c.check()));   // all at the same time, not one after another
  const rows: Doctor["connectors"] = [];
  for (const c of each) {
    const r = await c.check();
    rows.push({ kind: c.kind, name: c.name, ok: r.ok, ...(r.version && { version: r.version }), detail: r.detail,
      users: modules.filter(m => kindsOf(m).includes(c.kind)).map(m => m.name) });
  }
  const ms: Doctor["modules"] = [];
  for (const m of modules) {
    const why = await needs(each, kindsOf(m), true);
    ms.push({ name: m.name, ...(why && { why }) });
  }
  const blueprintRows: Doctor["rows"] = [];
  for (const row of blueprint.rows) {
    const m = modules.find(x => x.name === row.uses);
    const own = !m ? noKind(row.uses) : m.refuse?.(row) ?? await needs(each, m.needs(row), true);
    const why = own !== undefined && own === ms.find(x => x.name === row.uses)?.why ? sameKind(row.uses) : own;
    blueprintRows.push({ name: row.name, engaged: engagedAs(row.uses, row.on.map(on), row.mode), ...(why && { why }) });
  }
  return { connectors: rows, modules: ms, hosts: hosts ?? [], styles: blueprint.idle ?? [], rows: [...blueprintRows, ...blueprint.refused.map(r => ({ name: r.name, why: r.why }))], once: each };
}

/**
 * What doctor reports: each connector, module and row of the blueprint (doctorRows), then the authorship coverage of the
 * work item `item` gives. A blueprint that cannot be read is said on its row; a store that cannot be read, on authorship.
 */
export async function doctor(ports: Ports, item: () => Promise<string | undefined>): Promise<Doctor> {
  // The blueprint in use, as the runner reads it: the last one a person accepted in any work item, else the base's.
  const u = await used(ports.artifacts, acceptancesIn(ports.store), ports.styles)
    .catch((e: Error) => e);
  const f = u instanceof Error ? unread(`cannot read the blueprint: ${u.message}`) : activeBlueprint(u.config, ports.styles);
  const hosts = await ports.hosts?.().catch(() => undefined);
  // A working file in use (no base, nothing accepted) names no model: its argv is never run, not even for `--version`.
  const { model: _, ...bare } = f;
  const { once: each, ...rows } = await doctorRows(ports.connectors, ports.modules, !(u instanceof Error) && u.from === "work" ? bare : f, hosts);
  const authorship = async () => {
    const to = await item();
    if (!to) return "lines written: no work item";
    const why = await needs(each, ["provenance"], true);
    const c = attribution((await ports.store.read(to)).records);
    return why ? `lines written: not known: ${why}` : written(c, each.filter(x => x.kind === "provenance").map(x => x.name).join(", ") || undefined);
  };
  const note = (await ports.artifacts.config("work").catch(() => undefined))?.note;   // the adapter's advice on the working file: an old name, two files
  return { ...rows, blueprint: (u instanceof Error ? `cannot read the blueprint: ${u.message}` : blueprintFrom(u, await ports.artifacts.base().catch(() => undefined))) + (note ? `; ${note}` : ""),
    authorship: await authorship().catch((e: Error) => `lines written: not known: ${e.message}`) };
}

/** One line per connector, then the kinds of module under "kinds:", one line per host in use, where the blueprint comes from, one per module of the blueprint ("module engine-tests (kind check), …"), then the authorship counts. */
export const doctorText = (d: Doctor) => [
  ...d.connectors.map(c => `${c.kind} ${c.name}: ${c.ok ? "ok" : "not ok"}${c.version ? ` ${c.version}` : ""}: ${c.detail}; used by ${c.users.join(", ") || "none"}`),
  `${KINDS}:`, ...d.modules.map(m => `  ${m.name}: ${m.why ? `${NO_VERDICT}: ${m.why}` : "ok"}`),
  ...d.hosts.map(h => `host ${h.name}: ${hostSays(h)}`),
  ...d.styles.map(s => `style ${s}`),
  `blueprint in use: ${d.blueprint}`,
  ...d.rows.map(r => `module ${r.name}${r.engaged ? ` ${r.engaged}: ${r.why ? `${NO_VERDICT}: ${r.why}` : "ok"}` : `: refused: ${r.why}`}`),
  d.authorship].join("\n");
