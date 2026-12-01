import type { Connector, ConnectorCheck } from "./ports";

/** The connector kinds each core module reaches the outside world through. */
export const MODULES: Record<string, string[]> = {
  outcome: ["store"],
  graph: ["store"],
  evidence: ["store", "vcs", "provenance"],
  check: ["store", "process", "tool"],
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

/** One line per connector (its kind, health and the modules using it), then one per module with its status. Each check runs once. */
export async function doctorLines(connectors: Connector[]): Promise<{ lines: string[]; once: Connector[] }> {
  const once = connectors.map(c => { const r = checked(c); return { ...c, check: () => r }; });
  const lines: string[] = [];
  for (const c of once) {
    const r = await c.check();
    const users = Object.keys(MODULES).filter(m => MODULES[m]!.includes(c.kind));
    lines.push(`${c.kind} ${c.name}: ${r.ok ? "ok" : "not ok"}${r.version ? ` ${r.version}` : ""}: ${r.detail}; used by ${users.join(", ") || "none"}`);
  }
  for (const [m, kinds] of Object.entries(MODULES)) {
    const why = await needs(once, kinds);
    lines.push(`module ${m}: ${why ? `unchecked: ${why}` : "ok"}`);
  }
  return { lines, once };
}
