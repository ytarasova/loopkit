import { atom, read, update, type EngineInterface, type On } from "claude-code";
import { CI_PROBE, ciIn, createLoopkit, hostSession, pagesFrom, readers, registry, type Connector, type Delivery, type Host, type Loopkit, type Ports, type Proc, type StatusFacts, type Writer } from "./core.js";
import { failed, publish, writePage } from "./draw";
import type { LoopkitQueue, LoopkitQueues } from "../types/index";

// The mod as a host (spec §6): it maps the session's events to triggers, and carries what the core delivers to the
// channels it has. It holds no policy: what goes to whom, and when it changed, is the core's (deliveries()); what runs,
// how often and how many at once is the runner's. It holds one queue per agent and nothing else.
type $ = EngineInterface;

// Per load of the module: a reload starts it again.
let folder: string | undefined;   // the `folder` option: the git working folder, else the session's
let ci: Promise<boolean> | undefined;   // whether a CI marker is set (inCI), read once
export const setFolder = (f: string | undefined) => { folder = f; ci = undefined; };   // at each load (register)

/** $.process.run as loopkit's Proc, in `cwd` (else the `folder` option, else the session's folder). Its rejection (cannot start, or past timeoutMs) answers 127. */
export function procOf($: $, cwd = folder): Proc & { cwd?: string } {
  return {
    cwd,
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
/**
 * Whether a CI marker is set in the environment the session's programs inherit. $.env.get takes only names spelled out,
 * so the CLI's one table is read through a program that prints each marker set (CI_PROBE, read by ciIn). Read once per
 * load. The program not run: CI, for want of knowing.
 */
const inCI = (proc: Proc) => ci ??= proc.run(CI_PROBE).then(ciIn);
/**
 * Whether a person drives this session (Ports.interactive): it draws somewhere (a terminal, Desktop; a `-p` run or the
 * SDK draws nowhere, with no person present) and no CI marker is set.
 */
async function personDrives($: $, proc: Proc): Promise<boolean> {
  return (await $.session.surfaces().catch(() => [])).length > 0 && !await inCI(proc);
}
// Where a person drives the session, a working blueprint's programs give feedback here (runner.ts asks only then).
export function loopkit($: $, proc: Proc, actor: Writer): Loopkit {
  // The pages (LOOPKIT_PAGES, LOOPKIT_PAGE_LAG), the session this one works for (LOOPKIT_SESSION) and the terminal's own
  // name (tmux) come from the environment as agent() last read it. A setting that cannot be read leaves the pages out.
  const e = env;
  let pages: Ports["pages"];
  try { pages = pagesFor(e, proc); } catch (x) { void log(proc, `pages not wired: ${(x as Error).message}`); }
  const lk = createLoopkit({ ...registry(proc, runner(proc)), proc, actor, now: () => new Date(), readers, interactive: () => personDrives($, proc),
    ...(pages && { pages }), ...(e.LOOPKIT_SESSION && { session: e.LOOPKIT_SESSION }), host: () => hostSession(e, proc) });
  return { ...lk, status: async () => withPages(lk, proc, await lk.status(), e) };
}
// The pages port, built once per environment and folder, not per turn: it runs its programs through the proc of the latest call.
const wired = new Map<string, { pages: NonNullable<Ports["pages"]>; at: { proc: Proc } }>();
function pagesFor(e: Record<string, string | undefined>, proc: Proc & { cwd?: string }): NonNullable<Ports["pages"]> {
  const key = JSON.stringify([e.LOOPKIT_PAGES, e.LOOPKIT_PAGE_LAG, proc.cwd]), hit = wired.get(key);
  if (hit) { hit.at.proc = proc; return hit.pages; }
  const at = { proc }, pages = pagesFrom(e, { run: (argv, opts) => at.proc.run(argv, opts) });   // a setting that does not read is not kept
  wired.set(key, { pages, at });
  return pages;
}
/**
 * The status facts, with the page counts when this session has a page: decisions and finished for an L1, an L2 or a
 * session whose level is not known, never for a known L3. A failure to read the pages leaves the counts out, one line in
 * the log; it never blocks the turn.
 */
async function withPages(lk: Loopkit, proc: Proc, status: StatusFacts, e: Record<string, string | undefined>): Promise<StatusFacts> {
  try {
    const counts = await lk.pageCounts();
    if (!counts) return status;
    return { ...status, pages: /^l?3$/i.test(e.LOOPKIT_LEVEL ?? "") ? { ...counts, decisions: 0, handedOff: 0 } : counts };
  } catch (x) {
    await log(proc, `page counts left out: ${(x as Error).message}`);
    return status;
  }
}
// The settings the mod reads from the session's environment, as the last agent() read them: $.env.get is asynchronous,
// loopkit() is not. Each name is spelled out, as $.env.get takes them.
let env: Record<string, string | undefined> = {};
async function readEnv($: $) {
  env = { LOOPKIT_PAGES: await $.env.get("LOOPKIT_PAGES"), LOOPKIT_PAGE_LAG: await $.env.get("LOOPKIT_PAGE_LAG"), LOOPKIT_SESSION: await $.env.get("LOOPKIT_SESSION"),
    LOOPKIT_LEVEL: await $.env.get("LOOPKIT_LEVEL"), TMUX: await $.env.get("TMUX"), TMUX_PANE: await $.env.get("TMUX_PANE") };
}
export async function agent($: $): Promise<Writer> { await readEnv($).catch(() => undefined); return { kind: "agent", name: "claude-code", session: await $.session.id() }; }
/** The report page written and the status line drawn; gives the status line's text, for the log. */
export async function show($: $, lk: Loopkit, proc: Proc) {
  const page = await writePage($, lk, proc);
  return publish($, { status: await lk.status(), ...(page && { page }) });
}
/** The same for the session's own folder and focus, whichever folder a row ran in: the status line is the session's. */
async function redraw($: $) {
  const proc = procOf($), lk = loopkit($, proc, await agent($));
  return (await lk.focus()).item ? show($, lk, proc) : "";
}

/** The mod as a host, for doctor: what it fires and the roles it carries to. It says so in the repo at each session's start. */
export const HOST: Host = { name: "claude-code", fires: ["turn-end", "change", "steps", "commit"], channels: ["worker", "orchestrator", "person"] };

// The session's own loop: events with no agentId.
const MAIN = "";
// The tools that write a file, and the input that names it.
const WRITES: Record<string, string> = { Edit: "file_path", Write: "file_path", MultiEdit: "file_path", NotebookEdit: "notebook_path" };
// An agent at work: one that ended, or idles waiting for a message, works nothing now.
const LIVE = ["pending", "running", "waiting"];

/**
 * One queue per agent, in the session's state so a reload keeps it: lines for its next tool result (worker); lines for
 * its turn end (orchestrator); its tool calls so far, which the `steps` trigger counts; and the folder it last wrote
 * in, where it works. A subagent's queue exists from its first tool call to its turn's end.
 */
const QUEUES = atom({ plugin: "loopkit", key: "queues" } as const, {} as LoopkitQueues);
const EMPTY: LoopkitQueue = { worker: [], orchestrator: [], steps: 0 };
/** Changes the agent's queue (made when absent, unless `only`: then an absent queue stays absent); gives it as it was. */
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

/** Who works the iteration above an agent's: the agent that started it, else the session; and the agent's own folder. */
async function placeOf($: $, who: string): Promise<{ cwd?: string; parent?: string }> {
  if (who === MAIN) return {};
  const a = (await $.agent.list()).find(x => x.id === who);
  return { ...(a?.cwd && { cwd: a.cwd }), parent: a?.parentId ?? MAIN };
}

/**
 * Carries deliveries to the channels this host has: the worker's to its next tool result, the orchestrator's to the
 * session's turn end, or a subagent orchestrator's next tool result (none when the worker is its own orchestrator).
 * A subagent with no queue has ended: a line for it is dropped. The person's channel is the status line, drawn again
 * after a run. The orchestrator's queue keeps which (folder, iteration, row) it was told of, not text: when its line
 * is carried, the core says it from the records then (orchestrated). Gives the count carried, for the log.
 */
async function carry($: $, who: string, parent: string | undefined, top: string, deliver: Delivery[]) {
  let n = 0;
  for (const d of deliver) {
    const to = d.to === "worker" ? who : d.to === "orchestrator" && parent !== undefined && parent !== who ? parent : undefined;
    if (to === undefined) continue;
    const add = d.to === "worker" ? (q: LoopkitQueue) => ({ ...q, worker: [...q.worker, d.text] })
      : (q: LoopkitQueue) => ({ ...q, orchestrator: [...q.orchestrator, { top, iteration: d.iteration, row: d.row }] });
    if (await onQueue($, to, add, to !== MAIN)) n++;
  }
  return n;
}
/**
 * The orchestrator's lines, when they are carried: per folder, the core gives the latest state of each (iteration,
 * row) it was told of, so several red-then-clean cycles are one line, and one red again since is none.
 */
async function orchestrated($: $, who: string, queued: LoopkitQueue["orchestrator"]): Promise<string[]> {
  // An entry an earlier copy of the mod left (a line of text, before a reload) is not one: it is dropped.
  const told = queued.filter(t => typeof t === "object" && t !== null && [t.top, t.iteration, t.row].every(x => typeof x === "string"));
  const lines: string[] = [];
  for (const top of new Set(told.map(t => t.top))) {
    const mine = told.filter(t => t.top === top);
    try {
      lines.push(...await loopkit($, procOf($, top), await agent($)).orchestrate(mine));
    } catch (e) {
      // That folder's records cannot be read now: what it was told goes back on the queue, for the next time it is
      // carried. A folder that is no git folder any more (a worktree removed) is gone for good: its entries go too.
      const gone = !(await topOf($, top));
      if (!gone) await onQueue($, who, q => ({ ...q, orchestrator: [...mine, ...q.orchestrator] }), true);
      await log(procOf($), `orchestrator lines for ${named(who)} from ${top} ${gone ? "dropped: no git folder there now" : "wait"}: ${(e as Error).message}`);
    }
  }
  return lines;
}

/** The top of the git working folder `dir` is in (the session's folder when none is given); undefined: in none. */
async function topOf($: $, dir?: string): Promise<string | undefined> {
  return (await placeIn($, dir))?.top;
}
/**
 * The top of the git working folder `dir` is in, and `dir`'s path from that top (git's own answer, so a folder reached
 * through a link, /tmp for /private/tmp, still reads right); undefined: in none.
 */
async function placeIn($: $, dir?: string): Promise<{ top: string; prefix: string } | undefined> {
  const r = await procOf($, dir).run(["git", "rev-parse", "--show-toplevel", "--show-prefix"]);
  const [top, prefix = ""] = r.stdout.split("\n");
  return r.code === 0 && top?.trim() ? { top: top.trim(), prefix: prefix.trim() } : undefined;
}
const dirOf = (path: string) => path.replace(/\/[^/]*$/, "") || "/";
const join = (base: string | undefined, path: string) => path.startsWith("/") || !base ? path : `${base.replace(/\/$/, "")}/${path}`;

/**
 * The folder a shell command commits in, when one of its commands is `git [options] commit`: its `-C` folder, after any
 * `cd` before it, from `cwd`. Undefined: it commits nothing (`git commit-tree` and `git log --grep commit` included).
 */
function commitsIn(command: string, cwd: string): string | undefined {
  let at = cwd;
  for (const part of command.split(/&&|\|\||[;|\n]/)) {
    const w = part.trim().split(/\s+/);
    while (w[0] && /^[A-Za-z_]\w*=/.test(w[0])) w.shift();   // VAR=value before the command
    if (w[0] === "cd" && w[1]) { at = join(at, w[1]); continue; }
    if (w[0] !== "git") continue;
    let i = 1, dir = at;
    for (; w[i]?.startsWith("-"); i += w[i] === "-C" || w[i] === "-c" ? 2 : 1) if (w[i] === "-C") dir = join(dir, w[i + 1] ?? "");
    if (w[i] === "commit") return dir;
  }
  return undefined;
}

/** Which live agent other than the session's own loop last wrote in this folder, if any: the session leaves it to them. */
async function worked($: $, top: string): Promise<string | undefined> {
  const live = new Set((await $.agent.list()).filter(a => LIVE.includes(a.status)).map(a => a.id));
  return Object.entries(await read($, QUEUES) ?? {}).find(([id, q]) => id !== MAIN && live.has(id) && q.folder === top)?.[0];
}

/**
 * Fires one trigger in a folder, as the agent's; carries what comes back, redraws the status line after a run, and logs
 * it. `quiet` (a step): logged only when a row ran.
 */
async function fireIn($: $, who: string, parent: string | undefined, top: string, x: Fire, quiet = false) {
  const proc = procOf($, top), at = `${x.on} by ${named(who)} in ${top}`;
  try {
    const by = who === MAIN ? await worked($, top) : undefined;
    if (by) return void (quiet || await log(proc, `${at}: left to ${named(by)}, which works this folder`));
    const lk = loopkit($, proc, await agent($));
    if (!(await lk.focus()).item) return void (quiet || await log(proc, `${at}: no work item is focused there; nothing judged`));
    const r = await lk.fire(x);
    if (r.unread?.length) await log(proc, `${at}: work items not read for the blueprint in use: ${r.unread.join("; ")}`);
    if (quiet && !r.ran && !r.deliver.length) return;
    const n = await carry($, who, parent, top, r.deliver);
    const status = r.ran ? await redraw($) : "";
    const judged = r.judged.map(j => `${j.judge.name} ${j.status}`).join(", ") || `no module on ${x.on}${x.paths ? ` matches ${x.paths.join(", ")}` : ""}`;
    await log(proc, `${at}: ${judged}; carried ${n} of ${r.deliver.length} (${r.deliver.map(d => d.to).join(", ") || "none"})${status && `; ${status}`}`);
  } catch (e) {
    await failed($);
    await log(proc, `error: ${(e as Error).message}`);
  }
}

/**
 * Reports what one tool call of an agent did. A write (a file, a commit) is reported in the folder of what it wrote,
 * from the top of its git working folder, which the agent then works; one in no git folder is logged and judged
 * nowhere. A step is reported where the agent works: a subagent, the folder it last wrote in; the session, its own.
 * A subagent that has written nothing (a read-only one) is no worker: it fires no step and holds no folder.
 */
async function report($: $, who: string, call: { file?: string; commit?: string; steps: number; cwd: string }) {
  const p = await placeOf($, who);
  const writes: [Fire, string][] = [...call.file !== undefined ? [[{ on: "change", paths: [call.file] }, dirOf(call.file)] as [Fire, string]] : [],
    ...call.commit !== undefined ? [[{ on: "commit" }, call.commit] as [Fire, string]] : []];
  for (const [x, dir] of writes) {
    const at = await placeIn($, dir);
    if (!at) { await log(procOf($), `${x.on} by ${named(who)}: ${x.paths?.[0] ?? dir} is in no git working folder; nothing judged`); continue; }
    await onQueue($, who, q => ({ ...q, folder: at.top }), who !== MAIN);
    await fireIn($, who, p.parent, at.top, x.paths ? { ...x, paths: x.paths.map(f => `${at.prefix}${f.slice(dir.length + 1)}`) } : x);
  }
  // A subagent that has written nothing is no worker: its steps fire nowhere. The session's fire in its own folder.
  const top = who === MAIN ? await topOf($) : (await read($, QUEUES) ?? {})[who]?.folder;
  if (top) await fireIn($, who, p.parent, top, { on: "steps", steps: call.steps }, true);
}

/** The host's hook: each tool call reports change, steps and commit where it acted, and carries the agent's lines. */
export function hostHooks(on: On) {
  // After each tool call: what the agent did is reported, never holding the call; what the core delivered to this
  // agent since its last call rides on this call's result. A classic PostToolUse, not tool.call: a tool.call hook
  // holds every call it may match, and turns off a call's move to the background.
  on("classic.PostToolUse", async ($, e, next) => {
    const r = await next(e);
    const who = e.agent_id ?? MAIN;
    // Its lines are taken and its step counted in one change. A subagent's turn end is its end: its lines as
    // orchestrator ride on its next tool result too.
    const q = (await onQueue($, who, q => ({ ...q, worker: [], orchestrator: who === MAIN ? q.orchestrator : [], steps: q.steps + 1 })))!;
    const input = (typeof e.tool_input === "object" && e.tool_input ? e.tool_input : {}) as Record<string, unknown>;
    const file = input[WRITES[e.tool_name] ?? ""];
    const call = { ...typeof file === "string" && { file: join(e.cwd, file) }, steps: q.steps + 1, cwd: e.cwd,
      ...e.tool_name === "Bash" && { commit: commitsIn(String(input.command ?? ""), e.cwd) } };
    if (call.commit === undefined) delete call.commit;
    // Not awaited: a run on a change takes as long as the tests; the agent works on meanwhile.
    $.clock.after(0, () => void report($, who, call).catch((x: Error) => log(procOf($), `error: ${x.message}`)));
    const lines = [...q.worker, ...who === MAIN ? [] : await orchestrated($, who, q.orchestrator)];
    if (!lines.length) return r;
    return { ...r, additionalContext: [...r.additionalContext ?? [], ...lines.map(t => `loopkit: ${t}`)] };
  });
}

/** A subagent's turn ended: it is a worker that ended. Its queue goes; nothing more is carried to it. */
export async function ended($: $, agentId: string) {
  await update($, QUEUES, qs => Object.fromEntries(Object.entries(qs).filter(([k]) => k !== agentId)));
}

/**
 * The session's own turn ended: it fires turn-end in its folder, unless a live agent works that folder; its
 * deliveries wait for its next tool result; the lines it has as orchestrator go to it now, as a row it reads at its
 * next request, which starts no turn. Gives what it did, for the log.
 */
export async function turnEnded($: $, lk: Loopkit, proc: Proc): Promise<string> {
  const top = await topOf($), by = top && await worked($, top);
  const t = by ? undefined : await lk.turnEnd();
  const n = t?.deliver && top ? await carry($, MAIN, undefined, top, t.deliver) : 0;
  const lines = await orchestrated($, MAIN, (await onQueue($, MAIN, q => ({ ...q, orchestrator: [] }), true))?.orchestrator ?? []);
  if (lines.length) await $.session.append({ message: { type: "user", content: [{ type: "text", text: lines.map(l => `loopkit: ${l}`).join("\n") }] } })
    .catch((x: Error) => log(proc, `session.append refused: ${x.message}`));
  return `${by ? `skipped, ${named(by)} works this folder` : `${t?.ran ? "modules ran" : "nothing ran"}, carried ${n} of ${t?.deliver?.length ?? 0}`}; `
    + `${lines.length} line${lines.length === 1 ? "" : "s"} to the session as orchestrator`;
}
