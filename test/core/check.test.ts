import { expect, test } from "bun:test";
import { runCommand } from "../../src/core/commands";
import { matches, parseConfig } from "../../src/core/judge";
import { FLOOR, kit, PASS } from "../support/kit";

const src = (k: ReturnType<typeof kit>) => { k.files.set(".loopkit/config.json", FLOOR); k.files.set("src/a.ts", "1"); };
const FAIL = { code: 1, stdout: "(fail) adds two numbers", stderr: "", timedOut: false };

test("turnEnd: a failing test returns findings, and none once fixed", async () => {           // P1
  const k = kit(); src(k);
  await k.lk.newItem("ask", ["one"]);
  k.world.run = FAIL;
  expect((await k.lk.turnEnd()).send).toContain("adds two numbers");
  k.world.run = PASS; k.files.set("src/a.ts", "fixed");
  expect((await k.lk.turnEnd()).send).toBeUndefined();
  const checks = (await k.records()).filter(r => r.kind === "judgement");
  expect(checks.map(j => j.status)).toEqual(["findings", "clean"]);
});
test("turnEnd: the same findings are sent at most twice", async () => {
  const k = kit(); src(k);
  await k.lk.newItem("ask", ["one"]);
  k.world.run = FAIL;
  const sent = [await k.lk.turnEnd(), await k.lk.turnEnd(), await k.lk.turnEnd()].map(r => r.send !== undefined);
  expect(sent).toEqual([true, true, false]);
});
test("turnEnd: the status counts delivered lines and open findings; none focused gives an empty status", async () => {
  const k = kit(); src(k);
  expect(await k.lk.turnEnd()).toEqual({ status: "" });
  await k.lk.newItem("ask", ["one", "two"]);
  k.world.run = FAIL;
  expect((await k.lk.turnEnd()).status).toBe("loopkit: 0/2 delivered · 1 findings");
  k.world.run = PASS;
  expect((await k.lk.turnEnd()).status).toBe("loopkit: 0/2 delivered · 0 findings");
});
test("check: a judgement on unpinned changes says so", async () => {                          // P5
  const k = kit(); src(k);
  await k.lk.newItem("ask", ["one"]);
  k.world.unpinned = "uncommitted changes";
  expect((await k.lk.check())[0]!.unpinned).toBe("uncommitted changes");
  k.world.unpinned = undefined;
  expect((await k.lk.check())[0]!.unpinned).toBeUndefined();
});
test("check: a check names the whole working state as its evidence and delivers no line", async () => {   // P16 groundwork
  const k = kit(); src(k);
  await k.lk.newItem("ask", ["one"]);
  const [j] = await k.lk.check();
  const e = (await k.records()).find(r => r.id === j!.evidence[0])!;
  expect(e).toMatchObject({ kind: "evidence", what: "tree", address: "tree:" });
  expect(j!.lines).toEqual([]);
  expect(j!.floor).toBeDefined();
  expect(j!.by).toEqual({ kind: "loopkit", name: "loopkit" });
  expect(j!.judge).toEqual({ kind: "check", name: "tests" });
});
test("check: a tool that is not installed, times out, or has no reader is unchecked with the reason", async () => {   // Review Focus
  const k = kit(); src(k);
  await k.lk.newItem("ask", ["one"]);
  k.world.run = { code: 127, stdout: "", stderr: "fake-test: not found", timedOut: false };
  expect((await k.lk.check())[0]).toMatchObject({ status: "unchecked", findings: [expect.stringContaining("not found")] });
  k.world.run = { code: 1, stdout: "", stderr: "", timedOut: true };
  expect((await k.lk.check())[0]).toMatchObject({ status: "unchecked", findings: [expect.stringContaining("timed out")] });
  k.files.set(".loopkit/config.json", FLOOR.replace('"fake"', '"nope"'));
  k.world.run = PASS;
  expect((await k.lk.check())[0]).toMatchObject({ status: "unchecked", findings: [expect.stringContaining("nope")] });
});
test("check: a missing or unhealthy connector the check needs makes it unchecked with the reason", async () => {
  const k = kit(); src(k);
  await k.lk.newItem("ask", ["one"]);
  k.world.connectors.splice(k.world.connectors.findIndex(c => c.kind === "tool"), 1);
  expect((await k.lk.check())[0]).toMatchObject({ status: "unchecked", findings: [expect.stringContaining("tool: no connector")] });
  k.world.connectors.push({ name: "fake", kind: "tool", check: async () => ({ ok: false, detail: "not installed" }) });
  expect((await k.lk.check())[0]).toMatchObject({ status: "unchecked", findings: [expect.stringContaining("tool: fake: not installed")] });
});
test("check: a row whose when matches no changed path does not run", async () => {
  const k = kit();
  k.files.set(".loopkit/config.json", FLOOR); k.files.set("docs/a.md", "1");
  await k.lk.newItem("ask", ["one"]);
  expect(await k.lk.check()).toEqual([]);
});
test("check: no config means no checks", async () => {
  const k = kit(); k.files.set("src/a.ts", "1");
  await k.lk.newItem("ask", ["one"]);
  const before = (await k.records()).length;
  expect(await k.lk.check()).toEqual([]);
  expect((await k.records()).length).toBe(before);
});
test("check: a second run on the same state reuses the evidence record", async () => {
  const k = kit(); src(k);
  await k.lk.newItem("ask", ["one"]);
  await k.lk.check();
  await k.lk.check();
  expect((await k.records()).filter(r => r.kind === "evidence").length).toBe(1);
});
test("config: parseConfig reads the rows and the model argv; null or unreadable text gives no checks and no model", () => {
  expect(parseConfig(FLOOR).checks.length).toBe(1);
  expect(parseConfig(FLOOR).model.argv).toEqual([]);
  const none = { checks: [], model: { argv: [] } };
  expect(parseConfig(null)).toEqual(none);
  expect(parseConfig("{")).toEqual(none);
  expect(parseConfig(JSON.stringify({ checks: [{ name: "x", tool: "t", run: [], when: [] }], model: { argv: [] } }))).toEqual(none);
});
test("config: when patterns: ** is any path, * any run without a slash", () => {
  expect(matches("src/**", "src/a/b.ts")).toBe(true);
  expect(matches("src/*", "src/a.ts")).toBe(true);
  expect(matches("src/*", "src/a/b.ts")).toBe(false);
  expect(matches("package.json", "package.json")).toBe(true);
  expect(matches("package.json", "packageXjson")).toBe(false);
  expect(matches("src/**", "docs/src/a.ts")).toBe(false);
});
test("cli: check exits 0 clean, 1 findings, 2 unchecked", async () => {
  const k = kit(); src(k);
  await k.lk.newItem("ask", ["one"]);
  const codes = [];
  for (const run of [PASS, FAIL, { code: 1, stdout: "", stderr: "", timedOut: true }]) {
    k.world.run = run;
    codes.push((await runCommand(k.lk, ["check"])).code);
  }
  expect(codes).toEqual([0, 1, 2]);
});
