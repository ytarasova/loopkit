import { expect, test } from "bun:test";
import { runCommand } from "../../src/core/commands";
import { deliveries } from "../../src/core/deliver";
import type { Host } from "../../src/core/host";
import { activeBlueprint } from "../../src/core/blueprint";
import type { Judgement } from "../../src/core/records";
import { CLI_HOST, hostsIn, STYLES } from "../../src/registry";
import { kit, PASS, stored } from "../support/kit";
import type { Unsaid } from "../../src/core/said";

const FAIL = { code: 1, stdout: "(fail) adds two numbers", stderr: "", timedOut: false };
const row = (name = "tests", more: Record<string, unknown> = {}) => ({ name, tool: "fake", run: ["fake-test"], when: ["src/**"], ...more });
const blueprint = (b: Record<string, unknown>) => JSON.stringify(b);

// deliveries() is pure: judgements built by hand, the previous one of the row first.
const j = (id: string, status: Judgement["status"], findings: Unsaid<Judgement["findings"]> = [], kind: Judgement["judge"]["kind"] = "check", name = "tests"): Judgement => stored<Judgement>({
  kind: "judgement", id, at: id, iteration: "i1", judge: { kind, name }, status, findings, evidence: [], links: [], lines: [], extras: [],
  ms: 1, by: { kind: "loopkit", name: "loopkit" } });
const to = (records: Judgement[]) => deliveries(records, [records.at(-1)!]).map(d => [d.to, d.text]);

test("deliver: findings that differ go to the worker with their weight; the same again go to nobody", () => {
  expect(to([j("a", "findings", ["one", { text: "two", severity: "nit" }])])).toEqual([["worker", "tests: not clean:\n  \"one\"\n  nit: \"two\""]]);
  expect(to([j("a", "findings", ["one"]), j("b", "findings", ["one"])])).toEqual([]);
  expect(to([j("a", "findings", ["one"]), j("b", "findings", ["one", "two"])])).toEqual([["worker", "tests: not clean:\n  \"one\"\n  \"two\""]]);
  expect(to([j("a", "clean"), j("b", "findings", ["one"])])).toEqual([["worker", "tests: not clean:\n  \"one\""]]);
});
test("deliver: findings then clean go to the worker and the orchestrator; clean after clean or unchecked, or a first clean, to nobody", () => {
  expect(to([j("a", "findings", ["one"]), j("b", "clean")])).toEqual([["worker", "tests: clean again"], ["orchestrator", "i1: tests clean again"]]);
  expect(to([j("a", "clean"), j("b", "clean")])).toEqual([]);
  expect(to([j("a", "clean")])).toEqual([]);
  expect(to([j("a", "unchecked", ["tests: timed out"]), j("b", "clean")])).toEqual([]);   // nobody heard of a failure
  expect(deliveries([j("a", "findings", ["one"])], [])).toEqual([]);   // no new judgement: nobody
});
test("deliver: unchecked goes to the worker when its reason differs from last time", () => {
  expect(to([j("a", "unchecked", ["tests: timed out"])])).toEqual([["worker", "tests: could not judge:\n  \"tests: timed out\""]]);
  expect(to([j("a", "unchecked", ["tests: timed out"]), j("b", "unchecked", ["tests: timed out"])])).toEqual([]);
  expect(to([j("a", "unchecked", ["x"]), j("b", "unchecked", ["y"])])).toHaveLength(1);
});
test("deliver: a finding addressed to the person goes to the person, once; never a check's", () => {
  const watch = (id: string, fs: Unsaid<Judgement["findings"]>) => j(id, "findings", fs, "model", "watch");
  const rewrite = { text: "a records ref rewritten", to: "person" as const, tag: "You should know" };
  expect(to([watch("a", [rewrite, "out of scope"])])).toEqual([["worker", "watch: not clean:\n  \"out of scope\""], ["person", "watch: \"You should know\": \"a records ref rewritten\""]]);
  expect(to([watch("a", [rewrite]), watch("b", [rewrite])])).toEqual([]);
  expect(to([j("a", "findings", [rewrite])])).toEqual([["worker", "tests: not clean:\n  \"a records ref rewritten\""]]);
  // Another row's judgement, or another iteration's, is not this row's previous one.
  expect(deliveries([j("a", "findings", ["one"]), j("b", "findings", ["one"], "check", "lint")], [j("b", "findings", ["one"], "check", "lint")])).toHaveLength(1);
});

test("styles: with none, no row has a change trigger; with tdd, each check row has one; a style not known is refused", () => {
  const cfg = (b: Record<string, unknown>) => ({ text: blueprint(b), hash: "h" });
  const ons = (b: Record<string, unknown>) => activeBlueprint(cfg(b), STYLES).rows.map(r => [r.name, r.on.map(t => t.on)]);
  const rows = { checks: [row("tests"), row("lint")] };
  expect(ons(rows)).toEqual([["tests", ["turn-end", "close"]], ["lint", ["turn-end", "close"]], ["review", ["close"]]]);
  expect(ons({ ...rows, styles: ["tdd"] })).toEqual([["tests", ["turn-end", "close", "change"]], ["lint", ["turn-end", "close", "change"]], ["review", ["close"]]]);
  expect(activeBlueprint(cfg({ ...rows, styles: ["tdd"] }), STYLES).rows[0]!.on.at(-1)).toEqual({ on: "change", debounceMs: 2000 });
  expect(activeBlueprint(cfg({ ...rows, styles: ["nope"] }), STYLES).refused).toEqual([{ name: "style nope", why: "style nope: no such style" }]);
});

test("doctor: shows the triggers a style adds, and marks a trigger no host here fires", async () => {
  const k = kit();
  k.files.set(".loopkit/blueprint.json", blueprint({ checks: [row()], styles: ["tdd"], modules: [{ name: "deploy-smoke", uses: "check", with: { tool: "fake", run: ["x"] }, on: ["deploy"] }] }));
  await k.lk.newItem("ask", ["one"]);
  const rows = (await runCommand(k.lk, ["doctor"])).text.split("\n").filter(l => l.startsWith("module "));
  expect(rows).toEqual(["module tests (kind check), on turn-end, close, change, blocks done: ok",
    "module deploy-smoke (kind check), on deploy (fired by no host here), change, blocks done: ok", "module review (kind review), on close, blocks done: ok"]);
});
test("styles: a style that finds nothing to apply to applies nothing and refuses nothing; doctor says so", async () => {
  const text = blueprint({ modules: [{ name: "watch", uses: "review", with: { angle: "watch" } }], styles: ["tdd"] });   // no check modules
  const f = activeBlueprint({ text, hash: "h" }, STYLES);
  expect(f.refused).toEqual([]);
  expect(f.idle).toEqual(["tdd: no modules of kind check"]);
  expect(f.rows.map(r => [r.name, r.on.map(t => t.on)])).toEqual([["watch", ["close"]], ["review", ["close"]]]);
  const k = kit();
  k.files.set(".loopkit/blueprint.json", text);
  await k.lk.newItem("ask", ["one"]);
  const lines = (await runCommand(k.lk, ["doctor"])).text.split("\n");
  expect(lines).toContain("style tdd: no modules of kind check");
  expect(lines.filter(l => l.includes("refused"))).toEqual([]);
});

test("deliver: three red-then-clean cycles before the orchestrator's line is carried are one line naming whose work; red again since, none", async () => {
  const k = kit();
  k.files.set(".loopkit/blueprint.json", blueprint({ checks: [row()] })); k.files.set("src/a.ts", "1");
  await k.lk.newItem("ask", ["one"]);
  await k.lk.startIteration("Task 16b");
  const told = [];
  for (let i = 0; i < 3; i++) for (const [run, text] of [[FAIL, `red ${i}`], [PASS, `green ${i}`]] as const) {
    k.world.run = run; k.files.set("src/a.ts", text);
    told.push(...((await k.lk.turnEnd()).deliver ?? []).filter(d => d.to === "orchestrator"));
  }
  expect(told).toHaveLength(3);   // one per cycle, as each happened
  expect(await k.lk.orchestrate(told)).toEqual(["1.1 \"Task 16b\": tests clean again"]);   // carried: the latest state, once
  k.world.run = FAIL; k.files.set("src/a.ts", "red again");
  await k.lk.turnEnd();
  expect(await k.lk.orchestrate(told)).toEqual([]);   // failed again since: the orchestrator hears no green
});

test("doctor: lists the hosts in use; with the CLI alone, a trigger only the mod fires is marked", async () => {
  const k = kit({ hosts: async () => [CLI_HOST] });
  k.files.set(".loopkit/blueprint.json", blueprint({ checks: [row()] }));
  await k.lk.newItem("ask", ["one"]);
  const text = (await runCommand(k.lk, ["doctor"])).text.split("\n");
  expect(text.filter(l => l.startsWith("host "))).toEqual(["host cli: fires nothing of its own (loopkit fire reports any trigger); carries to stdout"]);
  expect(text).toContain("module tests (kind check), on turn-end (fired by no host here), close, blocks done: ok");
});
test("hosts: the hosts in use are the CLI and each one registered in the repo; a line that is not a host is left out", async () => {
  const mod: Host = { name: "claude-code", fires: ["turn-end", "change"], channels: ["worker"] };
  const lines = [JSON.stringify(mod), "not json", JSON.stringify({ name: "cli", fires: ["x"], channels: [] }), JSON.stringify({ name: 3 })].join("\n");
  const proc = { run: async () => ({ code: 0, stdout: lines, stderr: "", timedOut: false }) };
  expect(await hostsIn(proc)).toEqual([CLI_HOST, mod]);
});

test("blueprint: a trigger that is not usable refuses its row alone, naming it", () => {
  const f = activeBlueprint({ text: blueprint({ modules: [
    { name: "ok", uses: "check", with: { tool: "fake", run: ["t"] }, on: [{ on: "steps", every: 6 }] },
    { name: "text-count", uses: "check", on: [{ on: "steps", every: "6" }] },
    { name: "zero", uses: "check", on: [{ on: "steps", every: 0 }] },
    { name: "slow", uses: "check", on: [{ on: "change", debounceMs: "2s" }] },
    { name: "gap", uses: "check", on: [{ on: "steps", minGap: 10 }] }] }), hash: "h" });
  expect(f.rows.map(r => r.name)).toEqual(["ok", "review"]);
  expect(f.refused).toEqual([
    { name: "text-count", why: "text-count: steps: every is a count of 1 or more" },
    { name: "zero", why: "zero: steps: every is a count of 1 or more" },
    { name: "slow", why: "slow: change: debounceMs is a number of 0 or more" },
    { name: "gap", why: "gap: steps: minGap is a time such as 10m" }]);
});
test("styles: laid over the implied review row too; a style's new row is read and refused as the blueprint's are", () => {
  const s = (rows: Record<string, unknown>[]) => [{ name: "s", guidance: [], rows }] as never;
  const cfg = { text: blueprint({ checks: [row()], styles: ["s"] }), hash: "h" };
  expect(activeBlueprint(cfg, s([{ uses: "review", on: ["turn-end"] }])).rows.find(r => r.name === "review")!.on.map(t => t.on)).toEqual(["close", "turn-end"]);
  const added = activeBlueprint(cfg, s([{ name: "second", uses: "review" }, { name: "bad", uses: "check", on: [{ on: "steps", every: 0 }] },
    { name: "watch", uses: "review", with: { angle: "watch" }, on: ["steps"] }, { on: ["change"] }, { uses: "check", on: [{ on: "change", debounceMs: -1 }] }]));
  expect(added.rows.map(r => [r.name, r.mode])).toEqual([["tests", "enforce"], ["review", "enforce"], ["watch", "observe"]]);
  expect(added.refused).toEqual([
    { name: "second", why: "second: the done-when review is the module named review; give this module another angle, or that name" },
    { name: "bad", why: "bad: steps: every is a count of 1 or more" },
    { name: "style s", why: "style s: module 4 needs a name, or uses naming a module" },
    { name: "style s", why: "style s: module 5: change: debounceMs is a number of 0 or more" }]);
});

// The runner's timer, driven by the test: each wait is held until the test lets it go.
const clock = () => {
  const waits: { ms: number; go: () => void }[] = [];
  const deadline = (ms: number) => { let go!: () => void; const expired = new Promise<void>(r => { go = r; }); waits.push({ ms, go }); return { expired, cancel: () => {} }; };
  return { deadline, waits: (ms: number) => waits.filter(w => w.ms === ms) };
};
// A program that finishes only when the test lets it.
const gated = () => {
  const held: (() => void)[] = [];
  let calls = 0;
  return { calls: () => calls, held, finish: () => held.splice(0).forEach(go => go()),
    run: async () => { calls++; await new Promise<void>(r => held.push(r)); return FAIL; } };
};
// Yields to the event loop until `cond` holds, at most n times: it waits on a condition, never on a duration.
const until = async (cond: () => boolean, n = 2000) => { for (let i = 0; i < n && !cond(); i++) await new Promise(r => setImmediate(r)); return cond(); };
// A fixture whose check row runs on change.
const changing = async (debounceMs?: number) => {
  const c = clock(), k = kit({ deadline: c.deadline });
  k.files.set(".loopkit/blueprint.json", blueprint({ modules: [{ name: "tests", uses: "check", when: ["src/**"], with: { tool: "fake", run: ["fake-test"] },
    on: [{ on: "change", ...(debounceMs !== undefined && { debounceMs }) }] }] }));
  k.files.set("src/a.ts", "1");
  await k.lk.newItem("ask", ["one"]);
  return { k, c };
};
const CHANGE = { on: "change", paths: ["src/a.ts"] };

test("trigger: ten changes in a row start at most two runs: one in flight, one more after it", async () => {
  const { k } = await changing(), prog = gated();
  k.proc.run = prog.run;
  k.files.set("src/a.ts", "0");
  const first = k.lk.fire(CHANGE);
  expect(await until(() => prog.calls() === 1)).toBe(true);
  // Nine more changes, each moving the work, while the first run is in flight.
  let settled = 0;
  const rest = Array.from({ length: 9 }, (_, i) => { k.files.set("src/a.ts", `${i + 1}`); return k.lk.fire(CHANGE).finally(() => settled++); });
  await until(() => settled === 8);   // eight collapse into the one queued
  expect(prog.calls()).toBe(1);
  prog.finish();
  expect(await until(() => prog.calls() === 2)).toBe(true);
  prog.finish();
  const fired = await Promise.all([first, ...rest]);
  expect(prog.calls()).toBe(2);
  expect(fired.filter(f => f.ran)).toHaveLength(2);
  expect(fired.flatMap(f => f.deliver)).toHaveLength(1);   // the same findings twice: delivered once
});
test("trigger: a change waits its debounceMs; ten inside it start one run", async () => {
  const { k, c } = await changing(50);
  let calls = 0;
  k.proc.run = async () => (calls++, FAIL);
  const fires = [];
  for (let i = 0; i < 10; i++) {
    k.files.set("src/a.ts", `${i}`);
    fires.push(k.lk.fire(CHANGE));
    await until(() => c.waits(50).length === i + 1);   // its wait has begun
  }
  for (const w of c.waits(50)) w.go();
  await Promise.all(fires);
  expect(calls).toBe(1);
});
test("trigger: two firings that want the same rows, one debounced, both finish: no firing holds a row the other waits for", async () => {
  const c = clock(), prog = gated(), k = kit({ deadline: c.deadline });
  const check = (name: string, change: Record<string, unknown>) => ({ name, uses: "check", with: { tool: "fake", run: ["t"] }, on: ["turn-end", { on: "change", ...change }] });
  k.files.set(".loopkit/blueprint.json", blueprint({ modules: [check("a", { debounceMs: 30 }), check("b", {})] }));
  k.files.set("src/a.ts", "1");
  await k.lk.newItem("ask", ["one"]);
  k.proc.run = prog.run;
  // The change waits on a's debounce (the old runner took b meanwhile); the turn end then wants a and b.
  let done = false;
  const change = k.lk.fire(CHANGE);
  await until(() => c.waits(30).length === 1);
  const end = k.lk.turnEnd();
  void Promise.all([change, end]).then(() => { done = true; });
  for (let i = 0; i < 10 && !done; i++) {
    for (const w of c.waits(30)) w.go();
    prog.finish();
    await until(() => done || prog.held.length > 0);
  }
  expect(done).toBe(true);
});
test("trigger: a trigger no row lists reads no records (the blueprint's acceptances come from the store's kept picks: Task 17a)", async () => {
  const { k } = await changing();
  const read = k.store.read;
  let n = 0;
  k.store.read = item => (n++, read(item));
  expect(await k.lk.fire({ on: "steps", steps: 1 })).toEqual({ judged: [], deliver: [], ran: false });
  expect(n).toBe(0);
});

test("trigger: change matches when against the paths it names; steps fires a row on a multiple of its every", async () => {
  const k = kit();
  k.files.set(".loopkit/blueprint.json", blueprint({ modules: [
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
  k.files.set(".loopkit/blueprint.json", blueprint({ checks: [row()] })); k.files.set("src/a.ts", "1");
  await k.lk.newItem("ask", ["one"]);
  k.world.run = FAIL;
  const r = await runCommand(k.lk, ["fire", "turn-end"]);
  expect(r.code).toBe(0);
  const out = JSON.parse(r.text);
  expect(out.judged).toMatchObject([{ id: "1.j1", judge: { name: "tests" }, status: "findings", trigger: "turn-end" }]);
  expect(out.deliver).toEqual([{ to: "worker", text: "tests: not clean:\n  \"(fail) adds two numbers\"", row: "tests", iteration: "1", judgement: "1.j1" }]);
  expect(JSON.parse((await runCommand(k.lk, ["fire", "change", "--paths", "src/a.ts,docs/b.md"])).text)).toEqual({ judged: [], deliver: [] });
  for (const bad of [["fire", "close"], ["fire", "steps", "--steps", "0"]]) expect((await runCommand(k.lk, bad)).code).toBe(1);
});
