// The ubiquitous language: "floor" is gone from everything a person reads; only the aliases that read old records keep it.
import { expect, test } from "bun:test";
import { readFileSync } from "node:fs";
import { runCommand } from "../../src/core/commands";
import { rowName, STANDING, subjectOf, blueprintOf } from "../../src/core/records";
import * as words from "../../src/core/words";
import { BLUEPRINT, kit } from "../support/kit";

const floor = /\bfloor\b/i, row = /\brows?\b/i;   // "row" is internal; a person reads "module"
// Source text without comments and without Math.floor: what is left is strings and code.
const strings = (file: string) => readFileSync(file, "utf8").replace(/\/\*[\s\S]*?\*\//g, "").replace(/^\s*\/\/.*$/gm, "").replace(/Math\.floor/g, "");

test("words: no user-facing string in words.ts, the README or the CLI help says floor", () => {
  expect(strings("src/core/words.ts")).not.toMatch(floor);
  expect(strings("src/core/commands.ts")).not.toMatch(floor);
  expect(readFileSync("README.md", "utf8")).not.toMatch(floor);
  for (const v of Object.values(words)) if (typeof v === "string") expect(v).not.toMatch(floor);
});

test("words: CLI output says blueprint, never floor: doctor, brief, a decision, a refused accept", async () => {
  const k = kit();
  k.files.set(".loopkit/blueprint.json", BLUEPRINT); k.files.set("src/a.ts", "1");
  await k.lk.newItem("ask", ["one"]);
  await k.lk.check();
  const out = [
    (await runCommand(k.lk, ["doctor"])).text, (await runCommand(k.lk, ["brief"])).text, (await runCommand(k.lk, ["--help"])).text,
    (await runCommand(k.lk, ["decide", "floor", "note", "--why", "x"])).text, (await runCommand(k.lk, ["report"])).text,
    (await runCommand(k.lk, ["report", "--summary"])).text, JSON.stringify(await k.lk.state()),
  ];
  for (const t of out) expect(t).not.toMatch(floor);
  expect(out[0]).toContain("blueprint in use:");
  k.files.set(".loopkit/blueprint.json", '{"verification":[]}');
  for (const row of (await k.lk.state()).needsYou) expect(row).not.toMatch(floor);
});

test("words: the terms say what each is: a check is the tool-decided kind; verification covers checks, reviews and proofs", () => {
  const t = words.TERMS;
  expect(Object.keys(t)).toEqual(["blueprint", "required verification", "verification", "check", "model review", "person review"]);
  expect(t.check).toMatch(/tool decides/);
  expect(t.check).toMatch(/review is never a check/);
  for (const w of ["checks", "model reviews", "person reviews", "proofs"]) expect(t.verification).toContain(w);
  expect(t.blueprint).toMatch(/activated modules/);
  expect(t["required verification"]).toMatch(/judgement modules the accepted blueprint activates/);
});

test("records: old `floor` wire shapes read as the new names; nothing is rewritten", () => {
  expect(subjectOf("floor")).toBe("blueprint");
  expect(subjectOf("1.2")).toBe("1.2");
  expect(STANDING).toContain("blueprint");
  expect(rowName({ judge: { kind: "check", name: "floor" } })).toBe("blueprint");
  expect(blueprintOf({ floor: "h1" })).toBe("h1");
  expect(blueprintOf({ blueprint: "h2", floor: "h1" })).toBe("h2");
});

test("blueprint: the rows list is `modules`; `verification` and the oldest name read as the same list", async () => {
  const { parseConfig } = await import("../../src/core/judge");
  const row = [{ name: "r", uses: "check" }];
  for (const key of ["modules", "verification", "floor"]) expect(parseConfig(JSON.stringify({ [key]: row })).modules).toEqual(row);
  expect(parseConfig(JSON.stringify({ modules: "x" })).unreadable).toBe("modules is not a list");
});

test("words: loopkit's own words in live brief, doctor, item show and report (record text written by people or agents is outside this guard)", async () => {
  const k = kit();
  k.files.set(".loopkit/blueprint.json", BLUEPRINT); k.files.set("src/a.ts", "1");
  await k.lk.newItem("an ask", ["a line"]);
  await runCommand(k.lk, ["evidence", "add", "src/a.ts"]);
  k.world.answer = new Error("model timed out");   // the model review gives no verdict
  await runCommand(k.lk, ["review", "--model"]);
  await k.lk.check();
  const live = async () => (await Promise.all([["brief"], ["doctor"], ["item", "show"], ["report"], ["report", "--summary"]].map(a => runCommand(k.lk, a)))).map(r => r.text);
  const check = async () => {
    for (const t of await live()) {
      expect(t).not.toMatch(floor);
      // A review is never a check and never "unchecked": no line that names a review says so.
      for (const line of t.split("\n")) if (/review/i.test(line)) expect(line).not.toMatch(/unchecked/i);
    }
  };
  await check();
  expect((await live())[0]).toContain("no verdict from the model review: model timed out");   // one plain line: no doubled review, no connector name
  expect((await live())[1]).toContain("blocks done");
  expect((await live())[1]).toContain("lines written:");   // the counts line is tested in evidence.test.ts
  k.world.connectors.splice(k.world.connectors.findIndex(c => c.kind === "model"), 1);   // no model: the review module cannot run
  await check();
  expect((await live())[1]).toContain("module review: no verdict:");
});

// The text of every string in a source file, with comments and `${...}` parts removed: what a person can be shown.
const literals = (file: string) => {
  let t = strings(file).replace(/\["\w+"\]|Pick<[^>]*>/g, "");   // a type index such as Doctor["rows"], or a Pick<..., "row">, is code
  for (let i = 0; i < 4; i++) t = t.replace(/\$\{[^{}]*\}/g, "");
  return [...t.matchAll(/"(?:[^"\\\n]|\\.)*"|`(?:[^`\\]|\\.)*`/g)].map(m => m[0]);
};

test("words: no user-facing string says row (a person reads module); a module whose own name contains row would be allowed, as its name", () => {
  const files = ["words", "commands", "blueprint", "brief", "connectors", "index", "screen", "report", "judge", "runner", "derive", "modules/check", "modules/review",
    "modules/person-review", "modules/listed", "modules/outcome", "modules/graph", "modules/evidence"].map(f => `src/core/${f}.ts`).concat(["src/adapters/checks.ts"]);
  for (const f of files) for (const s of literals(f)) expect([f, s.replace(/in a row/g, "").match(row)?.[0]]).toEqual([f, undefined]);   // "in a row" is the idiom
  for (const v of Object.values(words)) if (typeof v === "string") expect(v.replace(/in a row/g, "")).not.toMatch(row);
});

test("words: live help, doctor, brief, item show and report say module, never row", async () => {
  const k = kit();
  k.files.set(".loopkit/blueprint.json", BLUEPRINT); k.files.set("src/a.ts", "1");
  await k.lk.newItem("an ask", ["a line"]);
  await k.lk.check();
  for (const a of [["--help"], ["doctor"], ["brief"], ["item", "show"], ["report"], ["run", "nothing-here"]]) {
    const t = (await runCommand(k.lk, a)).text;
    expect([a, t.match(row)?.[0]]).toEqual([a, undefined]);
  }
});
