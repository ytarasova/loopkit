import type { EngineInterface, Register } from "claude-code";
import { clean, createLoopkit, readers, recordsNothing, registry, runCommand, type Actor, type Connector, type Focus, type Loopkit, type Proc } from "./core.js";
import { checking, drawHooks, failed, publish, remember, unsent, writePage } from "./draw";

// The mod is loop control only: every judgement is the library's. It runs in the mod sandbox, which has no process
// global; programs run through $.process.run.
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
// A line in mod.log there, its last 1000 lines kept: what the hooks did, for a mod that seems to do nothing. Never fails a hook.
const log = (proc: Proc, line: string) => proc.run(["sh", "-c", 'd="$(git rev-parse --path-format=absolute --git-common-dir)/loopkit" && mkdir -p "$d" '
  + '&& cat >> "$d/mod.log" && tail -n 1000 "$d/mod.log" > "$d/mod.log.tmp" && mv "$d/mod.log.tmp" "$d/mod.log"'],
  { input: `${new Date().toISOString()} ${line}\n` });
// Splits /loopkit's argument text into words; "..." or '...' keeps spaces. ponytail: no escapes inside quotes.
const words = (s: string) => [...s.matchAll(/"([^"]*)"|'([^']*)'|(\S+)/g)].map(m => m[1] ?? m[2] ?? m[3]!);
// Per load of the module: a reload starts them again.
let folder: string | undefined;                         // the `folder` option: the git working folder, else the session's
let brief: Promise<string | undefined> | undefined;     // the system prompt's brief, until the turn ends or /loopkit runs
const loopkit = (proc: Proc, actor: Actor): Loopkit => createLoopkit({ ...registry(proc, runner(proc)), proc, actor, now: () => new Date(), readers });
const agent = async ($: $): Promise<Actor> => ({ kind: "agent", name: "claude-code", session: await $.session.id() });
// What the session spent since this was last asked: its cumulative cost less the cost last seen, kept with the session's
// id in the session's state, which a reload keeps. Never seen charges nothing: the mod's first sight of the session,
// another session's cost (a resume), a cost above the one now (a clear), or a state that cannot be read or written.
const SEEN = { plugin: "loopkit-mod", key: "costSeenUsd" } as const;
async function spent($: $, start = false): Promise<number> {
  const session = await $.session.id(), now = (await $.session.usage()).cost?.usd ?? 0;
  const seen = (await $.state.get(SEEN).catch(() => undefined))?.value;
  const known = seen?.session === session && seen.usd <= now ? seen.usd : undefined;
  if (start && known !== undefined) return 0;
  return (await $.state.set(SEEN, { session, usd: now }).then(r => r.isSet, () => false)) && known !== undefined ? now - known : 0;
}
// Runs `work` only with a work item focused (not a git folder is none); what it throws sets the error status and is logged.
async function focused<T>($: $, work: (lk: Loopkit, proc: Proc) => Promise<T>): Promise<T | undefined> {
  const proc = procOf($, folder);
  try {
    const lk = loopkit(proc, await agent($));
    const f = await lk.focus().catch((e: Error) => /not a git repository/.test(e.message) ? {} as Focus : Promise.reject(e));
    if (!f.item) return undefined;
    return await work(lk, proc);
  } catch (e) {
    await failed($);
    await log(proc, `error: ${(e as Error).message}`);
    return undefined;
  }
}

export const register: Register = (on, options) => {
  folder = typeof options.folder === "string" && options.folder ? options.folder : undefined;
  drawHooks(on, options);   // the status line and /loopkit's output row, drawn

  on("session.start", async ($, e, next) => {
    await $.command.register({ name: "loopkit", description: "loopkit commands on the focused work item (try: /loopkit brief)", argumentHint: "<command>" });
    await spent($, true).catch(() => undefined);   // keeps the cost now unless one is kept: a start after a reload swallows no turn
    await focused($, async (lk, proc) => {
      const page = await writePage($, lk, proc);   // written now, so the status line's links have somewhere to go
      await log(proc, `session.start: core.js loaded; ${await publish($, { status: await lk.status(), ...(page && { page }) }, e.surface)}`);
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
    const costUsd = await spent($).catch(() => 0);   // asked at every turn end: the cost goes to the item focused now, or to none
    await focused($, async (lk, proc) => {
      const start = Date.now(), u = e.usage;
      if (u) await lk.noteUsage({ tokens: u.input_tokens + u.output_tokens + u.cache_read_input_tokens + u.cache_creation_input_tokens, costUsd });
      await checking($);
      const { send, ran, status } = await lk.turnEnd();
      // Findings the same as the last sent are not sent again while they stay the findings. A run whose findings differ
      // (none: its checks passed, whatever else the work's state) forgets the last sent, so a failure that returns is sent.
      if (!send && ran) await unsent($, undefined);
      const fresh = !!send && await unsent($, send);
      if (fresh) $.prompt.submit({ text: send }).catch((x: Error) => log(proc, `prompt.submit refused: ${x.message}`));
      const page = await writePage($, lk, proc);
      await log(proc, `turn.complete: awaited ${Date.now() - start} ms; ${fresh ? "findings sent" : "nothing sent"}; ${status ? await publish($, { status, ...(page && { page }) }) : ""}`);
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
    const { text, screen } = await runCommand(loopkit(proc, actor), argv.length ? argv : ["brief"]);
    await focused($, async lk => publish($, { status: await lk.status() }));
    await log(proc, `command.run: origin ${e.origin?.kind ?? "none"}, recorded as ${actor.kind}: /loopkit ${argv.slice(0, 2).join(" ")}`);
    return { text: remember(clean(text), screen) };   // no control character from record text reaches the transcript
  });
};
