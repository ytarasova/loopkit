import type { Connector, ConnectorCheck } from "./ports";

/** The connector kinds each core module reaches the outside world through. */
export const MODULES: Record<string, string[]> = {
  outcome: ["store"],
  graph: ["store"],
  evidence: ["store", "vcs", "provenance"],
  check: ["store", "process", "vcs", "tool"],
  review: ["store", "vcs", "model"],
};

/** A connector's check; a check that throws is unhealthy, with its message as the detail. */
export async function checked(c: Connector): Promise<ConnectorCheck> {
  try { return await c.check(); } catch (e) { return { ok: false, detail: (e as Error).message }; }
}

/** Why a module needing these connector kinds cannot run: the first kind with no healthy connector. Undefined when all have one. */
export async function needs(connectors: Connector[], kinds: string[]): Promise<string | undefined> {
  for (const kind of kinds) {
    const of = connectors.filter(c => c.kind === kind);
    if (!of.length) return `${kind}: no connector`;
    const results = await Promise.all(of.map(checked));
    if (!results.some(r => r.ok)) return `${kind}: ${of.map((c, i) => `${c.name}: ${results[i]!.detail}`).join("; ")}`;
  }
  return undefined;
}

/** The connectors with each check run at most once, however many times it is asked. */
export const once = (connectors: Connector[]): Connector[] =>
  connectors.map(c => { let r: Promise<ConnectorCheck> | undefined; return { ...c, check: () => r ??= checked(c) }; });

export type Doctor = {
  connectors: { kind: string; name: string; ok: boolean; version?: string; detail: string; users: string[] }[];
  modules: { name: string; why?: string }[];   // why: the unmet need, when it cannot run
  authorship: string;
};

/** Each connector (its kind, health and the modules using it), then each module with its status. Each check runs once. */
export async function doctorRows(connectors: Connector[]): Promise<Omit<Doctor, "authorship"> & { once: Connector[] }> {
  const each = once(connectors);
  await Promise.all(each.map(c => c.check()));   // all at the same time, not one after another
  const rows: Doctor["connectors"] = [];
  for (const c of each) {
    const r = await c.check();
    rows.push({ kind: c.kind, name: c.name, ok: r.ok, ...(r.version && { version: r.version }), detail: r.detail,
      users: Object.keys(MODULES).filter(m => MODULES[m]!.includes(c.kind)) });
  }
  const modules: Doctor["modules"] = [];
  for (const [m, kinds] of Object.entries(MODULES)) {
    const why = await needs(each, kinds);
    modules.push({ name: m, ...(why && { why }) });
  }
  return { connectors: rows, modules, once: each };
}

/** One line per connector, then one per module, then the authorship counts. */
export const doctorText = (d: Doctor) => [
  ...d.connectors.map(c => `${c.kind} ${c.name}: ${c.ok ? "ok" : "not ok"}${c.version ? ` ${c.version}` : ""}: ${c.detail}; used by ${c.users.join(", ") || "none"}`),
  ...d.modules.map(m => `module ${m.name}: ${m.why ? `unchecked: ${m.why}` : "ok"}`), d.authorship].join("\n");
