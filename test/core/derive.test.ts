import { expect, test } from "bun:test";
import { runCommand } from "../../src/core/commands";
import { derive, lineWord, trace } from "../../src/core/derive";
import { judgeName, OVERTURN } from "../../src/core/words";
import * as W from "../../src/core/words";
import type { Evidence, LkRecord } from "../../src/core/records";
import { BLUEPRINT, kit, plainly, says, stored, unsaid } from "../support/kit";
import { heard, inMarkdown, plain } from "../../src/core/said";

const item = async (lines = ["one"]) => {
  const k = kit();
  await k.lk.newItem("Ship the thing", lines);
  await k.person.approve((await k.lk.outcome()).id);
  return k;
};
const part = async (k: Awaited<ReturnType<typeof item>>, title: string, file: string, answer: string) => {
  const it = await k.lk.startIteration(title);
  k.files.set(file, "v1"); await k.lk.addEvidence(file);
  k.world.answer = answer;
  return { it, close: await k.lk.closeIteration("done", `${title} built`) };
};
const root = async (k: Awaited<ReturnType<typeof item>>) => (await k.lk.state()).iterations[0]!;

test("state: unasked work asks the owner nothing: it is under Off course; an agent's decision about the review that found it keeps it, listed with what an overturn does; a person's overturn puts it back (promise 3)", async () => {   // scope guard
  const k = await item();
  const it = await k.lk.startIteration("build it");
  k.files.set("spec.md", "v1"); await k.lk.addEvidence("spec.md");
  k.world.answer = says({ d1: "delivered" }, { extras: ["a billing module", "a dark mode"] });
  const j = await k.lk.modelReview();
  const off = async () => (await k.lk.state()).offCourse.map(o => plain(o.text)).filter(t => t.includes("unasked"));
  const both = [`${it.id} “build it”: unasked: “a billing module”; found by the model review of “build it” (${j.id})`, `${it.id} “build it”: unasked: “a dark mode”; found by the model review of “build it” (${j.id})`];
  const u = (await k.lk.state()).offCourse[0]!.unasked!;
  expect(unsaid({ ...u, found: plain(u.found) })).toEqual({ what: "a billing module", found: "found by the model review of “build it”", judgement: j.id });   // the page links the path
  expect(W.shortTitle(heard("Task 18: 'required checks' replaces the old word"))).toBe(heard("Task 18"));   // the owner's "found by the model review of Task 18"
  expect([(await k.lk.state()).needsYou.filter(n => n.includes("unasked")), await off()]).toEqual([[], both]);
  // Another agent decision about the same iteration (a deferral, a reword's) hides nothing (review I3).
  await k.lk.decide(it.id, "defer the docs", "later part");
  expect(await off()).toEqual(both);
  const d = await k.lk.decide(j.id, "keep both", "the owner asked for them in chat");   // about the review: it keeps the work at once
  expect([await off(), (await k.lk.state()).agents.find(a => a.id === d.id)!.effect]).toEqual([[], { unasked: 2 }]);
  expect(await k.lk.brief()).toContain("- by `fixture-agent`: `keep both`; why: `the owner asked for them in chat`; 1 Dec 00:00 (1.1.j1.k1)\n  loopkit decide 1.1.j1.k1 overturn --why <text>: overturning it puts 2 pieces of unasked work back under Off course");
  await k.person.decide(d.id, OVERTURN, "only reset was asked");                   // the owner overturns it: off course again
  expect([await off(), (await k.lk.state()).agents.map(a => a.id)]).toEqual([both, [expect.not.stringMatching(d.id)]]);
  // A person's confirm keeps it kept (review I2): it leaves the list and the work stays out of Off course.
  const e = await k.lk.decide(j.id, "keep both after all", "the owner said so again");
  await k.person.decide(e.id, "confirm", "yes");
  expect([await off(), (await k.lk.state()).agents.map(a => a.id)]).toEqual([[], [expect.not.stringMatching(e.id)]]);
});
test("state: a closed iteration's unasked work asks nothing; it stays under Off course", async () => {   // scope guard
  const k = await item();
  await k.lk.startIteration("build it");
  k.files.set("spec.md", "v1"); await k.lk.addEvidence("spec.md");
  k.world.answer = says({}, { extras: ["a billing module"] });
  expect((await k.lk.closeIteration("done", "built")).closed).toBeDefined();
  const s = await k.lk.state();
  expect(s.needsYou.filter(n => n.includes("unasked"))).toEqual([]);
  expect(s.offCourse.map(o => o.text).join("\n")).toContain("a billing module");
});

test("state: a line with no judgement is not-yet and the item is not done", async () => {            // P3
  const k = await item(["one", "two"]);
  k.files.set("spec.md", "v1"); await k.lk.addEvidence("spec.md");
  k.world.answer = says({ d1: "delivered" });
  await k.lk.modelReview();
  const s = await k.lk.state();
  expect(s.lines.map(l => l.status)).toEqual(["delivered", "not-yet"]);
  expect(s.done).toBe(false);
});
test("state: evidence changed after a clean judgement is stale", async () => {                       // P4
  const k = await item();
  k.files.set("spec.md", "v1"); await k.lk.addEvidence("spec.md");
  k.world.answer = says({ d1: "delivered" });
  await k.lk.modelReview();
  expect((await k.lk.state()).lines[0]!.status).toBe("delivered");
  k.files.set("spec.md", "v2");
  const s = await k.lk.state();
  expect(s.lines[0]!.status).toBe("stale");
  expect(s.iterations[0]!.status).toBe("stale");
});
test("state: a deleted evidence file makes the judgement stale and nothing throws", async () => {    // Review Focus
  const k = await item();
  k.files.set("spec.md", "v1"); await k.lk.addEvidence("spec.md");
  k.world.answer = says({ d1: "delivered" });
  await k.lk.modelReview();
  k.files.delete("spec.md");
  expect((await k.lk.state()).lines[0]!.status).toBe("stale");
});
test("state: a source edit after a clean check makes that check stale", async () => {                // P16
  const k = await item();
  k.files.set(".loopkit/blueprint.json", BLUEPRINT); k.files.set("src/a.ts", "1");
  expect((await k.lk.check())[0]!.status).toBe("clean");
  expect((await root(k)).own).toBe("clean");
  k.files.set("src/a.ts", "2");
  expect((await root(k)).own).toBe("stale");
  expect((await k.lk.state()).done).toBe(false);
});
test("state: the losing alternative stays in the trace and does not block done", async () => {       // P7
  const k = await item();
  const a = await k.lk.startIteration("with refs");
  const b = await k.lk.startIteration("with files", { alternativeTo: a.id });
  await k.lk.closeIteration("not-used", "refs travel with the repo", b.id);
  k.files.set("store.md", "v1"); await k.lk.at({ iteration: a.id }).addEvidence("store.md");
  k.world.answer = says({ d1: "delivered" });
  await k.lk.closeIteration("done", "built", a.id);
  await k.lk.closeIteration("done", "joined");
  expect((await k.lk.state()).done).toBe(true);
  const t = await k.lk.trace();
  expect(t.slice(t.indexOf("Closed, not used"))).toContain("with files");
  expect(t).toContain("refs travel with the repo");
});
test("state: a spec-only item is done by a model review and a person's review, with no commit and no check", async () => {   // P8
  const k = await item(["the spec names three options and recommends one"]);
  k.files.set("spec.md", "three options; pick the second"); await k.lk.addEvidence("spec.md");
  k.world.answer = says({ d1: "delivered" });
  await k.lk.modelReview();
  await k.person.personReview([], ["d1"]);
  expect((await k.lk.closeIteration("done", "spec written")).closed).toBeDefined();
  const s = await k.lk.state(), all = await k.records();
  expect(s.done).toBe(true);
  expect(all.filter((r): r is Evidence => r.kind === "evidence").every(e => e.version === undefined)).toBe(true);
  expect(all.some(r => r.kind === "judgement" && r.judge.kind === "check")).toBe(false);
});
test("state: two clean children and a failing join leave the parent in findings and open", async () => {   // P10
  const k = await item();
  expect((await part(k, "part a", "a.md", says({}))).close.closed).toBeDefined();
  expect((await part(k, "part b", "b.md", says({}))).close.closed).toBeDefined();
  expect((await root(k)).status).toBe("not-yet");                       // both parts clean, the join not judged
  k.world.answer = says({ d1: "delivered" }, { findings: ["the two parts disagree on the id format"] });
  const r = await k.lk.closeIteration("done", "joined");
  expect(r.closed).toBeUndefined();
  // The gate prefixes each finding with its judge and status (Task 7), so the text is matched within the list.
  expect(r.findings.join("\n")).toContain("the two parts disagree on the id format");
  expect((await root(k)).status).toBe("findings");
  expect((await k.lk.state()).done).toBe(false);
});
test("state: every part closed clean is not done until the work item itself is judged again", async () => {   // P17
  const k = await item();
  expect((await part(k, "the only part", "a.md", says({ d1: "delivered" }))).close.closed).toBeDefined();
  const before = await k.lk.state();
  expect(before.lines[0]!.status).toBe("delivered");
  expect(before.iterations[0]!.status).toBe("not-yet");
  expect(before.done).toBe(false);
  await k.lk.closeIteration("done", "the whole thing holds");            // the gate judges the root on its parts' evidence
  expect((await k.lk.state()).done).toBe(true);
});
test("state: a reworded line loses the delivered it earned under the old text", async () => {        // P18
  const k = await item(["a user can reset a password"]);
  k.files.set("spec.md", "v1"); await k.lk.addEvidence("spec.md");
  k.world.answer = says({ d1: "delivered" });
  await k.lk.modelReview();
  expect((await k.lk.state()).lines[0]!.status).toBe("delivered");
  const d = await k.person.decide("d1", "email only", "sms is out of scope");
  await k.lk.changeOutcome({ reword: { d1: "a user can reset a password by email" } }, "narrowed", d.id);
  expect((await k.lk.state()).lines[0]!.status).toBe("not-yet");
  await k.lk.modelReview();
  expect((await k.lk.state()).lines[0]!.status).toBe("delivered");
});
test("state: a blueprint changed with no decision shows under Needs you", async () => {                  // P18
  const k = await item();
  k.files.set(".loopkit/blueprint.json", BLUEPRINT); k.files.set("src/a.ts", "1");
  await k.lk.check();
  expect((await k.lk.state()).needsYou).not.toContain(W.BLUEPRINT_CHANGED);
  // Weakened to a row that always passes: the flag holds through the next check runs, until a decision.
  k.files.set(".loopkit/blueprint.json", JSON.stringify({ checks: [{ name: "tests", tool: "fake", run: ["true"], when: ["src/**"] }], model: { argv: [] } }));
  expect((await k.lk.state()).needsYou).toContain(W.BLUEPRINT_CHANGED);
  expect(await k.lk.check()).toMatchObject([{ status: "clean" }]);
  k.files.set("src/a.ts", "2"); await k.lk.check();
  expect((await k.lk.state()).needsYou).toContain(W.BLUEPRINT_CHANGED);
  await k.person.decide("blueprint", "the tests row runs true", "they moved to CI");
  expect((await k.lk.state()).needsYou).not.toContain(W.BLUEPRINT_CHANGED);
  await k.lk.check();
  expect((await k.lk.state()).needsYou).not.toContain(W.BLUEPRINT_CHANGED);
});
test("state: a person's review outranks a model's, for the line and for the iteration", async () => {
  const k = await item();
  k.files.set("spec.md", "v1"); await k.lk.addEvidence("spec.md");
  k.world.answer = says({ d1: "contradicted" });
  await k.lk.modelReview();
  expect((await k.lk.state()).lines[0]!.status).toBe("findings");
  await k.person.personReview([], ["d1"]);
  const s = await k.lk.state();
  expect(s.lines[0]!.status).toBe("delivered");
  expect(s.iterations[0]!.own).toBe("clean");
  expect(s.offCourse.map(o => o.text).join("\n")).toContain("d1");                       // the disagreement stays visible
  await k.lk.modelReview();                                              // a later model review does not overrule the person
  expect((await k.lk.state()).lines[0]!.status).toBe("delivered");
  k.files.set("spec.md", "v2");                                          // but the person judged v1
  expect((await k.lk.state()).lines[0]!.status).toBe("stale");
});
test("state: a file revised in two iterations is judged by the later one, and the earlier stays clean", async () => {
  const k = await item();
  const first = await part(k, "draft", "spec.md", says({ d1: "delivered" }));
  const second = await k.lk.startIteration("revision");
  k.files.set("spec.md", "v2"); await k.lk.addEvidence("spec.md");
  await k.lk.closeIteration("done", "revised");
  await k.lk.closeIteration("done", "joined");
  const s = await k.lk.state();
  expect(s.iterations.find(i => i.iteration.id === first.it.id)!.status).toBe("clean");
  expect(s.iterations.find(i => i.iteration.id === second.id)!.status).toBe("clean");
  expect(s.done).toBe(true);
});
test("trace: outcome, line, iteration, judgement, evidence, version, note, in that order", async () => {   // P12
  const k = await item();
  k.world.note = "agent wrote 12 lines";
  await k.lk.startIteration("build it");
  await k.lk.addEvidence("commit:abc123");
  k.world.answer = says({ d1: "delivered" });
  await k.lk.modelReview();
  const t = await k.lk.trace();
  let from = 0;
  for (const p of ["Ship the thing", "d1", "build it", judgeName({ judge: { kind: "model", name: "review" } }), "commit:abc123", "abc123", "agent wrote 12 lines"]) {
    const i = t.indexOf(p, from);
    expect(i).toBeGreaterThanOrEqual(0);
    from = i + p.length;
  }
});

// The rows.
test("state: an unapproved outcome is never done", async () => {
  const k = kit();
  await k.lk.newItem("Ship the thing", ["the spec names three options and recommends one"]);
  k.files.set("spec.md", "three options; pick the second"); await k.lk.addEvidence("spec.md");
  k.world.answer = says({ d1: "delivered" });
  await k.person.personReview([], ["d1"]);
  expect((await k.lk.closeIteration("done", "spec written")).closed).toBeDefined();
  const s = await k.lk.state();
  expect(s.done).toBe(false);
  expect(s.needsYou.join("\n")).toContain("not approved");
});
test("state: a later clean judgement by the same judge replaces its earlier findings", async () => {
  const k = await item();
  k.files.set("spec.md", "v1"); await k.lk.addEvidence("spec.md");
  k.world.answer = says({}, { findings: ["the id format is wrong"] });
  await k.lk.modelReview();
  k.files.set("spec.md", "v2"); await k.lk.addEvidence("spec.md");   // the fix: on unchanged evidence the review stands (rule 2)
  k.world.answer = says({});
  await k.lk.modelReview();
  const s = await k.lk.state();
  expect(s.iterations[0]!.own).toBe("clean");
  expect(s.numbers.rework.findingRounds).toBe(1);
});
test("state: an agent's decision counts at once: listed under Decided by agents, never under Needs you, until a person confirms or overturns it (promise 3)", async () => {
  const k = await item();
  const d = await k.lk.decide("d1", "email first", "the sms vendor is slow");
  let s = await k.lk.state();
  expect(s.needsYou.join("\n")).not.toContain("email first");
  expect(plainly(s.agents)).toEqual([{ id: d.id, about: "d1", what: "“email first”", why: "“the sms vendor is slow”", by: "“fixture-agent”", at: d.at, effect: "line" }]);
  expect(await k.lk.brief()).toContain("- by `fixture-agent`: `email first`; why: `the sms vendor is slow`; 1 Dec 00:00 (d1.k1)\n  loopkit decide d1.k1 overturn --why <text>: overturning it only notes that you disagree; nothing is undone; to undo it, change the line back with loopkit item change");   // the command alone on its own line
  await k.person.decide(d.id, "confirm", "fine");
  s = await k.lk.state();
  expect(unsaid([s.agents, s.decisions.map(x => x.what)])).toEqual([[], ["email first", "confirm"]]);
});
test("state: an agent's decision about an open iteration is listed with the one command that overturns it; approval names the owner's command", async () => {
  const k = kit();
  await k.lk.newItem("Ship the thing", ["one"]);
  const it = await k.lk.startIteration("part");
  await k.lk.decide(it.id, "email first", "the sms vendor is slow");
  const s = await k.lk.state();
  expect(s.needsYou).toEqual([`the outcome is not approved (version ${s.outcome.id}): the owner runs loopkit item approve --version ${s.outcome.id}; an agent cannot`]);
  const brief = await k.lk.brief();
  expect(brief).toContain("## Decided by agents, newest first\n- by `fixture-agent`: `email first`; why: `the sms vendor is slow`; 1 Dec 00:00 (1.1.k1)\n  loopkit decide 1.1.k1 overturn --why <text>: overturning it only notes that you disagree; nothing is undone");
  expect(brief.slice(brief.indexOf("## Decisions"))).not.toContain("email first");   // shown once
  await k.lk.closeIteration("not-used", "dropped");
  expect((await k.lk.state()).agents.map(a => plain(a.what))).toEqual(["“email first”"]);   // still the owner's to look at: it counted
});
test("state: Off course is newest first", async () => {
  const k = await item();
  k.files.set("spec.md", "v1"); await k.lk.addEvidence("spec.md");
  for (const x of ["older extra", "newer extra"]) { k.world.answer = says({}, { extras: [x] }); await k.lk.startIteration(x); k.files.set(`${x}.md`, "v1"); await k.lk.addEvidence(`${x}.md`); await k.lk.modelReview(); }
  expect((await k.lk.state()).offCourse.map(o => o.text)).toEqual([expect.stringContaining("newer extra"), expect.stringContaining("older extra")]);
});
test("state: the same findings three times running show under Off course", async () => {
  const k = await item();
  k.files.set("spec.md", "v1"); await k.lk.addEvidence("spec.md");
  k.world.answer = says({}, { findings: ["the id format is wrong"] });
  // Each round changes the work: on unchanged evidence the review stands and is not asked again (rule 2).
  const round = async (v: string) => { k.files.set("spec.md", v); await k.lk.addEvidence("spec.md"); await k.lk.modelReview(); };
  await k.lk.modelReview(); await round("v2");
  const id = (await root(k)).iteration.id;
  expect((await k.lk.state()).offCourse.map(o => o.text).join("\n")).not.toContain(id);
  await round("v3");
  expect((await k.lk.state()).offCourse.map(o => o.text).join("\n")).toContain(id);
});
test("state: a later model review saying not-yet does not revoke an earlier delivered", async () => {
  const k = await item();
  k.files.set("spec.md", "v1"); await k.lk.addEvidence("spec.md");
  k.world.answer = says({ d1: "delivered" });
  await k.lk.modelReview();
  k.world.answer = says({ d1: "not-yet" });
  await k.lk.modelReview();
  expect((await k.lk.state()).lines[0]!.status).toBe("delivered");
  k.files.set("spec.md", "v2");
  expect((await k.lk.state()).lines[0]!.status).toBe("stale");
});
test("state: findings lists open findings only", async () => {
  const k = await item();
  k.files.set("spec.md", "v1"); await k.lk.addEvidence("spec.md");
  k.world.answer = says({}, { findings: ["the id format is wrong"] });
  await k.lk.modelReview();
  expect((await k.lk.state()).findings.map(f => plain(f.text))).toEqual(["“the id format is wrong”"]);
  k.files.set("spec.md", "v2"); await k.lk.addEvidence("spec.md");   // the fix: on unchanged evidence the review stands (rule 2)
  k.world.answer = says({});
  await k.lk.modelReview();
  const s = await k.lk.state();
  expect(s.findings).toEqual([]);
  expect(s.numbers.rework.findingRounds).toBe(1);
});
test("state: unreadable records show under Needs you", async () => {
  const k = await item();
  expect(derive(await k.records(), { hashes: new Map(), skipped: 2, at: new Date() }).needsYou).toContain("2 unreadable records");
});

// Controller rulings.
test("state: evidence at a fixed version never goes stale; one under a moving name is shown as unpinned evidence", async () => {
  const k = await item();
  await k.lk.addEvidence("commit:abc123");
  k.world.answer = says({ d1: "delivered" });
  await k.lk.modelReview();
  // As recorded before addresses were resolved: the moving name kept, its version fixed at capture.
  const records: LkRecord[] = (await k.records()).map(r => r.kind === "evidence" ? { ...r, address: heard("commit:HEAD") } : r);
  const e = records.find(r => r.kind === "evidence")!;
  const s = derive(records, { hashes: new Map([[e.id, "moved"]]), skipped: 0, at: new Date() });
  expect(s.lines[0]!.status).toBe("delivered");
  expect(trace(s, records)).toContain("unpinned evidence");
  expect(trace(await k.lk.state(), await k.records())).not.toContain("unpinned evidence");
  const short = records.map(r => r.kind === "evidence" ? { ...r, address: heard("commit:abc1") } : r);   // a prefix of its version is fixed
  expect(trace(derive(short, { hashes: new Map(), skipped: 0, at: new Date() }), short)).not.toContain("unpinned evidence");
});
test("state: a check never speaks to a line, and a line with only not-yet stays not-yet", async () => {
  const k = await item();
  k.files.set("spec.md", "v1"); await k.lk.addEvidence("spec.md");
  k.world.answer = says({ d1: "not-yet" });
  await k.lk.modelReview();
  expect((await k.lk.state()).lines[0]!.status).toBe("not-yet");
});
test("state: numbers count lines, not-used closes, hours and cost", async () => {
  const k = await item(["one", "two"]);
  const a = await k.lk.startIteration("a");
  await k.lk.closeIteration("not-used", "dropped", a.id);
  k.files.set("spec.md", "v1"); await k.lk.addEvidence("spec.md");
  k.world.answer = says({ d1: "delivered" });
  await k.lk.modelReview();
  const n = (await k.lk.state()).numbers;
  expect(n).toMatchObject({ delivered: 1, total: 2, rework: { notUsed: 1, findingRounds: 0 }, costUsd: 0.01 });
  expect(n.hours).toBeGreaterThan(0);
});
test("cli: trace prints the walk and turnEnd counts delivered lines", async () => {
  const k = await item();
  k.files.set("spec.md", "v1"); await k.lk.addEvidence("spec.md");
  k.world.answer = says({ d1: "delivered" });
  await k.lk.modelReview();
  const r = await runCommand(k.lk, ["trace"]);
  expect(r).toMatchObject({ code: 0, text: expect.stringContaining(`d1 “one”: ${lineWord("delivered")}`) });
  expect((await k.lk.turnEnd()).status).toMatchObject({ delivered: 1, total: 1 });
});
test("state: with the vcs need unmet nothing is read: a judged line is stale and the blueprint is not claimed changed", async () => {
  const k = await item();
  k.files.set(".loopkit/blueprint.json", BLUEPRINT); k.files.set("src/a.ts", "1"); k.files.set("spec.md", "v1");
  await k.lk.check();
  await k.lk.addEvidence("spec.md");
  k.world.answer = says({ d1: "delivered" });
  await k.lk.modelReview();
  k.world.connectors.splice(k.world.connectors.findIndex(c => c.kind === "vcs"), 1);
  let read = 0;
  for (const m of ["config", "hash"] as const) { const f = k.artifacts[m]; k.artifacts[m] = (async (a: string) => { read++; return f(a as never); }) as never; }
  const s = await k.lk.state();
  expect(s.lines[0]!.status).toBe("stale");
  expect(s.needsYou).not.toContain(W.BLUEPRINT_CHANGED);
  expect(read).toBe(0);
});
test("state: a decision linking a close that lost to an earlier close of its iteration does not count", async () => {
  const k = await item();
  const a = await k.lk.startIteration("with refs");
  const b = await k.lk.startIteration("with files", { alternativeTo: a.id });
  await k.store.append((await k.lk.focus()).item!, stored<LkRecord[]>([{ kind: "close", iteration: b.id, as: "done", id: "c-first-0", at: "2026-12-01T05:00:00.000Z", by: { kind: "agent", name: "other" }, links: [] }]));
  await k.store.append((await k.lk.focus()).item!, stored<LkRecord[]>([
    { kind: "close", iteration: b.id, as: "not-used", id: "c-late-0", at: "2026-12-01T05:00:00.000Z", by: { kind: "agent", name: "x" }, why: "late", links: [b.id] },
    { kind: "decision", about: b.id, what: "chose with refs", id: "d-late-0", at: "2026-12-01T05:00:00.000Z", by: { kind: "agent", name: "x" }, why: "late", links: [a.id, b.id, "c-late-0"] },
  ]));
  const s = await k.lk.state();
  expect(s.decisions.map(d => d.id)).not.toContain("d-late-0");
  expect(s.needsYou.join("\n")).not.toContain("chose with refs");
});

// Fix round: review findings at the close gate.
test("state: only the latest check run counts, so a blueprint judgement from an unmet need ends once the rows run", async () => {
  const k = await item();
  k.files.set(".loopkit/blueprint.json", BLUEPRINT); k.files.set("src/a.ts", "1");
  const i = k.world.connectors.findIndex(c => c.kind === "vcs"), vcs = k.world.connectors[i]!;
  k.world.connectors.splice(i, 1, { name: "git", kind: "vcs", check: async () => ({ ok: false, detail: "not in a work tree" }) });
  expect((await k.lk.check())[0]!.judge.name).toBe("blueprint");
  k.world.connectors.splice(i, 1, vcs);
  expect((await k.lk.check())[0]!.status).toBe("clean");
  expect((await root(k)).own).toBe("clean");
});
test("state: a row dropped from the blueprint stops counting once the next run is written", async () => {
  const k = await item();
  const row = (name: string) => ({ name, tool: "fake", run: ["t"], when: ["src/**"] });
  k.files.set(".loopkit/blueprint.json", JSON.stringify({ checks: [row("unit"), row("lint")] })); k.files.set("src/a.ts", "1");
  k.world.run = { code: 1, stdout: "(fail) lint", stderr: "", timedOut: false };
  await k.lk.check();
  expect((await root(k)).own).toBe("findings");
  k.world.run = { code: 0, stdout: "", stderr: "", timedOut: false };
  k.files.set(".loopkit/blueprint.json", JSON.stringify({ checks: [row("unit")] }));
  await k.lk.check();
  expect((await root(k)).own).toBe("clean");
});
test("state: a check after the parts closed does not judge the join", async () => {
  const k = await item();
  await part(k, "the only part", "a.md", says({ d1: "delivered" }));
  k.files.set(".loopkit/blueprint.json", BLUEPRINT); k.files.set("src/a.ts", "1");
  expect((await k.lk.check())[0]!.status).toBe("clean");
  expect((await root(k)).status).toBe("not-yet");
});
test("state: a person's review that did not see evidence added since is stale for the line and the iteration, until a later review", async () => {
  const k = await item();
  k.files.set("spec.md", "v1"); await k.lk.addEvidence("spec.md");
  await k.person.personReview([], ["d1"]);
  expect((await k.lk.state()).lines[0]!.status).toBe("delivered");
  k.files.set("api.md", "v1"); await k.lk.addEvidence("api.md");
  const s = await k.lk.state();
  expect(s.lines[0]!.status).toBe("stale");
  expect(s.iterations[0]!.own).toBe("stale");
  k.world.answer = says({ d1: "delivered" });
  await k.lk.modelReview();                                              // the model judged what the person did not see
  expect((await k.lk.state()).lines[0]!.status).toBe("delivered");
  expect((await root(k)).own).toBe("clean");
});
test("state: a model's review the person overruled does not decide again when evidence it never saw is added", async () => {
  const k = await item();
  k.files.set("spec.md", "v1"); await k.lk.addEvidence("spec.md");
  await k.person.personReview([], ["d1"]);
  k.world.answer = says({ d1: "contradicted" });
  await k.lk.modelReview();                                              // overruled by the person
  expect((await k.lk.state()).lines[0]!.status).toBe("delivered");
  k.files.set("api.md", "v1"); await k.lk.addEvidence("api.md");          // seen by neither
  const s = await k.lk.state();
  expect(s.lines[0]!.status).toBe("stale");
  expect(s.iterations[0]!.own).toBe("findings");                         // the model's findings stand until judged again
});

// Fix round 1 (task review).
test("iter close: the root does not close done while a line is not delivered", async () => {
  const k = await item(["one", "two"]);
  k.files.set("spec.md", "v1"); await k.lk.addEvidence("spec.md");
  k.world.answer = says({ d1: "not-yet", d2: "not-yet" });
  const r = await k.lk.closeIteration("done", "all of it");
  expect(r.closed).toBeUndefined();
  expect(r.findings).toEqual(expect.arrayContaining(["d1: not yet", "d2: not yet"]));
});
test("iter close: the root does not close done on a contradicted line a later not-yet leaves standing", async () => {
  const k = await item();
  k.files.set("spec.md", "v1"); await k.lk.addEvidence("spec.md");
  k.world.answer = says({ d1: "contradicted" });
  await k.lk.modelReview();
  k.world.answer = says({ d1: "not-yet" });
  const r = await k.lk.closeIteration("done", "all of it");
  expect(r.closed).toBeUndefined();
  expect(r.findings).toContain("d1: contradicted");
});
// Derive rule 1 (fable-spec §8): the latest judgement per row counts, not the latest run. This test said "clean" under
// the old latest-run rule, where one row's run hid every other row's judgement.
test("state: a second row's run, even stamped in the same millisecond, does not hide the first row's findings", async () => {
  const k = await item();
  const row = (name: string) => ({ name, tool: "fake", run: ["t"], when: ["src/**"] });
  k.files.set(".loopkit/blueprint.json", JSON.stringify({ checks: [row("unit"), row("lint")] })); k.files.set("src/a.ts", "1");
  k.files.set("spec.md", "v1"); await k.lk.addEvidence("spec.md");
  k.world.run = { code: 1, stdout: "(fail) x", stderr: "", timedOut: false };
  const [unit] = await k.lk.check();
  k.world.answer = says({});
  await k.lk.modelReview();
  // A second writer's run, one row only, written in the same millisecond as the first.
  await k.store.append((await k.lk.focus()).item!, [{ ...unit!, id: "j-late-0", status: "clean", findings: [] }]);
  expect((await root(k)).own).toBe("findings");   // lint's findings stand
});
test("state: one row asked for by name leaves the other rows' judgements standing", async () => {   // derive rule 1
  const k = await item();
  const row = (name: string) => ({ name, tool: "fake", run: ["t"], when: ["src/**"] });
  k.files.set(".loopkit/blueprint.json", JSON.stringify({ checks: [row("unit"), row("lint")] })); k.files.set("src/a.ts", "1");
  k.world.run = { code: 1, stdout: "(fail) x", stderr: "", timedOut: false };
  await k.lk.check();
  k.world.run = { code: 0, stdout: "", stderr: "", timedOut: false }; k.files.set("src/a.ts", "2");
  expect((await runCommand(k.lk, ["run", "unit"])).code).toBe(0);
  const s = await k.lk.state();
  expect(s.iterations[0]!.own).toBe("findings");
  expect(s.findings.map(f => plain(f.text))).toEqual(["“(fail) x”"]);   // lint's, still counted
});
test("trace: starts with whether the item is done and why, shows provenance facts as fields, and lists iterations that speak to no line", async () => {
  const k = await item();
  k.world.note = JSON.stringify({ sessions: [{ id: "s1", tool: "agent-x", model: "m1" }], lines: ["src/a.ts s1::t1 1-5,9"], humans: 0 });
  await k.lk.startIteration("build it");
  await k.lk.addEvidence("commit:abc123");
  k.world.answer = says({ d1: "delivered" });
  await k.lk.modelReview();
  await k.lk.startIteration("tidy up");
  const t = plain(await k.lk.trace());
  expect(t.split("\n")[0]).toMatch(/^Not done: .*(open|not clean)/);
  expect(t).toContain("sessions: “s1” (“agent-x” “m1”)");
  expect(t).toContain("“src/a.ts” “1-5,9”");
  expect(t).toContain("humans: 0");
  expect(t).not.toContain('{"sessions"');
  expect(t.slice(t.indexOf("Other iterations"))).toContain("tidy up");
});
test("state: a model's delivered on a line that needs a person leaves it not yet, waiting on a person, with one Needs you row; a person's delivers it", async () => {   // rule 8
  const k = await item(["one", "two"]);
  await k.lk.changeOutcome({ needs: { d2: "person" } }, "the owner looks at it");
  k.files.set("spec.md", "v1"); await k.lk.addEvidence("spec.md");
  k.world.answer = says({ d1: "delivered", d2: "delivered" });
  await k.lk.modelReview();
  const s = await k.lk.state();
  expect(s.lines.map(l => [l.line.id, l.status, l.waits])).toEqual([["d1", "delivered", undefined], ["d2", "not-yet", "person"]]);
  const row = W.waitsOnPerson("d2", heard("two"));
  expect(row).toContain("loopkit review --person --delivered d2");
  expect(s.needsYou.filter(n => n === plain(row))).toHaveLength(1);   // state() is data: record text in quotes
  // The count equals the list: the status line's facts, the brief and the view.
  expect((await k.lk.status()).needsYou).toBe(s.needsYou.length);
  const brief = await k.lk.brief(), v = JSON.parse(await k.lk.report("json")) as { needsYou: string[] };
  expect(v.needsYou).toEqual(s.needsYou);   // both data: record text in quotes, no mark
  for (const part of row.split("\n")) expect(brief).toContain(inMarkdown(part));   // a second line (quoted text) sits under the first
  await k.person.personReview([], ["d2"]);
  const after = await k.lk.state();
  expect(after.lines.map(l => [l.line.id, l.status, l.waits])).toEqual([["d1", "delivered", undefined], ["d2", "delivered", undefined]]);
  expect(after.needsYou).not.toContain(row);
  expect((await k.lk.status()).needsYou).toBe(after.needsYou.length);
});
