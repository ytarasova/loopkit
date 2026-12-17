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

test("the refusal says the way out for a merge that never goes live: --none with a reason", async () => {
  const { k, send } = await ready();
  await send("finish");
  const r = await k.lk.closeIteration("done", "built");
  expect(r.findings.join("\n")).toContain("send live --none <reason> --merged 7");
  expect(r.findings.join("\n")).toContain("send signal --none <reason> --merged 7");
});

test("--none <reason> records a live or signal that did not happen: it unblocks the close; an empty reason is refused; a plain text is never a none", async () => {
  const { k, send } = await ready();
  await send("finish");
  const none = (what: string, reason: string) => runCommand(k.lk, ["send", what, "--none", reason, "--merged", "7"]);
  for (const empty of ["", "   "]) {
    const r = await none("live", empty);
    expect(r.code).toBe(1);
    expect(r.text).toContain("--none needs a reason");
  }
  expect((await none("finish", "x")).text).toContain("only a live or a signal");
  expect((await send("live", "--none", "no")).code).toBe(1);   // a text and --none together: one or the other
  expect((await none("live", "a flag-gated feature, off")).code).toBe(0);
  expect((await none("signal", "nothing to read")).code).toBe(0);
  const reports = (await k.store.read(await k.lk.focus().then(f => f.item!))).records.filter(r => r.kind === "report");
  expect(reports.filter(r => (r as { none?: boolean }).none).map(r => (r as { what: string }).what)).toEqual(["live", "signal"]);
  expect(String((reports.at(-2) as { text: unknown }).text)).toContain("not live: a flag-gated feature, off");
  expect(String((reports.at(-1) as { text: unknown }).text)).toContain("no signal: nothing to read");
  expect((await k.lk.closeIteration("done", "built")).closed).toBeDefined();
  // a plain text, whatever it says, is a go-live or a reading, and carries no flag
  const plain = await ready();
  await plain.send("finish");
  await plain.send("live", "never went live");
  const rs = (await plain.k.store.read((await plain.k.lk.focus()).item!)).records.filter(r => r.kind === "report");
  expect(rs.some(r => (r as { none?: boolean }).none)).toBe(false);
});

test("a finish in an earlier iteration does not block a later one; a finish in the open iteration does", async () => {
  const { k, send } = await ready();
  await send("finish");
  await k.lk.startIteration("the next part");   // opened after the finish
  k.files.set("b.md", "v1"); await k.lk.addEvidence("b.md");
  expect((await k.lk.closeIteration("done", "built")).closed).toBeDefined();
  await k.lk.startIteration("the third part");
  k.files.set("c.md", "v1"); await k.lk.addEvidence("c.md");
  expect((await runCommand(k.lk, ["send", "finish", "x", "--merged", "8"])).code).toBe(0);
  const r = await k.lk.closeIteration("done", "built");
  expect(r.closed).toBeUndefined();
  expect(r.findings.join("\n")).toContain("merge 8:");
});

test("after the last close a second finish hands the worktree off", async () => {
  const { k, send } = await ready();
  await send("finish"); await send("live"); await send("signal");
  expect((await k.lk.closeIteration("done", "built")).closed).toBeDefined();
  const root = (await k.lk.iterations())[0]!.iteration.id;
  await k.lk.closeIteration("done", "all built", root);
  const r = await send("finish");
  expect(r.text).not.toContain("refused");
  const last = (await k.store.read((await k.lk.focus()).item!)).records.filter(x => x.kind === "report").at(-1) as { text: unknown };
  expect(String(last.text)).toContain("is yours to remove");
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
