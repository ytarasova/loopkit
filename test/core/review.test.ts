import { expect, test } from "bun:test";
import { agentCliModel } from "../../src/adapters/model-agent-cli";
import { runCommand } from "../../src/core/commands";
import type { Proc, ProcResult } from "../../src/core/ports";
import { kit, says } from "../support/kit";

const reviewed = async (lines = ["one"]) => {
  const k = kit();
  await k.lk.newItem("ask", lines);
  k.files.set("spec.md", "v1");
  const e = await k.lk.addEvidence("spec.md");
  return { k, e };
};

test("modelReview: a contradicted line and unasked work become findings and extras", async () => {   // P9, first half
  const k = kit();
  await k.lk.newItem("ask", ["a user can reset a password", "an email is sent"]);
  k.files.set("spec.md", "v1"); await k.lk.addEvidence("spec.md");
  k.world.answer = says({ d1: "delivered", d2: "contradicted" }, { extras: ["a dark mode"] });
  const j = await k.lk.modelReview();
  expect(j.status).toBe("findings");
  expect(j.findings.join("\n")).toContain("d2");
  expect(j.extras).toEqual(["a dark mode"]);
  expect(j.by.kind).toBe("loopkit");
});
test("modelReview: an answer that is not the JSON asked for, or names an unknown line, is unchecked", async () => {   // Review Focus
  const k = kit();
  await k.lk.newItem("ask", ["one"]);
  k.files.set("spec.md", "v1"); await k.lk.addEvidence("spec.md");
  k.world.answer = "Looks good to me!";
  expect(await k.lk.modelReview()).toMatchObject({ status: "unchecked", findings: [expect.stringContaining("Looks good")] });
  k.world.answer = says({ d9: "delivered" });
  expect((await k.lk.modelReview()).status).toBe("unchecked");
});
test("iter close: closing as done runs the checks and the model review first, and findings keep it open", async () => {
  const k = kit();
  await k.lk.newItem("ask", ["one"]);
  k.files.set("spec.md", "v1"); await k.lk.addEvidence("spec.md");
  k.world.answer = says({ d1: "contradicted" });
  const no = await k.lk.closeIteration("done", "written");
  expect(no.closed).toBeUndefined();
  expect(no.findings.join("\n")).toContain("d1");
  expect((await k.records()).some(r => r.kind === "judgement" && r.judge.kind === "model")).toBe(true);
  k.world.answer = says({ d1: "delivered" });
  expect((await k.lk.closeIteration("done", "written")).closed).toBeDefined();
});
test("modelReview: a clean answer marks its lines delivered and names the evidence it read", async () => {
  const { k, e } = await reviewed();
  k.world.answer = says({ d1: "delivered" });
  const j = await k.lk.modelReview();
  expect(j.status).toBe("clean");
  expect(j.lines).toEqual([{ id: "d1", says: "delivered" }]);
  expect(j.evidence).toContain(e.id);
  expect(j.judge).toEqual({ kind: "model", name: "review" });
  expect(j.costUsd).toBe(0.01);
});
test("modelReview: nothing to review is unchecked", async () => {
  const k = kit();
  await k.lk.newItem("ask", ["one"]);
  expect(await k.lk.modelReview()).toMatchObject({ status: "unchecked", findings: ["nothing to review"] });
});
test("modelReview: a join reads its parts' evidence", async () => {
  const k = kit();
  await k.lk.newItem("ask", ["one"]);
  const root = (await k.lk.focus()).iteration!;
  await k.lk.startIteration("part");
  k.files.set("a.md", "a");
  const e = await k.lk.addEvidence("a.md");
  await k.lk.closeIteration("done", "written");
  const j = await k.lk.at({ iteration: root }).modelReview();
  expect(j.iteration).toBe(root);
  expect(j.evidence).toContain(e.id);
});
test("modelReview: a model that fails or times out is unchecked with the reason", async () => {   // Review Focus
  const { k } = await reviewed();
  k.world.answer = new Error("model timed out after 600000 ms");
  expect(await k.lk.modelReview()).toMatchObject({ status: "unchecked", findings: ["model timed out after 600000 ms"] });
});
test("modelReview: no healthy model connector is unchecked with the reason", async () => {
  const { k } = await reviewed();
  k.world.connectors.splice(k.world.connectors.findIndex(c => c.kind === "model"), 1);
  expect(await k.lk.modelReview()).toMatchObject({ status: "unchecked", findings: [expect.stringContaining("model: no connector")] });
});
test("personReview: an agent cannot record one", async () => {
  const { k } = await reviewed();
  await expect(k.lk.personReview([], ["d1"])).rejects.toThrow("only a person can do this");
});
test("personReview: a person's is recorded with what it delivers and contradicts", async () => {
  const { k, e } = await reviewed(["one", "two"]);
  const j = await k.person.personReview(["label is wrong"], ["d1"], ["d2"]);
  expect(j.judge).toEqual({ kind: "person", name: "person review" });
  expect(j.by.kind).toBe("person");
  expect(j.status).toBe("findings");
  expect(j.lines).toEqual([{ id: "d1", says: "delivered" }, { id: "d2", says: "contradicted" }]);
  expect(j.evidence).toContain(e.id);
  await expect(k.person.personReview([], ["d9"])).rejects.toThrow("no done-when line d9");
});
test("iter close: the model review runs even when a person has judged, and the person's outranks it", async () => {
  const { k } = await reviewed();
  await k.person.personReview([], ["d1"]);
  k.world.answer = says({ d1: "contradicted" });
  const r = await k.lk.closeIteration("done", "x");
  expect((await k.records()).some(r => r.kind === "judgement" && r.judge.kind === "model")).toBe(true);
  expect(r.closed).toBeDefined();
});
test("iter close: a person's judgement on a version since changed does not stand; the model's counts", async () => {
  const { k } = await reviewed();
  await k.person.personReview([], ["d1"]);
  k.files.set("spec.md", "v2");
  k.world.answer = says({ d1: "contradicted" });
  expect((await k.lk.closeIteration("done", "x")).closed).toBeUndefined();
});
test("iter close: with no evidence a person's clean judgement does not close it", async () => {
  const k = kit();
  await k.lk.newItem("ask", ["one"]);
  await k.person.personReview([], ["d1"]);
  const r = await k.lk.closeIteration("done", "x");
  expect(r.closed).toBeUndefined();
  expect(r.findings).toEqual(["review (unchecked): nothing to review"]);
});
test("iter close: a check in findings keeps it open whatever the reviews say", async () => {
  const { k } = await reviewed();
  k.files.set(".loopkit/config.json", JSON.stringify({ checks: [{ name: "tests", tool: "fake", run: ["t"], when: ["src/**"] }], model: { argv: [] } }));
  k.files.set("src/a.ts", "1");
  k.world.run = { code: 1, stdout: "(fail) adds", stderr: "", timedOut: false };
  await k.person.personReview([], ["d1"]);
  k.world.answer = says({ d1: "delivered" });
  const r = await k.lk.closeIteration("done", "x");
  expect(r.closed).toBeUndefined();
  expect(r.findings.join("\n")).toContain("(fail) adds");
});
test("review: a model and a person judgement on uncommitted changes say so", async () => {
  const { k } = await reviewed();
  k.world.unpinned = "uncommitted changes";
  expect((await k.lk.modelReview()).unpinned).toBe("uncommitted changes");
  expect((await k.person.personReview([], ["d1"])).unpinned).toBe("uncommitted changes");
});
test("iter close: closing as not-used runs no judge", async () => {
  const { k } = await reviewed();
  const a = await k.lk.startIteration("a");
  expect((await k.lk.closeIteration("not-used", "dead end", a.id)).closed).toBeDefined();
  expect((await k.records()).some(r => r.kind === "judgement")).toBe(false);
});
test("cli: review --model, review --person, and iter close refused with its findings", async () => {
  const { k } = await reviewed(["one", "two"]);
  k.world.answer = says({ d1: "delivered" }, { findings: ["a typo"] });
  const m = await runCommand(k.lk, ["review", "--model"]);
  expect(m).toMatchObject({ code: 1, text: expect.stringContaining("a typo") });
  expect((await runCommand(k.lk, ["review", "--person", "--delivered", "d1"])).code).toBe(1);   // an agent
  const p = await runCommand(k.person, ["review", "--person", "--delivered", "d1,d2", "--findings", "wrong label"]);
  expect(p).toMatchObject({ code: 1, text: expect.stringContaining("wrong label") });
  expect((await runCommand(k.lk, ["review"])).code).toBe(1);
  k.world.answer = "nope";
  const c = await runCommand(k.lk, ["iter", "close", "--done", "--why", "x"]);
  expect(c.code).toBe(1);
});

const stub = (out: Partial<ProcResult>) => {
  const calls: string[][] = [];
  const proc: Proc = { run: async argv => { calls.push(argv); return { code: 0, stdout: "", stderr: "", timedOut: false, ...out }; } };
  return { proc, calls };
};
const ARGV = ["claude", "-p", "--output-format", "json", "--no-session-persistence"];
test("agent-cli: the prompt is the last argument; text is read from result and cost from total_cost_usd", async () => {
  const { proc, calls } = stub({ stdout: '{"result":"x","total_cost_usd":0.5,"is_error":false,"subtype":"success"}' });
  const r = await agentCliModel(proc, async () => ARGV).ask("the prompt");
  expect(calls[0]).toEqual([...ARGV, "the prompt"]);
  expect(r).toEqual({ text: "x", costUsd: 0.5 });
});
test("agent-cli: is_error true is an error", async () => {
  const { proc } = stub({ code: 1, stdout: '{"is_error":true,"result":"boom"}' });
  await expect(agentCliModel(proc, async () => ARGV).ask("p")).rejects.toThrow("boom");
  const sub = stub({ stdout: '{"is_error":false,"subtype":"error_max_turns","result":""}' });
  await expect(agentCliModel(sub.proc, async () => ARGV).ask("p")).rejects.toThrow("error_max_turns");
});
test("agent-cli: an empty argv, a timeout or output that is not JSON is an error; the check says why", async () => {
  const none = agentCliModel(stub({}).proc, async () => []);
  await expect(none.ask("p")).rejects.toThrow("no model configured");
  expect(await none.check()).toMatchObject({ ok: false, detail: "no model configured" });
  await expect(agentCliModel(stub({ timedOut: true }).proc, async () => ARGV).ask("p")).rejects.toThrow("timed out");
  await expect(agentCliModel(stub({ stdout: "hello" }).proc, async () => ARGV).ask("p")).rejects.toThrow("hello");
  expect(await agentCliModel(stub({ stdout: "2.1.0 (Claude Code)" }).proc, async () => ARGV).check()).toMatchObject({ ok: true, version: "2.1.0 (Claude Code)" });
});
test("agent-cli: codex exec --json events are read: the last agent message is the text; a failed turn is an error", async () => {
  const events = [{ type: "thread.started" }, { type: "item.completed", item: { type: "error", message: "a warning" } },
    { type: "item.completed", item: { type: "agent_message", text: "{\"ok\":true}" } }, { type: "turn.completed", usage: {} }];
  const ok = stub({ stdout: events.map(e => JSON.stringify(e)).join("\n") });
  expect(await agentCliModel(ok.proc, async () => ["codex", "exec", "--json"]).ask("p")).toEqual({ text: "{\"ok\":true}" });
  const failed = stub({ stdout: [{ type: "thread.started" }, { type: "turn.failed", error: { message: "quota" } }].map(e => JSON.stringify(e)).join("\n") });
  await expect(agentCliModel(failed.proc, async () => ["codex", "exec", "--json"]).ask("p")).rejects.toThrow("quota");
});
