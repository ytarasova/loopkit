import { attribution } from "./evidence";
import { floor, unread, used, type Floor } from "./floor";
import { CORE_FIRES, type Host } from "./host";
import type { Module, Trigger } from "./module";
import type { Connector, ConnectorCheck, Ports } from "./ports";
import { floorFrom, hostSays, NO_HOST } from "./words";

/** A connector's check; a check that throws is unhealthy, with its message as the detail. */
export async function checked(c: Connector): Promise<ConnectorCheck> {
  try { return await c.check(); } catch (e) { return { ok: false, detail: (e as Error).message }; }
}

/**
 * Why a module needing these connectors cannot run: the first need with no healthy connector. A need is a kind, or a
 * kind and the one connector of it by name. Undefined when all have one.
 */
export async function needs(connectors: Connector[], kinds: ReturnType<Module["needs"]>): Promise<string | undefined> {
  for (const k of kinds) {
    const kind = typeof k === "string" ? k : k.kind;
    const of = connectors.filter(c => c.kind === kind && (typeof k === "string" || c.name === k.name));
    if (!of.length) return `${kind}: no connector${typeof k === "string" ? "" : ` named ${k.name}`}`;
    const results = await Promise.all(of.map(checked));
    if (!results.some(r => r.ok)) return `${kind}: ${of.map((c, i) => `${c.name}: ${results[i]!.detail}`).join("; ")}`;
  }
  return undefined;
}

/** The connectors as a floor uses them: a model connector checks the model that floor names (none: no model). */
export const boundTo = (connectors: Connector[], f: Pick<Floor, "model">): Connector[] =>
  connectors.map(c => c.kind === "model" ? { ...c, check: () => c.check(f.model ?? { argv: [] }) } : c);

/** The connectors with each check run at most once, however many times it is asked. */
export const once = (connectors: Connector[]): Connector[] =>
  connectors.map(c => { let r: Promise<ConnectorCheck> | undefined; return { ...c, check: () => r ??= checked(c) }; });

export type Doctor = {
  connectors: { kind: string; name: string; ok: boolean; version?: string; detail: string; users: string[] }[];
  modules: { name: string; why?: string }[];   // why: the unmet need, when it cannot run
  hosts: Host[];                               // the hosts in use here
  styles: string[];                            // what a style opted into found nothing to apply to
  // each row of the floor: engaged says its module, triggers and mode (absent: the row is refused); why: why it cannot run
  rows: { name: string; engaged?: string; why?: string }[];
  floor: string;                               // where the floor in use comes from (floor.ts used)
  authorship: string;
};

/** The connector kinds a module needs whatever its row's settings. */
const kindsOf = (m: Module) => m.needs({ name: m.name, uses: m.name, on: [], mode: "enforce" }).map(k => typeof k === "string" ? k : k.kind);

/**
 * Each connector (its kind, health and the modules using it), each module with its status, the hosts in use, then each
 * row of the floor with its module, triggers, mode and health. With the hosts in use given, a trigger none of them
 * fires, nor the core, is marked. Each check runs once.
 */
export async function doctorRows(connectors: Connector[], modules: Module[], floor: Floor, hosts?: Host[]): Promise<Omit<Doctor, "authorship" | "floor"> & { once: Connector[] }> {
  const fired = hosts && new Set([...CORE_FIRES, ...hosts.flatMap(h => h.fires)]);
  const on = (t: Trigger) => fired && !fired.has(t.on) ? `${t.on} (${NO_HOST})` : t.on;
  const each = once(boundTo(connectors, floor));   // the model the floor names
  await Promise.all(each.map(c => c.check()));   // all at the same time, not one after another
  const rows: Doctor["connectors"] = [];
  for (const c of each) {
    const r = await c.check();
    rows.push({ kind: c.kind, name: c.name, ok: r.ok, ...(r.version && { version: r.version }), detail: r.detail,
      users: modules.filter(m => kindsOf(m).includes(c.kind)).map(m => m.name) });
  }
  const ms: Doctor["modules"] = [];
  for (const m of modules) {
    const why = await needs(each, kindsOf(m));
    ms.push({ name: m.name, ...(why && { why }) });
  }
  const floorRows: Doctor["rows"] = [];
  for (const row of floor.rows) {
    const m = modules.find(x => x.name === row.uses);
    const why = !m ? `no module ${row.uses}` : m.refuse?.(row) ?? await needs(each, m.needs(row));
    floorRows.push({ name: row.name, engaged: `${row.uses}, on ${row.on.map(on).join(", ")}, ${row.mode}`, ...(why && { why }) });
  }
  return { connectors: rows, modules: ms, hosts: hosts ?? [], styles: floor.idle ?? [], rows: [...floorRows, ...floor.refused.map(r => ({ name: r.name, why: r.why }))], once: each };
}

/**
 * What doctor reports: each connector, module and row of the floor (doctorRows), then the authorship coverage of the
 * work item `item` gives. A blueprint that cannot be read is said on its row; a store that cannot be read, on authorship.
 */
export async function doctor(ports: Ports, item: () => Promise<string | undefined>): Promise<Doctor> {
  // The floor in use, as the runner reads it: a person's acceptance is read from the focused work item's records.
  const u = await used(ports.artifacts, async () => { const to = await item(); return to ? (await ports.store.read(to)).records : []; }, ports.styles)
    .catch((e: Error) => e);
  const f = u instanceof Error ? unread(`cannot read the floor: ${u.message}`) : floor(u.config, ports.styles);
  const hosts = await ports.hosts?.().catch(() => undefined);
  const { once: each, ...rows } = await doctorRows(ports.connectors, ports.modules, f, hosts);
  const authorship = async () => {
    const to = await item();
    if (!to) return "authorship: no work item";
    const why = await needs(each, ["provenance"]);
    const c = attribution((await ports.store.read(to)).records);
    return why ? `authorship: unchecked: ${why}` : `authorship: agent ${c.agent}, human ${c.human}, conflict ${c.conflict}, none ${c.none}`;
  };
  return { ...rows, floor: u instanceof Error ? `cannot read the floor: ${u.message}` : floorFrom(u, await ports.artifacts.base().catch(() => undefined)),
    authorship: await authorship().catch((e: Error) => `authorship: unchecked: ${e.message}`) };
}

/** One line per connector, then one per module, one per host in use, where the floor comes from, one per floor row, then the authorship counts. */
export const doctorText = (d: Doctor) => [
  ...d.connectors.map(c => `${c.kind} ${c.name}: ${c.ok ? "ok" : "not ok"}${c.version ? ` ${c.version}` : ""}: ${c.detail}; used by ${c.users.join(", ") || "none"}`),
  ...d.modules.map(m => `module ${m.name}: ${m.why ? `unchecked: ${m.why}` : "ok"}`),
  ...d.hosts.map(h => `host ${h.name}: ${hostSays(h)}`),
  ...d.styles.map(s => `style ${s}`),
  `floor: ${d.floor}`,
  ...d.rows.map(r => `row ${r.name}: ${r.engaged ? `${r.engaged}: ${r.why ? `unchecked: ${r.why}` : "ok"}` : `refused: ${r.why}`}`),
  d.authorship].join("\n");
