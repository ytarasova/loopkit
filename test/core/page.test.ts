// Hierarchical pages: each level's page rolled up from the level below, reviews and feedback on both pages, and the
// check that a page is whole and current, enforced at a step's close and at a finish.
import { expect, test } from "bun:test";
import { runCommand } from "../../src/core/commands";
import type { Page } from "../../src/core/page";
import type { Ports } from "../../src/core/ports";
import { kit } from "../support/kit";

const LAG = 30 * 60_000;
/** An in-memory pages folder; `files` is the folder itself, which a test may edit. */
const folder = () => {
  const files = new Map<string, Page>();
  const pages: NonNullable<Ports["pages"]> = { lagMs: LAG, html: p => p.session, read: async () => [...files.values()].map(p => structuredClone(p)),
    write: async p => void files.set(p.session, structuredClone(p)), worked: async () => undefined };
  return { files, pages };
};

/** L1 > L2 > two L3s in one store, sharing one pages folder, each page built bottom up. */
async function hierarchy() {
  const f = folder(), sent: [string, string][] = [];
  const k = kit({ pages: f.pages, send: async (to, text) => (sent.push([to, text]), { ok: true, detail: "" }),
    merged: async () => ({ text: "merged: https://example.test/7 at abc1234; the worktree on branch kit/a is yours to remove" }) });
  await k.lk.newItem("supervise every L2", ["each L2 page is current"], "l1", undefined, "chief");
  await k.lk.newItem("orchestrate the repo", ["each goal page is current"], "l2", "chief", "orch");
  await k.lk.newItem("goal a", ["a ships"], "a", "orch", "goal-a");
  await k.lk.newItem("goal b", ["b ships"], "b", "orch", "goal-b");
  const at = (item: string) => k.lk.at({ item, iteration: "1" });
  await at("a").addEvidence("https://example.test/pr/1");
  const build = async () => { for (const s of ["goal-a", "goal-b", "orch", "chief"]) await k.lk.page({ session: s }); };
  await build();
  const check = async (s: string) => k.lk.pageCheck(s);
  return { ...k, ...f, sent, at, build, check };
}

test("UC13, UC14: a parent page lists each child page, rolled up: status, ETA, the child's latest evidence linked, its as-of and last event", async () => {
  const h = await hierarchy();
  const orch = h.files.get("orch")!;
  expect(orch.parent).toBe("chief");
  expect(orch.children.map(c => c.session).sort()).toEqual(["goal-a", "goal-b"]);
  const a = orch.children.find(c => c.session === "goal-a")!;
  expect(a.items[0]).toMatchObject({ item: "a", ask: "goal a", delivered: 0, total: 1, status: "needs you", evidence: ["https://example.test/pr/1"] });
  expect(a.last).toMatchObject({ kind: "evidence", ref: "goal-a/1.e1" });
  expect(h.files.get("chief")!.children.map(c => c.session)).toEqual(["orch"]);
  expect(h.files.get("goal-a")!.asOf).toMatch(/^\d{4}-/);
  for (const s of ["goal-a", "goal-b", "orch", "chief"]) expect(await h.check(s)).toEqual([]);
});

test("UC17: a parent built from two sample goals passes, and fails with one removed, or with a child it does not list", async () => {
  const h = await hierarchy();
  expect(await h.check("orch")).toEqual([]);
  h.files.delete("goal-b");
  expect(await h.check("orch")).toEqual(['page "orch" links its child "goal-b", which has no page']);
  const out = await runCommand(h.lk, ["page", "--check", "orch"]);
  expect(out.code).toBe(1);
  await h.lk.page({ session: "goal-b" });
  await h.lk.newItem("goal c", ["c ships"], "c", "orch", "goal-c");
  await h.lk.page({ session: "goal-c" });
  expect(await h.check("orch")).toEqual(['page "orch" does not list its child "goal-c": rebuild it with loopkit page']);
  expect((await runCommand(h.lk, ["page", "orch"])).code).toBe(0);   // rebuilt, whole again
  expect(await h.check("orch")).toEqual([]);
  expect(await h.check("missing-session")).toEqual(['page "missing-session" is missing: build it with loopkit page']);
});

test("UC19, UC20: a page made stale fails at each level, a goal behind its own work and a parent behind its child, until rebuilt", async () => {
  const h = await hierarchy();
  h.advance(LAG + 60_000);
  await h.at("a").addEvidence("https://example.test/pr/2");
  const a = await h.check("goal-a");
  expect(a).toHaveLength(1);
  expect(a[0]).toMatch(/^page "goal-a" is out of date: as of .*, but evidence goal-a\/1\.e2 at .* is newer by more than the lag/);
  expect(await h.check("orch")).toEqual([]);   // its child's page has not moved yet
  await h.lk.page({ session: "goal-a" });
  expect(await h.check("goal-a")).toEqual([]);
  expect((await h.check("orch"))[0]).toMatch(/^page "orch" is out of date: .* evidence goal-a\/1\.e2/);
  await h.lk.page({ session: "orch" });
  expect(await h.check("orch")).toEqual([]);
  expect((await h.check("chief"))[0]).toMatch(/^page "chief" is out of date/);
  await h.lk.page({ session: "chief" });
  expect(await h.check("chief")).toEqual([]);
  // Within the lag, a newer event is not stale.
  await h.lk.page({ session: "goal-b" });
  await h.at("b").addEvidence("https://example.test/pr/3");
  expect(await h.check("goal-b")).toEqual([]);
});

test("UC21: a stale page blocks a step's close and a finish; a page published longer ago than the lag is out of date too", async () => {
  const h = await hierarchy();
  h.advance(LAG + 60_000);
  await h.at("a").addEvidence("https://example.test/pr/2");
  const { closed, findings } = await h.at("a").closeIteration("done", "step done");
  expect(closed).toBeUndefined();
  expect(findings.some(f => f.startsWith('page "goal-a" is out of date'))).toBe(true);
  const fin = await runCommand(h.lk.at({ item: "a", iteration: "1" }), ["send", "finish", "shipped", "--merged", "7"]);
  expect(fin.code).toBe(1);
  expect(fin.text).toContain('refused, nothing sent: page "goal-a" is out of date');
  await h.lk.page({ session: "goal-a" });
  const parentStale = await runCommand(h.lk.at({ item: "a", iteration: "1" }), ["send", "finish", "shipped", "--merged", "7"]);
  expect(parentStale.text).toContain('page "orch" is out of date');   // its parent's page trails it
  await h.lk.page({ session: "orch" });
  expect((await runCommand(h.lk.at({ item: "a", iteration: "1" }), ["send", "finish", "shipped", "--merged", "7"])).code).toBe(0);
  expect(h.sent.at(-1)![0]).toBe("orch");
  const p = await h.lk.page({ session: "goal-b", published: "https://example.test/artifact/b" });
  expect(p.page.published).toBe(p.page.asOf);
  h.advance(LAG + 60_000);
  await h.lk.page({ session: "goal-b" });   // rebuilt, not published again
  expect((await h.check("goal-b"))[0]).toMatch(/^page "goal-b" was published .* older than the page/);
});

test("UC15: a correction goes to a child alone; both pages show it, and whether the child acknowledged it", async () => {
  const h = await hierarchy();
  const l2 = h.lk.at({ item: "l2", iteration: "1" });
  expect((await runCommand(l2, ["send", "correction", "split the PR", "--to", "chief"])).text).toContain('"chief" is not a child of this session');
  expect((await runCommand(l2, ["send", "correction", "split the PR"])).text).toContain("needs --to");
  expect((await runCommand(l2, ["send", "correction", "split the PR", "--to", "goal-a"])).code).toBe(0);
  expect(h.sent.at(-1)).toEqual(["goal-a", "[l2] correction: split the PR"]);
  expect(h.files.get("orch")!.sent).toMatchObject([{ id: "orch/1.r1", to: "goal-a", what: "correction", text: "[l2] correction: split the PR" }]);
  expect((await h.check("goal-a"))).toEqual([]);   // within the lag
  await h.lk.page({ session: "goal-a" });
  expect(h.files.get("goal-a")!.received).toMatchObject([{ id: "orch/1.r1", from: "orch", what: "correction" }]);
  expect(h.files.get("goal-a")!.received[0]!.acked).toBeUndefined();
  const a = h.lk.at({ item: "a", iteration: "1" });
  expect((await runCommand(a, ["send", "ack", "done", "--answers", "orch/1.r9"])).text).toContain("names no report sent to this session");
  expect((await runCommand(a, ["send", "ack", "split into two", "--answers", "orch/1.r1"])).code).toBe(0);
  expect(h.sent.at(-1)![0]).toBe("orch");
  await h.lk.page({ session: "orch" });
  expect(h.files.get("orch")!.sent[0]!.acked).toBe(true);
  expect(h.files.get("orch")!.received).toMatchObject([{ from: "goal-a", what: "ack", answers: "orch/1.r1" }]);
});

test("UC16: feedback goes any direction, sideways included, and shows on both pages; the receiver's page is out of date until it shows it", async () => {
  const h = await hierarchy();
  const a = h.lk.at({ item: "a", iteration: "1" });
  h.advance(LAG + 60_000);
  await h.lk.page({ session: "goal-a" });
  expect((await runCommand(a, ["send", "feedback", "your tests are slow", "--to", "goal-b"])).code).toBe(0);
  expect(h.files.get("goal-a")!.sent.map(r => r.to)).toEqual(["goal-b"]);   // on the sender's page at once
  expect(await h.check("goal-a")).toEqual([]);
  expect((await h.check("goal-b"))[0]).toMatch(/^page "goal-b" is out of date: .* feedback goal-a\/1\.r1/);
  await h.lk.page({ session: "goal-b" });
  expect(h.files.get("goal-b")!.received.map(r => r.text)).toEqual(["[a] feedback: your tests are slow"]);
  expect((await runCommand(h.lk.at({ item: "l1", iteration: "1" }), ["send", "feedback", "good pace", "--to", "orch"])).code).toBe(0);   // down, two levels
  expect((await runCommand(a, ["send", "feedback", "x", "--to", "-rf"])).text).toContain("is not a session name");
});
