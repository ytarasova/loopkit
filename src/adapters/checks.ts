import type { Connector, Proc, Reader } from "../core/ports";

/**
 * bun test's report, read from stdout and stderr together. No test collected (a "0 pass" with no fail, or "No tests
 * found") is unchecked; exit 0 is clean; otherwise the "(fail)" lines, each once, are the findings. A failed run
 * with no "(fail)" line could not be read: unchecked, with its last lines.
 */
const bunTest: Reader = r => {
  const out = `${r.stdout}\n${r.stderr}`;
  if (/No tests found/.test(out) || (/^\s*0 pass/m.test(out) && !/^\s*[1-9]\d* fail/m.test(out)))
    return { status: "unchecked", findings: ["bun test collected no tests"] };
  if (r.code === 0) return { status: "clean", findings: [] };
  const lines = out.split("\n").map(l => l.trim()).filter(Boolean);
  const fails = [...new Set(lines.filter(l => l.startsWith("(fail)")))];
  if (fails.length) return { status: "findings", findings: fails };
  return { status: "unchecked", findings: [`bun test exited ${r.code} with no (fail) line`, ...lines.slice(-5)] };
};

/** One reader per check tool, keyed by the name a floor row gives in `tool`. A second tool is one more key. */
export const readers: Record<"bun-test", Reader> = { "bun-test": bunTest };

/** Each check tool as a connector of kind "tool", named as its reader: healthy when its program runs. */
export const toolConnectors = (proc: Proc): Connector[] => [{ name: "bun-test", kind: "tool", async check() {
  const r = await proc.run(["bun", "--version"], { timeoutMs: 15000 });
  return r.code === 0 ? { ok: true, version: r.stdout.trim(), detail: "runs bun test" } : { ok: false, detail: `bun is not installed: ${r.stderr.trim()}` };
} }];
