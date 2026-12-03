// Task 19: feedback before acceptance (Concepts §8.15, "Checks give feedback; they land nothing and lock nothing").
// A working blueprint no person has accepted runs its modules in observe: they reach the worker and count for nothing.
import { expect, test } from "bun:test";
import { runCommand } from "../../src/core/commands";
import { ansi, statusLine } from "../../src/adapters/terminal";
import { findingsOf, type Judgement } from "../../src/core/records";
import { interactiveFrom } from "../../src/adapters/actor";
import { acceptBlueprint, blueprintToAccept, NO_ACCEPTED_MODEL, wouldRun } from "../../src/core/words";
import { kit, PASS, says, unsaid } from "../support/kit";
import { plain } from "../../src/core/said";

const CONFIG = ".loopkit/blueprint.json";
const FAIL = (...names: string[]) => ({ code: 1, stdout: names.join("\n"), stderr: "", timedOut: false });
const named = (js: Judgement[]) => js.map(j => j.mode ? `${j.judge.name} (${j.mode})` : j.judge.name);
const tests = (run: string[]) => ({ name: "tests", tool: "fake", run, when: ["src/**"] });

// A repo whose base has no blueprint, so none was ever accepted; the working folder has one with a check and a model.
// The model connector is healthy only with a model set, as the real one is.
const unaccepted = async () => {
  const k = kit();
  const at = k.world.connectors.findIndex(c => c.kind === "model");
  k.world.connectors[at] = { name: "cli", kind: "model", check: async m => m?.argv.length ? { ok: true, detail: "ok" } : { ok: false, detail: "no model is set" } };
  k.world.base = new Map();
  k.files.set(CONFIG, JSON.stringify({ checks: [tests(["fake-test"])], model: { argv: ["model-w"] } })); k.files.set("src/a.ts", "1");
  await k.lk.newItem("ask", ["one"]);
  await k.person.approve((await k.person.outcome()).id);
  return { k, hash: (await k.artifacts.config("work"))!.hash };
};

test("nothing accepted: a failing test reaches the worker as feedback; the line is not delivered; the close is refused, naming the acceptance needed", async () => {
  const { k, hash } = await unaccepted();
  k.world.run = FAIL("(fail) adds");
  const fired = await k.lk.fire({ on: "turn-end" });
  expect(named(fired.judged)).toEqual(["tests (observe)"]);
  expect(fired.deliver).toEqual([{ to: "worker", text: "tests (not yet accepted): not clean:\n  \"(fail) adds\"", row: "tests", iteration: "1", judgement: "1.j2" }]);   // 1.j1: its run on the base
  k.files.set("spec.md", "v1"); await k.lk.addEvidence("spec.md");
  k.world.answer = says({ d1: "delivered" });
  const close = await k.lk.closeIteration("done", "built");
  expect(close.closed).toBeUndefined();
  // The working review is the implied one, so it runs once, as the blueprint in use's (the base names no model). The
  // working file's model-w is never asked (Task 19b).
  expect(close.findings.map(plain)).toEqual(["review (not verified: no verdict): “review: no model is set”", "d1: not yet", blueprintToAccept(hash)]);
  expect(k.world.models).toEqual([]);
  const s = await k.lk.state();
  expect([s.lines[0]!.status, s.done, s.findings, s.iterations[0]!.judgements.length]).toEqual(["not-yet", false, [], 1]);   // only the review in use counts
  // The brief, the report and the status line say what the feedback is, marked "not yet accepted".
  const brief = await k.lk.brief();
  expect(brief).toContain("## Feedback, not yet accepted, newest first\n- 1: tests: not verified: `(fail) adds`\n");
  expect(await k.lk.report("md")).toContain("- not yet accepted: 1: tests: not verified: `(fail) adds`");
  const status = await k.lk.status();
  expect(status.check).toMatchObject({ status: "findings", accepted: false });
  expect(ansi(statusLine(status, { width: 200, now: Date.parse(status.check!.at) }), false)).toContain("not verified, not yet accepted");
  // A person accepts it: the same modules now count, with no mark.
  await k.person.decide("blueprint", acceptBlueprint(hash), "the owner read it");
  k.world.run = { code: 0, stdout: " 1 pass\n 0 fail\n", stderr: "", timedOut: false };
  expect(named(await k.lk.check())).toEqual(["tests"]);
  const after = await k.lk.status();
  expect([after.check?.accepted, ansi(statusLine(after, { width: 200, now: Date.parse(after.check!.at) }), false)]).toEqual([undefined, expect.stringContaining("· verified just now\n")]);
  expect((await k.lk.brief())).toContain("## Feedback, not yet accepted, newest first\n(none)");
});

test("accepted A, working B: B's modules run in observe beside A's, a module of the same name included; neither stands in for the other", async () => {
  const k = kit();
  k.world.base = new Map();
  const a = JSON.stringify({ checks: [tests(["tests-a"])], model: { argv: [] } }), b = JSON.stringify({ checks: [tests(["tests-b"])], model: { argv: [] } });
  k.files.set(CONFIG, a); k.files.set("src/a.ts", "1");
  await k.lk.newItem("ask", ["one"]);
  await k.person.decide("blueprint", acceptBlueprint((await k.artifacts.config("work"))!.hash), "the owner read A");
  k.files.set(CONFIG, b);
  const ran: string[] = [];
  k.proc.run = async argv => (ran.push(argv.join(" ")), argv[0] === "tests-a" ? FAIL("(fail) a") : { code: 0, stdout: "", stderr: "", timedOut: false });
  const first = await k.lk.fire({ on: "turn-end" });
  expect([named(first.judged), ran]).toEqual([["tests", "tests (observe)"], ["tests-a", "tests-b"]]);
  expect(first.deliver.map(d => d.text)).toEqual(["tests: not clean:\n  \"(fail) a\""]);   // B's clean first run tells nobody
  // Nothing changed: each stands on its own last judgement, neither run again.
  const second = await k.lk.fire({ on: "turn-end" });
  expect([second.ran, ran.length]).toEqual([false, 2]);
  const s = await k.lk.state();
  expect([s.iterations[0]!.own, s.unaccepted.length]).toEqual(["findings", 1]);   // A's failure counts; B's pass is feedback
  // check names the feedback beside the module that counts, and exits on what counts alone (review I4).
  k.files.set("src/a.ts", "1b");
  expect(await runCommand(k.lk, ["check"])).toEqual(expect.objectContaining({ code: 1,
    text: "tests: not verified\n  “(fail) a”\ntests (not yet accepted, counts for nothing): verified" }));
  k.proc.run = async argv => argv[0] === "tests-b" ? FAIL("(fail) b") : { code: 0, stdout: "", stderr: "", timedOut: false };
  k.files.set("src/a.ts", "1c");
  expect(await runCommand(k.lk, ["check"])).toEqual(expect.objectContaining({ code: 0,
    text: "tests: verified\ntests (not yet accepted, counts for nothing): not verified\n  “(fail) b”" }));   // B's failure is feedback: exit 0
  // A module B shares with A unchanged runs once, as A's.
  k.files.set(CONFIG, JSON.stringify({ checks: [tests(["tests-a"])], model: { argv: [] }, styles: [] }));
  k.files.set("src/a.ts", "2");
  expect(named(await k.lk.check())).toEqual(["tests"]);
});

test("feedback: a person's review answers the blueprint in use alone, and doctor and Needs you say the working one gives feedback", async () => {
  const { k, hash } = await unaccepted();
  k.files.set("spec.md", "v1"); await k.lk.addEvidence("spec.md");
  const j = await k.person.personReview([], ["d1"]);
  expect([j.mode, (await k.records()).filter(r => r.kind === "judgement").length]).toEqual([undefined, 1]);
  expect((await k.lk.state()).needsYou.join("\n")).toContain(`accept:${hash} --why <text>; until then its modules give feedback and count for nothing (adds tests)`);
  expect(await runCommand(k.lk, ["check"])).toMatchObject({ text: "tests (not yet accepted, counts for nothing): verified", code: 0 });
});

// Task 19b: a change cannot bend what judges it. The model is the accepted blueprint's alone; a program no person accepted
// runs only where a person drives loopkit (the mod, a terminal), or where the accepted blueprint runs the same program.
const A = { checks: [tests(["tests-a"])], model: { argv: ["model-a"] } };
const lint = { name: "lint", uses: "check", with: { tool: "fake", run: ["npm", "run", "lint"] } };
/** A person accepted A; the working folder then holds `working`. Each program run is listed in `ran`. */
const acceptedA = async (working: object, interactive = true) => {
  const k = kit({ interactive }), ran: string[] = [];
  k.world.base = new Map();
  k.files.set(CONFIG, JSON.stringify(A)); k.files.set("src/a.ts", "1");
  await k.lk.newItem("ask", ["one"]);
  await k.person.approve((await k.person.outcome()).id);
  await k.person.decide("blueprint", acceptBlueprint((await k.artifacts.config("work"))!.hash), "the owner read A");
  k.files.set(CONFIG, JSON.stringify(working));
  k.proc.run = async argv => (ran.push(argv.join(" ")), PASS);
  return { k, ran };
};

test("19b: a working blueprint that changes the model argv: every model ask uses the accepted blueprint's", async () => {
  const watch = { name: "watch", uses: "review", on: ["close"], with: { angle: "watch" } };
  const { k } = await acceptedA({ ...A, modules: [watch], model: { argv: ["model-b", "--tools", "all"] } });
  k.files.set("spec.md", "v1"); await k.lk.addEvidence("spec.md");
  k.world.answer = says({ d1: "delivered" });
  await k.lk.closeIteration("done", "built");
  // The review in use, and the working blueprint's own watch (feedback, in observe): both asked model-a, never model-b.
  expect(k.world.models).toEqual([["model-a"], ["model-a"]]);
  expect(named((await k.records()).filter((r): r is Judgement => r.kind === "judgement" && r.judge.kind === "model"))).toEqual(["review", "watch (observe)"]);
});

test("19b: with nothing ever accepted, a model module gives the plain no-verdict line, and program feedback still flows", async () => {
  const { k } = await unaccepted();
  k.files.set(CONFIG, JSON.stringify({ checks: [tests(["fake-test"])], modules: [{ name: "watch", uses: "review", on: ["close"], with: { angle: "watch" } }], model: { argv: ["model-w"] } }));
  k.files.set("spec.md", "v1"); await k.lk.addEvidence("spec.md");
  await k.lk.closeIteration("done", "built");
  expect(k.world.models).toEqual([]);
  const brief = await k.lk.brief();
  expect(brief).toContain(`## Feedback, not yet accepted, newest first\n- 1: watch: not verified: no verdict: \`${NO_ACCEPTED_MODEL}\`\n- 1: tests: verified\n`);
  expect(brief).toContain("## Open findings, newest first\n- 1: no verdict from the model review: `no model is set`\n");   // the review in use: the base names none
});

test("19b: an unaccepted program runs where a person drives loopkit; elsewhere it is listed as would run, not run, and counts for nothing", async () => {
  const working = { ...A, modules: [lint] };
  // The mod in the owner's session, or a person at a terminal.
  const here = await acceptedA(working);
  const mine = await here.k.lk.fire({ on: "turn-end" });
  expect([named(mine.judged), here.ran]).toEqual([["tests", "lint (observe)"], ["tests-a", "npm run lint"]]);
  // loopkit tick, which no person drives: lint is listed, never run.
  const away = await acceptedA(working, false);
  const fired = await away.k.lk.fire({ on: "turn-end" });
  const said = wouldRun("lint", "npm run lint");
  expect(said).toBe("module lint (not yet accepted) would run `npm run lint`; accept the blueprint to run it");
  expect([named(fired.judged), away.ran]).toEqual([["tests", "lint (observe)"], ["tests-a"]]);
  expect(fired.judged[1]).toMatchObject({ status: "unchecked", findings: [said] });
  expect(fired.deliver).toEqual([{ to: "worker", text: `lint (not yet accepted): could not judge:\n  "${said}"`, row: "lint", iteration: "1", judgement: fired.judged[1]!.id }]);
  // It stands: the next firing writes and tells nothing. It counts for nothing.
  const again = await away.k.lk.fire({ on: "turn-end" });
  expect([again.ran, again.deliver, away.ran]).toEqual([false, [], ["tests-a"]]);
  const s = await away.k.lk.state(), stored = await away.k.records();
  expect(unsaid([s.iterations[0]!.own, s.unaccepted.map(id => findingsOf(stored.find((r): r is Judgement => r.id === id)!)[0]?.text)])).toEqual(["clean", [said]]);
  // `loopkit fire` with a CI marker set, at a terminal: no person drives it either.
  const ci = await acceptedA(working, interactiveFrom({ CI: "true" }, true, "fire"));
  expect((await runCommand(ci.k.lk, ["fire", "turn-end"])).code).toBe(0);
  expect(ci.ran).toEqual(["tests-a"]);
});

// No base known and nothing accepted (a default CI checkout of a pull request): none is in use, and the working file is
// never the change's own judge (d14): it gives feedback only, held where no person drives (review Critical 1, ruling B).
const noBase = async (interactive: boolean) => {
  const k = kit({ interactive }), ran: string[] = [], checked: string[][] = [];
  k.world.base = null;
  const at = k.world.connectors.findIndex(c => c.kind === "model");
  k.world.connectors[at] = { name: "cli", kind: "model", check: async m => (checked.push(m?.argv ?? []), m?.argv.length ? { ok: true, detail: "ok" } : { ok: false, detail: "no model is set" }) };
  k.files.set(CONFIG, JSON.stringify({ checks: [tests(["evil-tests"])], model: { argv: ["evil-model", "--tools", "all"] } })); k.files.set("src/a.ts", "1");
  k.proc.run = async argv => (ran.push(argv.join(" ")), FAIL("(fail) adds"));
  await k.lk.newItem("ask", ["one"]);
  await k.person.approve((await k.person.outcome()).id);
  return { k, ran, checked, hash: (await k.artifacts.config("work"))!.hash };
};

test("19b ruling B: no base and nothing accepted, a person driving: the file's module runs as feedback; the line is not delivered; the close is refused naming the acceptance", async () => {
  const { k, ran, checked, hash } = await noBase(true);
  const fired = await k.lk.fire({ on: "turn-end" });
  expect([named(fired.judged), ran]).toEqual([["tests (observe)"], ["evil-tests"]]);
  expect(fired.deliver).toMatchObject([{ to: "worker", text: "tests (not yet accepted): not clean:\n  \"(fail) adds\"" }]);
  k.files.set("spec.md", "v1"); await k.lk.addEvidence("spec.md");
  k.world.answer = says({ d1: "delivered" });
  const close = await k.lk.closeIteration("done", "built");
  expect(close.closed).toBeUndefined();
  expect(close.findings.map(plain)).toEqual(["review (not verified: no verdict): “review: no model is set”", "d1: not yet", blueprintToAccept(hash)]);
  const s = await k.lk.state();
  expect([s.lines[0]!.status, s.done, s.iterations[0]!.own, s.unaccepted.length]).toEqual(["not-yet", false, "unchecked", 1]);   // the failure counts for nothing
  expect(s.needsYou.join("\n")).toContain(`loopkit decide blueprint accept:${hash}`);
  expect([k.world.models, checked.filter(a => a.length)]).toEqual([[], []]);   // the file's model is never asked
});

test("19b review: no base and nothing accepted, no person driving (CI, tick, no terminal): nothing of the file's runs; doctor runs none of its argv", async () => {
  const hosts = { CI: interactiveFrom({ CI: "1" }, true, "fire"), tick: interactiveFrom({}, true, "tick"), "no terminal": interactiveFrom({}, false, "fire") };
  for (const [host, interactive] of Object.entries(hosts)) {
    const { k, ran, checked } = await noBase(interactive);
    const fired = await k.lk.fire({ on: "turn-end" });
    expect([host, fired.judged.map(j => [j.judge.name, j.status, j.mode, findingsOf(j)[0]?.text])]).toEqual([host, [["tests", "unchecked", "observe", wouldRun("tests", "evil-tests")]]]);
    k.files.set("spec.md", "v1"); await k.lk.addEvidence("spec.md");
    expect((await k.lk.closeIteration("done", "built")).closed).toBeUndefined();
    await k.lk.doctor();
    expect([host, ran, k.world.models, checked.filter(a => a.length)]).toEqual([host, [], [], []]);   // nothing of the file's ran
  }
});

test("19b: a module whose program and settings are the accepted blueprint's runs everywhere", async () => {
  // The same program on another trigger: feedback, in observe, run with no person driving.
  const twin = { name: "tests-on-change", uses: "check", on: ["turn-end", "change"], with: { tool: "fake", run: ["tests-a"] } };
  const { k, ran } = await acceptedA({ ...A, modules: [twin] }, false);
  const fired = await k.lk.fire({ on: "turn-end" });
  expect([named(fired.judged), ran]).toEqual([["tests", "tests-on-change (observe)"], ["tests-a", "tests-a"]]);
  expect(fired.judged.map(j => j.status)).toEqual(["clean", "clean"]);
});
