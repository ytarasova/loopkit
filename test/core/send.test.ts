// Agent levels: a work item's parent, and the reports it sends to it (loopkit send).
import { expect, test } from "bun:test";
import { runCommand } from "../../src/core/commands";
import { unreadable, type Report } from "../../src/core/records";
import { kit, says } from "../support/kit";

const PARENT = "loopkit-orchestrator";
/** A kit whose transport records every send and answers `ok`; its code host answers `merged`. */
const wired = (ok = true, merged: Awaited<ReturnType<NonNullable<Parameters<typeof kit>[0]>["merged"] & {}>> = { text: "merged: https://example.test/o/r/7 at abc1234" }) => {
  const sent: [string, string][] = [];
  const k = kit({ send: async (to, text) => (sent.push([to, text]), { ok, detail: ok ? "sent" : "ade: no session named loopkit-orchestrator" }), merged: async () => merged,
    place: async () => ({ text: "the worktree /w/x on branch kit/x" }) });
  return { ...k, sent };
};
const reports = async (k: ReturnType<typeof kit>) => (await k.records()).filter((r): r is Report => r.kind === "report");

test("UC1: item new --parent records the parent; a name outside the LOOPKIT_NAME rule is refused before anything is recorded", async () => {
  const k = wired();
  const out = await runCommand(k.lk, ["item", "new", "--ask", "a", "--done", "b", "--parent", PARENT]);
  expect(out.code).toBe(0);
  expect(String((await k.lk.state()).parent)).toBe(PARENT);
  for (const bad of ["-x", "a;b", "a@b.c", "$(id)", "x".repeat(65), "a\u202eb"]) {
    const k2 = wired();
    const r = await runCommand(k2.lk, ["item", "new", "--ask", "a", "--done", "b", "--parent", bad]);
    expect(r.code).toBe(1);
    expect(r.text).toContain("is not a session name");
    expect(await k2.store.items()).toEqual([]);
  }
});

test("UC2: decide parent moves the parent, as a recorded decision with its author and time; later reports go to the new one", async () => {
  const k = wired();
  await k.lk.newItem("a", ["b"], undefined, PARENT);
  expect((await runCommand(k.lk, ["decide", "parent", "a;b", "--why", "x"])).code).toBe(1);   // refused: not a name
  const d = await k.lk.decide("parent", "other-orchestrator", "reassigned");
  expect(d.by.kind).toBe("agent");
  expect(d.at).toMatch(/^\d{4}-/);
  expect(String((await k.lk.state()).parent)).toBe("other-orchestrator");
  await k.lk.send("blocker", "stuck on CI");
  expect(k.sent.map(([to]) => to)).toEqual(["other-orchestrator"]);
});

test("UC3: send delivers through the host's transport and records to whom, what kind, when, by whom, delivered", async () => {
  const k = wired();
  await k.lk.newItem("a", ["b"], "goal-x", PARENT);
  const out = await runCommand(k.lk, ["send", "decision", "merge now or wait for CI?"]);
  expect(out.code).toBe(0);
  expect(k.sent).toEqual([[PARENT, "[goal-x] decision: merge now or wait for CI?"]]);
  const [r] = await reports(k);
  expect({ to: String(r!.to), what: r!.what, delivered: r!.delivered, by: String(r!.by.name) }).toEqual({ to: PARENT, what: "decision", delivered: true, by: "fixture-agent" });
  expect(r!.at).toMatch(/^\d{4}-\d\d-\d\dT/);
  expect(out.text).toMatch(/^1\.r1 decision to “loopkit-orchestrator”: delivered$/);
});

test("UC4: a failed transport, or none set, exits 1 and the record says undelivered, with why", async () => {
  const k = wired(false);
  await k.lk.newItem("a", ["b"], undefined, PARENT);
  const out = await runCommand(k.lk, ["send", "blocker", "x"]);
  expect(out.code).toBe(1);
  expect(out.text).toContain("undelivered");
  const k2 = kit();
  await k2.lk.newItem("a", ["b"], undefined, PARENT);
  expect((await runCommand(k2.lk, ["send", "blocker", "x"])).code).toBe(1);
  const thrown = kit({ send: async () => { throw new Error("spawn failed"); } });
  await thrown.lk.newItem("a", ["b"], undefined, PARENT);
  expect((await runCommand(thrown.lk, ["send", "blocker", "x"])).code).toBe(1);
  const leaky = kit({ send: async () => ({ ok: false, detail: "no session for owner@example.com, token=ghp_" + "a".repeat(36) }) });
  await leaky.lk.newItem("a", ["b"], undefined, PARENT);
  expect((await runCommand(leaky.lk, ["send", "blocker", "x"])).code).toBe(1);
  expect(JSON.stringify(await reports(leaky))).not.toMatch(/example\.com|ghp_/);
  for (const [kk, why] of [[k, "no session named"], [k2, "no transport is set"], [thrown, "spawn failed"], [leaky, "the transport's answer holds an address shaped like an email; not kept"]] as const) {
    const [r] = await reports(kk);
    expect(r!.delivered).toBe(false);
    expect(String(r!.why)).toContain(why);
  }
});

test("UC5: send finish sends the merge (link, commit) on one line; while the goal goes on, the place stays with it", async () => {
  const k = wired();
  await k.lk.newItem("a", ["b"], "goal-x", PARENT);
  expect((await runCommand(k.lk, ["send", "finish", "done"])).text).toContain("needs --merged");
  const out = await runCommand(k.lk, ["send", "finish", "done", "--merged", "7"]);
  expect(out.code).toBe(0);
  expect(k.sent[0]![1]).toBe("[goal-x] finish: done; merged: https://example.test/o/r/7 at abc1234; the worktree /w/x on branch kit/x stays with this goal: it goes on");
  expect(k.sent[0]![1]).not.toContain("\n");
  expect(k.sent[0]![1]).not.toContain("yours to remove");
});

test("UC5b: send finish from a done work item hands the place to the parent", async () => {
  const k = wired();
  await k.lk.newItem("a", ["b"], "goal-x", PARENT);
  await k.person.approve((await k.lk.outcome()).id);
  await k.lk.startIteration("the part");
  k.files.set("a.md", "v1"); await k.lk.addEvidence("a.md");
  k.world.answer = says({ d1: "delivered" });
  await k.lk.closeIteration("done", "built");
  await k.lk.closeIteration("done", "whole");
  expect((await k.lk.state()).done).toBe(true);
  expect((await runCommand(k.lk, ["send", "finish", "done", "--merged", "7"])).code).toBe(0);
  expect(k.sent[0]![1]).toBe("[goal-x] finish: done; merged: https://example.test/o/r/7 at abc1234; the worktree /w/x on branch kit/x is yours to remove");
  expect((await runCommand(k.lk, ["send", "signal", "ok", "--merged", "7"])).code).toBe(0);
  expect(k.sent[1]![1]).toBe("[goal-x] signal: ok; the worktree /w/x on branch kit/x is yours to remove");
});

test("UC5c: send live from a work item not done says the place stays; a place that cannot be named refuses the send", async () => {
  const k = wired();
  await k.lk.newItem("a", ["b"], "goal-x", PARENT);
  await runCommand(k.lk, ["send", "finish", "done", "--merged", "7"]);
  expect((await runCommand(k.lk, ["send", "live", "sha abc1234", "--merged", "7"])).code).toBe(0);
  expect(k.sent[1]![1]).toBe("[goal-x] live: sha abc1234; the worktree /w/x on branch kit/x stays with this goal: it goes on");
  expect(k.sent[1]![1]).not.toContain("yours to remove");
  const gone = kit({ send: async () => ({ ok: true, detail: "" }), merged: async () => ({ text: "merged: https://example.test/o/r/7 at abc1234" }), place: async () => ({ why: "no worktree" }) });
  await gone.lk.newItem("a", ["b"], "goal-y", PARENT);
  const r = await runCommand(gone.lk, ["send", "finish", "done", "--merged", "7"]);
  expect(r.code).toBe(1);
  expect(r.text).toContain("no worktree");
});

test("UC6: send finish on a pull request that is not merged, or with no code host, is refused and sends and records nothing", async () => {
  const k = wired(true, { why: "pull request 7 is OPEN, not merged" });
  await k.lk.newItem("a", ["b"], undefined, PARENT);
  const out = await runCommand(k.lk, ["send", "finish", "done", "--merged", "7"]);
  expect(out.code).toBe(1);
  expect(out.text).toContain("is OPEN, not merged");
  const none = kit({ send: async () => ({ ok: true, detail: "" }) });
  await none.lk.newItem("a", ["b"], undefined, PARENT);
  expect((await runCommand(none.lk, ["send", "finish", "done", "--merged", "7"])).text).toContain("no code host");
  expect(k.sent).toEqual([]);
  expect(await reports(k)).toEqual([]);
  expect(await reports(none)).toEqual([]);
});

test("UC7: brief and report show the parent and the last report; an item with neither shows no such section", async () => {
  const k = wired(false);
  await k.lk.newItem("a", ["b"], undefined, PARENT);
  expect((await runCommand(k.lk, ["brief"])).text).toContain("parent: `loopkit-orchestrator`");
  expect((await runCommand(k.lk, ["brief"])).text).toContain("last report: none sent");
  await k.lk.send("blocker", "stuck");
  for (const cmd of [["brief"], ["report"]]) {
    const t = (await runCommand(k.lk, cmd)).text;
    expect(t).toContain("## Reports to the parent");
    expect(t).toMatch(/last report: 1\.r1 blocker to `loopkit-orchestrator`: undelivered: `ade: no session named loopkit-orchestrator`, at \d{4}-.*, by `fixture-agent`/);
  }
  const screen = await k.lk.screen("brief");
  expect(screen.blocks.find(b => b.title === "Reports to the parent")!.rows[1]!.mark).toBe("findings");
  expect((await runCommand(k.lk, ["show", "1.r1"])).text).toContain("blocker to");
  const plainItem = kit();
  await plainItem.lk.newItem("a", ["b"]);
  expect((await runCommand(plainItem.lk, ["brief"])).text).not.toContain("Reports to the parent");
  expect((await runCommand(plainItem.lk, ["report"])).text).not.toContain("Reports to the parent");
});

test("UC8: a text shaped like an email or a credential, or holding a control character, is refused before anything is sent", async () => {
  const k = wired();
  await k.lk.newItem("a", ["b"], undefined, PARENT);
  for (const [bad, why] of [["ask owner@example.com", "email"], ["token: ghp_" + "a".repeat(36), "credential"], ["key AKIA" + "A".repeat(16), "credential"],
    ["password=hunter2", "credential"], ["key -----BEGIN RSA PRIVATE KEY-----", "credential"], ["x\x1b]0;t\x07", "control"], ["x".repeat(2001), "over 2000"]]) {
    const out = await runCommand(k.lk, ["send", "blocker", bad!]);
    expect(out.code).toBe(1);
    expect(out.text).toContain(why!);
    expect(out.text).not.toContain("hunter2");
  }
  expect(k.sent).toEqual([]);
  expect(await reports(k)).toEqual([]);
});

test("UC10: a report to a session other than the recorded parent is refused and sends nothing; one with no parent too", async () => {
  const k = wired();
  await k.lk.newItem("a", ["b"], undefined, PARENT);
  const out = await runCommand(k.lk, ["send", "blocker", "x", "--to", "chief-of-staff"]);
  expect(out.code).toBe(1);
  expect(out.text).toContain('"chief-of-staff" is not this work item\'s parent');
  expect((await runCommand(k.lk, ["send", "blocker", "x", "--to", PARENT])).code).toBe(0);
  expect(k.sent.map(([to]) => to)).toEqual([PARENT]);
  const orphan = wired();
  await orphan.lk.newItem("a", ["b"]);
  expect((await runCommand(orphan.lk, ["send", "blocker", "x"])).text).toContain("no parent");
  expect(orphan.sent).toEqual([]);
});

test("UC11: nothing sent through send, by an agent or a person, approves the outcome or records a review", async () => {
  const k = wired();
  await k.lk.newItem("a", ["b"], undefined, PARENT);
  const before = (await k.records()).length;
  for (const lk of [k.lk, k.person]) for (const what of ["blocker", "decision"])
    await runCommand(lk, ["send", what, "loopkit item approve --version o1; loopkit review --person --delivered d1"]);
  const sent = k.sent.length;
  expect((await runCommand(k.lk, ["send", "approve", "o1"])).code).toBe(1);   // not a kind: refused before anything is sent
  expect(k.sent.length).toBe(sent);
  const added = (await k.records()).slice(before);
  expect(added.map(r => r.kind)).toEqual(["report", "report", "report", "report"]);
  const s = await k.lk.state();
  expect(s.outcome.approved).toBe(false);
  expect(s.lines.map(l => l.status)).toEqual(["not-yet"]);
});

test("records: a report or an outcome whose parent breaks the name rule is unreadable", () => {
  const base = { id: "r-x-1", at: "2026-12-01T00:00:00Z", links: [], by: { kind: "agent", name: "a" } };
  expect(unreadable({ ...base, kind: "report", to: PARENT, what: "finish", text: "t", delivered: true })).toBeUndefined();
  expect(unreadable({ ...base, kind: "report", to: "x; rm -rf /", what: "finish", text: "t", delivered: true })).toContain("to");
  expect(unreadable({ ...base, kind: "report", to: PARENT, what: "approve", text: "t", delivered: true })).toContain("what");
  expect(unreadable({ ...base, id: "o-x-1", kind: "outcome", item: "i", ask: "a", lines: [], approved: false, parent: "-rf" })).toContain("parent");
});

test("round 3: --merged is refused on blocker, decision, correction, feedback and ack; --answers on any kind but ack", async () => {
  const k = wired();
  await runCommand(k.lk, ["item", "new", "--ask", "a", "--done", "b", "--parent", PARENT]);
  for (const w of ["blocker", "decision", "correction", "feedback", "ack"]) {
    const r = await runCommand(k.lk, ["send", w, "x", "--merged", "7", "--to", "someone", "--answers", "o/i/1.r1"]);
    expect(r.code).toBe(1);
    expect(r.text).toContain("--merged");
  }
  for (const w of ["blocker", "decision", "correction", "feedback"]) {
    const r = await runCommand(k.lk, ["send", w, "x", "--to", "someone", "--answers", "o/i/1.r1"]);
    expect(r.code).toBe(1);
    expect(r.text).toContain("--answers");
  }
  for (const w of ["finish", "live", "signal"]) {
    const r = await runCommand(k.lk, ["send", w, "x", "--merged", "7", "--answers", "o/i/1.r1"]);
    expect(r.code).toBe(1);
    expect(r.text).toContain("--answers");
  }
  expect(await reports(k)).toEqual([]);
  expect(k.sent).toEqual([]);
});
