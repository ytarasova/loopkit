import { expect, test } from "bun:test";
import { ansi, render, statusLine } from "../../src/adapters/terminal";
import { runCommand } from "../../src/core/commands";
import { everyState } from "../support/fixture";

// Forms the owner retired, or raw statuses where the vocabulary has a word: none may reach a person.
const RETIRED: [string, RegExp][] = [
  ["\"8 of 10\" (the form is 8/10 done)", /\d+ of \d+ (done|delivered)/], ["the diamond mark", /◆/], ["the focus arrow", /▸/],
  ["stuck", /\bstuck\b/i], ["no progress", /no progress/i], ["pace", /lines\/h|\$[\d.]+\/h/], ["so far", /\bso far\b/],
  ["a raw not-yet or not-used", /(?<![-\w])not-(yet|used)\b/], ["a raw status in brackets", /\((clean|findings|unchecked)\)/],
  ["a raw status after a colon", /: (clean|findings|not-yet)$/m],
];

test("words: no rendered output carries a retired word or a raw status", async () => {
  const k = await everyState();
  const NOW = Date.parse("2026-12-02T00:00:00Z");
  const screen = async (of: "item" | "brief" | "trace" | "report" | "iterations") => ansi(render(await k.lk.screen(of), { width: 120, now: NOW }), false);
  const text = async (argv: string[]) => (await runCommand(k.lk, argv)).text;
  const outputs: Record<string, string> = {
    "item screen": await screen("item"), "brief screen": await screen("brief"), "trace screen": await screen("trace"),
    "report screen": await screen("report"), "iterations screen": await screen("iterations"),
    brief: await k.lk.brief(), trace: await k.lk.trace(), report: await k.lk.report("md"), summary: await k.lk.report("summary"),
    "status line": ansi(statusLine(await k.lk.status(), { width: 200, now: NOW }), false),
    "iter list": await text(["iter", "list"]), check: await text(["check"]), "review --model": await text(["review", "--model"]),
  };
  const found = Object.entries(outputs).flatMap(([where, out]) => RETIRED.filter(([, re]) => re.test(out)).map(([what]) => `${where}: ${what}`));
  expect(found).toEqual([]);
  // "Needs the owner" is the brief's alone (its reader is the agent); every other surface says "Needs you".
  for (const [where, out] of Object.entries(outputs)) if (where !== "brief") expect(out).not.toContain("Needs the owner");
});
