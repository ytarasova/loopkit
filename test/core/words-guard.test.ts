// The ubiquitous language: "floor" is gone from everything a person reads; only the aliases that read old records keep it.
import { expect, test } from "bun:test";
import { readdirSync, readFileSync } from "node:fs";
import { runCommand } from "../../src/core/commands";
import { rowName, STANDING, subjectOf, blueprintOf } from "../../src/core/records";
import * as words from "../../src/core/words";
import { BLUEPRINT, kit, plainly, says } from "../support/kit";
import { heard } from "../../src/core/said";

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
  expect(Object.keys(t)).toEqual(["module", "kind", "blueprint", "required verification", "verification", "check", "model review", "person review"]);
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
  expect((await live())[0]).toContain("no verdict from the model review: `model timed out`");   // one plain line: no doubled review, no connector name
  expect((await live())[1]).toContain("blocks done");
  expect((await live())[1]).toContain("lines written:");   // the counts line is tested in evidence.test.ts
  k.world.connectors.splice(k.world.connectors.findIndex(c => c.kind === "model"), 1);   // no model: the review module cannot run
  await check();
  expect((await live())[1]).toContain("\nkinds:\n  outcome: ok\n  graph: ok\n");
  expect((await live())[1]).toContain("\n  review: no verdict: no model is set up\n");
  expect((await live())[1]).toContain("\nmodule review (kind review), on close, blocks done: no verdict: the same as kind review above\n");
  // One word, one thing: "module <name>" is an entry of the blueprint; the code behind it is its kind (owner, Task 19).
  expect((await live())[1]).not.toMatch(/^(blueprint module|module (outcome|graph|evidence|check|person-review):)/m);
});

// The text of every string in a source file, with comments and `${...}` parts removed: what a person can be shown.
const literals = (file: string) => {
  let t = strings(file).replace(/\["\w+"\]|Pick<[^>]*>/g, "");   // a type index such as Doctor["rows"], or a Pick<..., "row">, is code
  // The page's style and script are code in a String.raw template: what a person can read there is its quoted strings,
  // less class names, styles and ids.
  t = t.replace(/String\.raw`[^`]*`/g, m => (m.replace(/("class"|style|id):\s*"[^"]*"/g, "").match(/"(?:[^"\\\n]|\\.)*"/g) ?? []).join("\n"));
  for (let i = 0; i < 4; i++) t = t.replace(/\$\{[^{}]*\}/g, "");
  return [...t.matchAll(/"(?:[^"\\\n]|\\.)*"|`(?:[^`\\]|\\.)*`/g)].map(m => m[0]);
};

// Every source file of the core, the adapters and the mod's own hooks and page server: a file added later is guarded
// without being listed. The mod's built bundle, its declarations and its tests are not sources.
const SOURCES = ["src/core", "src/adapters", "mod/hooks", "mod/serve"].flatMap(d => readdirSync(d, { recursive: true }).map(String)
  .filter(f => f.endsWith(".ts") && !f.endsWith(".d.ts") && !f.endsWith(".test.ts")).map(f => `${d}/${f}`));

test("words: no user-facing string in any core, adapter or mod source says row (a person reads module); a module whose own name contains row would be allowed, as its name", () => {
  for (const f of ["src/core/modules/review.ts", "src/adapters/report-page.ts", "src/adapters/git-ai.ts", "mod/hooks/loopkit.ts", "mod/hooks/host.ts", "mod/hooks/draw.ts", "mod/serve/serve.ts"])
    expect(SOURCES).toContain(f);
  for (const f of SOURCES) for (const s of literals(f)) expect([f, s.replace(/in a row/g, "").match(row)?.[0]]).toEqual([f, undefined]);   // "in a row" is the idiom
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

// Security review (Task 10c): every `loopkit …` command that carries a value is built by words.ts `run`, which takes
// checked tokens only. A template literal anywhere in the sources that names a loopkit command and puts a value in it
// must be `run`-tagged. The CLI's usage text names no record and is the one exception.
test("words: every loopkit command with a value in it is built by run, the one builder; no hand-built command anywhere", () => {
  const found: string[] = [];
  for (const f of [...SOURCES, ...readdirSync("src").filter(f => f.endsWith(".ts")).map(f => `src/${f}`)]) {   // the CLI too
    const t = readFileSync(f, "utf8").replace(/\/\*[\s\S]*?\*\//g, "").replace(/^\s*\/\/.*$/gm, "");
    for (const m of t.matchAll(/(\w*)`((?:[^`\\]|\\.)*)`/g))
      if (/loopkit (item|decide|review|iter|evidence|check|run|fire|trace|brief|report|doctor|show|focus)\b[^`]*\$\{/.test(m[2]!) && m[1] !== "run" && !m[2]!.startsWith("loopkit commands. A <")) found.push(`${f}: ${m[0].slice(0, 80)}`);
  }
  expect(found).toEqual([]);
  // The builder refuses any value that is not a checked token, and keeps placeholders that are its own words.
  expect(words.run`loopkit decide ${"1.k1"} confirm --why <text>`).toBe("loopkit decide 1.k1 confirm --why <text>");
  for (const bad of ["1.k1; rm -rf ~", "$(id)", "`id`", "d1 && x", "a | b", "o1\nrm", "accept:abc"]) expect(words.run`loopkit decide ${bad} confirm`).toBeUndefined();
});

// "out of date" replaces "stale" in everything a person reads, always with its cause (owner, 2026-12-02); the stored
// status stays `stale`, so code compares that word and this guard reads only what is shown.
const stale = /\bstale\b/i;
const leaves = (x: unknown): string[] => typeof x === "string" ? [x] : x && typeof x === "object" ? Object.values(x).flatMap(leaves) : [];
test("words: a person never reads stale: words.ts, the README and live brief, doctor, item show, trace, iter list and report say out of date, with the cause", async () => {
  expect(literals("src/core/words.ts").filter(s => stale.test(s))).toEqual([]);
  expect(readFileSync("README.md", "utf8")).not.toMatch(stale);
  for (const v of Object.values(words)) for (const s of leaves(v)) expect(s).not.toMatch(stale);
  const k = kit();
  k.files.set(".loopkit/blueprint.json", BLUEPRINT); k.files.set("src/a.ts", "1");
  await k.lk.newItem("an ask", ["a line"]);
  await k.lk.startIteration("part");
  await runCommand(k.lk, ["evidence", "add", "src/a.ts"]);
  k.world.answer = says({ d1: "delivered" });
  await runCommand(k.lk, ["review", "--model"]);
  k.files.set("src/a.ts", "2");                                        // the work moves: the line is out of date
  expect((await k.lk.state()).lines[0]!.status).toBe("stale");         // stored as before
  const out = (await Promise.all([["brief"], ["doctor"], ["item", "show"], ["trace"], ["iter", "list"], ["report"], ["report", "--summary"], ["--help"]]
    .map(a => runCommand(k.lk, a)))).map(r => r.text);
  for (const t of out) expect(t.match(stale)?.[0]).toBeUndefined();
  expect(out[0]).toContain("d1 `a line`: ⟳ out of date: the work changed since it was reviewed");
  expect(out[3]).toContain("out of date: the work changed since it was reviewed");
});

test("words: a reason an older loopkit stored with an internal name is shown in plain words; the record keeps it", async () => {
  const k = kit();
  await k.lk.newItem("an ask", ["a line"]);
  const item = (await k.store.focus()).item!, root = (await k.records())[1]!.id;
  const old = "review: model: agent-cli: no model configured";
  await k.store.append(item, [{ kind: "judgement", iteration: root, judge: { kind: "model", name: "review" }, status: "unchecked", findings: [old],
    evidence: [], lines: [], extras: [], ms: 0, id: "j-old-0", at: "2026-12-01T01:00:00.000Z", by: { kind: "loopkit", name: "loopkit" }, links: [] } as never]);
  expect(words.plainReason(heard(old))).toBe(heard("review: no model is set"));
  expect(await k.lk.brief()).toContain("- 1: no verdict from the model review: `no model is set`");
  expect(await k.lk.report("md")).toContain("open finding: 1: no verdict from the model review: `no model is set`");
  expect(plainly(JSON.parse(await k.lk.report("json")).judgements[0].findings)).toEqual(["“review: no model is set”"]);
  expect((await k.records()).find(r => r.id === "j-old-0")).toMatchObject({ findings: [old] });   // never rewritten
});
