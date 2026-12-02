import { expect, test } from "bun:test";
import { runCommand } from "../../src/core/commands";
import { kit, says } from "../support/kit";

const FORMATS = ["md", "html", "summary"] as const;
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

test("report: the first line is the outcome count, in all three formats", async () => {
  const k = kit();
  await k.lk.newItem("ask", ["one", "two"]);
  for (const f of FORMATS)
    expect((await k.lk.report(f)).replace(/<head>[\s\S]*?<\/head>/, "").replace(/<[^>]+>/g, "").trimStart().split("\n")[0]).toContain("Outcomes: 0 of 2 delivered");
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
  expect(rework).toContain("1 not used");
  expect(rework).toContain("1 finding round");
  expect(numbers).toContain("$0.01");
});

test("report: ask, finding and model text are HTML-escaped in the page", async () => {
  const k = kit();
  await k.lk.newItem(`<b>x</b> & "q" <script>alert(1)</script>`, ["one"]);
  k.files.set("spec.md", "v1"); await k.lk.addEvidence("spec.md");
  k.world.answer = says({}, { findings: ["<img onerror=1>"], extras: ["<script>x()</script>"] });
  await k.lk.modelReview();
  const page = await k.lk.report("html");
  expect(page).toContain("&lt;b&gt;");
  expect(page).toContain("&lt;img onerror=1&gt;");
  expect(page).not.toContain("<img onerror");
  expect(page).not.toMatch(/<script/i);
});

test("report: the page has no script tag and no http reference", async () => {
  const k = kit();
  await k.lk.newItem("ask", ["one"]);
  const page = await k.lk.report("html");
  expect(page).not.toMatch(/<script|https?:\/\//);
  expect(page).toContain('name="viewport"');                          // readable on a phone
  expect(page.match(/<details open>/g)?.length).toBe(2);               // the first two sections open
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
  const needs = section(text, "## Needs you", "## Off course"), off = section(text, "## Off course", "## Progress");
  const verification = section(text, "## Verification", "## Decisions"), decisions = section(text, "## Decisions", "## Numbers");
  for (let i = 0; i < 12; i++) { expect(needs).toContain(`thing ${i}`); expect(decisions).toContain(`thing ${i}`); }
  for (let i = 0; i < 7; i++) expect(off).toContain(`extra ${i}`);
  for (let i = 0; i < 17; i++) expect(verification).toContain(`finding ${i}`);
  expect(verification).toContain(j.id);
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
  expect(progress).toMatch(/\n {2}- i-\S+ part a: open/);
  expect(progress).toMatch(/\n {4}- i-\S+ leaf: not used: dropped/);
});

test("cli: report --html writes the page through the artifacts port", async () => {
  const k = kit();
  await k.lk.newItem("ask", ["one"]);
  expect(await runCommand(k.lk, ["report", "--html"])).toEqual({ text: "wrote .loopkit/report.html", code: 0 });
  expect(k.world.written.get(".loopkit/report.html")).toContain("Outcomes: 0 of 1 delivered");
  await runCommand(k.lk, ["report", "--html", "out/page.html"]);
  expect(k.world.written.has("out/page.html")).toBe(true);
  expect((await runCommand(k.lk, ["report"])).text).toStartWith("# Outcomes: 0 of 1 delivered");
  expect((await runCommand(k.lk, ["report", "--summary"])).text).not.toContain("## Progress");
  expect((await runCommand(k.lk, ["report", "--html", "--summary"])).code).toBe(1);
});
