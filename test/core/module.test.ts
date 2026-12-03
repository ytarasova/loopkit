import { expect, test } from "bun:test";
import { runCommand } from "../../src/core/commands";
import type { Module } from "../../src/core/module";
import { CORE_MODULES } from "../../src/core/modules/index";
import { kit, says } from "../support/kit";
import { plain } from "../../src/core/said";

// A module registered by a test alone: nothing under src/core/ names it.
const fake = (over: Partial<Module> = {}): Module => ({
  name: "fake", job: "says what the test tells it", useWhen: "in tests", judge: "check",
  needs: () => ["store"], sees: async () => [],
  run: async (_ports, scope) => ({ status: "findings", findings: [{ text: `seen ${scope.fired.on}` }], evidence: [] }),
  ...over,
});
const blueprint = (rows: unknown[]) => JSON.stringify({ modules: rows });

test("module: a fake module registered in a test runs through loopkit run, with no core edit", async () => {
  const k = kit({ modules: [...CORE_MODULES, fake()] });
  k.files.set(".loopkit/blueprint.json", blueprint([{ name: "faked", uses: "fake", on: ["close"] }]));
  await k.lk.newItem("ask", ["one"]);
  const r = await runCommand(k.lk, ["run", "faked"]);
  expect(r).toMatchObject({ code: 1, text: "faked: not verified\n  “seen ask”" });
  const j = (await k.records()).at(-1)!;
  expect(j).toMatchObject({ kind: "judgement", judge: { kind: "check", name: "faked" }, by: { kind: "loopkit" }, findings: ["seen ask"] });
  expect(j).not.toHaveProperty("trigger");   // asked: the trigger absent reads as ask
  const [again] = await k.lk.run("faked");   // it names nothing it sees: nothing to compare, so it runs each time
  expect(again!.id).not.toBe(j.id);
  expect((await runCommand(k.lk, ["run", "nowhere"])).code).toBe(1);
});

test("module: a module that appends a record itself is refused; only the runner writes", async () => {
  const k = kit({ modules: [...CORE_MODULES, fake({ async run(ports, scope) {
    await ports.store.append(scope.item, []);
    return { status: "clean", findings: [], evidence: [] };
  } })] });
  k.files.set(".loopkit/blueprint.json", blueprint([{ name: "sneaky", uses: "fake" }]));
  await k.lk.newItem("ask", ["one"]);
  const before = (await k.records()).length;
  const [j] = await k.lk.run("sneaky");
  expect(j).toMatchObject({ status: "unchecked", findings: ["sneaky: a module returns a result; loopkit writes the record"] });
  expect((await k.records()).length).toBe(before + 1);   // the judgement, and nothing the module wrote
});

test("module: the close gate fires the close trigger; the judgements it writes say so", async () => {
  const k = kit();
  await k.lk.newItem("ask", ["one"]);
  k.files.set("spec.md", "v1"); await k.lk.addEvidence("spec.md");
  k.world.answer = says({ d1: "delivered" });
  await k.lk.closeIteration("done", "written");
  expect((await k.records()).filter(r => r.kind === "judgement")).toMatchObject([{ judge: { name: "review" }, trigger: "close" }]);
});

// Derive rules 2 to 4 (fable-spec §8), each planted where the old rule gives the other answer.
const watched = async () => {
  const k = kit();
  k.files.set(".loopkit/blueprint.json", blueprint([{ name: "watch", uses: "review", with: { angle: "watch" }, on: ["close"] }]));
  await k.lk.newItem("ask", ["one"]);
  return k;
};

test("derive rule 2: a person's review leaves another model row's findings standing", async () => {
  const k = await watched();
  k.files.set("spec.md", "v1"); await k.lk.addEvidence("spec.md");
  k.world.answer = says({}, { findings: ["the watch saw a scope slip"] });
  await k.lk.run("watch");
  await k.person.personReview([], ["d1"]);
  const s = await k.lk.state();
  expect(s.iterations[0]!.own).toBe("findings");
  expect(s.findings.map(f => plain(f.text))).toEqual(["“the watch saw a scope slip”"]);
});

test("derive rule 3: a model judgement of a row other than review does not make the join", async () => {
  const k = await watched();
  const root = (await k.lk.focus()).iteration!;
  await k.lk.startIteration("part");
  k.files.set("a.md", "a"); await k.lk.addEvidence("a.md");
  k.world.answer = says({ d1: "delivered" });
  expect((await k.lk.closeIteration("done", "built")).closed).toBeDefined();
  const atRoot = k.lk.at({ iteration: root });
  await atRoot.run("watch");                                   // clean, after the part closed
  expect((await k.lk.state()).iterations[0]!.status).toBe("not-yet");
  await atRoot.modelReview();                                  // the review row's judgement joins
  expect((await k.lk.state()).iterations[0]!.status).toBe("clean");
});

test("derive rule 4: a row that judged the working state is not stale when evidence is added", async () => {
  const tree = async (ports: Parameters<Module["run"]>[0]) => { const w = await ports.artifacts.whole(); return [{ what: "tree", address: w.address, hash: w.hash }]; };
  const state: Module = fake({ name: "state", judge: "model", sees: tree,
    async run(ports) { return { status: "clean", findings: [], evidence: await tree(ports) }; } });
  const k = kit({ modules: [...CORE_MODULES, state] });
  k.files.set(".loopkit/blueprint.json", blueprint([{ name: "diff", uses: "state" }]));
  await k.lk.newItem("ask", ["one"]);
  const [j] = await k.lk.run("diff");
  k.files.set("notes.md", "n");                                // the working state moves: its judgement is stale
  expect((await k.lk.state()).stale).toContain(j!.id);
  const [again] = await k.lk.run("diff");
  await k.lk.addEvidence("notes.md");                          // evidence added, the working state unchanged
  expect((await k.lk.state()).stale).not.toContain(again!.id);
});

const checkRow = (name: string, when: string[]) => ({ name, tool: "fake", run: ["t"], when });

test("runner: a triggered run and a hand run of one row write the same judgement, but for its trigger, id and time", async () => {   // d11
  const fixture = async () => {
    const k = kit();
    k.files.set(".loopkit/blueprint.json", JSON.stringify({ checks: [checkRow("tests", ["src/**"])] })); k.files.set("src/a.ts", "1");
    k.world.run = { code: 1, stdout: "(fail) adds", stderr: "", timedOut: false };
    await k.lk.newItem("ask", ["one"]);
    return k;
  };
  const [byTrigger, byHand] = [await fixture(), await fixture()];
  await byTrigger.lk.turnEnd();
  await byHand.lk.run("tests");
  const judged = async (k: ReturnType<typeof kit>) => {
    const r = await k.records(), j = r.findLast(x => x.kind === "judgement")!, e = r.find(x => x.id === (j as { evidence: string[] }).evidence[0]);
    const { id: _i, at: _a, ms: _m, trigger: _t, evidence: _e, links: _l, iteration: _it, ...rest } = j as Record<string, unknown>;
    return { ...rest, evidence: e && { what: (e as unknown as { what: string }).what, hash: (e as { hash: string }).hash } };
  };
  expect(await judged(byTrigger)).toEqual(await judged(byHand));
  expect((await byTrigger.records()).findLast(x => x.kind === "judgement")).toMatchObject({ trigger: "turn-end", judge: { name: "tests" }, status: "findings" });
});

test("blueprint: a malformed row stands turn after turn while the work moves: written once, never 'same failure'", async () => {   // review I2
  const k = kit();
  k.files.set(".loopkit/blueprint.json", JSON.stringify({ checks: [checkRow("tests", ["src/**"]), { name: "lint", tool: "fake", run: [], when: [] }] }));
  await k.lk.newItem("ask", ["one"]);
  const lint = async () => (await k.records()).filter(r => r.kind === "judgement" && r.judge.name === "lint").length;
  const counts = [];
  for (let i = 0; i < 6; i++) { k.files.set("src/a.ts", String(i)); await k.lk.turnEnd(); counts.push(await lint()); }
  expect(counts).toEqual([1, 1, 1, 1, 1, 1]);
  expect((await k.lk.state()).offCourse.map(o => o.text).join("\n")).not.toContain("same failure");
});

test("blueprint: a check row whose when stops matching is history: the close passes, as before", async () => {   // review I3
  const k = kit();
  k.files.set(".loopkit/blueprint.json", JSON.stringify({ checks: [checkRow("unit", ["src/**"]), checkRow("docs", ["docs/**"])] }));
  k.files.set("src/a.ts", "1"); k.files.set("docs/a.md", "1");
  await k.lk.newItem("ask", ["one"]);
  await k.lk.startIteration("part");
  expect((await k.lk.check()).map(j => j.judge.name)).toEqual(["unit", "docs"]);
  k.files.delete("docs/a.md");                                 // docs/** matches no changed path now
  k.files.set("spec.md", "v1"); await k.lk.addEvidence("spec.md");
  k.world.answer = says({ d1: "delivered" });
  expect(await k.lk.closeIteration("done", "built")).toMatchObject({ findings: [] });
});

test("blueprint: one done-when review per close: the row named review; another row doing it is refused; a watch is its own", async () => {   // review M3
  const reviews = async (rows: unknown[]) => {
    const k = kit();
    k.files.set(".loopkit/blueprint.json", blueprint(rows));
    await k.lk.newItem("ask", ["one"]);
    k.files.set("spec.md", "v1"); await k.lk.addEvidence("spec.md");
    await k.lk.closeIteration("done", "written");
    return { rows: (await runCommand(k.lk, ["doctor"])).text.split("\n").filter(l => l.startsWith("module ")),
      asked: k.world.prompts.length };
  };
  const named = await reviews([{ name: "review", uses: "review", on: ["close"] }]);
  expect(named).toEqual({ rows: ["module review (kind review), on close, blocks done: ok"], asked: 1 });
  const other = await reviews([{ name: "done-review", uses: "review", on: ["close"] }]);
  expect(other.asked).toBe(1);                                  // the model asked once, by the implied review row
  expect(other.rows).toEqual(["module review (kind review), on close, blocks done: ok",
    "module done-review: refused: done-review: the done-when review is the module named review; give this module another angle, or that name"]);
  const watch = await reviews([{ name: "watch", uses: "review", with: { angle: "watch" }, on: ["close"] }]);
  expect(watch.rows.map(l => l.split(":")[0])).toEqual(["module watch (kind review), on close, blocks done", "module review (kind review), on close, blocks done"]);
});

test("runner: a module past its time is unchecked with the reason; nothing hangs", async () => {   // review M10
  const k = kit({ modules: [...CORE_MODULES, fake({ run: () => new Promise(() => {}) })] });
  k.files.set(".loopkit/blueprint.json", blueprint([{ name: "slow", uses: "fake", with: { timeoutMs: 20 } }]));
  await k.lk.newItem("ask", ["one"]);
  expect(await k.lk.run("slow")).toMatchObject([{ status: "unchecked", findings: ["slow: timed out after 20 ms"] }]);
});
