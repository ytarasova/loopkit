import type { EngineInterface, Register } from "claude-code";
import { createLoopkit, readers, recordsNothing, registry, runCommand, statusLine, type Actor, type Connector, type Focus, type Loopkit, type Proc, type Usage } from "./core.js";

// The mod is loop control only: every judgement is the library's. It runs in the mod sandbox, which has no process
// global; programs run through $.process.run.
const ERROR = "loopkit: error (see /loopkit report)";
type $ = EngineInterface;

/** $.process.run as loopkit's Proc, in `cwd` (else the session's folder). Its rejection (cannot start, or past timeoutMs) answers 127. */
const procOf = ($: $, cwd: string | undefined): Proc => ({
  async run(argv, opts = {}) {
    try {
      const r = await $.process.run(argv, { ...(cwd && { cwd }), ...(opts.input !== undefined && { stdin: opts.input }),
        ...(opts.timeoutMs !== undefined && { timeoutMs: opts.timeoutMs }) });
      return { code: r.exitCode, stdout: r.stdout, stderr: r.stderr, timedOut: false };
    } catch (e) {
      const m = (e as Error).message;
      return { code: 127, stdout: "", stderr: m, timedOut: /timed? ?out/i.test(m) };
    }
  },
});
const runner = (proc: Proc): Connector => ({ name: "claude-code", kind: "process", check: async () => (r => r.code === 0
  ? { ok: true, detail: "runs programs through the mod API" } : { ok: false, detail: `cannot run programs: ${r.stderr.trim()}` })(await proc.run(["sh", "-c", "exit 0"])) });
// <git common dir>/loopkit: the mod's own files, outside the working folder, so a turn end changes nothing there.
const own = async (proc: Proc) => `${(await proc.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"])).stdout.trim()}/loopkit`;
// A line in mod.log there, its last 1000 lines kept: what the hooks did, for a mod that seems to do nothing. Never fails a hook.
const log = (proc: Proc, line: string) => proc.run(["sh", "-c", 'd="$(git rev-parse --path-format=absolute --git-common-dir)/loopkit" && mkdir -p "$d" '
  + '&& cat >> "$d/mod.log" && tail -n 1000 "$d/mod.log" > "$d/mod.log.tmp" && mv "$d/mod.log.tmp" "$d/mod.log"'],
  { input: `${new Date().toISOString()} ${line}\n` });
// Splits /loopkit's argument text into words; "..." or '...' keeps spaces. ponytail: no escapes inside quotes.
const words = (s: string) => [...s.matchAll(/"([^"]*)"|'([^']*)'|(\S+)/g)].map(m => m[1] ?? m[2] ?? m[3]!);
// Per load of the module: a reload starts them again.
let folder: string | undefined;                         // the `folder` option: the git working folder, else the session's
let brief: Promise<string | undefined> | undefined;     // the system prompt's brief, until the turn ends or /loopkit runs
const loopkit = (proc: Proc, actor: Actor): Loopkit =>
  createLoopkit({ ...registry(proc, runner(proc)), proc, actor, now: () => new Date(), readers });
const agent = async ($: $): Promise<Actor> => ({ kind: "agent", name: "claude-code", session: await $.session.id() });
// What this turn cost. A session's cost is cumulative: its first usage on the item keeps the session's cost then as
// its baseline (that turn counts 0); later turns charge the cost now less the baseline and what it noted since.
async function turnCost($: $, proc: Proc, item: string): Promise<{ costUsd: number; baselineUsd?: number }> {
  const session = await $.session.id(), now = (await $.session.usage()).cost?.usd ?? 0;
  const usage = (await registry(proc, runner(proc)).store.read(item)).records.filter((r): r is Usage => r.kind === "usage");
  const withdrawn = new Set(usage.flatMap(r => r.corrects ? [r.corrects] : [])), mine = usage.filter(r => r.by.session === session);
  if (!mine.length) return { costUsd: 0, baselineUsd: now };
  const base = mine.find(r => r.baselineUsd !== undefined)?.baselineUsd ?? 0;
  return { costUsd: Math.max(0, mine.reduce((n, r) => n - (withdrawn.has(r.id) ? 0 : r.costUsd), now - base)) };
}
// Runs `work` only with a work item focused (not a git folder is none); what it throws sets the error status and is logged.
async function focused<T>($: $, work: (lk: Loopkit, proc: Proc, item: string) => Promise<T>): Promise<T | undefined> {
  const proc = procOf($, folder);
  try {
    const lk = loopkit(proc, await agent($));
    const f = await lk.focus().catch((e: Error) => /not a git repository/.test(e.message) ? {} as Focus : Promise.reject(e));
    if (!f.item) return undefined;
    return await work(lk, proc, f.item);
  } catch (e) {
    $.ui.status(ERROR);
    await log(proc, `error: ${(e as Error).message}`);
    return undefined;
  }
}

export const register: Register = (on, options) => {
  folder = typeof options.folder === "string" && options.folder ? options.folder : undefined;

  on("session.start", async ($, e, next) => {
    await $.command.register({ name: "loopkit", description: "loopkit commands on the focused work item (try: /loopkit brief)", argumentHint: "<command>" });
    await focused($, async (lk, proc) => {
      const status = statusLine(await lk.state());
      $.ui.status(status);
      await log(proc, `session.start: core.js loaded; ${status}`);
    });
    return next(e);
  });

  on("prompt.compose", async ($, e, next) => {
    const composed = await next(e);
    const text = await (brief ??= focused($, async (lk, proc) => {
      const b = await lk.brief();
      await log(proc, `prompt.compose: brief of ${b.length} characters`);
      return b;
    }));
    return text ? { sections: [...composed.sections, { id: `${$.plugin.name}:brief`, text, scope: "session" as const }] } : composed;
  });

  on("turn.complete", async ($, e, next) => {
    const r = await next(e);
    if (e.agentId !== undefined) return r;   // a subagent's turn: its parent's turn end checks the work
    brief = undefined;
    await focused($, async (lk, proc, item) => {
      const start = Date.now(), u = e.usage;
      if (u) await lk.noteUsage({ tokens: u.input_tokens + u.output_tokens + u.cache_read_input_tokens + u.cache_creation_input_tokens,
        ...await turnCost($, proc, item) });
      const { send, status } = await lk.turnEnd();
      if (send) $.prompt.submit({ text: send }).catch((x: Error) => log(proc, `prompt.submit refused: ${x.message}`));
      await lk.report("html", `${await own(proc)}/report.html`);
      $.ui.status(status);
      await log(proc, `turn.complete: awaited ${Date.now() - start} ms; ${send ? "findings sent" : "nothing sent"}; ${status}`);
    });
    return r;
  });

  on("command.run", { command: "loopkit" }, async ($, e) => {
    brief = undefined;
    const proc = procOf($, folder);
    const argv = words(e.args).map(a => a === "--pr" ? "--summary" : a);
    // Only the owner's own Enter at the terminal is the person; any other origin, or none, is the agent.
    const owner = e.origin?.kind === "composer" && !recordsNothing(argv);
    let actor = await agent($);
    if (owner) {
      const login = (await $.env.get("LOOPKIT_NAME")) ?? (await proc.run(["gh", "api", "user", "--jq", ".login"], { timeoutMs: 15000 })).stdout.trim();
      if (!login || login.includes("@")) return { text: "loopkit: set LOOPKIT_NAME to your name (not an email), or log in with `gh auth login`" };
      actor = { kind: "person", name: login };
    }
    const { text } = await runCommand(loopkit(proc, actor), argv.length ? argv : ["brief"]);
    await log(proc, `command.run: origin ${e.origin?.kind ?? "none"}, recorded as ${actor.kind}: /loopkit ${argv.slice(0, 2).join(" ")}`);
    return { text };
  });
};
