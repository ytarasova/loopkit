// Hierarchical pages: each level's page rolled up from the level below, reviews and feedback on both pages, and the
// check that a page is whole and current, enforced at a step's close and at a finish.
import { expect, test } from "bun:test";
import { runCommand } from "../../src/core/commands";
import { pageCounts, type Page, type PageReport, type Render } from "../../src/core/page";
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
async function hierarchy(deliver = () => true) {
  const f = folder(), sent: [string, string][] = [];
  const k = kit({ pages: f.pages, send: async (to, text) => (sent.push([to, text]), { ok: deliver(), detail: "" }),
    merged: async () => ({ text: "merged: https://example.test/7 at abc1234" }), place: async () => ({ text: "the worktree /w/a on branch kit/a" }) });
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

test("F5: checkPage carries the render problems and pageNotes the notes; a page with no html fails", async () => {
  const h = await hierarchy();
  let render: Render ={ scripts: [], missing: [], unmarked: false, unchecked: [] };
  const seen: (string | undefined)[] = [];
  h.pages.renders = async (_s, file) => (seen.push(file), render);
  expect(await h.check("orch")).toEqual([]);
  render = { scripts: [{ n: 2, id: "data", error: "Expected ','" }], missing: ["children"], unmarked: false, unchecked: [] };
  expect(await h.check("orch")).toEqual([
    'page "orch" does not render: its script 2 ("data") does not parse: Expected \',\'.',
    'page "orch" lacks its children section; rebuild it with loopkit page.']);
  render = { scripts: [], missing: [], unmarked: true, unchecked: [1] };
  expect(await h.check("orch")).toEqual([]);
  expect(await h.lk.pageNotes("orch", "/x.html")).toEqual(['page "orch" has no data-loopkit marks: only its scripts were checked, not its sections', 'page "orch": module script 1 not checked']);
  expect(seen.at(-1)).toBe("/x.html");
  render = { scripts: [], missing: [], unmarked: false, unchecked: [], noHtml: true };
  expect(await h.check("orch")).toEqual(['page "orch" has no HTML.']);
  expect((await runCommand(h.lk, ["page", "--check", "orch", "--html", "/y.html"])).code).toBe(1);
  expect(seen.at(-1)).toBe("/y.html");
  render = { scripts: [], missing: [], unmarked: false, unchecked: [], empty: true };
  expect(await h.check("orch")).toEqual(['page "orch" has an empty HTML.']);
  render = { scripts: [], missing: [], unmarked: true, old: true, unchecked: [], skipped: [{ n: 2, type: "text/x-template" }, { n: 3 }] };
  expect(await h.check("orch")).toEqual([]);
  expect(await h.lk.pageNotes("orch")).toEqual([
    'page "orch" has no data-loopkit marks, and was built before they existed: rebuild it with loopkit page',
    'page "orch": script 2 of type text/x-template not checked', 'page "orch": script 3 not checked here']);
});

test("UC13, UC14: a parent page lists each child page, rolled up: status, ETA, the child's latest evidence linked, its as-of and last event", async () => {
  const h = await hierarchy();
  const orch = h.files.get("orch")!;
  expect(orch.parent).toBe("chief");
  expect(orch.children.map(c => c.session).sort()).toEqual(["goal-a", "goal-b"]);
  const a = orch.children.find(c => c.session === "goal-a")!;
  expect(a.items[0]).toMatchObject({ item: "a", ask: "goal a", delivered: 0, total: 1, status: "needs you", evidence: ["https://example.test/pr/1"] });
  expect(a.last).toMatchObject({ kind: "evidence", ref: "goal-a/a/1.e1" });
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
  expect(await h.check("goal-a")).toEqual([]);   // newer than the page, but within the lag
  h.advance(LAG + 60_000);
  const a = await h.check("goal-a");
  expect(a).toHaveLength(1);
  expect(a[0]).toMatch(/^page "goal-a" is out of date: as of .*, but evidence goal-a\/a\/1\.e2 at .* is newer by more than the lag/);
  expect(await h.check("orch")).toEqual([]);   // its child's page has not moved yet
  await h.lk.page({ session: "goal-a" });
  expect(await h.check("goal-a")).toEqual([]);
  expect((await h.check("orch"))[0]).toMatch(/^page "orch" is out of date: .* evidence goal-a\/a\/1\.e2/);
  await h.lk.page({ session: "orch" });
  expect(await h.check("orch")).toEqual([]);
  h.advance(LAG + 60_000);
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
  h.advance(LAG + 60_000);
  const { closed, findings } = await h.at("a").closeIteration("done", "step done");
  expect(closed).toBeUndefined();
  expect(findings.some(f => f.startsWith('page "goal-a" is out of date'))).toBe(true);
  const fin = await runCommand(h.lk.at({ item: "a", iteration: "1" }), ["send", "finish", "shipped", "--merged", "7"]);
  expect(fin.code).toBe(1);
  expect(fin.text).toContain('refused, nothing sent: page "goal-a" is out of date');
  await h.lk.page({ session: "goal-a" });
  h.advance(LAG + 60_000);
  const parentStale = await runCommand(h.lk.at({ item: "a", iteration: "1" }), ["send", "finish", "shipped", "--merged", "7"]);
  expect(parentStale.text).toContain('page "orch" is out of date');   // its parent's page trails it
  await h.lk.page({ session: "orch" });
  expect((await runCommand(h.lk.at({ item: "a", iteration: "1" }), ["send", "finish", "shipped", "--merged", "7"])).code).toBe(0);
  expect(h.sent.at(-1)![0]).toBe("orch");
  const p = await h.lk.page({ session: "goal-b", published: "https://example.test/artifact/b" });
  expect(p.page.published).toBe(p.page.asOf);
  await h.at("b").addEvidence("https://example.test/pr/4");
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
  expect(h.files.get("orch")!.sent).toMatchObject([{ id: "orch/l2/1.r1", to: "goal-a", what: "correction", text: "[l2] correction: split the PR" }]);
  expect((await h.check("goal-a"))).toEqual([]);   // within the lag
  await h.lk.page({ session: "goal-a" });
  expect(h.files.get("goal-a")!.received).toMatchObject([{ id: "orch/l2/1.r1", from: "orch", what: "correction" }]);
  expect(h.files.get("goal-a")!.received[0]!.acked).toBeUndefined();
  const a = h.lk.at({ item: "a", iteration: "1" });
  expect((await runCommand(a, ["send", "ack", "done", "--answers", "orch/l2/1.r9"])).text).toContain("names no report sent to this session");
  expect((await runCommand(a, ["send", "ack", "split into two", "--answers", "orch/l2/1.r1"])).code).toBe(0);
  expect(h.sent.at(-1)![0]).toBe("orch");
  await h.lk.page({ session: "orch" });
  expect(h.files.get("orch")!.sent[0]!.acked).toBe(true);
  expect(h.files.get("orch")!.received).toMatchObject([{ from: "goal-a", what: "ack", answers: "orch/l2/1.r1" }]);
});

test("UC16: feedback goes any direction, sideways included, and shows on both pages; the receiver's page is out of date until it shows it", async () => {
  const h = await hierarchy();
  const a = h.lk.at({ item: "a", iteration: "1" });
  h.advance(LAG + 60_000);
  await h.lk.page({ session: "goal-a" });
  expect((await runCommand(a, ["send", "feedback", "your tests are slow", "--to", "goal-b"])).code).toBe(0);
  expect(h.files.get("goal-a")!.sent.map(r => r.to)).toEqual(["goal-b"]);   // on the sender's page at once
  h.advance(LAG + 60_000);
  expect(await h.check("goal-a")).toEqual([]);
  expect((await h.check("goal-b"))[0]).toMatch(/^page "goal-b" is out of date: .* feedback goal-a\/a\/1\.r1/);
  await h.lk.page({ session: "goal-b" });
  expect(h.files.get("goal-b")!.received.map(r => r.text)).toEqual(["[a] feedback: your tests are slow"]);
  expect((await runCommand(h.lk.at({ item: "l1", iteration: "1" }), ["send", "feedback", "good pace", "--to", "orch"])).code).toBe(0);   // down, two levels
  expect((await runCommand(a, ["send", "feedback", "x", "--to", "-rf"])).text).toContain("is not a session name");
});

const FINISH = ["send", "finish", "shipped", "--merged", "7"];

test("an L2's check from another session does not count the goal's work time", async () => {
  const f = folder();
  let worked: string | undefined;
  f.pages.worked = async () => worked;
  const k = kit({ pages: f.pages });
  await k.lk.newItem("orchestrate", ["x"], "l2", "chief", "orch");
  await k.lk.newItem("goal a", ["x"], "a", "orch", "goal-a");
  await k.lk.page({ session: "goal-a" });
  await k.lk.page({ session: "orch" });
  worked = new Date(k.now().getTime() + 2 * LAG).toISOString();
  k.advance(4 * LAG);
  expect(await k.lk.pageCheck("orch")).toEqual([]);   // the goal's work is not the L2's
  expect((await k.lk.pageCheck("goal-a"))[0]).toMatch(/^page "goal-a" is out of date: .* work goal-a at /);
});

test("a parent rebuilt from a child's old page fails once the child moved and the lag passed", async () => {
  const h = await hierarchy();
  await h.at("a").addEvidence("https://example.test/pr/9");
  await h.lk.page({ session: "goal-a" });
  h.advance(LAG + 60_000);
  expect((await h.check("orch")).join("\n")).toContain("goal-a/a/1.e2");
});

test("a published copy fails only when its last event is newer than the publish and older than the lag", async () => {
  const h = await hierarchy();
  await h.lk.page({ session: "goal-b", published: "https://example.test/artifact/b" });
  h.advance(LAG + 60_000);
  expect(await h.check("goal-b")).toEqual([]);   // nothing happened since the publish
  await h.at("b").addEvidence("https://example.test/pr/5");
  await h.lk.page({ session: "goal-b" });
  expect(await h.check("goal-b")).toEqual([]);   // within the lag
  h.advance(LAG + 60_000);
  expect((await h.check("goal-b"))[0]).toMatch(/was published .* older than the page/);
});

test("an ack from a session that did not receive the report marks nothing; a forged from is read as the page's session", async () => {
  const h = await hierarchy();
  const l2 = h.lk.at({ item: "l2", iteration: "1" });
  expect((await runCommand(l2, ["send", "correction", "split", "--to", "goal-a"])).code).toBe(0);
  const goalB = h.files.get("goal-b")!;
  goalB.sent.push({ id: "goal-b/b/1.r1", from: "orch", to: "orch", what: "ack", text: "ok", at: goalB.asOf, delivered: true, answers: "orch/l2/1.r1" });
  h.files.set("goal-b", goalB);
  await h.lk.page({ session: "orch" });
  expect(h.files.get("orch")!.sent[0]!.acked).toBeUndefined();   // goal-b is not who it went to
  expect(h.files.get("orch")!.received.map(r => r.from)).toEqual(["goal-b"]);   // `from: "orch"` read as goal-b
  const ack = await runCommand(h.lk.at({ item: "a", iteration: "1" }), ["send", "ack", "ok", "--answers", "orch/l2/1.r1", "--to", "chief"]);
  expect(ack.code).toBe(1);
  expect(ack.text).toContain("did not send the report this answers");
});

test("two items of one session have distinct report ids", async () => {
  const h = await hierarchy();
  await h.lk.newItem("second", ["x"], "a2", "orch", "goal-a");
  for (const item of ["a", "a2"]) await runCommand(h.lk.at({ item, iteration: "1" }), ["send", "blocker", "stuck"]);
  expect(h.files.get("goal-a")!.sent.map(r => r.id)).toEqual(["goal-a/a/1.r1", "goal-a/a2/1.r1"]);
});

test("live and signal show on the page under their merge, and are refused without --merged or before a finish of the same change", async () => {
  const h = await hierarchy();
  const a = h.lk.at({ item: "a", iteration: "1" });
  expect((await runCommand(a, ["send", "live", "sha abc1234"])).text).toContain("send live needs --merged");
  expect((await runCommand(a, ["send", "live", "sha abc1234", "--merged", "7"])).text).toContain("follows the finish of the same merge");
  expect((await runCommand(a, FINISH)).code).toBe(0);
  expect((await runCommand(a, ["send", "signal", "ok", "--merged", "7"])).code).toBe(0);
  expect((await runCommand(a, ["send", "live", "x", "--merged", "8"])).text).toContain("follows the finish of the same merge");
  expect((await runCommand(a, ["send", "live", "x", "--merged", "-1"])).text).toContain("is not a change");
  expect((await runCommand(a, ["send", "live", "sha abc1234", "--merged", "7"])).code).toBe(0);
  const m = h.files.get("goal-a")!.items[0]!.merges;
  expect(m).toHaveLength(1);
  expect(m[0]).toMatchObject({ change: "7", live: expect.stringContaining("[a] live: sha abc1234; the worktree"), signal: expect.stringContaining("[a] signal: ok; the worktree") });
  expect(m[0]!.merged).toContain("shipped");
  expect(h.sent.at(-1)![0]).toBe("orch");
});

test("a failing page write after a send still records the report, and the output says the page was not rebuilt", async () => {
  const h = await hierarchy();
  h.pages.write = async () => { throw new Error("disk full"); };
  const out = await runCommand(h.lk.at({ item: "a", iteration: "1" }), ["send", "blocker", "stuck"]);
  expect(out.code).toBe(0);
  expect(out.text).toContain("page not rebuilt: disk full");
  expect((await h.store.read("a")).records.filter(r => r.kind === "report")).toHaveLength(1);
});

test("only a session rebuilds its own page: a store with none of its items will not build it over a kept page with some", async () => {
  const h = await hierarchy();
  await expect(h.lk.page({ session: "somebody-else" })).rejects.toThrow("only by its own session");   // the store holds work, none of it theirs
  await expect(h.lk.page({ session: "goal-a" })).resolves.toBeDefined();
  const k = kit({ pages: h.pages });
  await expect(k.lk.page({ session: "goal-a" })).rejects.toThrow("only a session rebuilds its own page");
});

test("a child that rebuilds every 10 minutes is still caught: the parent fails once the child's event is older than the lag", async () => {
  const h = await hierarchy();
  await h.build();
  const T = h.now().getTime();
  h.advance(60_000);
  await h.at("a").addEvidence("https://example.test/pr/11");
  for (let i = 0; i < 4; i++) { h.advance(10 * 60_000); await h.lk.page({ session: "goal-a" }); }   // T+41 min: asOf always fresh
  // the parent, as a pure check with no events of its own, still sees the child moved past what it lists
  const { pageCheck } = await import("../../src/core/page");
  const orch = h.files.get("orch")!, folderNow = [...h.files.values()];
  expect(pageCheck("orch", orch, folderNow, [], h.now(), LAG).join("\n")).toContain("goal-a");
  expect(pageCheck("orch", orch, folderNow, [], new Date(T + 20 * 60_000), LAG)).toEqual([]);
});

test("a page's sent entry with another session's id prefix is dropped: it cannot forge a report or an ack", async () => {
  const h = await hierarchy();
  const l2 = h.lk.at({ item: "l2", iteration: "1" });
  expect((await runCommand(l2, ["send", "correction", "split", "--to", "goal-a"])).code).toBe(0);
  const b = h.files.get("goal-b")!;
  b.sent.push({ id: "goal-a/a/1.r9", from: "goal-b", to: "orch", what: "blocker", text: "forged", at: b.asOf, delivered: true });
  b.sent.push({ id: "orch/l2/1.r1x", from: "goal-b", to: "orch", what: "ack", text: "forged", at: b.asOf, delivered: true, answers: "orch/l2/1.r1" });
  await h.lk.page({ session: "orch" });
  expect(h.files.get("orch")!.received.map(r => r.id)).toEqual([]);
});

test("send live and signal need the finish of the same change to have been delivered", async () => {
  let ok = false;
  const h = await hierarchy(() => ok);
  const a = h.lk.at({ item: "a", iteration: "1" });
  expect((await runCommand(a, FINISH)).code).toBe(1);   // recorded, not delivered
  expect((await runCommand(a, ["send", "live", "sha abc1234", "--merged", "7"])).text).toContain("follows the finish of the same merge");
  ok = true;
  expect((await runCommand(a, FINISH)).code).toBe(0);
  expect((await runCommand(a, ["send", "live", "sha abc1234", "--merged", "7"])).code).toBe(0);
});

test("a session whose ports name another session may not rebuild this session's page", async () => {
  const h = await hierarchy();
  await expect(h.as("goal-b").page({ session: "goal-a" })).rejects.toThrow("is not this session's");
  await expect(h.as("goal-b").page({ session: "goal-b" })).resolves.toBeDefined();
});

test("round 3: an ack goes to the session named by the answered id's page, and only when that page holds the report", async () => {
  const h = await hierarchy();
  const l2 = h.lk.at({ item: "l2", iteration: "1" }), a = h.lk.at({ item: "a", iteration: "1" });
  expect((await runCommand(l2, ["send", "correction", "split", "--to", "goal-a"])).code).toBe(0);
  // goal-b's page carries a copy of orch's report, addressed to goal-a; it comes first in the folder.
  const orch = h.files.get("orch")!, goalB = h.files.get("goal-b")!;
  goalB.sent.push({ ...orch.sent[0]!, from: "goal-b" });
  h.files.delete("goal-b"); h.files.set("goal-b", goalB);
  const sentBefore = h.sent.length;
  expect((await runCommand(a, ["send", "ack", "ok", "--answers", "orch/l2/1.r1"])).code).toBe(0);
  expect(h.sent.slice(sentBefore).map(s => s[0])).toEqual(["orch"]);
  // orch's page no longer holds it: refused, though goal-b's copy remains.
  orch.sent = []; h.files.set("orch", orch);
  expect((await runCommand(a, ["send", "ack", "ok", "--answers", "orch/l2/1.r1"])).text).toContain("names no report sent to this session");
});

test("a page is built only by its own session: a store holding only another session's work refuses; an empty store builds", async () => {
  const f = folder(), k = kit({ pages: f.pages, session: "orch" });
  await k.lk.newItem("goal a", ["a ships"], "a", "orch", "goal-a");
  await expect(k.lk.page({ session: "orch" })).rejects.toThrow("only by its own session");
  const empty = kit({ pages: folder().pages, session: "orch" });   // an L2 with no work items of its own
  expect((await empty.lk.page({ session: "orch" })).page.session).toBe("orch");
});

test("a host naming its terminal session refuses a page for another session when the store holds none of that session's work", async () => {
  const wrong = kit({ pages: folder().pages, session: "orch", host: async () => "goal-a" });
  await expect(wrong.lk.page({ session: "orch" })).rejects.toThrow('is not the terminal session "goal-a"');
  const cli = await runCommand(wrong.lk, ["page", "orch"]);
  expect(cli.code).toBe(1);
  expect(cli.text).toContain("is not the terminal session");
  const right = kit({ pages: folder().pages, session: "orch", host: async () => "orch" });
  expect((await right.lk.page({ session: "orch" })).page.session).toBe("orch");
});

test("item new with no --session takes ports.session, and the host check applies to it", async () => {
  const host = async () => "kit-agent-levels";
  const bad = kit({ host, session: "loopkit-orchestrator" });
  const r = await runCommand(bad.lk, ["item", "new", "--ask", "a", "--done", "b"]);
  expect(r.code).toBe(1);
  expect(r.text).toContain('"loopkit-orchestrator" is not the terminal session');
  expect(await bad.store.items()).toEqual([]);
  const ok = kit({ host, session: "kit-agent-levels" });
  expect((await runCommand(ok.lk, ["item", "new", "--ask", "a", "--done", "b"])).code).toBe(0);
});

test("a shared store's other session's item does not defeat the host check: the host named, a differing session is refused whatever the store holds", async () => {
  let host: string | undefined;
  const k = kit({ pages: folder().pages, session: "orch", host: async () => host });
  await k.lk.newItem("orchestrate", ["pages current"], "l2", undefined, "orch");   // no host known: the parent's standing item is made
  host = "kit-agent-levels";
  await expect(k.lk.page({ session: "orch" })).rejects.toThrow('is not the terminal session "kit-agent-levels"');
});

test("an item recorded under another session than the host's: the page is refused through the CLI naming the fix, and builds after decide session <host>", async () => {
  let host: string | undefined;
  const k = kit({ pages: folder().pages, host: async () => host });
  await k.lk.newItem("old goal", ["old ships"], "old", undefined, "old-name");
  host = "kit-agent-levels";
  const r = await runCommand(k.lk, ["page"]);
  expect(r.code).toBe(1);
  expect(r.text).toContain("loopkit decide session kit-agent-levels");
  expect((await runCommand(k.lk, ["decide", "session", "kit-agent-levels", "--why", "the terminal's name"])).code).toBe(0);
  const ok = await runCommand(k.lk, ["page"]);
  expect(ok.code).toBe(0);
});

test("F2: the host refusal suggests decide session only for the focused item's own session; another session is said to be claimed, naming no fix", async () => {
  let host: string | undefined;
  const k = kit({ pages: folder().pages, host: async () => host });
  await k.lk.newItem("old goal", ["old ships"], "old", undefined, "old-name");
  host = "kit-agent-levels";
  const own =await runCommand(k.lk, ["page"]);
  expect(own.text).toContain("loopkit decide session kit-agent-levels");
  const other = await runCommand(k.lk, ["page", "orch"]);
  expect(other.code).toBe(1);
  expect(other.text).toContain("is claimed");
  expect(other.text).not.toContain("decide session");
});

test("F2 round 2: item new and decide session name their own session, so a mismatch gets the fix", async () => {
  const k = kit({ pages: folder().pages, host: async () => "kit-agent-levels" });
  const made = await runCommand(k.lk, ["item", "new", "--ask", "a", "--done", "b", "--session", "kit-agent-levle"]);
  expect(made.code).toBe(1);
  expect(made.text).toContain("--session kit-agent-levels");
  expect((await runCommand(k.lk, ["item", "new", "--ask", "a", "--done", "b", "--session", "kit-agent-levels"])).code).toBe(0);
  const typo = await runCommand(k.lk, ["decide", "session", "kit-agent-levle", "--why", "x"]);
  expect(typo.code).toBe(1);
  expect(typo.text).toContain("loopkit decide session kit-agent-levels");
});

test("page checks apply only to an item with a parent in a repo that has pages: a root item, and a repo with no page, close and finish normally", async () => {
  // the folder holds a page, the item has a parent, its own page is missing: refused
  const withPages = kit({ pages: folder().pages, session: "orch", send: async () => ({ ok: true, detail: "" }), merged: async () => ({ text: "merged: x" }), place: async () => ({ text: "the worktree /w" }) });
  await withPages.lk.newItem("orchestrate", ["x"], "l2", "chief", "orch");
  await withPages.lk.page({ session: "orch" });   // the folder now holds a page
  await withPages.lk.newItem("goal a", ["a ships"], "a", "orch", "goal-a");
  expect((await withPages.lk.at({ item: "a" }).pageGate(true)).join("\n")).toContain('page "goal-a" is missing');
  expect(await withPages.lk.at({ item: "l2" }).pageGate(false)).toEqual([]);   // current
  // a root item (no parent), pages or not
  const root = kit({ pages: folder().pages, session: "orch" });
  await root.lk.newItem("solo", ["x"], "solo", undefined, "orch");
  expect(await root.lk.pageGate(true)).toEqual([]);
  // a repo with no page in its folder: a child item closes and finishes without one
  const bare = kit({ pages: folder().pages });
  await bare.lk.newItem("goal b", ["b ships"], "b", "orch", "goal-b");
  expect(await bare.lk.pageGate(true)).toEqual([]);
  const fin = await runCommand(bare.lk, ["send", "finish", "x", "--merged", "7"]);
  expect(fin.text).not.toContain("page");
  expect(await kit().lk.pageGate(true).catch(() => "no item")).toBe("no item");
});

test("a merge that never went live shows on the page and the parent's page as `not live: <reason>`, a missing signal as `no signal: <reason>`", async () => {
  const h = await hierarchy();
  const a = h.lk.at({ item: "a", iteration: "1" });
  await runCommand(a, ["send", "finish", "x", "--merged", "7"]);
  expect((await runCommand(a, ["send", "live", "--none", "  ", "--merged", "7"])).text).toContain("needs a reason");
  expect((await runCommand(a, ["send", "live", "--none", "behind a flag", "--merged", "7"])).code).toBe(0);
  expect((await runCommand(a, ["send", "signal", "--none", "no traffic yet", "--merged", "7"])).code).toBe(0);
  await h.build();
  const merge = (p: string) => h.files.get(p)!.items.find(i => i.item === "a")?.merges[0];
  expect(merge("goal-a")).toMatchObject({ change: "7" });
  expect(merge("goal-a")!.live).toContain("not live: behind a flag");
  expect(merge("goal-a")!.signal).toContain("no signal: no traffic yet");
  const onParent = h.files.get("orch")!.children.find(c => c.session === "goal-a")!.items[0]!.merges[0]!;
  expect(onParent.live).toContain("not live: behind a flag");
  expect(onParent.signal).toContain("no signal: no traffic yet");
  expect(h.files.get("goal-a")!.sent.filter(r => r.none).map(r => r.what)).toEqual(["live", "signal"]);
});

test("item new inside a terminal with no session given records the host name, and its page builds; no host name known allows everything", async () => {
  const k = kit({ pages: folder().pages, host: async () => "kit-agent-levels" });
  const o = await k.lk.newItem("goal x", ["x ships"], "goal-x");
  expect(String(o.session)).toBe("kit-agent-levels");
  expect((await k.lk.page({ session: "kit-agent-levels" })).page.session).toBe("kit-agent-levels");
  const none = kit({ pages: folder().pages, host: async () => undefined });
  expect((await none.lk.newItem("goal y", ["y ships"], "goal-y")).session).toBeUndefined();
  expect((await kit({ pages: folder().pages, host: async () => undefined }).lk.page({ session: "orch" })).page.session).toBe("orch");
});

test("item new --session and decide session are refused when the host names another session; allowed with no host name; decide parent never is", async () => {
  const k = kit({ host: async () => "kit-agent-levels" });
  const bad = await runCommand(k.lk, ["item", "new", "--ask", "a", "--done", "b", "--session", "loopkit-orchestrator"]);
  expect(bad.code).toBe(1);
  expect(bad.text).toContain('"kit-agent-levels"');
  expect(await k.store.items()).toEqual([]);
  expect((await runCommand(k.lk, ["item", "new", "--ask", "a", "--done", "b", "--session", "kit-agent-levels"])).code).toBe(0);
  expect((await runCommand(k.lk, ["decide", "session", "loopkit-orchestrator", "--why", "x"])).code).toBe(1);
  expect((await runCommand(k.lk, ["decide", "session", "kit-agent-levels", "--why", "x"])).code).toBe(0);
  expect((await runCommand(k.lk, ["decide", "parent", "loopkit-orchestrator", "--why", "x"])).code).toBe(0);
  const none = kit({ host: async () => undefined });
  expect((await runCommand(none.lk, ["item", "new", "--ask", "a", "--done", "b", "--session", "loopkit-orchestrator"])).code).toBe(0);
  expect((await runCommand(none.lk, ["decide", "session", "other", "--why", "x"])).code).toBe(0);
});

const rep = (id: string, what: PageReport["what"], extra: Partial<PageReport> = {}): PageReport =>
  ({ id, from: "x", to: "orch", what, text: "t", at: "2026-12-01T00:00:00Z", delivered: true, ...extra });
const pg = (session: string, parent: string | undefined, received: PageReport[] = []): Page =>
  ({ session, ...(parent && { parent }), asOf: "2026-12-01T00:00:00Z", items: [], children: [], sent: [], received });

test("Loopkit.pageCounts: a child's decision to the session counts once the session's page lists it; none with no pages folder", async () => {
  const h = await hierarchy();
  const orch = h.as("orch");
  expect(await orch.pageCounts()).toEqual({ outOfDate: 0, decisions: 0, handedOff: 0 });
  await h.at("a").send("decision", "merge now or wait?");
  await h.build();
  expect(await orch.pageCounts()).toMatchObject({ decisions: 1 });
  expect(await kit().lk.pageCounts()).toBeUndefined();
  const none = kit({ pages: folder().pages, session: "orch" });   // a pages folder, but the session has no page in it yet
  expect(await none.lk.pageCounts()).toBeUndefined();
});

test("pageCounts: out-of-date pages of this session and its children; unacked decisions on them; unacked hand-offs on this page", () => {
  const folder = [
    pg("orch", "chief", [rep("a/1/1", "decision"), rep("a/1/2", "decision", { acked: true }), rep("a/1/3", "blocker"),
      rep("a/1/4", "finish", { text: "done; the worktree /w/a on branch kit/a is yours to remove" }),
      rep("a/1/5", "live", { text: "sha abc; the worktree /w/a on branch kit/a stays with this goal: it goes on" }),
      rep("a/1/6", "signal", { text: "ok; the worktree /w/b on branch kit/b is yours to remove", acked: true })]),
    pg("goal-a", "orch", [rep("b/1/1", "decision")]), pg("goal-b", "orch"), pg("elsewhere", "chief", [rep("c/1/1", "decision")]),
  ];
  expect(pageCounts("orch", folder, ["goal-a", "elsewhere"])).toEqual({ outOfDate: 1, decisions: 2, handedOff: 1 });
  expect(pageCounts("orch", folder, ["orch", "goal-b", "goal-a"])).toMatchObject({ outOfDate: 3 });
  expect(pageCounts("orch", [], [])).toEqual({ outOfDate: 0, decisions: 0, handedOff: 0 });
});
