// `loopkit heavy <who> <command...>`: run a heavy check in one of a few machine-wide slots, and `loopkit heavy status`.
// A slot is a folder taken with an atomic mkdir; the paths are those of the shell script ~/.local/bin/heavy, so both share slots.
import { spawn, spawnSync } from "node:child_process";
import { mkdirSync, readFileSync, rmdirSync, rmSync, statSync, writeFileSync } from "node:fs";
import { homedir, constants } from "node:os";
import { basename, dirname, join } from "node:path";
import { NAME } from "../core/records";

const USAGE = "usage: loopkit heavy <who> <command...> | loopkit heavy status";
const STALE_NO_PID_MS = 60 * 60 * 1000;
type Env = Record<string, string | undefined>;

const slotDir = (base: string, i: number) => (i === 1 ? base : `${base}.${i}`);
const ownerOf = (dir: string) => { try { return readFileSync(join(dir, "owner"), "utf8").trim(); } catch { return undefined; } };
const count = (s: string | undefined) => (s !== undefined && /^[1-9]\d{0,2}$/.test(s) ? Number(s) : undefined);
const alive = (pid: number) => { try { process.kill(pid, 0); return true; } catch (e) { return (e as NodeJS.ErrnoException).code !== "ESRCH"; } };
const release = (dir: string) => { rmSync(join(dir, "owner"), { force: true }); try { rmdirSync(dir); } catch { /* not empty or gone */ } };
const sleep = (ms: number) => new Promise<void>(r => setTimeout(r, ms));

/** Clears the slot when its holder is gone (its pid is dead, or it has no pid and is over 60 minutes old); true when it did. */
function stale(dir: string): boolean {
  const owner = ownerOf(dir), pid = owner?.split(" ")[1];
  if (pid !== undefined && /^\d+$/.test(pid)) {
    if (alive(Number(pid))) return false;
    console.error(`heavy: stale slot (pid ${pid} gone): ${owner}; taking over`);
  } else {
    try { if (Date.now() - statSync(dir).mtimeMs < STALE_NO_PID_MS) return false; } catch { return true; }
    console.error(`heavy: stale slot (no live pid, over 60 min): ${owner ?? ""}; taking over`);
  }
  release(dir);
  return true;
}

function take(dir: string, line: string): boolean {
  try { mkdirSync(dir); } catch (e) {
    if ((e as NodeJS.ErrnoException).code !== "EEXIST" || !stale(dir)) return false;
    try { mkdirSync(dir); } catch { return false; }
  }
  writeFileSync(join(dir, "owner"), `${line}\n`);
  return true;
}

/**
 * Runs `loopkit heavy` for these words (after `heavy`) and returns the exit code. `repoSlots` is asked only when no
 * machine setting (LOOPKIT_HEAVY_SLOTS, then HEAVY_SLOTS) gives the slot count; it gives the blueprint's `heavy.slots`.
 */
export async function heavy(args: string[], env: Env, repoSlots: () => Promise<number | undefined>): Promise<number> {
  const base = env.HEAVY_LOCK || join(homedir(), ".local/state/ark-heavy.lock");
  const n = count(env.LOOPKIT_HEAVY_SLOTS) ?? count(env.HEAVY_SLOTS) ?? (await repoSlots().catch(() => undefined)) ?? 2;
  if (args[0] === "status") {
    for (let i = 1; i <= n; i++) {
      const d = slotDir(base, i);
      let free = false; try { statSync(d); } catch { free = true; }
      console.log(`slot ${i}: ${ownerOf(d) ?? (free ? "free" : "taken, no owner yet")}`);
    }
    return 0;
  }
  const [who, ...command] = args;
  if (!who || !command.length) { console.error(USAGE); return 2; }
  if (!NAME.test(who) || /\s/.test(who)) { console.error(`loopkit heavy: <who> must be a name without spaces (letters, digits, - ' . _), not ${JSON.stringify(who)}`); return 2; }

  const top = spawnSync("git", ["rev-parse", "--show-toplevel"], { encoding: "utf8" });
  const tree = top.status === 0 && top.stdout.trim() ? basename(top.stdout.trim()) : "-";
  const line = `${who}:${tree} ${process.pid} ${new Date().toISOString().replace(/\.\d+Z$/, "Z")} ${command.join(" ").replace(/[\x00-\x1f]/g, " ")}`;
  const wait = Number(env.LOOPKIT_HEAVY_WAIT_MS) || 60_000;
  mkdirSync(dirname(base), { recursive: true });

  let held: string | undefined, child: ReturnType<typeof spawn> | undefined;
  const onSignal = (sig: NodeJS.Signals) => {
    if (child) child.kill(sig);   // the child's exit then ends this run and releases the slot
    else { if (held) release(held); process.exit(128 + constants.signals[sig]); }
  };
  const sigs = ["SIGINT", "SIGTERM", "SIGHUP"] as const;
  for (const s of sigs) process.on(s, onSignal);
  process.on("exit", () => { if (held) release(held); });

  try {
    while (!held) {
      for (let i = 1; i <= n && !held; i++) if (take(slotDir(base, i), line)) held = slotDir(base, i);
      if (held) break;
      console.error(`heavy: waiting, all ${n} slots held:`);
      for (let i = 1; i <= n; i++) console.error(`  ${ownerOf(slotDir(base, i)) ?? "(taken, no owner yet)"}`);
      await sleep(wait);
    }
    return await new Promise<number>(done => {
      child = spawn(command[0]!, command.slice(1), { stdio: "inherit" });
      child.on("error", e => { console.error(`heavy: ${command[0]}: ${e.message}`); done(127); });
      child.on("exit", (code, sig) => done(sig ? 128 + constants.signals[sig] : (code ?? 1)));
    });
  } finally {
    if (held) release(held);
    held = undefined;
    for (const s of sigs) process.off(s, onSignal);
  }
}
