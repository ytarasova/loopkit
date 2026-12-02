import { afterAll, expect, test } from "bun:test";
import { writeFileSync } from "node:fs";
import { derive } from "../../src/core/derive";
import type { LkRecord } from "../../src/core/records";
import { briefScreen, eta, outcomeScreen, statusFacts, traceScreen, verification } from "../../src/core/screen";
import * as W from "../../src/core/words";
import { FLOOR, kit, PERSON, says } from "../support/kit";
import { removeTempRepos, tempRepo } from "../support/repo";
import { repoKit } from "../support/repo-kit";

afterAll(removeTempRepos);

const T0 = Date.parse("2026-12-01T00:00:00Z"), H = 3600000;
const by = PERSON;
const base = (r: object, at: number) => ({ at: new Date(T0 + at).toISOString(), by, links: [], ...r }) as unknown as LkRecord;
/** A work item of four lines; a person's review delivers each line given, at the hour given. */
function item(delivered: [string, number][], lines = 4): LkRecord[] {
  return [
    base({ id: "o-1", kind: "outcome", item: "x", ask: "ask", approved: true, lines: Array.from({ length: lines }, (_, i) => ({ id: `d${i + 1}`, text: `line ${i + 1}`, set: "o-1" })) }, 0),
    base({ id: "i-1", kind: "iteration", item: "x", title: "root", parents: [] }, 0),
    base({ id: "e-1", kind: "evidence", iteration: "i-1", what: "file", address: "a", hash: "h", version: "v1" }, 0),
    ...delivered.map(([line, hour], n) => base({ id: `j-${n}`, kind: "judgement", iteration: "i-1", judge: { kind: "person", name: "person review" },
      status: "clean", findings: [], evidence: ["e-1"], lines: [{ id: line, says: "delivered" }], extras: [], ms: 0 }, hour * H)),
  ];
}
const stateAt = (records: LkRecord[], hour: number) => derive(records, { hashes: new Map(), skipped: 0, at: new Date(T0 + hour * H) });

test("eta: lines left times the median gap between deliveries, the start counted; too little data gives none", () => {
  // Gaps 1h, 1h, 1h, 7h: the median is 1h where the mean would be 2.5h; four lines left of eight.
  const four = item([["d1", 1], ["d2", 2], ["d3", 3], ["d4", 10]], 8);
  expect(eta(stateAt(four, 11), four)).toBe(4 * H);
  const two = item([["d1", 1], ["d2", 3]]);
  expect(eta(stateAt(two, 4), two)).toBe(2 * 1.5 * H);                // gaps 1h and 2h: median 1.5h
  const together = item([["d1", 2], ["d2", 2]]);
  expect(eta(stateAt(together, 4), together)).toBe(2 * 2 * H);       // delivered at once: one delivery, 2h after the start
  const one = item([["d1", 1]]);
  expect(eta(stateAt(one, 4), one)).toBeUndefined();                  // one delivered line is not enough
  expect(eta(stateAt(item([]), 4), item([]))).toBeUndefined();         // none
  const all = item([["d1", 1], ["d2", 2]], 2);
  expect(eta(stateAt(all, 4), all)).toBeUndefined();                  // nothing left
  expect(statusFacts(stateAt(one, 4), one, "i-1").etaMs).toBeUndefined();
});

test("status: verified only from a check on the focused work's evidence now; else not verified", async () => {   // evidence identity
  const k = kit();
  await k.lk.newItem("ask", ["one"]);
  k.files.set(".loopkit/config.json", FLOOR); k.files.set("src/a.ts", "1");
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
  repo.write(".loopkit/config.json", JSON.stringify({ checks: [{ name: "tests", tool: "bun-test",
    run: ["sh", "-c", "echo ' 1 pass'; echo ' 0 fail'"], when: ["src/**"] }], model: { argv: [] } }));
  repo.write("src/a.ts", "1");
  repo.sh("git add -A && git commit -q -m floor && git branch -m work");   // no default branch: no base, as this test is not about one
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
