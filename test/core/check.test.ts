import { expect, test } from "bun:test";
import { runCommand } from "../../src/core/commands";
import { matches, parseConfig } from "../../src/core/judge";
import { BLUEPRINT, kit, PASS, unsaid } from "../support/kit";
import { plain } from "../../src/core/said";

const src = (k: ReturnType<typeof kit>) => { k.files.set(".loopkit/blueprint.json", BLUEPRINT); k.files.set("src/a.ts", "1"); };
const FAIL = { code: 1, stdout: "(fail) adds two numbers", stderr: "", timedOut: false };
// What a turn end delivers to the worker, as one text; undefined when nothing.
const sent = (r: { deliver?: { to: string; text: string }[] }) => r.deliver?.filter(d => d.to === "worker").map(d => d.text).join("\n") || undefined;

test("turnEnd: a failing test delivers its findings to the worker; once fixed, clean again to the worker and the orchestrator", async () => {   // P1
  const k = kit(); src(k);
  await k.lk.newItem("ask", ["one"]);
  k.world.run = FAIL;
  expect(sent(await k.lk.turnEnd())).toContain("adds two numbers");
  k.world.run = PASS; k.files.set("src/a.ts", "fixed");
  expect((await k.lk.turnEnd()).deliver).toMatchObject([{ to: "worker", text: "tests: clean again" }, { to: "orchestrator", text: "1 “ask”: tests clean again", iteration: "1" }]);
  const checks = (await k.records()).filter(r => r.kind === "judgement");
  expect(checks.map(j => j.status)).toEqual(["findings", "clean"]);
});
test("turnEnd: the same findings on a moved working state are delivered once: the previous judgement is the memory", async () => {
  const k = kit(); src(k);
  await k.lk.newItem("ask", ["one"]);
  k.world.run = FAIL;
  const delivered = [];
  for (const v of ["2", "3", "4"]) { k.files.set("src/a.ts", v); delivered.push(sent(await k.lk.turnEnd()) !== undefined); }
  expect(delivered).toEqual([true, false, false]);
  expect((await k.records()).filter(r => r.kind === "judgement")).toHaveLength(3);   // each moved state is judged
  k.world.run = { ...FAIL, stdout: "(fail) subtracts" }; k.files.set("src/a.ts", "5");
  expect(sent(await k.lk.turnEnd())).toContain("subtracts");   // findings that differ go again
});
test("turnEnd: on an unchanged working state the check is not run again and nothing is written", async () => {
  const k = kit(); src(k);
  await k.lk.newItem("ask", ["one"]);
  k.world.run = FAIL;
  let runs = 0;
  const run = k.proc.run;
  k.proc.run = async (argv, opts) => (runs++, run(argv, opts));
  expect(sent(await k.lk.turnEnd())).toContain("adds two numbers");
  const before = (await k.records()).length;
  const again = await k.lk.turnEnd();
  expect(sent(again)).toBeUndefined();
  expect(again.status).toMatchObject({ delivered: 0, total: 1, check: { status: "findings" } });
  expect(runs).toBe(1);
  expect((await k.records()).length).toBe(before);
});
test("turnEnd: the status counts delivered lines and verifies the focused work; none focused gives an empty status", async () => {
  const k = kit(); src(k);
  expect(await k.lk.turnEnd()).toEqual({});
  await k.lk.newItem("ask", ["one", "two"]);
  k.world.run = FAIL;
  expect((await k.lk.turnEnd()).status).toMatchObject({ delivered: 0, total: 2, check: { status: "findings" } });
  k.world.run = PASS; k.files.set("src/a.ts", "fixed");
  expect((await k.lk.turnEnd()).status).toMatchObject({ delivered: 0, total: 2, check: { status: "clean" } });
});
test("turnEnd: on an unchanged working state a changed blueprint runs the check again", async () => {
  const k = kit(); src(k);
  await k.lk.newItem("ask", ["one"]);
  let runs = 0;
  const run = k.proc.run;
  k.proc.run = async (argv, opts) => (runs++, run(argv, opts));
  await k.lk.turnEnd();
  const config = k.artifacts.config;
  k.artifacts.config = async from => ({ ...(await config(from))!, hash: "another blueprint" });   // merged to the base too; the tree hash is unchanged
  await k.lk.turnEnd();
  expect(runs).toBe(2);
});
test("turnEnd: on an unchanged working state an unchecked row runs again every turn", async () => {
  const k = kit(); src(k);
  await k.lk.newItem("ask", ["one"]);
  k.world.run = { code: 1, stdout: "", stderr: "", timedOut: true };
  let runs = 0;
  const run = k.proc.run;
  k.proc.run = async (argv, opts) => (runs++, run(argv, opts));
  await k.lk.turnEnd(); await k.lk.turnEnd();
  expect(runs).toBe(2);
  expect((await k.records()).filter(r => r.kind === "judgement").map(j => j.status)).toEqual(["unchecked", "unchecked"]);
});
test("check: a judgement on unpinned changes says so", async () => {                          // P5
  const k = kit(); src(k);
  await k.lk.newItem("ask", ["one"]);
  k.world.unpinned = "uncommitted changes";
  expect(unsaid((await k.lk.check())[0]!.unpinned)).toBe("uncommitted changes");
  k.world.unpinned = undefined; k.files.set("src/a.ts", "committed");
  expect((await k.lk.check())[0]!.unpinned).toBeUndefined();
});
test("check: a check names the whole working state as its evidence and delivers no line", async () => {   // P16 groundwork
  const k = kit(); src(k);
  await k.lk.newItem("ask", ["one"]);
  const [j] = await k.lk.check();
  const e = (await k.records()).find(r => r.id === j!.evidence[0])!;
  expect(e).toMatchObject({ kind: "evidence", what: "tree", address: "tree:" });
  expect(j!.lines).toEqual([]);
  expect(j!.blueprint).toBeDefined();
  expect(unsaid(j!.by)).toEqual({ kind: "loopkit", name: "loopkit" });
  expect(j!.judge).toEqual({ kind: "check", name: "tests" });
});
test("check: a tool that is not installed, times out, or has no reader is unchecked with the reason", async () => {   // Review Focus
  const k = kit(); src(k);
  await k.lk.newItem("ask", ["one"]);
  k.world.run = { code: 127, stdout: "", stderr: "fake-test: not found", timedOut: false };
  expect((await k.lk.check())[0]).toMatchObject({ status: "unchecked", findings: [expect.stringContaining("not found")] });
  k.world.run = { code: 1, stdout: "", stderr: "", timedOut: true };
  expect((await k.lk.check())[0]).toMatchObject({ status: "unchecked", findings: [expect.stringContaining("timed out")] });
  k.files.set(".loopkit/blueprint.json", BLUEPRINT.replace('"fake"', '"nope"'));
  k.world.run = PASS;
  expect((await k.lk.check())[0]).toMatchObject({ status: "unchecked", findings: [expect.stringContaining("nope")] });
});
test("check: a missing or unhealthy connector the check needs makes it unchecked with the reason", async () => {
  const k = kit(); src(k);
  await k.lk.newItem("ask", ["one"]);
  k.world.connectors.splice(k.world.connectors.findIndex(c => c.kind === "tool"), 1);
  expect((await k.lk.check())[0]).toMatchObject({ status: "unchecked", findings: [expect.stringContaining("no tool named")] });
  k.world.connectors.push({ name: "fake", kind: "tool", check: async () => ({ ok: false, detail: "not installed" }) });
  expect((await k.lk.check())[0]).toMatchObject({ status: "unchecked", findings: [expect.stringContaining("not installed")] });
});
test("check: a row whose when matches no changed path does not run", async () => {
  const k = kit();
  k.files.set(".loopkit/blueprint.json", BLUEPRINT); k.files.set("docs/a.md", "1");
  await k.lk.newItem("ask", ["one"]);
  expect(await k.lk.check()).toEqual([]);
});
test("check: no config means no checks", async () => {
  const k = kit(); k.files.set("src/a.ts", "1");
  await k.lk.newItem("ask", ["one"]);
  const before = (await k.records()).length;
  expect(await k.lk.check()).toEqual([]);
  expect((await k.records()).length).toBe(before);
});
test("check: a second run on the same state reuses the evidence record", async () => {
  const k = kit(); src(k);
  await k.lk.newItem("ask", ["one"]);
  await k.lk.check();
  await k.lk.check();
  expect((await k.records()).filter(r => r.kind === "evidence").length).toBe(1);
});
test("config: parseConfig reads the rows and the model argv; null gives no checks and no model", () => {
  expect(parseConfig(BLUEPRINT).checks.length).toBe(1);
  expect(parseConfig(BLUEPRINT).model.argv).toEqual([]);
  expect(parseConfig(BLUEPRINT).unreadable).toBeUndefined();
  expect(parseConfig(null)).toEqual({ checks: [], model: { argv: [] } });
  expect(parseConfig(JSON.stringify({ checks: [{ name: "x", tool: "t", run: ["x"], when: [], timeoutMs: 5 }] })).checks[0]!.timeoutMs).toBe(5);
});
test("config: empty, unparseable or malformed text gives no checks and the reason", () => {
  for (const text of ["", "  ", "{", "[]", JSON.stringify({ checks: [], model: { argv: "claude" } })]) {
    const c = parseConfig(text);
    expect(c.checks).toEqual([]);
    expect(c.unreadable).toBeTruthy();
  }
  // A malformed row is refused alone (fable-spec §7); it no longer voids the whole blueprint.
  const c = parseConfig(JSON.stringify({ checks: [{ name: "x", tool: "t", run: [], when: [] }] }));
  expect(c).toMatchObject({ checks: [], refused: [{ name: "x" }] });
  expect(c.unreadable).toBeUndefined();
});
test("check: a blueprint with one malformed row runs the others; the bad one is one unchecked judgement naming it", async () => {
  const k = kit(); src(k);
  const good = { name: "tests", tool: "fake", run: ["t"], when: ["src/**"] };
  k.files.set(".loopkit/blueprint.json", JSON.stringify({ checks: [good, { name: "lint", tool: "fake", run: [], when: ["src/**"] }],
    modules: [{ name: "odd", uses: "check", on: "close" }] }));
  await k.lk.newItem("ask", ["one"]);
  const js = await k.lk.check();
  expect(js.map(j => [j.judge.name, j.status])).toEqual([["tests", "clean"], ["lint", "unchecked"], ["odd", "unchecked"]]);
  expect(unsaid(js[1]!.findings)).toEqual(["lint needs name, tool, a non-empty run, when, and a positive timeoutMs if any"]);
  expect(unsaid(js[2]!.findings)).toEqual(["odd: on is a list of triggers, each a name or { on: <name> }"]);
  const before = (await k.records()).length;
  expect((await k.lk.check()).map(j => j.status)).toEqual(["clean", "unchecked", "unchecked"]);   // all stand: nothing new
  expect((await k.records()).length).toBe(before);
  expect((await k.lk.state()).iterations[0]!.own).toBe("unchecked");
});
test("check: an unreadable config is one unchecked judgement, never no checks", async () => {
  const k = kit(); src(k);
  await k.lk.newItem("ask", ["one"]);
  for (const text of ["", "{"]) {
    k.files.set(".loopkit/blueprint.json", text);
    const js = await k.lk.check();
    expect(js).toHaveLength(1);
    expect(js[0]).toMatchObject({ status: "unchecked", findings: [expect.stringMatching(/^config unreadable: /)] });
  }
  expect((await runCommand(k.lk, ["check"])).code).toBe(2);
});
const vcsDown = (k: ReturnType<typeof kit>, missing = false) => {
  const i = k.world.connectors.findIndex(c => c.kind === "vcs");
  if (missing) k.world.connectors.splice(i, 1);
  else k.world.connectors.splice(i, 1, { name: "git", kind: "vcs", check: async () => ({ ok: false, detail: "not in a work tree" }) });
};
test("check: no work item focused writes nothing and gives no judgement", async () => {
  const k = kit(); src(k);
  expect(await k.lk.check()).toEqual([]);
  expect(await k.lk.turnEnd()).toEqual({});
  expect((await runCommand(k.lk, ["check"])).code).toBe(0);
  expect(await k.store.items()).toEqual([]);
});
test("check: an unmet vcs need is unchecked with the reason before any artifact is read, from turnEnd too", async () => {
  const k = kit(); src(k);
  await k.lk.newItem("ask", ["one"]);
  vcsDown(k);
  let read = 0;
  for (const m of ["config", "changed", "whole"] as const) { const f = k.artifacts[m]; k.artifacts[m] = (async (a: never) => { read++; return f(a); }) as never; }
  expect(sent(await k.lk.turnEnd())).toContain("cannot check: not in a work tree");
  expect(read).toBe(0);
});
test("check: with vcs missing or unhealthy, even with no config, one unchecked judgement stands; the same reason is not written again", async () => {
  for (const missing of [true, false]) {
    const k = kit(); k.files.set("src/a.ts", "1");   // no config
    await k.lk.newItem("ask", ["one"]);
    vcsDown(k, missing);
    const reason = missing ? "cannot check: no vcs is set up" : "cannot check: not in a work tree";
    const [first] = await k.lk.check();
    expect(first).toMatchObject({ status: "unchecked", findings: [reason] });
    expect((await k.lk.check())[0]!.id).toBe(first!.id);
    expect((await runCommand(k.lk, ["check"])).code).toBe(2);
    expect(sent(await k.lk.turnEnd())).toBeUndefined();   // sent when it was first written; it stands, so not again
    expect((await k.records()).filter(r => r.kind === "judgement")).toHaveLength(1);
  }
});
test("check: a changed reason, or one after other check judgements, is written anew", async () => {
  const k = kit(); src(k);
  await k.lk.newItem("ask", ["one"]);
  vcsDown(k);
  await k.lk.check();
  vcsDown(k, true);
  await k.lk.check();
  k.world.connectors.push({ name: "git", kind: "vcs", check: async () => ({ ok: true, detail: "" }) });
  await k.lk.check();
  vcsDown(k, true);
  await k.lk.check();
  expect((await k.records()).filter(r => r.kind === "judgement").map(j => j.kind === "judgement" && j.judge.name))
    .toEqual(["blueprint", "blueprint", "tests", "blueprint"]);
});
test("check: with vcs healthy and no config, nothing is written", async () => {
  const k = kit(); k.files.set("src/a.ts", "1");
  await k.lk.newItem("ask", ["one"]);
  const before = (await k.records()).length;
  expect(await k.lk.check()).toEqual([]);
  expect(await k.lk.turnEnd()).toEqual({ ran: false, status: expect.objectContaining({ delivered: 0, total: 1 }) });
  expect((await k.records()).length).toBe(before);
});
test("turnEnd: reads the store no more than the check it runs", async () => {
  const k = kit(); src(k);
  await k.lk.newItem("ask", ["one"]);
  await k.lk.check();
  const read = k.store.read;
  let n = 0;
  k.store.read = item => (n++, read(item));
  await k.lk.check();
  const byCheck = n;
  n = 0;
  await k.lk.turnEnd();
  expect(n).toBe(byCheck);
});
test("check: each connector is checked once per run, however many rows", async () => {
  const k = kit(); src(k);
  k.files.set(".loopkit/blueprint.json", JSON.stringify({ checks: [1, 2, 3].map(i => ({ name: `t${i}`, tool: "fake", run: ["x"], when: ["src/**"] })) }));
  await k.lk.newItem("ask", ["one"]);
  let n = 0;
  k.world.connectors.splice(k.world.connectors.findIndex(c => c.kind === "tool"), 1,
    { name: "fake", kind: "tool", check: async () => (n++, { ok: true, detail: "" }) });
  expect(await k.lk.check()).toHaveLength(3);
  expect(n).toBe(1);
});
test("check: findings are capped at 50 lines plus how many more, each line cut at 300 characters", async () => {
  const k = kit(); src(k);
  await k.lk.newItem("ask", ["one"]);
  k.world.run = { code: 1, stdout: Array.from({ length: 60 }, (_, i) => `${i} ${"x".repeat(400)}`).join("\n"), stderr: "", timedOut: false };
  const delivered = sent(await k.lk.turnEnd());   // the first judgement of the row: delivered, capped
  const [j] = await k.lk.check();                 // the same state: the judgement stands
  expect(j!.findings).toHaveLength(51);
  expect(unsaid(j!.findings.at(-1))).toBe("and 10 more");
  expect((unsaid(j!.findings)[0] as string).length).toBe(303);
  expect((await k.records()).find(r => r.id === j!.id)).toMatchObject({ findings: j!.findings });
  expect(delivered!.split("\n").length).toBeLessThan(60);
});
test("check: a row's timeoutMs is the run's limit", async () => {
  const k = kit(); src(k);
  k.files.set(".loopkit/blueprint.json", JSON.stringify({ checks: [{ name: "tests", tool: "fake", run: ["x"], when: ["src/**"], timeoutMs: 5 }] }));
  await k.lk.newItem("ask", ["one"]);
  let limit: number | undefined;
  k.proc.run = async (_argv, opts) => { limit = opts?.timeoutMs; return { code: 1, stdout: "", stderr: "", timedOut: true }; };
  expect(unsaid((await k.lk.check())[0]!.findings)).toEqual(["tests: timed out after 5 ms"]);
  expect(limit).toBe(5);
});
test("check: the judgement keeps the kind of actor who started the run", async () => {
  const k = kit(); src(k);
  await k.lk.newItem("ask", ["one"]);
  expect((await k.lk.check())[0]!.startedBy).toBe("agent");
  k.files.set("src/a.ts", "2");
  expect((await k.person.check())[0]!.startedBy).toBe("person");
});
test("config: when patterns: ** is any path, * any run without a slash", () => {
  expect(matches("src/**", "src/a/b.ts")).toBe(true);
  expect(matches("src/*", "src/a.ts")).toBe(true);
  expect(matches("src/*", "src/a/b.ts")).toBe(false);
  expect(matches("package.json", "package.json")).toBe(true);
  expect(matches("package.json", "packageXjson")).toBe(false);
  expect(matches("src/**", "docs/src/a.ts")).toBe(false);
});
test("cli: check exits 0 clean, 1 findings, 2 unchecked", async () => {
  const k = kit(); src(k);
  await k.lk.newItem("ask", ["one"]);
  const codes = [];
  for (const run of [PASS, FAIL, { code: 1, stdout: "", stderr: "", timedOut: true }]) {
    k.world.run = run; k.files.set("src/a.ts", String(codes.length));
    codes.push((await runCommand(k.lk, ["check"])).code);
  }
  expect(codes).toEqual([0, 1, 2]);
});
test("cli: findings outrank unchecked: two rows, one in findings and one unchecked, exit 1", async () => {
  const k = kit(); src(k);
  const row = (name: string, tool: string) => ({ name, tool, run: ["x"], when: ["src/**"] });
  k.files.set(".loopkit/blueprint.json", JSON.stringify({ checks: [row("a", "fake"), row("b", "nope")] }));
  await k.lk.newItem("ask", ["one"]);
  k.world.run = FAIL;
  expect((await runCommand(k.lk, ["check"])).code).toBe(1);
  k.world.run = PASS; k.files.set("src/a.ts", "fixed");
  expect((await runCommand(k.lk, ["check"])).code).toBe(2);
});
test("noteUsage: a turn's cost adds to the work item's numbers; none focused throws", async () => {
  const k = kit();
  await expect(k.lk.noteUsage({ tokens: 10, costUsd: 0.5 })).rejects.toThrow("no work item");
  await k.lk.newItem("ask", ["one"]);
  const before = (await k.records()).length;
  await k.lk.noteUsage({ tokens: 0, costUsd: 0 });
  expect((await k.records()).length).toBe(before);   // a turn that used nothing adds no record
  await k.lk.noteUsage({ tokens: 7, costUsd: 0 });   // no cost known: the tokens are still kept
  expect((await k.records()).at(-1)).toMatchObject({ kind: "usage", tokens: 7, costUsd: 0 });
  await k.lk.noteUsage({ tokens: 10, costUsd: 0.5 });
  expect((await k.records()).at(-1)).toMatchObject({ kind: "usage", tokens: 10, costUsd: 0.5 });
  expect((await k.lk.state()).numbers.costUsd).toBe(0.5);
});
test("usage: a withdrawal takes a cost back and is shown with who, why and when", async () => {
  const k = kit();
  await k.lk.newItem("ask", ["one"]);
  await k.lk.noteUsage({ tokens: 10, costUsd: 2 });
  await k.lk.noteUsage({ tokens: 20, costUsd: 1302.32 });
  const bad = (await k.records()).at(-1)!;
  expect((await k.lk.state()).numbers.costUsd).toBeCloseTo(1304.32);
  await expect(k.lk.noteUsage({ tokens: 0, costUsd: 0, corrects: bad.id })).rejects.toThrow("needs a why");
  await k.lk.noteUsage({ tokens: 0, costUsd: 0, corrects: bad.id, why: "charged the session's earlier spend" });   // recorded though it used nothing
  const w = (await k.records()).at(-1)!;
  const s = await k.lk.state();
  expect(s.numbers.costUsd).toBeCloseTo(2);
  expect(unsaid(s.withdrawals)).toEqual([{ id: w.id, corrects: bad.id, usd: 1302.32, by: "fixture-agent", byKind: "agent", why: "charged the session's earlier spend", at: w.at }]);
  expect(s.needsYou.join("\n")).not.toContain("A turn was charged");
  // An agent took it back: it counts at once and is listed under Decided by agents, with the command that overturns it.
  const decided = "by `fixture-agent`: removes a $1,302.32 charge; why: `charged the session's earlier spend`; 1 Dec 00:00 (1.u3 about 1.u2)\n  - loopkit decide 1.u3 overturn --why <text>: overturning it charges $1,302.32 again";
  let md = await k.lk.report("md");
  expect(md.slice(md.indexOf("## Decided by agents"), md.indexOf("## Off course"))).toContain(decided);
  expect(md.slice(md.indexOf("## Decisions"), md.indexOf("## Numbers"))).toContain("(none)");   // shown once
  expect(md).toEndWith("- Cost: $2.00, model cost recorded, not counting $1,302.32 taken back by an agent");   // the removed charge is listed above
  expect(md).not.toContain("withdrawn");
  expect(await k.lk.report("summary")).toEndWith("- Cost: $2.00, model cost recorded, not counting $1,302.32 taken back by an agent");
  expect(JSON.parse(await k.lk.report("json")).withdrawals).toEqual(s.withdrawals.map(x => ({ ...x, id: "1.u3", corrects: "1.u2" })));   // the view the page is drawn from, in paths
  expect(await k.lk.brief()).toContain(`- ${decided.replace("\n  - ", "\n  ")}`);   // the brief indents the command without a dash
  // A person confirms it: it is a decision like any other, under Decisions in the report; no longer recent in the brief.
  await k.person.decide(w.id, "confirm", "read it");
  const line = "Removed a $1,302.32 charge: `charged the session's earlier spend` — by `fixture-agent`, 1 Dec 00:00";
  expect(await k.lk.brief()).not.toContain("$1,302.32");
  md = await k.lk.report("md");
  expect(md.slice(md.indexOf("## Decisions"), md.indexOf("## Numbers"))).toContain(line);
  expect((await k.lk.state()).numbers.costUsd).toBeCloseTo(2);
});
test("usage: a withdrawal as recorded before `why` takes the why of a decision about the record", async () => {
  const k = kit();
  await k.lk.newItem("ask", ["one"]);
  await k.lk.noteUsage({ tokens: 20, costUsd: 30 });
  const bad = (await k.records()).at(-1)!;
  const item = (await k.store.focus()).item!;
  // As the record of the first correction is stored: a baselineUsd no code reads now, and no why.
  await k.store.append(item, [{ kind: "usage", item, tokens: 0, costUsd: 0, baselineUsd: 30, corrects: bad.id, id: "u-old-0", at: "2026-12-01T01:00:00.000Z", by: { kind: "agent", name: "other", session: "s2" }, links: [] } as never]);
  expect((await k.lk.state()).numbers.costUsd).toBe(30);   // no why yet: ignored
  expect((await k.lk.state()).offCourse.map(o => plain(o.text))).toContain(`usage u-old-0 by “other” corrects ${bad.id}, which has no why: ignored`);
  await k.lk.decide(bad.id, "withdrawn by a correcting usage record", "charged twice");
  const s = await k.lk.state();
  expect(s.numbers.costUsd).toBe(0);
  expect(s.withdrawals).toMatchObject([{ id: "u-old-0", usd: 30, by: "other", why: "charged twice" }]);
  expect(s.offCourse.map(o => o.text).join("\n")).not.toContain("u-old-0");
});
test("usage: a corrects that names no usage record of the item, or one withdrawn already, is ignored and shown off course", async () => {
  const k = kit();
  const o = await k.lk.newItem("ask", ["one"]);
  await k.lk.noteUsage({ tokens: 10, costUsd: 5 });
  const good = (await k.records()).at(-1)!;
  const item = (await k.store.focus()).item!;
  await k.store.append(item, [{ kind: "usage", item: "another", tokens: 1, costUsd: 7, id: "u-far-0", at: "2026-12-01T01:00:00.000Z", by: { kind: "agent", name: "other" }, links: [] } as never]);
  for (const corrects of ["u-nowhere-0", o.id, "u-far-0"]) await k.lk.noteUsage({ tokens: 0, costUsd: 0, corrects, why: "erase it" });
  let s = await k.lk.state();
  expect(s.numbers.costUsd).toBe(12);
  expect(s.withdrawals).toEqual([]);
  for (const id of ["u-nowhere-0", o.id, "u-far-0"])
    expect(s.offCourse.map(x => x.text).filter(t => t.includes(`corrects ${id}, which names no usage record of this item: ignored`)).length).toBe(1);
  expect(await k.lk.report("md")).toContain("corrects u-nowhere-0, which names no usage record of this item: ignored");
  await k.lk.noteUsage({ tokens: 0, costUsd: 0, corrects: good.id, why: "first" });
  await k.lk.noteUsage({ tokens: 0, costUsd: 0, corrects: good.id, why: "second" });
  s = await k.lk.state();
  expect(s.numbers.costUsd).toBe(7);
  expect(unsaid(s.withdrawals.map(w => w.why))).toEqual(["first"]);
  expect(s.offCourse[0]!.text).toContain(`corrects ${good.id}, which is already withdrawn: ignored`);
});
test("usage: one turn over the bound is counted and shown under Needs you; the blueprint config can set the bound", async () => {
  const k = kit();
  await k.lk.newItem("ask", ["one"]);
  await k.lk.noteUsage({ tokens: 10, costUsd: 24 });
  expect((await k.lk.state()).needsYou.join("\n")).not.toContain("A turn was charged");
  await k.lk.noteUsage({ tokens: 10, costUsd: 30 });
  const s = await k.lk.state();
  expect(s.numbers.costUsd).toBe(54);
  expect(s.needsYou).toContain("A turn was charged $30.00 — more than the $25.00 limit; check it");
  k.files.set(".loopkit/blueprint.json", JSON.stringify({ checks: [], turnCostBoundUsd: 50 }));
  expect((await k.lk.state()).needsYou.join("\n")).not.toContain("A turn was charged");
  expect(parseConfig(JSON.stringify({ turnCostBoundUsd: -1 })).unreadable).toBe("turnCostBoundUsd is not a positive number");
});
