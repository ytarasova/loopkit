import { expect, test } from "bun:test";
import { runCommand } from "../../src/core/commands";
import { deliveries } from "../../src/core/deliver";
import { floor } from "../../src/core/floor";
import type { Judgement } from "../../src/core/records";
import { STYLES } from "../../src/registry";
import { kit } from "../support/kit";

const FAIL = { code: 1, stdout: "(fail) adds two numbers", stderr: "", timedOut: false };
const row = (name = "tests", more: Record<string, unknown> = {}) => ({ name, tool: "fake", run: ["fake-test"], when: ["src/**"], ...more });
const blueprint = (b: Record<string, unknown>) => JSON.stringify(b);

// deliveries() is pure: judgements built by hand, the previous one of the row first.
const j = (id: string, status: Judgement["status"], findings: Judgement["findings"] = [], kind: Judgement["judge"]["kind"] = "check", name = "tests"): Judgement => ({
  kind: "judgement", id, at: id, iteration: "i1", judge: { kind, name }, status, findings, evidence: [], links: [], lines: [], extras: [],
  ms: 1, by: { kind: "loopkit", name: "loopkit" } });
const to = (records: Judgement[]) => deliveries(records, [records.at(-1)!]).map(d => [d.to, d.text]);

test("deliver: findings that differ go to the worker with their weight; the same again go to nobody", () => {
  expect(to([j("a", "findings", ["one", { text: "two", severity: "nit" }])])).toEqual([["worker", "tests: not clean:\n  one\n  nit: two"]]);
  expect(to([j("a", "findings", ["one"]), j("b", "findings", ["one"])])).toEqual([]);
  expect(to([j("a", "findings", ["one"]), j("b", "findings", ["one", "two"])])).toEqual([["worker", "tests: not clean:\n  one\n  two"]]);
  expect(to([j("a", "clean"), j("b", "findings", ["one"])])).toEqual([["worker", "tests: not clean:\n  one"]]);
});
test("deliver: findings then clean go to the worker and the orchestrator; clean then clean, or a first clean, to nobody", () => {
  expect(to([j("a", "findings", ["one"]), j("b", "clean")])).toEqual([["worker", "tests: clean again"], ["orchestrator", "tests: clean again"]]);
  expect(to([j("a", "clean"), j("b", "clean")])).toEqual([]);
  expect(to([j("a", "clean")])).toEqual([]);
  expect(deliveries([j("a", "findings", ["one"])], [])).toEqual([]);   // no new judgement: nobody
});
test("deliver: unchecked goes to the worker when its reason differs from last time", () => {
  expect(to([j("a", "unchecked", ["tests: timed out"])])).toEqual([["worker", "tests: could not judge:\n  tests: timed out"]]);
  expect(to([j("a", "unchecked", ["tests: timed out"]), j("b", "unchecked", ["tests: timed out"])])).toEqual([]);
  expect(to([j("a", "unchecked", ["x"]), j("b", "unchecked", ["y"])])).toHaveLength(1);
});
test("deliver: a finding addressed to the person goes to the person, once; never a check's", () => {
  const watch = (id: string, fs: Judgement["findings"]) => j(id, "findings", fs, "model", "watch");
  const rewrite = { text: "a records ref rewritten", to: "person" as const, tag: "You should know" };
  expect(to([watch("a", [rewrite, "out of scope"])])).toEqual([["worker", "watch: not clean:\n  out of scope"], ["person", "watch: You should know: a records ref rewritten"]]);
  expect(to([watch("a", [rewrite]), watch("b", [rewrite])])).toEqual([]);
  expect(to([j("a", "findings", [rewrite])])).toEqual([["worker", "tests: not clean:\n  a records ref rewritten"]]);
  // Another row's judgement, or another iteration's, is not this row's previous one.
  expect(deliveries([j("a", "findings", ["one"]), j("b", "findings", ["one"], "check", "lint")], [j("b", "findings", ["one"], "check", "lint")])).toHaveLength(1);
});

test("styles: with none, no row has a change trigger; with tdd, each check row has one; a style not known is refused", () => {
  const cfg = (b: Record<string, unknown>) => ({ text: blueprint(b), hash: "h" });
  const ons = (b: Record<string, unknown>) => floor(cfg(b), STYLES).rows.map(r => [r.name, r.on.map(t => t.on)]);
  const rows = { checks: [row("tests"), row("lint")] };
  expect(ons(rows)).toEqual([["tests", ["turn-end", "close"]], ["lint", ["turn-end", "close"]], ["review", ["close"]]]);
  expect(ons({ ...rows, styles: ["tdd"] })).toEqual([["tests", ["turn-end", "close", "change"]], ["lint", ["turn-end", "close", "change"]], ["review", ["close"]]]);
  expect(floor(cfg({ ...rows, styles: ["tdd"] }), STYLES).rows[0]!.on.at(-1)).toEqual({ on: "change", debounceMs: 2000 });
  expect(floor(cfg({ ...rows, styles: ["nope"] }), STYLES).refused).toEqual([{ name: "style nope", why: "style nope: no such style" }]);
});

test("doctor: shows the triggers a style adds, and marks a trigger no host here fires", async () => {
  const k = kit();
  k.files.set(".loopkit/config.json", blueprint({ checks: [row()], styles: ["tdd"], floor: [{ name: "deploy-smoke", uses: "check", with: { tool: "fake", run: ["x"] }, on: ["deploy"] }] }));
  await k.lk.newItem("ask", ["one"]);
  const rows = (await runCommand(k.lk, ["doctor"])).text.split("\n").filter(l => l.startsWith("row "));
  expect(rows).toEqual(["row tests: check, on turn-end, close, change, enforce: ok",
    "row deploy-smoke: check, on deploy (fired by no host here), change, enforce: ok", "row review: review, on close, enforce: ok"]);
});

// A fixture whose check row runs on change, its program slow enough for triggers to pile up behind it.
const changing = async (debounceMs?: number) => {
  const k = kit();
  k.files.set(".loopkit/config.json", blueprint({ floor: [{ name: "tests", uses: "check", when: ["src/**"], with: { tool: "fake", run: ["fake-test"] },
    on: [{ on: "change", ...(debounceMs !== undefined && { debounceMs }) }] }] }));
  k.files.set("src/a.ts", "1");
  await k.lk.newItem("ask", ["one"]);
  let runs = 0;
  k.proc.run = async () => { runs++; await Bun.sleep(100); return FAIL; };
  return { k, runs: () => runs };
};

test("trigger: ten changes in a row start at most two runs: one in flight, one more after it", async () => {
  const { k, runs } = await changing();
  // Each change moves the work, 2 ms apart, while the first run (100 ms) is in flight.
  const fired = await Promise.all(Array.from({ length: 10 }, async (_, i) => {
    await Bun.sleep(i * 2);
    k.files.set("src/a.ts", `${i}`);
    return k.lk.fire({ on: "change", paths: ["src/a.ts"] });
  }));
  expect(runs()).toBe(2);
  expect(fired.filter(f => f.ran)).toHaveLength(2);
  expect(fired.flatMap(f => f.deliver)).toHaveLength(1);   // the same findings twice: delivered once
});
test("trigger: a change waits its debounceMs; ten inside it start one run", async () => {
  const { k, runs } = await changing(50);
  await Promise.all(Array.from({ length: 10 }, async (_, i) => {
    await Bun.sleep(i);
    k.files.set("src/a.ts", `${i}`);
    return k.lk.fire({ on: "change", paths: ["src/a.ts"] });
  }));
  expect(runs()).toBe(1);
});
test("trigger: two firings that want the same rows, one debounced, both finish: no firing holds a row the other waits for", async () => {
  const k = kit();
  const check = (name: string, change: Record<string, unknown>) => ({ name, uses: "check", with: { tool: "fake", run: ["t"] }, on: ["turn-end", { on: "change", ...change }] });
  k.files.set(".loopkit/config.json", blueprint({ floor: [check("a", { debounceMs: 30 }), check("b", {})] }));
  k.files.set("src/a.ts", "1");
  await k.lk.newItem("ask", ["one"]);
  k.proc.run = async () => { await Bun.sleep(60); return FAIL; };
  // The change takes b at once and waits on a's debounce; the turn end, meanwhile, finds a free and b in flight.
  const change = k.lk.fire({ on: "change", paths: ["src/a.ts"] });
  await Bun.sleep(5);
  const end = k.lk.turnEnd();
  const done = await Promise.race([Promise.all([change, end]).then(() => "done"), Bun.sleep(2000).then(() => "stuck")]);
  expect(done).toBe("done");
});
test("trigger: change matches when against the paths it names; steps fires a row on a multiple of its every", async () => {
  const k = kit();
  k.files.set(".loopkit/config.json", blueprint({ floor: [
    { name: "tests", uses: "check", when: ["src/**"], with: { tool: "fake", run: ["t"] }, on: ["change"] },
    { name: "every3", uses: "check", with: { tool: "fake", run: ["t"] }, on: [{ on: "steps", every: 3 }] }] }));
  k.files.set("src/a.ts", "1");
  await k.lk.newItem("ask", ["one"]);
  expect((await k.lk.fire({ on: "change", paths: ["docs/x.md"] })).judged).toEqual([]);
  expect((await k.lk.fire({ on: "change", paths: ["src/a.ts"] })).judged.map(x => x.judge.name)).toEqual(["tests"]);
  const at = async (steps: number) => (await k.lk.fire({ on: "steps", steps })).judged.map(x => x.judge.name);
  expect([await at(1), await at(2), await at(3)]).toEqual([[], [], ["every3"]]);
});

test("cli: fire prints the judgements and what goes to whom as JSON, in paths; ask and close are the core's", async () => {
  const k = kit();
  k.files.set(".loopkit/config.json", blueprint({ checks: [row()] })); k.files.set("src/a.ts", "1");
  await k.lk.newItem("ask", ["one"]);
  k.world.run = FAIL;
  const r = await runCommand(k.lk, ["fire", "turn-end"]);
  expect(r.code).toBe(0);
  const out = JSON.parse(r.text);
  expect(out.judged).toMatchObject([{ id: "1.j1", judge: { name: "tests" }, status: "findings", trigger: "turn-end" }]);
  expect(out.deliver).toEqual([{ to: "worker", text: "tests: not clean:\n  (fail) adds two numbers", row: "tests", judgement: "1.j1" }]);
  expect(JSON.parse((await runCommand(k.lk, ["fire", "change", "--paths", "src/a.ts,docs/b.md"])).text)).toEqual({ judged: [], deliver: [] });
  for (const bad of [["fire", "close"], ["fire", "steps", "--steps", "0"]]) expect((await runCommand(k.lk, bad)).code).toBe(1);
});
