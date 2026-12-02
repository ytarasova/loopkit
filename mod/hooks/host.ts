import { atom, update, type EngineInterface, type On } from "claude-code";
import { createLoopkit, readers, registry, type Actor, type Connector, type Delivery, type Loopkit, type Proc } from "./core.js";
import { failed, publish, writePage } from "./draw";
import type { LoopkitQueue, LoopkitQueues } from "../types/index";

// The mod as a host (spec §6): it maps the session's events to triggers, and carries what the core delivers to the
// channels it has. It holds no policy: what goes to whom, and when it changed, is the core's (deliveries()); what runs,
// how often and how many at once is the runner's. It holds one queue per agent and nothing else.
type $ = EngineInterface;

// Per load of the module: a reload starts it again.
let folder: string | undefined;   // the `folder` option: the git working folder, else the session's
export const setFolder = (f: string | undefined) => { folder = f; };

/** $.process.run as loopkit's Proc, in `cwd` (else the `folder` option, else the session's folder). Its rejection (cannot start, or past timeoutMs) answers 127. */
export function procOf($: $, cwd = folder): Proc {
  return {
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
  };
}
const runner = (proc: Proc): Connector => ({ name: "claude-code", kind: "process", check: async () => (r => r.code === 0
  ? { ok: true, detail: "runs programs through the mod API" } : { ok: false, detail: `cannot run programs: ${r.stderr.trim()}` })(await proc.run(["sh", "-c", "exit 0"])) });
// A line in mod.log there, its last 1000 lines kept: what the hooks did, for a mod that seems to do nothing. Never fails a hook.
export const log = (proc: Proc, line: string) => proc.run(["sh", "-c", 'd="$(git rev-parse --path-format=absolute --git-common-dir)/loopkit" && mkdir -p "$d" '
  + '&& cat >> "$d/mod.log" && tail -n 1000 "$d/mod.log" > "$d/mod.log.tmp" && mv "$d/mod.log.tmp" "$d/mod.log"'],
  { input: `${new Date().toISOString()} ${line}\n` });
export const loopkit = (proc: Proc, actor: Actor): Loopkit => createLoopkit({ ...registry(proc, runner(proc)), proc, actor, now: () => new Date(), readers });
export async function agent($: $): Promise<Actor> { return { kind: "agent", name: "claude-code", session: await $.session.id() }; }
/** The report page written and the status line drawn; gives the status line's text, for the log. */
export async function show($: $, lk: Loopkit, proc: Proc) {
  const page = await writePage($, lk, proc);
  return publish($, { status: await lk.status(), ...(page && { page }) });
}
/** The same for the session's own folder and focus, whichever folder a row ran in: the status line is the session's. */
async function redraw($: $) {
  const proc = procOf($), lk = loopkit(proc, await agent($));
  return (await lk.focus()).item ? show($, lk, proc) : "";
}

// The session's own loop: events with no agentId.
const MAIN = "";
// The tools that write a file, and the input that names it.
const WRITES: Record<string, string> = { Edit: "file_path", Write: "file_path", MultiEdit: "file_path", NotebookEdit: "notebook_path" };
const COMMIT = /\bgit\b[^|;&\n]*\bcommit\b/;
// An agent at work: one that ended, or idles waiting for a message, works nothing now.
const LIVE = ["pending", "running", "waiting"];

/**
 * One queue per agent, in the session's state so a reload keeps it: lines for its next tool result (worker); lines for
 * its turn end (orchestrator); its tool calls so far, which the `steps` trigger counts. A subagent's queue exists from
 * its first tool call to its turn's end.
 */
const QUEUES = atom({ plugin: "loopkit-mod", key: "queues" } as const, {} as LoopkitQueues);
const EMPTY: LoopkitQueue = { worker: [], orchestrator: [], steps: 0 };
/** Changes the agent's queue (made when absent, unless `only`: an agent with no queue has ended); gives it as it was. */
async function onQueue($: $, who: string, change: (q: LoopkitQueue) => LoopkitQueue, only = false): Promise<LoopkitQueue | undefined> {
  let was: LoopkitQueue | undefined;
  await update($, QUEUES, qs => {
    was = qs[who] ?? (only ? undefined : EMPTY);
    return was ? { ...qs, [who]: change(was) } : qs;
  });
  return was;
}
const named = (who: string) => who === MAIN ? "the session" : `agent ${who}`;
type Fire = Parameters<Loopkit["fire"]>[0];

/** Where an agent works and who works the iteration above it (the agent that started it, else the session). */
async function placeOf($: $, who: string): Promise<{ cwd?: string; parent?: string }> {
  if (who === MAIN) return {};
  const a = (await $.agent.list()).find(x => x.id === who);
  return { ...(a?.cwd && { cwd: a.cwd }), parent: a?.parentId ?? MAIN };
}

/**
 * Carries deliveries to the channels this host has: the worker's to its next tool result, the orchestrator's to the
 * session's turn end, or a subagent orchestrator's next tool result (none when the worker is its own orchestrator).
 * A worker that ended has no queue: its lines are dropped.
 * The person's channel is the status line, drawn again after the firing. Gives the count carried, for the log.
 */
async function carry($: $, who: string, parent: string | undefined, deliver: Delivery[]) {
  let n = 0;
  for (const d of deliver) {
    const to = d.to === "worker" ? who : d.to === "orchestrator" && parent !== undefined && parent !== who ? parent : undefined;
    if (to === undefined) continue;
    const kind = d.to === "worker" ? "worker" : "orchestrator";
    // A worker that is a subagent with no queue has ended; the session and an orchestrator always take the line.
    if (await onQueue($, to, q => ({ ...q, [kind]: [...q[kind], d.text] }), kind === "worker" && who !== MAIN)) n++;
  }
  return n;
}

/** A path as the work names it, from the top of its folder (either spelling given); one outside is kept as given. */
const relative = (path: string, tops: (string | undefined)[]) => {
  const top = tops.map(t => t?.replace(/\/$/, "")).find(t => t && path.startsWith(`${t}/`));
  return top ? path.slice(top.length + 1) : path;
};

/**
 * The git working folder an agent in `cwd` works, and its top: `cwd` when it is in one; else the session's (the
 * `folder` option), as for an agent with no worktree of its own that works the session's folder. None: not a git folder.
 */
async function folderOf($: $, cwd: string | undefined): Promise<{ proc: Proc; cwd?: string; top: string } | undefined> {
  for (const at of cwd ? [cwd, undefined] : [undefined]) {
    const proc = procOf($, at), r = await proc.run(["git", "rev-parse", "--show-toplevel"]);
    if (r.code === 0) return { proc, ...(at && { cwd: at }), top: r.stdout.trim() };
  }
  return undefined;
}

/** Fires an agent's triggers in its folder; carries what comes back, and draws the status line when a row ran. */
async function report($: $, who: string, at: string | undefined, parent: string | undefined, fired: Fire[]) {
  const where = await folderOf($, at);
  if (!where) return;
  const { proc, cwd, top } = where;
  try {
    // The session's own calls, as its turn end, leave a folder another live agent works to that agent.
    if (who === MAIN && await worked($, proc)) return;
    const lk = loopkit(proc, await agent($));
    if (!(await lk.focus()).item) return;
    for (const x of fired) {
      const r = await lk.fire(x.paths ? { ...x, paths: x.paths.map(p => relative(p, [top, cwd])) } : x);
      if (!r.ran && !r.deliver.length) continue;
      const n = await carry($, who, parent, r.deliver);
      await log(proc, `${x.on} by ${named(who)}${cwd ? ` in ${cwd}` : ""}: ${r.judged.map(j => `${j.judge.name} ${j.status}`).join(", ") || "nothing ran"}; `
        + `carried ${n} of ${r.deliver.length} (${r.deliver.map(d => d.to).join(", ") || "none"}); ${r.ran ? await redraw($) : ""}`);
    }
  } catch (e) {
    await failed($);
    await log(proc, `error: ${(e as Error).message}`);
  }
}

/** Which agent other than the session's own loop is live in this folder, if any: the session's calls and turn end leave it to them. */
async function worked($: $, proc: Proc): Promise<string | undefined> {
  const live = (await $.agent.list()).filter(a => LIVE.includes(a.status));
  if (!live.length) return undefined;
  const here = (await proc.run(["git", "rev-parse", "--show-toplevel"])).stdout.trim();
  for (const a of live) if ((await folderOf($, a.cwd))?.top === here) return a.id;
  return undefined;
}

/** The host's hook: each tool call reports change, steps and commit in its agent's folder, and carries the worker's lines. */
export function hostHooks(on: On) {
  // After each tool call: what the agent did is reported in its folder, never holding the call; what the core
  // delivered to this agent since its last call rides on this call's result. A classic PostToolUse, not tool.call: a
  // tool.call hook holds every call it may match, and turns off a call's move to the background.
  on("classic.PostToolUse", async ($, e, next) => {
    const r = await next(e);
    const who = e.agent_id ?? MAIN;
    // Its lines are taken and its step counted in one change. A subagent's turn end is its end: its lines as
    // orchestrator ride on its next tool result too.
    const q = (await onQueue($, who, q => ({ worker: [], orchestrator: who === MAIN ? q.orchestrator : [], steps: q.steps + 1 })))!;
    const input = (typeof e.tool_input === "object" && e.tool_input ? e.tool_input : {}) as Record<string, unknown>;
    const file = input[WRITES[e.tool_name] ?? ""];
    const fired: Fire[] = [];
    if (typeof file === "string") fired.push({ on: "change", paths: [file] });
    fired.push({ on: "steps", steps: q.steps + 1 });
    if (e.tool_name === "Bash" && COMMIT.test(String(input.command ?? ""))) fired.push({ on: "commit" });
    // Not awaited: a run on a change takes as long as the tests; the agent works on meanwhile.
    $.clock.after(0, () => void placeOf($, who).then(p => report($, who, who === MAIN ? undefined : p.cwd ?? e.cwd, p.parent, fired),
      (x: Error) => log(procOf($), `error: ${x.message}`)));
    const lines = [...q.worker, ...who === MAIN ? [] : q.orchestrator];
    if (!lines.length) return r;
    return { ...r, additionalContext: [...r.additionalContext ?? [], ...lines.map(t => `loopkit: ${t}`)] };
  });
}

/** A subagent's turn ended: it is a worker that ended. Its queue goes; nothing fires for it. */
export async function ended($: $, agentId: string) {
  await update($, QUEUES, qs => Object.fromEntries(Object.entries(qs).filter(([k]) => k !== agentId)));
}

/**
 * The session's own turn ended: it fires turn-end in its folder, unless another live agent works that folder; its
 * deliveries wait for its next tool result; the lines it has as orchestrator go to it now, as a row it reads at its
 * next request, which starts no turn. Gives what it did, for the log.
 */
export async function turnEnded($: $, lk: Loopkit, proc: Proc): Promise<string> {
  const by = await worked($, proc);
  const t = by ? undefined : await lk.turnEnd();
  const n = t?.deliver ? await carry($, MAIN, undefined, t.deliver) : 0;
  const lines = (await onQueue($, MAIN, q => ({ ...q, orchestrator: [] })))!.orchestrator;
  if (lines.length) await $.session.append({ message: { type: "user", content: [{ type: "text", text: lines.map(l => `loopkit: ${l}`).join("\n") }] } })
    .catch((x: Error) => log(proc, `session.append refused: ${x.message}`));
  return `${by ? `skipped, ${named(by)} works this folder` : `${t?.ran ? "rows ran" : "nothing ran"}, carried ${n} of ${t?.deliver?.length ?? 0}`}; `
    + `${lines.length} line${lines.length === 1 ? "" : "s"} to the session as orchestrator`;
}
