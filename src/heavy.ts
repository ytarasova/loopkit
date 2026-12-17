// `loopkit heavy <who> <command...>`: run a heavy check in one of a few machine-wide slots, and `loopkit heavy status`.
// A slot is a folder taken with an atomic mkdir; the paths are those of the shell script ~/.local/bin/heavy, so both share slots.
// First come, first served, in the script's queue: a waiter's ticket is a file `<epoch seconds>-<pid>` in `<base>.queue`,
// and only as many of the oldest live tickets as there are free slots may take one.
// It sits beside registry.ts, the other composition root that uses node: it is no port of the core.
import { spawn, spawnSync } from "node:child_process";
import { mkdirSync, readdirSync, readFileSync, rmdirSync, rmSync, statSync, writeFileSync } from "node:fs";
import { homedir, constants } from "node:os";
import { basename, join } from "node:path";
import { NAME } from "./core/records";

const USAGE = "usage: loopkit heavy <who> <command...> | loopkit heavy status";
const STALE_NO_PID_MS = 60 * 60 * 1000;
type Env = Record<string, string | undefined>;

const slotDir = (base: string, i: number) => (i === 1 ? base : `${base}.${i}`);
const ownerOf = (dir: string) => { try { return readFileSync(join(dir, "owner"), "utf8").trim(); } catch { return undefined; } };
/** A slot count: a whole number from 1 to 999, else undefined. */
const slots = (n: number) => (Number.isInteger(n) && n >= 1 && n <= 999 ? n : undefined);
const fromEnv = (s: string | undefined) => (s !== undefined && /^\d{1,3}$/.test(s) ? slots(Number(s)) : undefined);
const alive = (pid: number) => { try { process.kill(pid, 0); return true; } catch (e) { return (e as NodeJS.ErrnoException).code !== "ESRCH"; } };
const sleep = (ms: number) => new Promise<void>(r => setTimeout(r, ms));
/** The queue's ticket names, oldest first as `sort -n` gives them: by the leading number, a tie by the whole name's bytes. */
const tickets = (queue: string) => {
  let names: string[] = [];
  try { names = readdirSync(queue); } catch { /* no queue yet */ }
  return names.sort((a, b) => (parseFloat(a) || 0) - (parseFloat(b) || 0) || (a < b ? -1 : a > b ? 1 : 0));
};
/** What holds a slot, as status and the waiting list say it. */
const holder = (dir: string) => {
  const owner = ownerOf(dir);
  if (owner) return owner;
  try { statSync(dir); return "taken, no owner yet"; } catch { return "free"; }
};

/** Removes the slot when its owner file still says `seen` (undefined: has none): a slot another run took meanwhile stays. */
function clear(dir: string, seen: string | undefined): boolean {
  if (ownerOf(dir) !== seen) return false;
  rmSync(join(dir, "owner"), { force: true });
  try { rmdirSync(dir); } catch { /* not empty or gone */ }
  return true;
}

/** Clears the slot when its holder is gone (its pid is dead, or it has no pid and is over 60 minutes old); true when it did. */
function stale(dir: string): boolean {
  const owner = ownerOf(dir), pid = owner?.split(" ")[1];
  if (pid !== undefined && /^\d+$/.test(pid)) {
    if (alive(Number(pid))) return false;
    console.error(`loopkit heavy: stale slot (pid ${pid} gone): ${owner}; taking over`);
  } else {
    try { if (Date.now() - statSync(dir).mtimeMs < STALE_NO_PID_MS) return false; } catch { return true; }
    console.error(`loopkit heavy: stale slot (no live pid, over 60 min): ${owner ?? ""}; taking over`);
  }
  return clear(dir, owner);
}

function take(dir: string, line: string): boolean {
  try { mkdirSync(dir); } catch (e) {
    if ((e as NodeJS.ErrnoException).code !== "EEXIST") throw e;
    return false;
  }
  try { writeFileSync(join(dir, "owner"), `${line}\n`); } catch (e) { rmSync(dir, { recursive: true, force: true }); throw e; }
  return true;
}

/**
 * Runs `loopkit heavy` for these words (after `heavy`) and returns the exit code. The slot count is read at every poll,
 * as the shell script reads it: HEAVY_SLOTS, else the number in the file `<base>.slots`, else LOOPKIT_HEAVY_SLOTS, else
 * the blueprint's `heavy.slots` (`repoSlots`, asked once and only when nothing before it gives a count), else 2. A source
 * that is missing or is not a whole number from 1 to 999 falls through to the next.
 */
export async function heavy(args: string[], env: Env, repoSlots: () => Promise<unknown>): Promise<number> {
  const base = env.HEAVY_LOCK || join(homedir(), ".local/state/ark-heavy.lock");
  let repoMemo: Promise<number | undefined> | undefined;
  const repo = () => repoMemo ??= repoSlots().catch(() => undefined).then(s => (typeof s === "number" ? slots(s) : undefined));
  const fileCount = () => { try { return fromEnv(readFileSync(`${base}.slots`, "utf8").trim()); } catch { return undefined; } };
  const count = async () => fromEnv(env.HEAVY_SLOTS) ?? fileCount() ?? fromEnv(env.LOOPKIT_HEAVY_SLOTS) ?? (await repo()) ?? 2;
  let n = await count();
  const queue = `${base}.queue`;
  if (args[0] === "status") {
    for (let i = 1; i <= n; i++) console.log(`slot ${i}: ${holder(slotDir(base, i))}`);
    for (const t of tickets(queue)) console.log(`queue: ${(() => { try { return readFileSync(join(queue, t), "utf8").trim(); } catch { return ""; } })()}`);
    return 0;
  }
  const [who, ...command] = args;
  if (!who || !command.length) { console.error(USAGE); return 2; }
  if (!NAME.test(who) || /\s/.test(who)) { console.error(`loopkit heavy: <who> must be a name without spaces (letters, digits, - ' . _), not ${JSON.stringify(who)}`); return 2; }

  const top = spawnSync("git", ["rev-parse", "--show-toplevel"], { encoding: "utf8" });
  // No space in the worktree's name: the pid must stay the second field of the owner line, for the script too.
  const tree = top.status === 0 && top.stdout.trim() ? basename(top.stdout.trim()).replace(/\s+/g, "-") : "-";
  // One line, trimmed as ownerOf trims the file, so the line written and the line compared at release are the same.
  const line = `${who}:${tree} ${process.pid} ${new Date().toISOString().replace(/\.\d+Z$/, "Z")} ${command.join(" ")}`.replace(/[\x00-\x1f]/g, " ").trimEnd();
  const wait = Number(env.LOOPKIT_HEAVY_WAIT_MS) || 10_000;
  mkdirSync(queue, { recursive: true });   // and so the base's folder
  const ticket = join(queue, `${Math.floor(Date.now() / 1000)}-${process.pid}`);

  let held: string | undefined, child: ReturnType<typeof spawn> | undefined;
  // Our ticket, and only our own slot: one whose owner file no longer holds our line was taken over, and is not ours to remove.
  const release = () => { rmSync(ticket, { force: true }); if (held) clear(held, line); held = undefined; };
  const onSignal = (sig: NodeJS.Signals) => {
    if (child) child.kill(sig);   // the child's exit then ends this run and releases the slot
    else { release(); process.exit(128 + constants.signals[sig]); }
  };
  const sigs = ["SIGINT", "SIGTERM", "SIGHUP"] as const;
  for (const s of sigs) process.on(s, onSignal);
  process.on("exit", release);

  try {
    writeFileSync(ticket, `${line}\n`);
    for (let said = false; !held; said = true) {
      // Free slots, after clearing any whose holder is gone.
      n = await count();
      let free = 0;
      for (let i = 1; i <= n; i++) {
        const d = slotDir(base, i);
        try { statSync(d); stale(d); } catch { /* not there */ }
        try { statSync(d); } catch { free++; }
      }
      // Our place among the live tickets, oldest first; a ticket whose pid is gone is removed.
      let place = 0;
      for (const t of tickets(queue)) {
        const path = join(queue, t);
        if (path === ticket) break;
        try { if (!statSync(path).isFile()) continue; } catch { continue; }   // a folder or a vanished ticket is no ticket
        const pid = t.slice(t.indexOf("-") + 1);
        if (/^\d+$/.test(pid) && alive(Number(pid))) place++;
        else try { rmSync(path, { force: true }); } catch { /* the next round tries again */ }
      }
      if (place < free) for (let i = 1; i <= n && !held; i++) if (take(slotDir(base, i), line)) held = slotDir(base, i);
      if (held) break;
      if (!said) console.error(`loopkit heavy: waiting, place ${place + 1} in the queue; loopkit heavy status shows who holds the slots`);
      await sleep(wait);
    }
    rmSync(ticket, { force: true });
    return await new Promise<number>(done => {
      child = spawn(command[0]!, command.slice(1), { stdio: "inherit" });
      child.on("error", e => { console.error(`loopkit heavy: ${command[0]}: ${e.message}`); done(127); });
      child.on("exit", (code, sig) => done(sig ? 128 + constants.signals[sig] : (code ?? 1)));
    });
  } finally {
    release();
    for (const s of sigs) process.off(s, onSignal);
  }
}
