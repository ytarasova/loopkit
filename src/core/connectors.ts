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

/** One line per connector (its kind, health and the modules using it), then one per module with its status. Each check runs once. */
export async function doctorLines(connectors: Connector[]): Promise<{ lines: string[]; once: Connector[] }> {
  const each = once(connectors);
  await Promise.all(each.map(c => c.check()));   // all at the same time, not one after another
  const lines: string[] = [];
  for (const c of each) {
    const r = await c.check();
    const users = Object.keys(MODULES).filter(m => MODULES[m]!.includes(c.kind));
    lines.push(`${c.kind} ${c.name}: ${r.ok ? "ok" : "not ok"}${r.version ? ` ${r.version}` : ""}: ${r.detail}; used by ${users.join(", ") || "none"}`);
  }
  for (const [m, kinds] of Object.entries(MODULES)) {
    const why = await needs(each, kinds);
    lines.push(`module ${m}: ${why ? `unchecked: ${why}` : "ok"}`);
  }
  return { lines, once: each };
}
