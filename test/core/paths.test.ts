import { expect, test } from "bun:test";
import { runCommand } from "../../src/core/commands";
import { paths, resolve, STORED } from "../../src/core/paths";
import type { LkRecord } from "../../src/core/records";
import { reportPage } from "../../src/adapters/report-page";
import { ansi, render } from "../../src/adapters/terminal";
import { everyState } from "../support/fixture";
import { kit, says, unsaid } from "../support/kit";
import * as W from "../../src/core/words";

/** A graph with a join, an alternative closed not used, evidence, judgements, closes and decisions about each kind. */
async function graph() {
  const k = kit();
  const o = await k.lk.newItem("ask", ["one", "two"]);
  const root = (await k.records()).find(r => r.kind === "iteration")!;
  const a = await k.lk.startIteration("A");                                   // 1.1
  k.files.set("a.md", "v1");
  const ea = await k.lk.addEvidence("a.md");                                   // 1.1.e1
  k.world.answer = says({ d1: "delivered" });
  const ja = await k.lk.modelReview();                                         // 1.1.j1, on 1.1.e1
  const a1 = await k.lk.startIteration("A1", { parents: [a.id] });             // 1.1.1
  const a2 = await k.lk.startIteration("A2", { alternativeTo: a1.id });        // 1.1.2, an alternative
  await k.lk.closeIteration("not-used", "A1 is kept");                         // 1.1.2.c1, and 1.1.2.k1: chose A1
  const b = await k.lk.startIteration("B", { parents: [root.id] });            // 1.2
  const join = await k.lk.startIteration("J", { parents: [a.id, b.id] });      // 1.1.3: under its first parent
  const k1 = await k.lk.decide(ea.id, "replaces an earlier commit", "amended");   // 1.1.e1.k1
  const k2 = await k.lk.decide(k1.id, "confirmed", "seen");                    // 1.1.e1.k1.k1
  const ko = await k.lk.decide(o.id, "the ask is right", "read it");           // o1.k1
  await k.lk.noteUsage({ tokens: 10, costUsd: 1 });                            // 1.u1
  const u = (await k.records()).findLast(r => r.kind === "usage")!;
  const ku = await k.lk.decide(u.id, "withdraw it", "a reload");               // 1.u1.k1
  const kf = await k.lk.decide("blueprint", "the blueprint is right", "checked");      // 1.k1: about no record
  const kl = await k.lk.decide("d2", "tighten d2", "too loose");               // d2.k1: about a done-when line
  const o2 = await k.lk.changeOutcome({ add: ["three"] }, "more");             // o2
  return { k, o, root, a, ea, ja, a1, a2, b, join, k1, k2, ko, u, ku, kf, kl, o2 };
}

test("paths: each record's path, from the root down, numbered in record order", async () => {
  const g = await graph(), records = await g.k.records(), p = paths(records);
  const close = records.find(r => r.kind === "close")!, chose = records.find(r => r.kind === "decision" && unsaid(r.what) === "chose A1")!;
  expect(Object.fromEntries([
    ["o", g.o], ["root", g.root], ["a", g.a], ["ea", g.ea], ["ja", g.ja], ["a1", g.a1], ["a2", g.a2], ["close", close], ["chose", chose],
    ["b", g.b], ["join", g.join], ["k1", g.k1], ["k2", g.k2], ["ko", g.ko], ["u", g.u], ["ku", g.ku], ["kf", g.kf], ["kl", g.kl], ["o2", g.o2],
  ].map(([n, r]) => [n, p.get((r as LkRecord).id)]))).toEqual({
    o: "o1", root: "1", a: "1.1", ea: "1.1.e1", ja: "1.1.j1", a1: "1.1.1", a2: "1.1.2", close: "1.1.2.c1", chose: "1.1.2.k1",
    b: "1.2", join: "1.1.3", k1: "1.1.e1.k1", k2: "1.1.e1.k1.k1", ko: "o1.k1", u: "1.u1", ku: "1.u1.k1", kf: "1.k1", kl: "d2.k1", o2: "o2",
  });
  expect(p.size).toBe(records.length);                                         // every record has one
  expect(new Set(p.values()).size).toBe(records.length);                       // and no two share it
});

test("paths: a record's path never changes when more records are added", async () => {
  const g = await graph(), before = paths(await g.k.records());
  g.k.files.set("b.md", "v1");
  await g.k.lk.focus({ item: (await g.k.lk.focus()).item, iteration: g.a.id });
  await g.k.lk.addEvidence("b.md");                                            // 1.1.e2
  await g.k.lk.startIteration("A3", { parents: [g.a.id] });                    // 1.1.4
  await g.k.lk.decide(g.ea.id, "again", "more");                               // 1.1.e1.k2
  await g.k.lk.noteUsage({ tokens: 1, costUsd: 1 });                           // 1.u2
  const after = paths(await g.k.records());
  for (const [id, path] of before) expect(after.get(id)).toBe(path);
  expect([...after.values()].filter(x => !new Set(before.values()).has(x)).sort()).toEqual(["1.1.4", "1.1.e1.k2", "1.1.e2", "1.u2"]);
});

test("resolve: every prefix of a deep path, and the stored id, name the same record; an unknown path names the nearest prefix", async () => {
  const g = await graph(), records = await g.k.records();
  const deep = "1.1.e1.k1.k1", want = [g.root.id, g.a.id, g.ea.id, g.k1.id, g.k2.id];
  deep.split(".").forEach((_, i) => expect(resolve(records, deep.split(".").slice(0, i + 1).join("."))).toBe(want[i]!));
  for (const r of records) expect(resolve(records, r.id)).toBe(r.id);
  expect(resolve(records, "d2")).toBe("d2");                                   // a done-when line is its own path
  expect(() => resolve(records, "1.1.e9.k1")).toThrow("no 1.1.e9.k1 in this work item; the nearest that exists is 1.1");
  expect(() => resolve(records, "7.2")).toThrow("no 7.2 in this work item; the nearest that exists is none: the root is 1");
  expect(resolve(records, "blueprint")).toBeUndefined();                           // not a path: the caller decides
});

test("commands: every input that takes an id takes a path, and replies in paths", async () => {
  const g = await graph(), lk = g.k.lk;
  const run = async (...argv: string[]) => (await runCommand(lk, argv)).text;
  expect(await run("decide", "1.1.e1.k1", "confirm", "--why", "seen")).toBe("1.1.e1.k1.k2: 1.1.e1.k1: “confirm”");
  expect(await run("iter", "start", "C", "--parent", "1.2")).toBe("1.2.1 “C”");
  expect(await run("iter", "start", "C2", "--alt-of", "1.2.1")).toBe("1.2.2 “C2”");
  expect(await run("iter", "close", "1.2.2", "--not-used", "--why", "C kept")).toBe("1.2.2 closed, not used");
  expect(await run("focus", (await lk.focus()).item!, "1.1")).toContain(" 1.1\noutcome version o2");
  expect(await run("evidence", "add", "a.md", "--iter", "1.2")).toStartWith("1.2.e1: “file” “a.md”");
  expect(await run("decide", "1.1.e9", "x", "--why", "y")).toBe("no 1.1.e9 in this work item; the nearest that exists is 1.1");
  expect(await run("iter", "start", "D", "--parent", "1.9")).toBe("no 1.9 in this work item; the nearest that exists is 1");
  expect(await run("item", "change", "--remove", "d2", "--why", "w", "--decision", "d2.k1")).toContain("version o3");
  const out = [await run("iter", "list"), await run("brief"), await run("trace"), await run("report")].join("\n");
  expect(out).not.toMatch(STORED);
});

test("outputs: no command that prints records shows a stored id, as text, as a screen, drawn, or in the page", async () => {
  const k = await everyState({ page: reportPage });
  const records = await k.records();
  const all = [...paths(records).values()];
  const argvs = [["item", "show"], ["iter", "list"], ["trace"], ["brief"], ["report"], ["report", "--summary"], ["report", "--json"],
    ["report", "--html"], ["doctor"], ["focus"], ["check"], ["review", "--model"], ...all.map(p => ["show", p]), ["show", "d2"],
    ["decide", "1.3.e1", "keep it", "--why", "read"], ["iter", "start", "more", "--parent", "1.3"], ["evidence", "add", "src/audit.ts"],
    ["iter", "close", "--not-used", "--why", "no"], ["iter", "close", "1.2", "--not-used", "--why", "again"], ["decide", "1.9.e1", "x", "--why", "y"],
    ["iter", "close", "1", "--done", "--why", "early"], ["item", "change", "--add", "four", "--why", "more"]];
  const person = [["review", "--person", "--delivered", "d1"], ["item", "approve", "--version", "o2"], ["item", "approve"]];
  const outs: string[] = [];
  for (const [lk, list] of [[k.lk, argvs], [k.person, person]] as const)
    for (const argv of list) {
      const r = await runCommand(lk, argv);
      outs.push(r.text, JSON.stringify(r.screen ?? {}), r.screen ? ansi(render(r.screen, { width: 100, now: Date.now(), page: "file:///r.html" }), true) : "");
    }
  const end = await k.lk.turnEnd();
  outs.push(JSON.stringify(end), JSON.stringify(await k.lk.status()), k.world.written.get(".loopkit/report.html")!);
  expect(outs.join("\n")).toContain("1.3.e1");                        // the paths are there
  expect(outs.join("\n").match(STORED) ?? []).toEqual([]);
});

test("show: a join is a part of every parent, by its one path; walking down from either parent reaches it", async () => {
  const g = await graph();
  const parts = async (p: string) => (await runCommand(g.k.lk, ["show", p])).screen!.blocks.find(b => b.title === W.SHOW.parts)!.rows.map(r => r.cols![0]);
  expect(await parts("1.1")).toContain("1.1.3");                       // under its first parent, where it is numbered
  expect(await parts("1.2")).toContain("1.1.3");                       // and under its other parent, by the same path
  const shown = (await runCommand(g.k.lk, ["show", "1.1.3"])).text;
  expect(shown).toContain(`${W.SHOW.under} 1.1, 1.2`);
});

test("decisions: what one is about is said only where its path does not say it, in Needs you, Decided by agents, the brief and the report", async () => {
  const g = await graph(), brief = (await runCommand(g.k.lk, ["brief"])).text, report = (await runCommand(g.k.lk, ["report"])).text;
  expect(brief).toContain("decision 1.k1 about blueprint, for the owner");   // a standing subject: Needs you
  for (const text of [brief, report]) {
    expect(text).toMatch(/\(1\.1\.e1\.k1\)\n  (- )?loopkit decide 1\.1\.e1\.k1 overturn --why <text>/);   // Decided by agents: no "about 1.1.e1"; the command on its own line
    expect(text).toContain("- by `fixture-agent`: `replaces an earlier commit`; why: `amended`; ");
    expect(text).toContain("- 1.k1 about blueprint: `the blueprint is right`; why: `checked` (by `fixture-agent`)");
    expect(text).not.toMatch(/1\.1\.e1\.k1 about 1\.1\.e1|by fixture-agent about 1\.1\.e1\b/);
  }
  expect(W.BLUEPRINT_CHANGED).toContain("loopkit decide blueprint <what> --why <text>");   // Needs you names the command, as every row does
});

test("commands: output that names a record is never shown with its stored id; output that names none still goes out", async () => {
  const g = await graph();
  const broken = { ...g.k.lk, shown: () => Promise.reject(new Error("store unreadable")) } as typeof g.k.lk;
  await expect(runCommand(broken, ["iter", "list"])).rejects.toThrow("store unreadable");
  expect((await runCommand(broken, ["doctor"])).code).toBe(0);
});
