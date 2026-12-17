import { afterAll, expect, test } from "bun:test";
import { existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, statSync, utimesSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { heavyChecks, runsHeavy } from "../../src/adapters/heavy-checks";
import { removeTempRepos, sh, tempRepo } from "../support/repo";

afterAll(removeTempRepos);

const CLI = resolve("src/cli.ts");
const tmp = () => mkdtempSync(join(tmpdir(), "loopkit-heavy-"));
// Each test has its own lock base, so no real slot is ever touched. A "" setting counts as unset.
const heavyEnv = (lock: string, set: Record<string, string> = {}) =>
  ({ ...process.env, HEAVY_LOCK: lock, LOOPKIT_HEAVY_SLOTS: "2", HEAVY_SLOTS: "", LOOPKIT_HEAVY_WAIT_MS: "100", ...set });
const run = (lock: string, args: string[], set: Record<string, string> = {}, cwd?: string) =>
  Bun.spawn(["bun", CLI, "heavy", ...args], { env: heavyEnv(lock, set), cwd, stdout: "pipe", stderr: "pipe" });
const sync = (lock: string, args: string[], set: Record<string, string> = {}, cwd?: string) =>
  Bun.spawnSync(["bun", CLI, "heavy", ...args], { env: heavyEnv(lock, set), cwd });
const until = async (ok: () => boolean, ms = 8000) => {
  for (const end = Date.now() + ms; !ok(); await Bun.sleep(25)) if (Date.now() > end) throw new Error("timed out");
};

test("heavy: two runs hold a slot each, a third waits for one to end", async () => {
  const dir = tmp(), lock = join(dir, "lock"), mark = join(dir, "third");
  const a = run(lock, ["one", "sleep", "2"]), b = run(lock, ["two", "sleep", "2"]);
  await until(() => existsSync(join(lock, "owner")) && existsSync(join(`${lock}.2`, "owner")));
  const c = run(lock, ["three", "touch", mark]);
  await Bun.sleep(700);
  expect(existsSync(mark)).toBe(false);   // both slots still held
  expect(await c.exited).toBe(0);
  expect(existsSync(mark)).toBe(true);
  await a.exited; await b.exited;
  expect(existsSync(lock) || existsSync(`${lock}.2`)).toBe(false);
}, 20000);

test("heavy: a slot whose owner pid is dead is taken over", () => {
  const lock = join(tmp(), "lock");
  mkdirSync(lock);
  writeFileSync(join(lock, "owner"), "old 2147483646 2020-01-01T00:00:00Z make x\n");   // the shell script's owner format: no colon
  const r = sync(lock, ["me", "true"], { LOOPKIT_HEAVY_SLOTS: "1" });
  expect(r.exitCode).toBe(0);
  expect(r.stderr.toString()).toContain("taking over");
  expect(existsSync(lock)).toBe(false);
});

test("heavy: SIGTERM releases the slot and exits 143", async () => {
  const lock = join(tmp(), "lock");
  const p = run(lock, ["me", "sleep", "30"]);
  await until(() => existsSync(join(lock, "owner")));
  p.kill("SIGTERM");
  expect(await p.exited).toBe(143);
  expect(existsSync(lock)).toBe(false);
});

test("heavy: the exit code of the command passes through", () => {
  const lock = join(tmp(), "lock");
  expect(sync(lock, ["me", "sh", "-c", "exit 7"]).exitCode).toBe(7);
  expect(existsSync(lock)).toBe(false);
});

test("heavy: the slot is released whatever the command's last word ends in", () => {
  for (const last of [["true", ""], ["echo", "x "], ["echo", "x\n"], ["echo", "\t"]]) {
    const lock = join(tmp(), "lock");
    expect(sync(lock, ["me", ...last]).exitCode).toBe(0);
    expect(existsSync(lock)).toBe(false);
  }
});

test("heavy: status lists each slot, free or held", async () => {
  const lock = join(tmp(), "lock");
  const p = run(lock, ["holder", "sleep", "5"]);
  await until(() => existsSync(join(lock, "owner")));
  const out = sync(lock, ["status"]).stdout.toString().split("\n");
  expect(out[0]).toMatch(/^slot 1: holder:\S+ \d+ \d{4}-\d\d-\d\dT\S+Z sleep 5$/);
  expect(out[1]).toBe("slot 2: free");
  p.kill("SIGTERM");
  await p.exited;
});

test("heavy: the slot count comes from LOOPKIT_HEAVY_SLOTS", () => {
  const lock = join(tmp(), "lock");
  expect(sync(lock, ["status"], { LOOPKIT_HEAVY_SLOTS: "3" }).stdout.toString().trim().split("\n")).toEqual(["slot 1: free", "slot 2: free", "slot 3: free"]);
});

test("heavy: a bad <who> is refused with 2", () => {
  const lock = join(tmp(), "lock");
  for (const who of ["has space", "a:b", "", "x\ny"]) expect(sync(lock, [who, "true"]).exitCode).toBe(2);
  expect(sync(lock, ["only-who"]).exitCode).toBe(2);
  expect(existsSync(lock)).toBe(false);
});

test("heavy: a worktree folder with a space keeps the pid the second field of the owner line", async () => {
  const lock = join(tmp(), "lock"), tree = join(tmp(), "my tree");
  mkdirSync(tree);
  sh("git init -q", tree);
  const p = run(lock, ["me", "sleep", "5"], {}, tree);
  await until(() => existsSync(join(lock, "owner")));
  const f = readFileSync(join(lock, "owner"), "utf8").trim().split(" ");
  expect([f[0], f[1]]).toEqual(["me:my-tree", String(p.pid)]);
  p.kill("SIGTERM");
  await p.exited;
});

test("heavy: the repo's heavy.slots counts only as a whole number from 1 to 999, else 2", async () => {
  const repo = await tempRepo();
  const lock = join(tmp(), "lock"), none = { LOOPKIT_HEAVY_SLOTS: "" };
  mkdirSync(join(repo.cwd, ".loopkit"));
  const slotsFor = (slots: unknown) => {
    writeFileSync(join(repo.cwd, ".loopkit/blueprint.json"), JSON.stringify({ heavy: { slots } }));
    return sync(lock, ["status"], none, repo.cwd).stdout.toString().trim().split("\n").length;
  };
  expect(slotsFor(3)).toBe(3);
  for (const bad of [0, -1, 1.5, "3", 1000, 1e21, null]) expect(slotsFor(bad)).toBe(2);
  expect(sync(lock, ["status"], { LOOPKIT_HEAVY_SLOTS: "4" }, repo.cwd).stdout.toString().trim().split("\n").length).toBe(4);   // the machine wins
}, 60000);   // about ten CLI runs

test("heavy: the slot count is HEAVY_SLOTS, else the <lock>.slots file, else LOOPKIT_HEAVY_SLOTS, else the blueprint's, else 2", async () => {
  const repo = await tempRepo();
  const lock = join(tmp(), "lock"), file = `${lock}.slots`;
  mkdirSync(join(repo.cwd, ".loopkit"));
  writeFileSync(join(repo.cwd, ".loopkit/blueprint.json"), JSON.stringify({ heavy: { slots: 5 } }));
  const slotsOf = (set: Record<string, string>) => sync(lock, ["status"], set, repo.cwd).stdout.toString().trim().split("\n").length;
  const none = { LOOPKIT_HEAVY_SLOTS: "", HEAVY_SLOTS: "" };
  expect(slotsOf(none)).toBe(5);   // the blueprint's, with no file
  writeFileSync(file, "3\n");
  expect(slotsOf(none)).toBe(3);   // the file beats the blueprint
  expect(slotsOf({ ...none, LOOPKIT_HEAVY_SLOTS: "4" })).toBe(3);   // and LOOPKIT_HEAVY_SLOTS
  expect(slotsOf({ ...none, HEAVY_SLOTS: "6", LOOPKIT_HEAVY_SLOTS: "4" })).toBe(6);   // HEAVY_SLOTS beats the file
  for (const bad of ["", "0", "abc", "1.5", "1000", "-2", "2 3"]) {   // a bad file falls through
    writeFileSync(file, bad);
    expect(slotsOf({ ...none, LOOPKIT_HEAVY_SLOTS: "4" })).toBe(4);
    expect(slotsOf(none)).toBe(5);
  }
  expect(slotsOf({ ...none, HEAVY_SLOTS: "x", LOOPKIT_HEAVY_SLOTS: "0" })).toBe(5);   // a bad env falls through too
  expect(sync(join(tmp(), "other"), ["status"], none, tmp()).stdout.toString().trim().split("\n").length).toBe(2);   // nothing set: 2
}, 60000);   // about twenty CLI runs

test("heavy: a waiter picks up a changed .slots file at its next poll", async () => {
  const dir = tmp(), lock = join(dir, "lock"), mark = join(dir, "mark");
  const holder = run(lock, ["h", "sleep", "60"], { LOOPKIT_HEAVY_SLOTS: "1" });
  await until(() => existsSync(join(lock, "owner")));
  const waiter = run(lock, ["w", "touch", mark], { LOOPKIT_HEAVY_SLOTS: "1" });
  await Bun.sleep(600);
  expect(existsSync(mark)).toBe(false);   // one slot, held
  writeFileSync(`${lock}.slots`, "2\n");
  expect(await waiter.exited).toBe(0);   // slot 2 taken, the command ran
  expect(existsSync(mark)).toBe(true);
  holder.kill("SIGTERM");
  await holder.exited;
});

test("heavy: a slot with no owner is taken over only after 60 minutes", async () => {
  const lock = join(tmp(), "lock"), set = { LOOPKIT_HEAVY_SLOTS: "1" };
  mkdirSync(lock);
  const waiting = run(lock, ["me", "true"], set);   // a fresh folder with no owner: someone is taking it
  await Bun.sleep(700);
  expect(waiting.exitCode).toBeNull();
  expect(readdirSync(`${lock}.queue`).length).toBe(1);   // its ticket
  waiting.kill("SIGINT");   // a signal while waiting: no child, exit 128 + 2
  expect(await waiting.exited).toBe(130);
  expect(readdirSync(`${lock}.queue`)).toEqual([]);   // the ticket is gone
  expect(existsSync(lock)).toBe(true);   // not ours: left alone
  const old = new Date(Date.now() - 2 * 3600_000);
  utimesSync(lock, old, old);
  const r = sync(lock, ["me", "true"], set);
  expect(r.exitCode).toBe(0);
  expect(r.stderr.toString()).toContain("taking over");
  expect(existsSync(lock)).toBe(false);
});

test("heavy: a ticket whose pid is dead is cleared and does not block", async () => {
  const lock = join(tmp(), "lock"), q = `${lock}.queue`;
  mkdirSync(q);
  writeFileSync(join(q, "1-2147483646"), "dead:tree 2147483646 2020-01-01T00:00:00Z make x\n");
  const p = run(lock, ["me", "true"], { LOOPKIT_HEAVY_SLOTS: "1" });
  const code = await Promise.race([p.exited, Bun.sleep(4000).then(() => "hung")]);
  if (code === "hung") p.kill("SIGKILL");
  expect(code).toBe(0);
  expect(readdirSync(q)).toEqual([]);
});

test("heavy: status lists the queue after the slots, in sort -n order", () => {
  const lock = join(tmp(), "lock"), q = `${lock}.queue`;
  mkdirSync(q);
  // 99 before 100 (numeric); the tie at 5 by the whole name: 5-12 before 5-2.
  for (const [name, who] of [["100-1", "c"], ["99-2", "b"], ["5-2", "a2"], ["5-12", "a1"]] as const) writeFileSync(join(q, name), `${who}:t 1 2020 cmd\n`);
  const out = sync(lock, ["status"]).stdout.toString().trim().split("\n");
  expect(out).toEqual(["slot 1: free", "slot 2: free", "queue: a1:t 1 2020 cmd", "queue: a2:t 1 2020 cmd", "queue: b:t 1 2020 cmd", "queue: c:t 1 2020 cmd"]);
});

test("heavy: a folder in the queue is no ticket and does not stop the run", async () => {
  const lock = join(tmp(), "lock"), q = `${lock}.queue`;
  mkdirSync(join(q, "1-2147483646"), { recursive: true });   // older than ours, and a folder: skipped, not removed
  const p = run(lock, ["me", "true"], { LOOPKIT_HEAVY_SLOTS: "1" });
  const code = await Promise.race([p.exited, Bun.sleep(4000).then(() => "hung")]);
  if (code === "hung") p.kill("SIGKILL");
  expect(code).toBe(0);
});

// The shell script is the other tool in the queue: whichever tool waited first goes first. The script is a copy kept
// beside the tests (fixtures/heavy.sh), run with bash, so this runs wherever the tests do. The script polls every 10 s.
const SCRIPT = resolve("test/fixtures/heavy.sh");
const script = (lock: string, args: string[]) =>
  Bun.spawn(["bash", SCRIPT, ...args], { env: { ...process.env, HEAVY_LOCK: lock, HEAVY_SLOTS: "2" }, stdout: "pipe", stderr: "pipe" });
for (const [name, first, second] of [["the script's older waiter goes before a later loopkit heavy", script, run], ["a loopkit heavy older waiter goes before a later script's", run, script]] as const)
  test(`heavy: first come, first served: ${name}`, async () => {
    const dir = tmp(), lock = join(dir, "lock"), q = `${lock}.queue`, a = join(dir, "first"), b = join(dir, "second");
    const h1 = run(lock, ["h1", "sleep", "60"]), h2 = run(lock, ["h2", "sleep", "60"]);
    await until(() => existsSync(join(lock, "owner")) && existsSync(join(`${lock}.2`, "owner")));
    const older = first(lock, ["older", "touch", a]);
    await until(() => existsSync(q) && readdirSync(q).length === 1);
    await Bun.sleep(1100);   // a later epoch second: no tie to settle
    const newer = second(lock, ["newer", "touch", b]);
    await until(() => readdirSync(q).length === 2);
    h1.kill("SIGTERM");   // one slot frees
    expect(await older.exited).toBe(0);
    expect(await newer.exited).toBe(0);
    expect(existsSync(a) && existsSync(b)).toBe(true);
    expect(statSync(a).mtimeMs).toBeLessThanOrEqual(statSync(b).mtimeMs);
    h2.kill("SIGTERM");
    await h2.exited;
    expect(readdirSync(q)).toEqual([]);
  }, 60000);

test("heavy: a child killed by a signal exits 128 + it, and a missing command exits 127, each releasing the slot", () => {
  const lock = join(tmp(), "lock");
  expect(sync(lock, ["me", "sh", "-c", "kill -9 $$"]).exitCode).toBe(137);
  expect(existsSync(lock)).toBe(false);
  const r = sync(lock, ["me", "no-such-command-loopkit-heavy"]);
  expect(r.exitCode).toBe(127);
  expect(r.stderr.toString()).toContain("loopkit heavy: no-such-command-loopkit-heavy");
  expect(existsSync(lock)).toBe(false);
});

test("heavy: a slot another run took over is not removed by the one that lost it", async () => {
  const lock = join(tmp(), "lock");
  const p = run(lock, ["me", "sleep", "5"]);
  await until(() => existsSync(join(lock, "owner")));
  writeFileSync(join(lock, "owner"), "other 2147483646 2020-01-01T00:00:00Z make x\n");
  p.kill("SIGTERM");
  expect(await p.exited).toBe(143);
  expect(readFileSync(join(lock, "owner"), "utf8")).toContain("other");
});

test("runsHeavy: a named check outside loopkit heavy is matched", () => {
  const checks = heavyChecks({ heavy: { slots: 2, checks: [{ name: "pre-queue", run: "make pre-queue" }, { name: "unit", run: ["bun", "test"] }, { run: "bad" }] } });
  expect(checks).toEqual([{ name: "pre-queue", run: ["make", "pre-queue"] }, { name: "unit", run: ["bun", "test"] }]);
  const hit = (c: string) => runsHeavy(c, checks);
  expect(hit("make pre-queue")).toBe("pre-queue");
  expect(hit("CI=1 FOO=a make pre-queue --fast")).toBe("pre-queue");
  expect(hit("cd x && make pre-queue")).toBe("pre-queue");
  expect(hit("echo hi; bun test test/a.test.ts | tail")).toBe("unit");
  expect(hit("loopkit heavy w make pre-queue")).toBeUndefined();
  expect(hit("bun src/cli.ts heavy w bun test")).toBeUndefined();
  expect(hit("bun test heavy")).toBe("unit");   // `heavy` as an argument is no lock
  expect(hit("bun x/cli.ts heavy w make pre-queue")).toBeUndefined();
  expect(hit("(make pre-queue)")).toBe("pre-queue");
  expect(hit("{ make pre-queue; }")).toBe("pre-queue");
  expect(hit("time make pre-queue")).toBe("pre-queue");
  expect(hit("env A=1 nice make pre-queue")).toBe("pre-queue");
  expect(hit("exec A=1 command bun test")).toBe("unit");
  expect(hit("heavy w make pre-queue")).toBeUndefined();
  expect(hit("echo make pre-queue")).toBeUndefined();
  expect(hit("make pre")).toBeUndefined();
  expect(heavyChecks({})).toEqual([]);
});
