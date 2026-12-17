// The model rule: a master plan with a build step on opus or fable fails the check.
import { expect, test } from "bun:test";
import { readFileSync } from "node:fs";
import { planCheck } from "../../src/core/plan";

const plan = (...steps: string[]) => `# Plan\n\n**Steps**\n\n${steps.join("\n")}\n\n**Gates**\n\n1. Model: opus build, outside the steps.\n`;

test("a build step on opus fails, naming the step; on fable too", () => {
  const why = planCheck(plan("1. Core: the parser. Model: sonnet.", "2. Adapter and CLI,\n   wired in. Model: opus.", "3a. Docs. Model: fable."));
  expect(why).toHaveLength(2);
  expect(why[0]).toContain("step 2 is a build step on opus");
  expect(why[1]).toContain("step 3a is a build step on fable");
});

test("a sonnet or haiku build step, and a design, review or diagnosis step on opus, pass", () => {
  expect(planCheck(plan("1. Build it. Model: sonnet.", "2. Rename. Model: haiku.", "3. Design the data model. Model: opus.",
    "4. Fresh-context review of the diff. Model: opus.", "5. Diagnose the failed gate. Model: fable.", "6. Built earlier. Built on: opus (before the rule)."))).toEqual([]);
});

test("this repo's own master plan passes", () => {
  expect(planCheck(readFileSync("docs/superpowers/plans/2026-12-16-agent-levels-master.md", "utf8"))).toEqual([]);
});

test("F1: both of this repo's master plans pass", () => {
  for (const f of ["agent-levels", "levels-mod"]) expect(planCheck(readFileSync(`docs/superpowers/plans/2026-12-16-${f}-master.md`, "utf8"))).toEqual([]);
});

test("exemption is by the step's leading words only, and the model is read through markdown, claude- names and any steps heading", () => {
  for (const step of ["1. Implement the review module per the design doc. Model: opus.", "1. Build it. Model: **opus**.", "1. Build it. Model: `opus`.",
    "1. Build it. Model: claude-opus-5-5.", "- Build it. Model: opus.", "1. Build it. Model: claude-fable-5-2."])
    expect(planCheck(plan(step))).toHaveLength(1);
  expect(planCheck("### Steps\n\n1. Build it. Model: opus.\n")).toHaveLength(1);
  expect(planCheck("## Steps\n\n- Build it. Model: Opus 5.5.\n")).toHaveLength(1);
  expect(planCheck(plan("1. Fresh-context review of the branch. Model: opus.", "2. Design the hook API. Model: opus.", "3. Whole-tree review. Model: fable.", "4. Diagnosis of the red gate. Model: opus."))).toEqual([]);
});

test("round 3: only a heading or a wholly bold line ends Steps; a review-titled build step is a build step", () => {
  expect(planCheck("## Steps\n\n1. Build it.\n**Model:** opus\n")).toHaveLength(1);
  expect(planCheck(plan("1. Review fixes: build the adapter. Model: opus."))).toHaveLength(1);
  expect(planCheck(plan("1. Design and implement the hook. Model: opus.", "2. Review and port the check. Model: opus.", "3. Review of the diff. Model: opus."))).toHaveLength(2);
});

test("round 4: a design, review or diagnosis step is exempt unless it carries a second, build verb", () => {
  for (const t of ["Diagnose the failing build", "Design the build pipeline", "Review the fix", "Design the port for pages"])
    expect(planCheck(plan(`1. ${t}. Model: opus.`))).toEqual([]);
  for (const t of ["Review fixes: build the adapter", "Design and build the adapter", "Review, then fix the findings", "Design; implement it", "Review and port the check"])
    expect(planCheck(plan(`1. ${t}. Model: opus.`))).toHaveLength(1);
});

test("F1: build verbs are read in the whole step before Model:; after and/then only a build verb counts; any bold line but a model line ends Steps", () => {
  expect(planCheck(plan("1. Review: build the adapter. Model: opus."))).toHaveLength(1);
  expect(planCheck(plan("1. Review of the diff. Then implement the fixes. Model: opus."))).toHaveLength(1);
  expect(planCheck(plan("1. Review and approve the PR. Model: opus.", "2. Review the diff, then sign off. Model: opus."))).toEqual([]);
  expect(planCheck("## Steps\n\n1. Build X. Model: sonnet.\n**Gates:**\n2. Build Y. Model: opus.\n")).toEqual([]);
  expect(planCheck("## Steps\n\n1. Build X.\n**Model: opus**\n**Gates:**\n")).toHaveLength(1);
});

test("round 4: a wholly bold line with a colon belongs to the step above; a bold line without one ends Steps", () => {
  expect(planCheck("## Steps\n\n1. Build X.\n**Model: opus**\n")).toHaveLength(1);
  // a `**Note**` line ends Steps, so the opus step 2 after it is outside Steps and passes
  expect(planCheck("## Steps\n\n1. Build X. Model: sonnet.\n**Note**\n2. Build Y. Model: opus.\n")).toEqual([]);
});
