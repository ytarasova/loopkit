import { strings, TIMEOUT_MS, verdict } from "../judge";
import type { Module, Row } from "../module";

/** The row's settings as this module reads them; undefined when they are not usable. */
const settings = (row: Row) => {
  const { tool, run, timeoutMs } = row.with ?? {};
  return typeof tool === "string" && strings(run, true) && (timeoutMs === undefined || (typeof timeoutMs === "number" && timeoutMs > 0))
    ? { name: row.name, tool, run, ...(timeoutMs !== undefined && { timeoutMs: timeoutMs as number }) } : undefined;
};

/**
 * Runs the row's program on the whole working state and reads what it printed with the row's tool (a key of
 * ports.readers). A timed-out run, a program not found, or a tool with no reader is unchecked with the reason.
 */
export const check: Module = {
  name: "check",
  job: "runs the module's program on the work as it is and reads its result with the module's tool",
  useWhen: "a program can tell whether the work holds: its tests, its types, a linter",
  judge: "check",
  needs: row => ["store", "process", "vcs", typeof row.with?.tool === "string" ? { kind: "tool", name: row.with.tool } : "tool"],
  refuse: row => settings(row) ? undefined : `${row.name}: with needs a tool, a non-empty run, and a positive timeoutMs if any`,
  async sees(ports) {
    const w = await ports.artifacts.whole();
    return [{ what: "tree", address: w.address, hash: w.hash }];
  },
  async run(ports, _scope, row) {
    const s = settings(row)!, w = await ports.artifacts.whole(), read = ports.readers[s.tool];
    const v = !read ? { status: "unchecked" as const, findings: [`${row.name}: no reader for the tool ${s.tool}`] }
      : verdict(s, await ports.proc.run(s.run, { timeoutMs: s.timeoutMs ?? TIMEOUT_MS }), read);
    return { status: v.status, findings: v.findings.map(f => typeof f === "string" ? { text: f } : f), evidence: [{ what: "tree", address: w.address, hash: w.hash }],
      ...(w.unpinned !== undefined && { unpinned: w.unpinned }), ...(read?.unnamed && { unnamed: true as const }) };
  },
};
