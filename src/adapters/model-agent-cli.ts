import type { Connector, Model, Proc } from "../core/ports";

const TIMEOUT_MS = 600000;
// A prompt of more bytes than this goes on stdin instead: Linux caps one argument at 128 KiB. Both CLIs read stdin when no prompt is given.
const ARG_MAX = 100000;
const short = (s: string) => s.trim().slice(0, 200);

/**
 * The answer in an agent CLI's JSON output. Two dialects: claude -p --output-format json prints one object, the text in
 * .result and the cost in .total_cost_usd, an error as .is_error or a .subtype other than success. codex exec --json
 * prints one event per line, the text in the last agent_message item, a failure as a turn.failed or error event, and
 * no cost.
 */
function answer(stdout: string): { text: string; costUsd?: number } {
  let one: Record<string, unknown> | undefined;
  try { one = JSON.parse(stdout); } catch { /* not one object: maybe one event per line */ }
  if (one && typeof one === "object" && !Array.isArray(one)) {
    if (one.is_error === true || (one.subtype !== undefined && one.subtype !== "success"))
      throw new Error(`model error: ${one.subtype ?? ""} ${short(String(one.result ?? ""))}`.replace(/\s+/g, " ").trim());
    if (typeof one.result !== "string") throw new Error(`model output has no result: ${short(stdout)}`);
    return { text: one.result, ...(typeof one.total_cost_usd === "number" && { costUsd: one.total_cost_usd }) };
  }
  let text: string | undefined;
  for (const line of stdout.split("\n")) {
    let e: { type?: string; message?: string; error?: { message?: string }; item?: { type?: string; text?: string } } | null;
    try { e = JSON.parse(line); } catch { continue; }
    if (typeof e !== "object" || e === null) continue;
    if (e.type === "turn.failed" || e.type === "error") throw new Error(`model error: ${e.error?.message ?? e.message ?? e.type}`);
    if (e.type === "item.completed" && e.item?.type === "agent_message" && typeof e.item.text === "string") text = e.item.text;
  }
  if (text === undefined) throw new Error(`model output is not the JSON expected: ${short(stdout) || "(empty)"}`);
  return { text };
}

/**
 * A model reached through an agent CLI run non-interactively: the argv the ask (or the check) gives, the blueprint in use's, else `argv`
 * (read at each use), with the prompt appended as the last argument, or on stdin when it is too long for one. Empty
 * argv: no model configured. A connector of kind "model": healthy when that program runs.
 */
export function agentCliModel(proc: Proc, argv: () => Promise<string[]>): Model & Connector {
  const configured = async (given?: string[]) => {
    const a = given ?? await argv();
    if (!a.length) throw new Error("no model configured");
    return a;
  };
  return {
    name: "agent-cli",
    kind: "model",
    async ask(prompt, model) {
      const a = await configured(model?.argv), big = new TextEncoder().encode(prompt).length > ARG_MAX;
      const r = await proc.run(big ? a : [...a, prompt], { timeoutMs: TIMEOUT_MS, ...(big && { input: prompt }) });
      if (r.timedOut) throw new Error(`model timed out after ${TIMEOUT_MS} ms`);
      if (r.code !== 0 && !r.stdout.trim()) throw new Error(`model exited ${r.code}: ${short(r.stderr) || "(no output)"}`);
      return answer(r.stdout);
    },
    async check(model) {
      const a = model?.argv ?? await argv();
      if (!a.length) return { ok: false, detail: "no model configured" };
      const r = await proc.run([a[0]!, "--version"], { timeoutMs: 15000 });
      return r.code === 0 ? { ok: true, version: r.stdout.trim(), detail: `runs ${a[0]} non-interactively` }
        : { ok: false, detail: `${a[0]} does not run: ${short(r.stderr) || `exit ${r.code}`}` };
    },
  };
}
