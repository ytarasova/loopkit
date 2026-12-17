// A step's close waits for its merges' go-live and signal (plan 3, section 1).
import { expect, test } from "bun:test";
import { runCommand } from "../../src/core/commands";
import { kit, says } from "../support/kit";

const MERGED = { text: "merged: https://example.test/o/r/7 at abc1234" };
/** A kit whose transport answers ok unless `down` says otherwise, with an iteration ready to close. */
async function ready() {
  const down = { on: false };
  const k = kit({ send: async () => ({ ok: !down.on, detail: "x" }), merged: async () => MERGED, place: async () => ({ text: "the worktree /w/x on branch kit/x" }) });
  await k.lk.newItem("a", ["b"], "goal-x", "loopkit-orchestrator");
  await k.person.approve((await k.lk.outcome()).id);
  await k.lk.startIteration("the part");
  k.files.set("a.md", "v1"); await k.lk.addEvidence("a.md");
  k.world.answer = says({ d1: "delivered" });
  const send = (what: string, ...more: string[]) => runCommand(k.lk, ["send", what, "x", "--merged", "7", ...more]);
  return { k, down, send };
}

test("a finish for 7 and nothing after it cannot close a step; the refusal names the change and what it lacks", async () => {
  const { k, send } = await ready();
  expect((await send("finish")).code).toBe(0);
  const r = await k.lk.closeIteration("done", "built");
  expect(r.closed).toBeUndefined();
  expect(r.findings.join("\n")).toContain("merge 7: no go-live, no signal reading");
  expect(r.findings.join("\n")).toContain("loopkit send live|signal <text> --merged 7");
});

test("with live only it is still refused, naming the signal; with live and signal it closes", async () => {
  const { k, send } = await ready();
  await send("finish");
  await send("live");
  const r = await k.lk.closeIteration("done", "built");
  expect(r.closed).toBeUndefined();
  expect(r.findings.join("\n")).toContain("merge 7: no signal reading");
  expect(r.findings.join("\n")).not.toContain("no go-live");
  await send("signal");
  expect((await k.lk.closeIteration("done", "built")).closed).toBeDefined();
});

test("an undelivered live does not count", async () => {
  const { k, down, send } = await ready();
  await send("finish");
  down.on = true;
  await send("live");
  down.on = false;
  await send("signal");
  const r = await k.lk.closeIteration("done", "built");
  expect(r.closed).toBeUndefined();
  expect(r.findings.join("\n")).toContain("merge 7: no go-live");
});
