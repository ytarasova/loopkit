// Task 17a: the blueprint comes from the base; decisions stand until a person answers them; findings carry a severity.
import { afterAll, expect, test } from "bun:test";
import { runCommand } from "../../src/core/commands";
import { acceptBlueprint, blueprintChange, blueprintDiffers, blueprintLost, BLUEPRINT_CHANGED, LOST_JUDGES, OVERTURN, wouldRun } from "../../src/core/words";
import { important } from "../../src/core/derive";
import { findingsOf, type Judgement } from "../../src/core/records";
import { AGENT, BLUEPRINT, kit, PERSON, says, unsaid } from "../support/kit";
import { plain } from "../../src/core/said";
import { repoKit } from "../support/repo-kit";
import { removeTempRepos, tempRepo } from "../support/repo";

afterAll(removeTempRepos);
const CONFIG = ".loopkit/blueprint.json";
const FAIL = (...names: string[]) => ({ code: 1, stdout: names.join("\n"), stderr: "", timedOut: false });
const lint = { name: "lint", uses: "check", with: { tool: "fake", run: ["lint"] } };
// A kit whose base holds BLUEPRINT (one check row, tests); the working folder starts the same.
const based = async () => {
  const k = kit();
  k.world.base = new Map([[CONFIG, BLUEPRINT]]);
  k.files.set(CONFIG, BLUEPRINT); k.files.set("src/a.ts", "1");
  await k.lk.newItem("ask", ["one"]);
  return k;
};
const workHash = async (k: ReturnType<typeof kit>) => (await k.artifacts.config("work"))!.hash;
const needs = async (k: ReturnType<typeof kit>) => plain((await k.lk.state()).needsYou.join("\n"));

// Each judgement by its module, and "observe" for feedback from a working blueprint not accepted (Task 19).
const named = (js: Judgement[]) => js.map(j => j.mode ? `${j.judge.name} (${j.mode})` : j.judge.name);

test("blueprint: a change that drops a failing row from the working blueprint is still judged by it; Needs you shows the change with its hash", async () => {
  const k = await based();
  k.world.run = FAIL("(fail) adds");
  k.files.set(CONFIG, JSON.stringify({ modules: [lint], model: { argv: [] } }));   // tests dropped, lint added
  const js = await k.lk.check();
  expect(js.map(j => [j.judge.name, j.status, j.mode])).toEqual([["tests", "findings", undefined], ["lint", "findings", "observe"]]);   // lint: feedback only
  const hash = await workHash(k);
  expect(await needs(k)).toContain(blueprintDiffers(blueprintChange(["lint"], ["tests"], []), hash));
  expect(await needs(k)).toContain(`loopkit decide blueprint accept:${hash} --why <text>`);
  expect((await k.lk.state()).iterations[0]!.own).toBe("findings");
});

test("blueprint: an agent's decide blueprint leaves it; a person's naming the hash clears it and the working blueprint takes effect; a later edit shows again", async () => {
  const k = await based();
  k.world.run = FAIL("(fail) adds");
  k.files.set(CONFIG, JSON.stringify({ modules: [lint], model: { argv: [] } }));
  const hash = await workHash(k);
  await k.lk.decide("blueprint", acceptBlueprint(hash), "the agent would like it");
  expect(await needs(k)).toContain(`accept:${hash}`);
  expect(named(await k.lk.check())).toEqual(["tests", "lint (observe)"]);
  await expect(k.person.decide("blueprint", `accept:${"0".repeat(8)}`, "a hash no blueprint has")).rejects.toThrow("no blueprint here has the hash 00000000");
  expect(await needs(k)).toContain(`accept:${hash}`);
  await k.person.decide("blueprint", acceptBlueprint(hash), "lint replaces the tests here");
  expect(await needs(k)).not.toContain("working blueprint differs");
  expect(named(await k.lk.check())).toEqual(["lint"]);
  // A later edit is a new hash: it shows again, and the blueprint stays the one accepted last (the Task 17a ruling); the
  // edited lint runs beside it as feedback.
  const ran: string[] = [];
  const run = k.proc.run; k.proc.run = async (argv, o) => (ran.push(argv.join(" ")), run(argv, o));
  k.files.set(CONFIG, JSON.stringify({ modules: [{ ...lint, with: { tool: "fake", run: ["true"] } }], model: { argv: [] } }));
  const next = await workHash(k);
  expect(await needs(k)).toContain(blueprintDiffers(blueprintChange([], [], ["lint"]), next, { item: (await k.lk.focus()).item!, path: "1.k2" }));
  expect([named(await k.lk.check()), ran]).toEqual([["lint", "lint (observe)"], ["lint", "true"]]);   // the accepted lint judges; the edited one gives feedback
  const s = await k.lk.state(), rs = await k.records();
  expect(s.iterations[0]!.judgements.flatMap(id => named([rs.find(r => r.id === id) as Judgement]))).toEqual(["lint"]);   // only the accepted counts
});

test("blueprint: with no base known none is in use and the working one gives feedback only, and doctor says so; with one, doctor names it", async () => {
  const k = kit();
  k.world.base = null;
  k.files.set(CONFIG, BLUEPRINT);
  await k.lk.newItem("ask", ["one"]);
  expect((await runCommand(k.lk, ["doctor"])).text).toContain(`blueprint in use: none: no base is known and none was accepted; the working one (${await workHash(k)}) gives feedback only, until a person accepts it`);
  k.world.base = new Map([[CONFIG, BLUEPRINT]]);
  expect((await runCommand(k.lk, ["doctor"])).text).toContain(`blueprint in use: the base's blueprint ${await workHash(k)}`);
  k.files.set(CONFIG, JSON.stringify({ modules: [lint] }));
  expect((await runCommand(k.lk, ["doctor"])).text).toContain(`; the working one (${await workHash(k)}) differs and is not accepted`);
});

test("blueprint: the old flag clears only on a person's decision about the blueprint, never an agent's", async () => {
  const k = kit();
  k.files.set(CONFIG, BLUEPRINT); k.files.set("src/a.ts", "1");
  await k.lk.newItem("ask", ["one"]);
  await k.lk.check();
  k.files.set(CONFIG, JSON.stringify({ checks: [{ name: "tests", tool: "fake", run: ["true"], when: ["src/**"] }] }));
  expect(await needs(k)).toContain(BLUEPRINT_CHANGED);
  await k.lk.decide("blueprint", "fine", "an agent says so");
  expect(await needs(k)).toContain(BLUEPRINT_CHANGED);
  await k.person.decide("blueprint", "fine", "the owner says so");
  expect(await needs(k)).not.toContain(BLUEPRINT_CHANGED);
});

test("severity: a test failing on base and branch is pre-existing and does not block the close; a new failure is important and blocks; the base run happens once", async () => {
  const k = await based();
  const close = async (title: string) => {
    await k.lk.startIteration(title);
    k.files.set(`${title}.md`, "v1"); await k.lk.addEvidence(`${title}.md`);
    k.world.answer = says({ d1: "delivered" });
    return k.lk.closeIteration("done", "finished");
  };
  k.world.run = FAIL("(fail) old"); k.world.baseRun = FAIL("(fail) old");
  const first = await close("p1");
  expect(first.closed).toBeDefined();
  expect(k.world.baseRuns).toBe(1);
  const checks = (await k.records()).filter((r): r is Judgement => r.kind === "judgement" && r.judge.kind === "check");
  expect(unsaid(checks.map(j => [j.evidence.length, j.findings]))).toEqual([[1, ["(fail) old"]], [1, [{ text: "(fail) old", severity: "pre-existing" }]]]);
  expect((await k.lk.brief())).toContain("pre-existing: `(fail) old`");
  expect((await k.lk.trace())).toContain(", 1 pre-existing");
  k.world.run = FAIL("(fail) old", "(fail) new"); k.files.set("src/a.ts", "2");
  const second = await close("p2");
  expect(second.closed).toBeUndefined();
  expect(second.findings.map(plain)).toContain("tests (not verified): “(fail) new”");
  expect(k.world.baseRuns).toBe(1);   // the base run stands for that base and blueprint
  const r = await runCommand(k.lk, ["check"]);
  expect(r).toMatchObject({ code: 1, text: expect.stringContaining("  pre-existing: “(fail) old”\n  “(fail) new”") });
});

test("severity: the base run is recorded before the row's judgement, on the base tree; it is neither judged nor delivered", async () => {
  const k = await based();
  k.world.run = FAIL("(fail) old", "(fail) new"); k.world.baseRun = FAIL("(fail) old");
  const r = await k.lk.fire({ on: "turn-end" });
  expect(r.judged.map(j => j.judge.name)).toEqual(["tests"]);
  expect(r.deliver).toMatchObject([{ to: "worker", text: "tests: not clean:\n  pre-existing: \"(fail) old\"\n  \"(fail) new\"" }]);
  const rs = await k.records();
  const [base, work] = rs.filter((x): x is Judgement => x.kind === "judgement");
  expect(base!.evidence.map(id => rs.find(e => e.id === id))).toMatchObject([{ kind: "evidence", what: "tree", address: "base:" }]);
  expect(unsaid([base!.findings, work!.findings])).toEqual([["(fail) old"], [{ text: "(fail) old", severity: "pre-existing" }, "(fail) new"]]);
  const s = await k.lk.state();
  expect([s.findings.map(f => plain(f.text)), important(s), s.iterations[0]!.judgements]).toEqual([["pre-existing: “(fail) old”", "“(fail) new”"], 1, [work!.id]]);
  // Three runs with only the old failure: no "three the same" (the base run is no turn; pre-existing alone counts for nothing).
  const o = await based();
  o.world.run = FAIL("(fail) old"); o.world.baseRun = FAIL("(fail) old");
  for (const v of ["2", "3", "4"]) { o.files.set("src/a.ts", v); await o.lk.fire({ on: "turn-end" }); }
  expect([o.world.baseRuns, (await o.lk.state()).offCourse]).toEqual([1, []]);
});

test("severity: a review's nit counts for nothing; old findings read as important", async () => {
  const k = kit();
  await k.lk.newItem("ask", ["one"]);
  k.files.set("spec.md", "v1"); await k.lk.addEvidence("spec.md");
  k.world.answer = JSON.stringify({ lines: [{ id: "d1", says: "delivered" }], extras: [], findings: [{ text: "a typo", severity: "nit" }] });
  const j = await k.lk.modelReview();
  expect(j).toMatchObject({ status: "findings", findings: [{ text: "a typo", severity: "nit" }] });
  expect(k.world.prompts.at(-1)).toContain('"severity": "important | nit | pre-existing"');
  const s = await k.lk.state();
  expect([s.lines[0]!.status, s.iterations[0]!.own, s.findings.map(f => plain(f.text))]).toEqual(["delivered", "clean", ["nit: “a typo”"]]);
  k.files.set("spec.md", "v2"); await k.lk.addEvidence("spec.md");
  k.world.answer = says({ d1: "delivered" }, { findings: ["a real defect"] });   // text alone: important
  await k.lk.modelReview();
  expect((await k.lk.state()).iterations[0]!.own).toBe("findings");
});

test("standing: an agent's decision about approval on a closed iteration still shows; a person's decision about approval removes it", async () => {
  const k = kit();
  await k.lk.newItem("ask", ["one"]);
  const d = await k.lk.decide("approval", "the reviewer agent may approve parts", "speed");
  const other = await k.lk.decide("d1", "email first", "vendor");
  await k.lk.closeIteration("not-used", "dropped");
  expect(await needs(k)).toContain(`decision ${d.id} about approval, for the owner to confirm or overturn: loopkit decide ${d.id} confirm --why <text>\nby “fixture-agent”: “the reviewer agent may approve parts”`);
  expect(await needs(k)).not.toContain(other.id);   // not a standing subject: it left with its iteration
  await k.person.decide("approval", "no: a person approves", "the owner's call");
  expect(await needs(k)).not.toContain(d.id);
});

// Under Decided by agents: each record's id. The status line's need-you count is the Needs you list's length.
const decided = async (k: ReturnType<typeof kit>) => (await k.lk.state()).agents.map(a => a.id);

test("standing: an agent's decision is answered only by a person's decision about it, not by one about the same subject nor any later person record", async () => {
  const k = kit();
  await k.lk.newItem("ask", ["one"]);
  const d = await k.lk.decide("d1", "email first", "vendor");
  k.files.set("spec.md", "v1"); await k.lk.addEvidence("spec.md");
  await k.person.approve((await k.person.outcome()).id);
  await k.person.personReview([], []);
  await k.person.decide("d1", "unrelated", "another matter about the same line");   // the same subject, not a standing one
  await k.person.decide("1", "unrelated", "another matter");
  expect(await decided(k)).toContain(d.id);
  await k.person.decide(d.id, "confirm", "agreed");
  expect(await decided(k)).not.toContain(d.id);
  // The review's case: an agent's decision about 1, then a person's unrelated decision about 1.
  const e = await k.lk.decide("1", "split the work", "size");
  await k.person.decide("1", "unrelated", "another matter");
  expect(await decided(k)).toContain(e.id);
  expect(await needs(k)).not.toContain(e.id);   // it counts: never under Needs you
});

test("promise 3: an agent's withdrawal counts at once, listed under Decided by agents and not under Needs you; a person's overturn restores the charge", async () => {
  const k = kit();
  await k.lk.newItem("ask", ["one"]);
  await k.lk.noteUsage({ tokens: 10, costUsd: 3 });
  const u = (await k.records()).at(-1)!.id;
  await k.lk.noteUsage({ tokens: 0, costUsd: 0, corrects: u, why: "counted twice" });
  const w = (await k.records()).at(-1)!.id;
  let s = await k.lk.state();
  expect([s.numbers.costUsd, await decided(k), s.needsYou.join("\n")]).toEqual([0, [w], expect.not.stringContaining("charge")]);
  expect((await k.lk.brief())).toContain(`## Decided by agents, newest first\n- by \`fixture-agent\`: removes a $3.00 charge; why: \`counted twice\`; 1 Dec 00:00 (1.u2 about 1.u1)\n  loopkit decide 1.u2 ${OVERTURN} --why <text>: overturning it charges $3.00 again`);
  // The count equals the list, on every surface: state, the status line's facts, the brief's screen and the brief.
  const count = async () => [(await k.lk.state()).needsYou.length, (await k.lk.status()).needsYou,
    (await k.lk.screen("brief")).counts.find(c => c.text.includes("need"))!.text, (await k.lk.brief()).split("## Needs the owner\n")[1]!.split("\n\n")[0]!.split("\n").length];
  expect(await count()).toEqual([1, 1, "1 needs you", 1]);
  // The owner overturns it, with the command the list gives: the charge stands again.
  await k.person.decide(w, OVERTURN, "it was not counted twice");
  s = await k.lk.state();
  expect([s.numbers.costUsd, s.withdrawals, await decided(k)]).toEqual([3, [], []]);
  expect(unsaid(s.decisions.map(d => d.what))).toEqual([OVERTURN]);
  // A person's own withdrawal waits on no one and is listed nowhere but Decisions.
  await k.person.noteUsage({ tokens: 10, costUsd: 2 });
  const v = (await k.records()).at(-1)!.id;
  await k.person.noteUsage({ tokens: 0, costUsd: 0, corrects: v, why: "mine, wrong" });
  expect([await decided(k), await needs(k)]).toEqual([[], expect.not.stringContaining("$2.00")]);
});

test("promise 3: an overturn about the charge the withdrawal corrected overturns it too; it never just drops the entry (review M7)", async () => {
  const k = kit();
  await k.lk.newItem("ask", ["one"]);
  await k.lk.noteUsage({ tokens: 10, costUsd: 3 });
  const u = (await k.records()).at(-1)!.id;
  await k.lk.noteUsage({ tokens: 0, costUsd: 0, corrects: u, why: "counted twice" });
  await k.person.decide(u, OVERTURN, "it was not counted twice");
  const s = await k.lk.state();
  expect([s.numbers.costUsd, s.withdrawals, await decided(k)]).toEqual([3, [], []]);
});

test("decide: identity and approval are subjects as blueprint is", async () => {
  const k = kit();
  await k.lk.newItem("ask", ["one"]);
  for (const s of ["blueprint", "identity", "approval"])
    expect(await runCommand(k.lk, ["decide", s, "x", "--why", "y"])).toMatchObject({ code: 0, text: expect.stringContaining(`: ${s}: “x”`) });
});

test("live shape: a branch adding a blueprint runs its modules in observe until a person accepts its hash; then they count", async () => {
  const repo = await tempRepo();
  repo.sh("git update-ref refs/remotes/origin/main HEAD && git symbolic-ref refs/remotes/origin/HEAD refs/remotes/origin/main && git checkout -q -b work");
  repo.write(CONFIG, JSON.stringify({ checks: [{ name: "ok", tool: "exit-code", run: ["sh", "-c", "exit 0"], when: ["**"] }], model: { argv: [] } }));
  repo.sh("git add -A && git commit -q -m blueprint");
  const agent = repoKit(repo.cwd), person = repoKit(repo.cwd, PERSON);
  await agent.newItem("ask", ["one"]);
  // The base has no blueprint: the branch's is feedback, counting for nothing (§8.15). An agent's shell is no person
  // driving loopkit, so its program is listed, not run (Task 19b); in the mod, or at a person's terminal, it runs.
  expect((await agent.check()).map(j => [j.judge.name, j.status, j.mode, findingsOf(j)[0]?.text])).toEqual([["ok", "unchecked", "observe", wouldRun("ok", "sh -c exit 0")]]);
  expect((await repoKit(repo.cwd, AGENT, says({}), true).check()).map(j => [j.judge.name, j.status, j.mode])).toEqual([["ok", "clean", "observe"]]);
  expect((await agent.state()).iterations[0]!.judgements).toEqual([]);
  const hash = repo.sh(`git rev-parse HEAD:${CONFIG}`);
  expect((await agent.state()).needsYou.join("\n")).toContain(`loopkit decide blueprint accept:${hash}`);
  expect((await runCommand(agent, ["doctor"])).text).toContain("blueprint in use: the base's blueprint (none: the base has no blueprint); the working one");
  await person.decide("blueprint", acceptBlueprint(hash), "the owner read it");
  expect(repo.sh(`git rev-parse refs/loopkit-local/blueprint/${hash}`)).toBe(hash);   // kept when the accept is recorded
  expect((await agent.check()).map(j => [j.judge.name, j.status])).toEqual([["ok", "clean"]]);
  expect((await agent.state()).needsYou.join("\n")).not.toContain("working blueprint differs");
});

// Fix round 1 (task-17a-review.md).
test("base run: an unchecked base run stands for its base and blueprint too; nothing is pre-existing and it is not run again", async () => {
  const k = await based();
  k.world.run = FAIL("(fail) old"); k.world.baseRun = { code: 1, stdout: "", stderr: "", timedOut: true };
  for (const v of ["2", "3"]) { k.files.set("src/a.ts", v); await k.lk.fire({ on: "turn-end" }); }
  expect(k.world.baseRuns).toBe(1);
  expect((await k.lk.state()).iterations[0]!.own).toBe("findings");   // the old failure stays important
});

test("base run: an exit-code row's new failure blocks, though the exit code and the last lines are those of the base", async () => {
  const k = kit();
  k.world.connectors.push({ name: "exit-code", kind: "tool", check: async () => ({ ok: true, detail: "fake" }) });
  const types = JSON.stringify({ modules: [{ name: "types", uses: "check", on: ["turn-end", "close"], with: { tool: "exit-code", run: ["tsc"] } }] });
  k.world.base = new Map([[CONFIG, types]]); k.files.set(CONFIG, types);
  await k.lk.newItem("ask", ["one"]);
  const tail = ["e1", "e2", "e3", "e4", "e5"];
  k.world.run = FAIL("a new error in an early file", ...tail); k.world.baseRun = FAIL(...tail);
  const [j] = (await k.lk.fire({ on: "turn-end" })).judged;
  expect(unsaid(j!.findings)).toEqual(["exited 1", ...tail]);   // nothing marked pre-existing
  expect([(await k.lk.state()).iterations[0]!.own, k.world.baseRuns]).toEqual(["findings", 0]);   // no failure to compare: no base run
});

test("blueprint: one blueprint change is one Needs you row; an agent's accept offers the person the command that accepts it", async () => {
  const k = kit();
  k.files.set(CONFIG, BLUEPRINT); k.files.set("src/a.ts", "1");
  await k.lk.newItem("ask", ["one"]);
  await k.lk.check();                                       // judged on BLUEPRINT, with no base known
  k.world.base = new Map();                                 // a base with no blueprint: the blueprint in use moves, and the working one differs
  const hash = await workHash(k), rows = (await k.lk.state()).needsYou.filter(n => n.includes("blueprint"));
  expect(rows).toEqual([blueprintDiffers(blueprintChange(["tests"], [], []), hash)]);
  const d = await k.lk.decide("blueprint", acceptBlueprint(hash), "the agent read it");
  const row = (await k.lk.state()).needsYou.find(n => n.startsWith(`decision ${d.id}`))!;
  expect(row).toContain(`loopkit decide blueprint accept:${hash} --why <text>`);
  expect(row).not.toContain("confirm --why");
});

// The controller's ruling: the blueprint is the last one a person accepted by hash, in any work item; the base's only when
// none was ever accepted.
const A = JSON.stringify({ checks: [{ name: "tests", tool: "fake", run: ["tests"], when: ["src/**"] }], model: { argv: ["model-a"] } });
const B = JSON.stringify({ modules: [lint], model: { argv: ["model-b"] } });
const acceptedA = async () => {
  const k = kit();
  k.world.base = new Map([[CONFIG, BLUEPRINT]]);   // the base's blueprint: tests, run as fake-test
  k.files.set(CONFIG, A); k.files.set("src/a.ts", "1"); k.files.set("spec.md", "v1");
  await k.lk.newItem("ask", ["one"], "first");
  await k.person.decide("blueprint", acceptBlueprint(await workHash(k)), "the owner read A");
  const ran: string[] = [];
  const run = k.proc.run; k.proc.run = async (argv, o) => (ran.push(argv.join(" ")), run(argv, o));
  return { k, ran, a: await workHash(k) };
};

test("ruling: accepted A, working edits to B: judged by A, one Needs you row for B", async () => {
  const { k, ran, a } = await acceptedA();
  k.files.set(CONFIG, B);
  const b = await workHash(k);
  expect(named(await k.lk.check())).toEqual(["tests", "lint (observe)"]);
  expect(ran).toEqual(["tests", "lint"]);   // A's row, A's program judges; B's lint gives feedback; not the base's fake-test
  expect((await k.lk.state()).needsYou.filter(n => n.includes("blueprint"))).toEqual([blueprintDiffers(blueprintChange(["lint"], ["tests"], []), b, { item: "first", path: "1.k1" })]);
  expect(await needs(k)).toContain("; the one in use was accepted in first as 1.k1)");   // where the blueprint in use was accepted
  expect((await runCommand(k.lk, ["doctor"])).text).toContain(`blueprint in use: the blueprint a person accepted last, ${a}, accepted in first as 1.k1; the working one (${b}) differs`);
});

test("ruling: a new work item in the same repo is judged by the last accepted A, its model included", async () => {
  const { k, ran, a } = await acceptedA();
  await k.lk.newItem("another ask", ["one"], "second");
  expect((await k.lk.check()).map(j => j.judge.name)).toEqual(["tests"]);
  expect(ran).toEqual(["tests"]);
  await k.lk.addEvidence("spec.md");
  await k.lk.modelReview();
  expect(k.world.models).toEqual([["model-a"]]);
  expect(await needs(k)).not.toContain(a);   // A is the blueprint here too: nothing to accept
});

test("ruling: nothing ever accepted: the base's blueprint; an accept whose blueprint cannot be read is passed over", async () => {
  const k = await based();
  k.files.set(CONFIG, B);
  let ran = "";
  const run = k.proc.run; k.proc.run = async (argv, o) => (ran = argv.join(" "), run(argv, o));
  expect([named(await k.lk.check()), ran]).toEqual([["tests", "lint (observe)"], "lint"]);   // the base's tests judge; B's lint ran last, as feedback
  await expect(k.person.decide("blueprint", acceptBlueprint("gone"), "a typo")).rejects.toThrow("no blueprint here has the hash gone");   // refused when recorded
  const b = await workHash(k);
  await k.person.decide("blueprint", acceptBlueprint(b), "the owner read B");
  k.files.set(CONFIG, JSON.stringify({ modules: [lint], model: { argv: ["c"] } }));   // the work moves on to C
  k.blobs.delete(b);                                                     // and B's blueprint is gone (pruned, or never fetched here)
  expect(await needs(k)).toContain(blueprintLost(b, LOST_JUDGES.base));   // passed over, never silently, naming what judges instead
  expect([named(await k.lk.check()), ran]).toEqual([["tests", "lint (observe)"], "lint"]);   // the base's tests judge; C's lint gives feedback
});

test("19b round 3: an accepted blueprint that cannot be read, with no base known: Needs you says no blueprint judges", async () => {
  const k = kit();
  k.world.base = null;
  k.files.set(CONFIG, JSON.stringify({ modules: [lint] }));
  await k.lk.newItem("ask", ["one"]);
  const b = await workHash(k);
  await k.person.decide("blueprint", acceptBlueprint(b), "the owner read it");
  k.files.set(CONFIG, BLUEPRINT); k.blobs.delete(b);
  expect((await k.lk.state()).needsYou).toContain(blueprintLost(b, LOST_JUDGES.none));
  expect(blueprintLost(b, LOST_JUDGES.none)).toContain("cannot be read any more, so no blueprint judges;");
});

test("ruling: the planted drop of a failing row is still judged by the accepted A", async () => {
  const { k } = await acceptedA();
  k.world.run = FAIL("(fail) adds");
  k.files.set(CONFIG, JSON.stringify({ modules: [lint], model: { argv: ["model-a"] } }));   // tests dropped
  expect((await k.lk.check()).map(j => [j.judge.name, j.status, j.mode])).toEqual([["tests", "findings", undefined], ["lint", "findings", "observe"]]);
  expect((await k.lk.state()).iterations[0]!.own).toBe("findings");
});

test("blueprint: the model's health is that of the model the blueprint in use names: removing it from the working blueprint changes nothing", async () => {
  const k = kit();
  const at = k.world.connectors.findIndex(c => c.kind === "model");
  k.world.connectors[at] = { name: "cli", kind: "model", check: async m => m?.argv.length ? { ok: true, detail: `runs ${m.argv[0]}` } : { ok: false, detail: "no model configured" } };
  k.world.base = new Map([[CONFIG, JSON.stringify({ model: { argv: ["base-model"] } })]]); k.files.set(CONFIG, JSON.stringify({}));
  k.files.set("spec.md", "v1");
  await k.lk.newItem("ask", ["one"]);
  await k.lk.addEvidence("spec.md");
  expect((await k.lk.modelReview()).status).not.toBe("unchecked");
  expect(k.world.models).toEqual([["base-model"]]);
  expect((await runCommand(k.lk, ["doctor"])).text).toContain("model cli: ok: runs base-model");
});

test("page: a base run is left out of the judgements and the timeline", async () => {
  const k = await based();
  k.world.run = FAIL("(fail) old"); k.world.baseRun = FAIL("(fail) old");
  await k.lk.fire({ on: "turn-end" });
  const v = JSON.parse(await k.lk.report("json")) as { judgements: unknown[]; timeline: { kind: string }[] };
  expect([v.judgements.length, v.timeline.filter(t => t.kind === "judgement").length]).toEqual([1, 1]);
});

// Fix round 3 (task-17a-rereview-1.md).
test("N1: Y judged on the base blueprint; a person accepts A in X: Y shows no 'blueprint changed', before or after its next check", async () => {
  // The re-review's probe (scratchpad rr17a/cross.test.ts), asserting the fix.
  const AX = JSON.stringify({ checks: [{ name: "tests", tool: "fake", run: ["tests-a"], when: ["src/**"] }], model: { argv: [] } });
  const k = kit();
  k.world.base = new Map([[CONFIG, BLUEPRINT]]);
  k.files.set(CONFIG, BLUEPRINT); k.files.set("src/a.ts", "1");
  await k.lk.newItem("ask y", ["one"], "y");
  await k.lk.check();                                   // Y judged on the base blueprint
  const y = await k.lk.focus();
  k.files.set(CONFIG, AX);
  const a = (await k.artifacts.config("work"))!.hash;
  await k.lk.newItem("ask x", ["one"], "x");
  await k.person.decide("blueprint", acceptBlueprint(a), "the owner read A");
  await k.lk.focus(y);
  expect((await k.lk.state()).needsYou).not.toContain(BLUEPRINT_CHANGED);
  await k.lk.check();
  expect((await k.lk.state()).needsYou.filter(n => n.includes("blueprint"))).toEqual([]);
});

test("N3: a work item whose records cannot be read is skipped for the blueprint: the others still judge; doctor and fire say which", async () => {
  const { k } = await acceptedA();
  const each = k.store.each.bind(k.store);
  k.store.each = async (key, pick) => [...await each(key, pick), { item: "broken", why: "no records.jsonl at its tip" }];
  expect((await k.lk.check()).map(j => j.judge.name)).toEqual(["tests"]);   // A still judges
  expect((await k.lk.fire({ on: "turn-end" })).unread).toEqual(["broken: no records.jsonl at its tip"]);
  expect((await runCommand(k.lk, ["doctor"])).text).toContain("work items not read for their acceptances: broken: no records.jsonl at its tip");
});

test("blueprint: a record written under the old subject `floor` still accepts; `decide floor` is read as `decide blueprint`, quietly", async () => {
  const k = await based();
  k.files.set(CONFIG, JSON.stringify({ modules: [lint], model: { argv: [] } }));
  const hash = await workHash(k);
  const item = (await k.store.focus()).item!;
  // A person's decision as an older loopkit wrote it: never rewritten, so about stays `floor`.
  await k.store.append(item, [{ kind: "decision", about: "floor", what: acceptBlueprint(hash), id: "d-old-0", at: "2020-01-01T00:00:00.000Z",
    by: { kind: "person", name: "owner" }, links: [] } as never]);
  expect(await needs(k)).not.toContain("working blueprint differs");
  expect((await k.lk.check()).map(j => j.judge.name)).toEqual(["lint"]);   // the accepted one is in use
  expect(unsaid((await k.lk.state()).decisions.map(d => d.about))).toEqual(["blueprint"]);   // shown under its new name
  // The old word typed as input: recorded as `blueprint`, and it accepts the same.
  k.files.set(CONFIG, JSON.stringify({ modules: [{ ...lint, name: "lint2" }], model: { argv: [] } }));
  const next = await workHash(k);
  const out = await runCommand(k.person, ["decide", "floor", acceptBlueprint(next), "--why", "renamed"]);
  expect(out.text).toContain(": blueprint: “accept:");
  expect(await needs(k)).not.toContain("working blueprint differs");
  expect((await k.lk.check()).map(j => j.judge.name)).toEqual(["lint2"]);
});

test("blueprint: an agent's old-subject decision about `floor` still waits on a person, who answers it under the new subject", async () => {
  const k = await based();
  const item = (await k.store.focus()).item!;
  await k.store.append(item, [{ kind: "decision", about: "floor", what: "drop tests", id: "d-agent-0", at: "2026-12-01T01:00:00.000Z",
    by: { kind: "agent", name: "worker" }, links: [] } as never]);
  expect(await needs(k)).toContain("d-agent-0");
  await k.person.decide("blueprint", "seen", "fine");
  expect(await needs(k)).not.toContain("d-agent-0");
});
