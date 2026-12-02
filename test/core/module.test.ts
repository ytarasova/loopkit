import { expect, test } from "bun:test";
import { runCommand } from "../../src/core/commands";
import type { Module } from "../../src/core/module";
import { CORE_MODULES } from "../../src/core/modules/index";
import { kit, says } from "../support/kit";

// A module registered by a test alone: nothing under src/core/ names it.
const fake = (over: Partial<Module> = {}): Module => ({
  name: "fake", job: "says what the test tells it", useWhen: "in tests", judge: "check",
  needs: () => ["store"], sees: async () => [],
  run: async (_ports, scope) => ({ status: "findings", findings: [{ text: `seen ${scope.fired.on}` }], evidence: [] }),
  ...over,
});
const blueprint = (rows: unknown[]) => JSON.stringify({ floor: rows });

test("module: a fake module registered in a test runs through loopkit run, with no core edit", async () => {
  const k = kit({ modules: [...CORE_MODULES, fake()] });
  k.files.set(".loopkit/config.json", blueprint([{ name: "faked", uses: "fake", on: ["close"] }]));
  await k.lk.newItem("ask", ["one"]);
  const r = await runCommand(k.lk, ["run", "faked"]);
  expect(r).toMatchObject({ code: 1, text: "faked: not verified\n  seen ask" });
  const j = (await k.records()).at(-1)!;
  expect(j).toMatchObject({ kind: "judgement", judge: { kind: "check", name: "faked" }, by: { kind: "loopkit" }, findings: ["seen ask"] });
  expect(j).not.toHaveProperty("trigger");   // asked: the trigger absent reads as ask
  expect((await runCommand(k.lk, ["run", "nowhere"])).code).toBe(1);
});

test("module: a module that appends a record itself is refused; only the runner writes", async () => {
  const k = kit({ modules: [...CORE_MODULES, fake({ async run(ports, scope) {
    await ports.store.append(scope.item, []);
    return { status: "clean", findings: [], evidence: [] };
  } })] });
  k.files.set(".loopkit/config.json", blueprint([{ name: "sneaky", uses: "fake" }]));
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
  k.files.set(".loopkit/config.json", blueprint([{ name: "watch", uses: "review", on: ["close"] }]));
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
  expect(s.findings.map(f => f.text)).toEqual(["the watch saw a scope slip"]);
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
  const state: Module = fake({ name: "state", judge: "model", async run(ports) {
    const w = await ports.artifacts.whole();
    return { status: "clean", findings: [], evidence: [{ what: "tree", address: w.address, hash: w.hash }] };
  } });
  const k = kit({ modules: [...CORE_MODULES, state] });
  k.files.set(".loopkit/config.json", blueprint([{ name: "diff", uses: "state" }]));
  await k.lk.newItem("ask", ["one"]);
  const [j] = await k.lk.run("diff");
  k.files.set("notes.md", "n");                                // the working state moves: its judgement is stale
  expect((await k.lk.state()).stale).toContain(j!.id);
  const [again] = await k.lk.run("diff");
  await k.lk.addEvidence("notes.md");                          // evidence added, the working state unchanged
  expect((await k.lk.state()).stale).not.toContain(again!.id);
});
