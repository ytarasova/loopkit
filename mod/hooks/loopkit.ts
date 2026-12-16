import type { EngineInterface, Register } from "claude-code";
import { clean, NAME, recordsNothing, registerHost, runCommand, type Focus, type Loopkit, type Proc } from "./core.js";
import { checking, drawHooks, failed, publish, remember, writePage } from "./draw";
import { levelCommand, ran, setHere, startLevel } from "./levels";
import { pageHooks } from "./pagehooks";
import { agent, ended, HOST, hostHooks, log, loopkit, procOf, setFolder, show, turnEnded } from "./host";

// The mod is loop control only: every judgement is the library's. It runs in the mod sandbox, which has no process
// global; programs run through $.process.run.
type $ = EngineInterface;

// Splits /loopkit's argument text into words; "..." or '...' keeps spaces. ponytail: no escapes inside quotes.
const words = (s: string) => [...s.matchAll(/"([^"]*)"|'([^']*)'|(\S+)/g)].map(m => m[1] ?? m[2] ?? m[3]!);
// Per load of the module: a reload starts it again.
let brief: Promise<string | undefined> | undefined;     // the system prompt's brief, until the turn ends or /loopkit runs
// What the session spent since this was last asked: its cumulative cost less the cost last seen, kept with the session's
// id in the session's state, which a reload keeps. Never seen charges nothing: the mod's first sight of the session,
// another session's cost (a resume), a cost above the one now (a clear), or a state that cannot be read or written.
const SEEN = { plugin: "loopkit", key: "costSeenUsd" } as const;
async function spent($: $, start = false): Promise<number> {
  const session = await $.session.id(), now = (await $.session.usage()).cost?.usd ?? 0;
  const seen = (await $.state.get(SEEN).catch(() => undefined))?.value;
  const known = seen?.session === session && seen.usd <= now ? seen.usd : undefined;
  if (start && known !== undefined) return 0;
  return (await $.state.set(SEEN, { session, usd: now }).then(r => r.isSet, () => false)) && known !== undefined ? now - known : 0;
}
// Runs `work` only with a work item focused (not a git folder is none); what it throws sets the error status and is logged.
async function focused<T>($: $, work: (lk: Loopkit, proc: Proc) => Promise<T>): Promise<T | undefined> {
  const proc = procOf($);
  try {
    const lk = loopkit($, proc, await agent($));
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
  const folder = typeof options.folder === "string" && options.folder ? options.folder : undefined;
  setFolder(folder);
  setHere(folder);
  drawHooks(on, options);   // the status line and /loopkit's output row, drawn
  hostHooks(on);            // a tool call reports what the agent did, and carries what the core delivered to it
  pageHooks(on);            // a finish or a close on an out-of-date page is refused with the fix

  on("session.start", async ($, e, next) => {
    if (!folder) setHere(e.cwd);
    await $.command.register({ name: "loopkit", description: "loopkit commands on the focused work item (try: /loopkit brief)", argumentHint: "<command>" });
    await spent($, true).catch(() => undefined);   // keeps the cost now unless one is kept: a start after a reload swallows no turn
    await focused($, async (lk, proc) => {
      await registerHost(proc, HOST);              // the mod says it is a host in use here, for doctor
      const page = await writePage($, lk, proc);   // written now, so the status line's links have somewhere to go
      await log(proc, `session.start: core.js loaded; ${await publish($, { status: await lk.status(), ...(page && { page }) }, e.surface)}`);
    });
    await startLevel($);   // the level's loop starts again here: a reload or restart is how it survives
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
    if (e.agentId !== undefined) { await ended($, e.agentId); return r; }   // a subagent's turn: a worker that ended
    brief = undefined;
    await ran($, e.durationMs);   // a turn that started before the last fire's submit is not that fire's run
    const costUsd = await spent($).catch(() => 0);   // asked at every turn end: the cost goes to the item focused now, or to none
    await focused($, async (lk, proc) => {
      const start = Date.now(), u = e.usage;
      if (u) await lk.noteUsage({ tokens: u.input_tokens + u.output_tokens + u.cache_read_input_tokens + u.cache_creation_input_tokens, costUsd })
        .catch(async (err: unknown) => log(proc, `turn.complete: usage not noted: ${err instanceof Error ? err.message : "refused"}`));   // a refused cost never stops the check
      await checking($);
      const did = await turnEnded($, lk, proc);
      await log(proc, `turn.complete: awaited ${Date.now() - start} ms; ${did}; ${await show($, lk, proc)}`);
    });
    return r;
  });

  on("command.run", { command: "loopkit" }, async ($, e) => {
    brief = undefined;
    const proc = procOf($);
    const argv = words(e.args).map(a => a === "--pr" ? "--summary" : a);
    if (argv[0] === "level") return { text: await levelCommand($, argv.slice(1)) };
    // Only the owner's own Enter at the terminal is the person; any other origin, or none, is the agent.
    const owner = e.origin?.kind === "composer" && !recordsNothing(argv);
    let actor = await agent($);
    if (owner) {
      const login = (await $.env.get("LOOPKIT_NAME")) ?? (await proc.run(["gh", "api", "user", "--jq", ".login"], { timeoutMs: 15000 })).stdout.trim();
      if (!login || !NAME.test(login)) return { text: "loopkit: set LOOPKIT_NAME to your name (not an email: letters, digits, spaces and - ' . _, at most 64), or log in with `gh auth login`" };
      actor = { kind: "person", name: login };
    }
    const { text, screen } = await runCommand(loopkit($, proc, actor), argv.length ? argv : ["brief"]);
    await focused($, async lk => publish($, { status: await lk.status() }));
    await log(proc, `command.run: origin ${e.origin?.kind ?? "none"}, recorded as ${actor.kind}: /loopkit ${argv.slice(0, 2).join(" ")}`);
    return { text: remember(clean(text), screen) };   // no control character from record text reaches the transcript
  });
};
