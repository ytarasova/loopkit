import type { Finding } from "../core/module";
import type { Connector, Proc, Reader } from "../core/ports";

/**
 * bun test's report, read from stdout and stderr together. No test collected (a "0 pass" with no fail, or "No tests
 * found") is unchecked. Exit 0 is clean only with a positive pass count; with none it is unchecked. Otherwise the
 * "(fail)" lines, each once and without their timing, are the findings. A failed run with no "(fail)" line could not
 * be read: unchecked, with its last lines.
 */
const bunTest: Reader = r => {
  const out = `${r.stdout}\n${r.stderr}`;
  if (/No tests found/.test(out) || (/^\s*0 pass/m.test(out) && !/^\s*[1-9]\d* fail/m.test(out)))
    return { status: "unchecked", findings: ["bun test collected no tests"] };
  if (r.code === 0) return /^\s*[1-9]\d* pass/m.test(out) ? { status: "clean", findings: [] }
    : { status: "unchecked", findings: ["bun test exited 0 with no passing test reported"] };
  const lines = out.split("\n").map(l => l.trim()).filter(Boolean);
  // The timing ("[0.19ms]", "[1.20s]") differs run to run; without it the same failure reads the same.
  const fails = [...new Set(lines.filter(l => l.startsWith("(fail)")).map(l => l.replace(/\s*\[[\d.]+m?s\]$/, "")))];
  if (fails.length) return { status: "findings", findings: fails };
  return { status: "unchecked", findings: [`bun test exited ${r.code} with no (fail) line`, ...lines.slice(-5)] };
};

/** Any program: exit 0 is clean; any other code is a finding saying so, with the last lines it printed. */
const exitCode: Reader = r => r.code === 0 ? { status: "clean", findings: [] }
  : { status: "findings", findings: [`exited ${r.code}`, ...`${r.stdout}\n${r.stderr}`.split("\n").map(l => l.trim()).filter(Boolean).slice(-5)] };

const STATUSES = ["clean", "findings", "unchecked"];
const FINDING_KEYS = ["text", "severity", "to", "tag", "about"];
/**
 * A program that prints a Result as JSON on stdout: `{ "status": ..., "findings": [...] }`, each finding a text or
 * `{ "text", "severity"?, "to"?, "tag"?, "about"? }`. Anything else is unchecked, with what it printed.
 */
const resultJson: Reader = r => {
  const bad = { status: "unchecked" as const, findings: [`the program did not print a Result: ${r.stdout.trim().slice(0, 200) || `exit ${r.code}`}`] };
  let x: { status?: unknown; findings?: unknown };
  try { x = JSON.parse(r.stdout); } catch { return bad; }
  if (typeof x !== "object" || x === null || !STATUSES.includes(x.status as string) || !Array.isArray(x.findings)) return bad;
  const findings = x.findings.map(f => typeof f === "string" ? f : typeof f === "object" && f !== null && typeof f.text === "string"
    && Object.entries(f).every(([k, v]) => FINDING_KEYS.includes(k) && typeof v === "string") ? f as Finding : undefined);
  if (findings.some(f => f === undefined)) return bad;
  return { status: x.status as "clean" | "findings" | "unchecked", findings: findings as (string | Finding)[] };
};

/** One reader per check tool, keyed by the name a floor row gives in `with.tool`. A second tool is one more key. */
export const readers = { "bun-test": bunTest, "exit-code": exitCode, "result-json": resultJson } satisfies Record<string, Reader>;

/**
 * Each check tool as a connector of kind "tool", named as its reader: healthy when its program runs. exit-code and
 * result-json read whatever program the row runs, so they are always healthy; a program not found is the row's own
 * unchecked judgement.
 */
export const toolConnectors = (proc: Proc): Connector[] => [{ name: "bun-test", kind: "tool", async check() {
  const r = await proc.run(["bun", "--version"], { timeoutMs: 15000 });
  return r.code === 0 ? { ok: true, version: r.stdout.trim(), detail: "runs bun test" } : { ok: false, detail: `bun is not installed: ${r.stderr.trim()}` };
} }, ...[["exit-code", "reads the exit code of the row's program"], ["result-json", "reads the Result the row's program prints"]]
  .map(([name, detail]) => ({ name: name!, kind: "tool", check: async () => ({ ok: true, detail: detail! }) }))];
