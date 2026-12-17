import { expect, test } from "bun:test";
import { existsSync, mkdirSync, mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { heavyChecks, runsHeavy } from "../../src/adapters/heavy-checks";

const CLI = resolve("src/cli.ts");
const tmp = () => mkdtempSync(join(tmpdir(), "loopkit-heavy-"));
// Each test has its own lock base, so no real slot is ever touched.
const heavyEnv = (lock: string, set: Record<string, string> = {}) =>
  ({ ...process.env, HEAVY_LOCK: lock, LOOPKIT_HEAVY_SLOTS: "2", LOOPKIT_HEAVY_WAIT_MS: "100", ...set });
const run = (lock: string, args: string[], set: Record<string, string> = {}) =>
  Bun.spawn(["bun", CLI, "heavy", ...args], { env: heavyEnv(lock, set), stdout: "pipe", stderr: "pipe" });
const sync = (lock: string, args: string[], set: Record<string, string> = {}) =>
  Bun.spawnSync(["bun", CLI, "heavy", ...args], { env: heavyEnv(lock, set) });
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
  writeFileSync(join(lock, "owner"), "old:tree 2147483646 2020-01-01T00:00:00Z make x\n");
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
  expect(hit("heavy w make pre-queue")).toBeUndefined();
  expect(hit("echo make pre-queue")).toBeUndefined();
  expect(hit("make pre")).toBeUndefined();
  expect(heavyChecks({})).toEqual([]);
});
