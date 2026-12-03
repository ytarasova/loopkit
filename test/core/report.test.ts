import { expect, test } from "bun:test";
import { runCommand } from "../../src/core/commands";
import { reportPage } from "../../src/adapters/report-page";
import { kit, says } from "../support/kit";
import * as W from "../../src/core/words";

const FORMATS = ["md", "summary"] as const;
/** The text from the first `from` up to the first `to` after it. */
const section = (text: string, from: string, to: string) => {
  const i = text.indexOf(from);
  expect(i).toBeGreaterThanOrEqual(0);
  return text.slice(i, text.indexOf(to, i));
};

test("report: a contradicted line and unasked work show under Off course", async () => {       // P9, second half
  const k = kit();
  await k.lk.newItem("ask", ["a user can reset a password", "an email is sent"]);
  k.files.set("spec.md", "v1"); await k.lk.addEvidence("spec.md");
  k.world.answer = says({ d1: "delivered", d2: "contradicted" }, { extras: ["a dark mode"] });
  await k.lk.modelReview();
  for (const f of FORMATS) {
    const text = await k.lk.report(f);
    const off = text.slice(text.indexOf("Off course"), text.indexOf(f === "summary" ? "Numbers" : "Progress"));
    expect(off).toContain("d2");
    expect(off).toContain("a dark mode");
  }
});

test("report: the first line is the outcome count, in both text formats", async () => {
  const k = kit();
  await k.lk.newItem("ask", ["one", "two"]);
  for (const f of FORMATS) expect((await k.lk.report(f)).split("\n")[0]).toContain(`Outcomes: ${W.done(0, 2)}`);
});

test("report: a decision an agent recorded shows its author and appears under Needs you", async () => {
  const k = kit();
  await k.lk.newItem("ask", ["one"]);
  await k.lk.decide("x", "y", "z");
  for (const f of FORMATS) expect(section(await k.lk.report(f), "Needs you", "Off course")).toContain("fixture-agent");
});

test("report: numbers show outcome, rework, time and cost", async () => {
  const k = kit();
  await k.lk.newItem("ask", ["one"]);
  await k.lk.startIteration("a try");
  await k.lk.closeIteration("not-used", "went another way");
  k.files.set("spec.md", "v1"); await k.lk.addEvidence("spec.md");
  k.world.answer = says({}, { findings: ["not there yet"] });
  await k.lk.modelReview();
  const numbers = (await k.lk.report("md")).slice((await k.lk.report("md")).indexOf("## Numbers"));
  for (const label of ["Outcome", "Rework", "Time", "Cost"]) expect(numbers).toContain(label);
  const rework = numbers.split("\n").find(l => l.includes("Rework"))!;
  expect(rework).toContain(W.reworkSaid(1, 1));   // in words, the same as the page (owner, 2026-12-02)
  expect(numbers).toContain("$0.01");
});

test("report: the numbers say what they count, the same in the md report, the summary and the terminal", async () => {
  const k = kit();
  await k.lk.newItem("ask", ["one"]);
  k.files.set("spec.md", "v1"); await k.lk.addEvidence("spec.md");
  await k.lk.modelReview();
  const terminal = (await k.lk.screen("report")).blocks.find(b => b.title === "Numbers")!.rows.map(r => `${r.cols![0]}: ${r.text}`);
  for (const text of [await k.lk.report("md"), await k.lk.report("summary"), terminal.join("\n")]) {
    expect(text).toMatch(/^- Time: \S+$|^Time: \S+$/m);   // the time alone
    expect(text).toMatch(/Timeline: working \S+/);
    expect(text).not.toMatch(/since work started|of it active/);
    expect(text).toMatch(/Cost: \$0\.01$/m);   // the number alone, as the page shows it
    expect(text).not.toContain("so far");
  }
});

test("report: a summary line is at most 240 characters; a fence in the text cannot close the md report's", async () => {
  const k = kit();
  await k.lk.newItem("ask", [`a very long line ${"x".repeat(400)}`]);
  await k.lk.startIteration("``` breaks out\n# a heading");
  for (const line of (await k.lk.report("summary")).split("\n")) expect(line.length).toBeLessThanOrEqual(240);
  const md = await k.lk.report("md"), fence = md.split("\n").find(l => /^`{3,}$/.test(l))!;
  expect(fence.length).toBeGreaterThan(3);
  expect(md.split("\n").filter(l => l === fence)).toHaveLength(2);
});

test("report: the summary is under 60 lines for an item with 30 iterations", async () => {
  const k = kit();
  await k.lk.newItem("ask", ["one"]);
  for (let i = 0; i < 30; i++) await k.lk.startIteration(`step ${i}`);
  for (let i = 0; i < 30; i++) await k.lk.decide(`thing ${i}`, "x", "y");
  expect((await k.lk.report("summary")).split("\n").length).toBeLessThan(60);
});

test("report: shows in full what the brief caps, and each result names its record and its evidence's address", async () => {
  const k = kit();
  await k.lk.newItem("ask", ["one"]);
  for (let i = 0; i < 12; i++) await k.lk.decide(`thing ${i}`, "x", "y");
  await k.lk.startIteration("build it");
  await k.lk.addEvidence("commit:abc123");
  k.world.answer = says({ d1: "delivered" }, { findings: Array.from({ length: 17 }, (_, i) => `finding ${i}`), extras: Array.from({ length: 7 }, (_, i) => `extra ${i}`) });
  const j = await k.lk.modelReview();
  const text = await k.lk.report("md");
  const agents = section(text, "## Decided by agents", "## Off course"), off = section(text, "## Off course", "## Progress");
  const verification = section(text, "## Verification", "## Decisions");
  for (let i = 0; i < 12; i++) expect(agents).toContain(`(1.k${i + 1} about \`thing ${i}\`)\n`);   // each shown once, there
  for (let i = 0; i < 7; i++) expect(off).toContain(`extra ${i}`);
  for (let i = 0; i < 17; i++) expect(verification).toContain(`finding ${i}`);
  expect(j.id).not.toBe("1.1.j1");
  expect(verification).toContain("review 1.1.j1:");                   // the judgement by its path
  expect(verification).toContain("commit:abc123");
  expect(text).not.toContain("more:");
});

test("report: Progress is the iteration graph, indented, with not-used ones marked", async () => {
  const k = kit();
  await k.lk.newItem("ask", ["one"]);
  await k.lk.startIteration("part a");
  await k.lk.startIteration("leaf");
  await k.lk.closeIteration("not-used", "dropped");
  const progress = section(await k.lk.report("md"), "## Progress", "## Verification");
  expect(progress).toContain("\n  - 1.1 `part a`: open");
  expect(progress).toContain(`\n    - 1.1.1 \`leaf\`: ${W.MARK["not-used"].word}: \`dropped\``);
});

test("cli: report --html writes the page through the artifacts port", async () => {
  const k = kit({ page: reportPage });
  await k.lk.newItem("ask", ["one"]);
  expect(await runCommand(k.lk, ["report", "--html"])).toEqual({ text: "wrote .loopkit/report.html", code: 0 });
  expect(k.world.written.get(".loopkit/report.html")).toStartWith("<!doctype html>");
  await runCommand(k.lk, ["report", "--html", "out/page.html"]);
  expect(k.world.written.has("out/page.html")).toBe(true);
  expect((await runCommand(k.lk, ["report"])).text).toStartWith(`# Outcomes: ${W.done(0, 1)}`);
  expect((await runCommand(k.lk, ["report", "--summary"])).text).not.toContain("## Progress");
  expect((await runCommand(k.lk, ["report", "--html", "--summary"])).code).toBe(1);
  expect((await runCommand(k.lk, ["report", "--json", "--summary"])).code).toBe(1);
  expect(JSON.parse((await runCommand(k.lk, ["report", "--json"])).text).outcome.ask).toBe("ask");
});
