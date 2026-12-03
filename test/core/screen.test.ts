import { afterAll, expect, test } from "bun:test";
import { writeFileSync } from "node:fs";
import { derive } from "../../src/core/derive";
import type { LkRecord } from "../../src/core/records";
import { ACTIVE_GAP_CAP_MS, briefScreen, eta, outcomeScreen, statusFacts, traceScreen, verification } from "../../src/core/screen";
import * as W from "../../src/core/words";
import { BLUEPRINT, kit, PERSON, says } from "../support/kit";
import { removeTempRepos, tempRepo } from "../support/repo";
import { repoKit } from "../support/repo-kit";
import { plainly } from "../support/kit";

afterAll(removeTempRepos);

const T0 = Date.parse("2026-12-01T00:00:00Z"), M = 60000;
const by = PERSON;
const base = (r: object, at: number) => ({ at: new Date(T0 + at).toISOString(), by, links: [], ...r }) as unknown as LkRecord;
type Judged = { lines: string[]; min: number; kind?: "model" | "person"; ms?: number; says?: "delivered" | "contradicted"; status?: "clean" | "unchecked" };
/**
 * A work item of `lines` lines on one open iteration, its evidence at the start (e-1, no fixed version, so it can move);
 * a judgement at each minute given (a model's unless said, taking `ms`) saying the lines given are delivered.
 */
function item(judged: Judged[], lines = 4, o: { needs?: string[]; approved?: boolean } = {}): LkRecord[] {
  return [
    base({ id: "o-1", kind: "outcome", item: "x", ask: "ask", approved: o.approved ?? true, lines: Array.from({ length: lines }, (_, i) =>
      ({ id: `d${i + 1}`, text: `line ${i + 1}`, set: "o-1", ...(o.needs?.includes(`d${i + 1}`) && { needs: "person" }) })) }, 0),
    base({ id: "i-1", kind: "iteration", item: "x", title: "root", parents: [] }, 0),
    base({ id: "e-1", kind: "evidence", iteration: "i-1", what: "file", address: "a", hash: "h" }, 0),
    ...judged.map((j, n) => base({ id: `j-${n}`, kind: "judgement", iteration: "i-1", judge: { kind: j.kind ?? "model", name: "review" },
      status: j.status ?? (j.says === "contradicted" ? "findings" : "clean"), findings: j.says === "contradicted" ? ["no"] : [], evidence: ["e-1"],
      lines: j.status === "unchecked" ? [] : j.lines.map(id => ({ id, says: j.says ?? "delivered" })), extras: [], ms: j.ms ?? M }, j.min * M)),
  ];
}
/** The state at the last record; `moved`: e-1 has another hash now, so every judgement of it is stale. */
const stateOf = (records: LkRecord[], moved = false) =>
  derive(records, { hashes: new Map([["e-1", moved ? "h2" : "h"]]), skipped: 0, at: new Date(Date.parse(records.at(-1)!.at)) });
const etaOf = (records: LkRecord[], moved = false) => eta(stateOf(records, moved), records);

test("eta: a line never delivered costs the median gap between deliveries, the start counted", () => {
  // Gaps 10m, 10m, 20m: the median is 10m where the mean would be 13m20s; two lines never delivered.
  const r = item([{ lines: ["d1"], min: 10 }, { lines: ["d2"], min: 20 }, { lines: ["d3"], min: 40 }], 5);
  expect(etaOf(r)).toBe(2 * 10 * M);
  // Lines delivered together are one delivery.
  expect(etaOf(item([{ lines: ["d1", "d2"], min: 10 }, { lines: ["d3"], min: 30 }], 5))).toBe(2 * 15 * M);   // gaps 10m and 20m
});

test("eta: a line delivered before and not now costs the median time a judging run takes; with fewer than two runs, the median wait from evidence to judgement", () => {
  // d1 and d2 delivered at 10m and 20m, then the evidence moved: both stale. Runs took 1m, 3m and 2m (median 2m); an
  // unchecked run is not a judging run. d3, d4 never delivered: 10m each.
  const r = item([{ lines: ["d1"], min: 10, ms: M }, { lines: ["d2"], min: 20, ms: 3 * M }, { lines: [], min: 25, ms: 2 * M }, { lines: [], min: 26, ms: 10, status: "unchecked" }]);
  expect(stateOf(r, true).lines.map(l => l.status)).toEqual(["stale", "stale", "not-yet", "not-yet"]);
  expect(etaOf(r, true)).toBe(2 * 2 * M + 2 * 10 * M);
  // A contradicted line needs rework before it is judged again: it costs a delivery gap (10m), not a judging run (Task 19 fix).
  const c = item([{ lines: ["d1"], min: 10, ms: M }, { lines: ["d2"], min: 20, ms: 3 * M }, { lines: ["d1"], min: 30, ms: 2 * M, says: "contradicted" }]);
  expect(stateOf(c).lines.map(l => l.status)).toEqual(["findings", "delivered", "not-yet", "not-yet"]);
  expect(etaOf(c)).toBe(3 * 10 * M);
  // Person's reviews only: no model ran, so nothing to price a run by; the person's own time is not the agent's.
  const p = item([{ lines: ["d1"], min: 10, kind: "person", ms: 0 }, { lines: ["d2"], min: 20, kind: "person", ms: 0 }]);
  expect(etaOf(p, true)).toBe(2 * 10 * M);
});

test("eta: with fewer than two model runs, the wait from evidence to a model's judgement, in active time; a person's review is left out", () => {
  // A model's review at 10m (one run), a person's 12h later. Waits: the model's 10m only (the person's 12h10m is left
  // out). Gaps between deliveries, active: 10m and 30m, median 20m. d1, d2 stale: 10m each; d3, d4 never: 20m each.
  const r = item([{ lines: ["d1"], min: 10, ms: M }, { lines: ["d2"], min: 10 + 12 * 60, kind: "person", ms: 0 }]);
  expect(etaOf(r, true)).toBe(2 * 10 * M + 2 * 20 * M);
});

test("eta: a line that needs a person, delivered by a model, waits on the person and costs nothing", () => {
  const r = item([{ lines: ["d1", "d2"], min: 10 }, { lines: ["d3"], min: 20 }], 4, { needs: ["d2"] });
  expect(stateOf(r).lines.map(l => l.waits)).toEqual([undefined, "person", undefined, undefined]);
  expect(etaOf(r)).toBe(10 * M);                                       // d4 alone
});

test("eta: gaps are active time, each gap between records capped at 30m, so a night away counts 30m", () => {
  const r = item([{ lines: ["d1"], min: 10 }, { lines: ["d2"], min: 10 + 12 * 60 }]);
  expect(etaOf(r)).toBe(2 * 20 * M);                                   // gaps 10m and 30m (not 12h): median 20m
  expect(ACTIVE_GAP_CAP_MS).toBe(30 * M);
});

test("eta: a mix: never delivered, delivered before, waiting on a person, delivered", () => {
  // d1 delivered at 10m; d2 (needs a person) delivered by a model at 20m; d3 delivered at 30m, contradicted at 40m; d4, d5 never.
  const r = item([{ lines: ["d1"], min: 10, ms: M }, { lines: ["d2"], min: 20, ms: 3 * M }, { lines: ["d3"], min: 30, ms: 2 * M },
    { lines: ["d3"], min: 40, ms: 4 * M, says: "contradicted" }], 5, { needs: ["d2"] });
  expect(stateOf(r).lines.map(l => [l.status, l.waits])).toEqual([["delivered", undefined], ["not-yet", "person"], ["findings", undefined], ["not-yet", undefined], ["not-yet", undefined]]);
  // Deliveries at 10m, 20m, 30m: gaps 10m each. d3 contradicted is rework: 10m, as d4 and d5 are.
  expect(etaOf(r)).toBe(3 * 10 * M);
});

test("eta: an outcome not approved still shows the agent's time left; the approval is one Needs you item, counted", () => {   // controller's ruling, 2026-12-02
  const r = item([{ lines: ["d1"], min: 10 }, { lines: ["d2"], min: 20 }], 4, { approved: false });
  const s = stateOf(r);
  expect(eta(s, r)).toBe(2 * 10 * M);                                  // d3, d4: never delivered, 10m each
  expect(s.lines.some(l => l.waits)).toBe(false);                      // approval makes no line wait
  expect(s.needsYou.filter(n => n.startsWith("the outcome is not approved"))).toHaveLength(1);
  const f = statusFacts(s, r, "i-1");
  expect(f.etaMs).toBe(2 * 10 * M);
  expect(f.needsYou).toBe(s.needsYou.length);
});

test("eta: none when every line left waits on a person, nothing is left, or fewer than two deliveries; never ~0m", () => {
  const waiting = item([{ lines: ["d1"], min: 10 }, { lines: ["d2", "d3"], min: 20 }], 3, { needs: ["d2", "d3"] });
  expect(etaOf(waiting)).toBeUndefined();
  const all = item([{ lines: ["d1"], min: 10 }, { lines: ["d2"], min: 20 }], 2);
  expect(etaOf(all)).toBeUndefined();
  const once = item([{ lines: ["d1", "d2"], min: 10 }]);
  expect(etaOf(once)).toBeUndefined();                                  // one delivery, of two lines
  expect(etaOf(item([]))).toBeUndefined();
  expect(statusFacts(stateOf(once), once, "i-1").etaMs).toBeUndefined();
  expect(W.left(1000)).toBe("ETA ~5m");                                // the least it says
});

test("status: verified only from a check on the focused work's evidence now; else not verified", async () => {   // evidence identity
  const k = kit();
  await k.lk.newItem("ask", ["one"]);
  k.files.set(".loopkit/blueprint.json", BLUEPRINT); k.files.set("src/a.ts", "1");
  const said = async () => verification(await k.lk.status(), Date.parse("2026-12-01T01:00:00Z")).text;
  expect(await said()).toBe(W.NOT_VERIFIED);                                       // no check yet
  await k.lk.check();
  expect(await said()).toStartWith("verified");
  k.files.set("src/a.ts", "2");                                                   // the work moved since: that check is not on it
  expect(await said()).toBe(W.NOT_VERIFIED);
  await k.lk.check();
  expect(await said()).toStartWith("verified");
  await k.lk.startIteration("a part with no judgement");                          // the focused work has none of its own
  expect(await said()).toBe(W.NOT_VERIFIED);
  k.world.run = { code: 1, stdout: "(fail) adds\n", stderr: "", timedOut: false };
  await k.lk.check();
  expect(await said()).toBe(W.NOT_VERIFIED);                                       // a finding on it
});

test("status: a check run in another working copy counts as unchecked for this one", async () => {   // evidence identity
  const repo = await tempRepo();
  repo.write(".loopkit/blueprint.json", JSON.stringify({ checks: [{ name: "tests", tool: "bun-test",
    run: ["sh", "-c", "echo ' 1 pass'; echo ' 0 fail'"], when: ["src/**"] }], model: { argv: [] } }));
  // The blueprint is the base's (origin/main has it), as this test is not about one: it judges in both copies. The work
  // (src/a.ts) comes after the base.
  repo.sh("git add -A && git commit -q -m blueprint && git update-ref refs/remotes/origin/main HEAD && git branch -m work");
  repo.write("src/a.ts", "1");
  repo.sh("git add -A && git commit -q -m work");
  const wt = `${repo.cwd}-wt`;
  repo.sh(`git worktree add -q ${wt} -b other`);
  const here = repoKit(repo.cwd), there = repoKit(wt);
  await here.newItem("ask", ["one"]);
  await there.focus(await here.focus());
  writeFileSync(`${wt}/src/a.ts`, "2");                                           // the other copy's work differs
  expect(await there.check()).toMatchObject([{ status: "clean" }]);
  expect((await there.status()).check?.status).toBe("clean");
  expect((await here.status()).check?.status).toBe("unchecked");
});

test("screens: the outcome, the brief and the trace as data, what needs the owner first", async () => {
  const k = kit();
  const o = await k.lk.newItem("ask\nsecond line", ["one", "two"]);
  expect(outcomeScreen(o).blocks.map(b => b.title)).toEqual(["Needs you", "Ask", "Done when"]);
  k.files.set("spec.md", "v1"); await k.lk.addEvidence("spec.md");
  k.world.answer = says({ d1: "delivered", d2: "contradicted" }, { findings: ["no email"] });
  await k.lk.modelReview();
  const records = await k.records(), state = await k.lk.state();
  const b = briefScreen(state, records);
  expect(b.blocks[0]!.title).toBe("Needs you");
  expect(b.blocks.find(x => x.title === "Done when")!.rows.map(r => [r.mark, r.cols![0]])).toEqual([["not-yet", "d1"], ["findings", "d2"]]);
  const t = traceScreen(state, records);
  const tree = t.blocks.find(x => x.tree)!;
  expect(tree.rows.map(r => r.depth)).toEqual([0, 1, 2, 3, 0, 1, 2, 3]);
  expect((await k.lk.screen("item")).status).toMatchObject({ delivered: 0, total: 2, needsYou: 1 });
});

test("brief screen: a judgement with no verdict is marked so from its flag, not from its text (the old /no verdict, / match missed the line)", async () => {
  const k = kit();
  await k.lk.newItem("ask", ["one"]);
  k.files.set("spec.md", "v1"); await k.lk.addEvidence("spec.md");
  k.world.answer = new Error("model timed out");
  await k.lk.modelReview();
  const rows = (await k.lk.screen("brief")).blocks.find(b => b.title === W.TITLE.findings)!.rows;
  expect(plainly(rows)).toEqual([{ mark: "unchecked", cols: ["1"], text: "no verdict from the model review: “model timed out”" }]);
  expect(rows[0]!.text).not.toMatch(new RegExp(`^\\S+: ${W.NO_VERDICT}, `));   // the old match, on the full line, fails
});
