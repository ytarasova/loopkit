// Task 19: feedback before acceptance (Concepts §8.15, "Checks give feedback; they land nothing and lock nothing").
// A working blueprint no person has accepted runs its modules in observe: they reach the worker and count for nothing.
import { expect, test } from "bun:test";
import { runCommand } from "../../src/core/commands";
import { ansi, statusLine } from "../../src/adapters/terminal";
import type { Judgement } from "../../src/core/records";
import { acceptBlueprint, blueprintToAccept } from "../../src/core/words";
import { kit, says } from "../support/kit";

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
  expect(fired.deliver).toEqual([{ to: "worker", text: "tests (not yet accepted): not clean:\n  (fail) adds", row: "tests", iteration: "1", judgement: "1.j2" }]);   // 1.j1: its run on the base
  k.files.set("spec.md", "v1"); await k.lk.addEvidence("spec.md");
  k.world.answer = says({ d1: "delivered" });
  const close = await k.lk.closeIteration("done", "built");
  expect(close.closed).toBeUndefined();
  expect(close.findings).toEqual(["review (not verified: no verdict): review: no model is set", "d1: not yet", blueprintToAccept(hash)]);
  expect(k.world.models).toEqual([["model-w"]]);   // the working blueprint's review ran, with its model, and said d1 is delivered
  const s = await k.lk.state();
  expect([s.lines[0]!.status, s.done, s.findings, s.iterations[0]!.judgements.length]).toEqual(["not-yet", false, [], 1]);   // only the review in use counts
  // The brief, the report and the status line say what the feedback is, marked "not yet accepted".
  const brief = await k.lk.brief();
  expect(brief).toContain("## Feedback, not yet accepted, newest first\n- 1: review: verified\n- 1: tests: not verified: (fail) adds\n");
  expect(await k.lk.report("md")).toContain("- not yet accepted: 1: tests: not verified: (fail) adds");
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
  expect(first.deliver.map(d => d.text)).toEqual(["tests: not clean:\n  (fail) a"]);   // B's clean first run tells nobody
  // Nothing changed: each stands on its own last judgement, neither run again.
  const second = await k.lk.fire({ on: "turn-end" });
  expect([second.ran, ran.length]).toEqual([false, 2]);
  const s = await k.lk.state();
  expect([s.iterations[0]!.own, s.unaccepted.length]).toEqual(["findings", 1]);   // A's failure counts; B's pass is feedback
  // check names the feedback beside the module that counts, and exits on what counts alone (review I4).
  k.files.set("src/a.ts", "1b");
  expect(await runCommand(k.lk, ["check"])).toEqual(expect.objectContaining({ code: 1,
    text: "tests: not verified\n  (fail) a\ntests (not yet accepted, counts for nothing): verified" }));
  k.proc.run = async argv => argv[0] === "tests-b" ? FAIL("(fail) b") : { code: 0, stdout: "", stderr: "", timedOut: false };
  k.files.set("src/a.ts", "1c");
  expect(await runCommand(k.lk, ["check"])).toEqual(expect.objectContaining({ code: 0,
    text: "tests: verified\ntests (not yet accepted, counts for nothing): not verified\n  (fail) b" }));   // B's failure is feedback: exit 0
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
