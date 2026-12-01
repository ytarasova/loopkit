import { expect, test } from "bun:test";
import { runCommand } from "../../src/core/commands";
import type { Outcome } from "../../src/core/records";
import { kit } from "../support/kit";

const latest = async (k: ReturnType<typeof kit>) => (await k.records()).filter((r): r is Outcome => r.kind === "outcome").at(-1)!;

test("cli: item approve from an agent is refused", async () => {                             // P15
  const k = kit();
  await k.lk.newItem("ask", ["one"]);
  const r = await runCommand(k.lk, ["item", "approve"]);
  expect(r.code).toBe(1);
  expect(r.text).toContain("only a person can do this");
  expect((await latest(k)).approved).toBe(false);
  expect((await runCommand(k.person, ["item", "approve"])).code).toBe(0);
  expect((await latest(k)).approved).toBe(true);
});
test("outcome: removing a line without a decision is refused", async () => {                 // P11
  const k = kit();
  await k.lk.newItem("ask", ["one", "two"]);
  await expect(k.lk.changeOutcome({ remove: ["d2"] }, "not needed")).rejects.toThrow("needs a recorded decision");
  await expect(k.lk.changeOutcome({ remove: ["d2"] }, "not needed", "d-nope")).rejects.toThrow("needs a recorded decision");
  const d = await k.person.decide("d2", "drop it", "out of scope");
  const o = await k.lk.changeOutcome({ remove: ["d2"] }, "not needed", d.id);
  expect(o.lines.map(l => l.id)).toEqual(["d1"]);
  expect(o.links).toContain(d.id);
});
test("outcome: rewording a line without a decision is refused", async () => {                // P18, first half
  const k = kit();
  await k.lk.newItem("ask", ["a user can reset a password"]);
  await expect(k.lk.changeOutcome({ reword: { d1: "a user can ask for a reset" } }, "simpler")).rejects.toThrow("needs a recorded decision");
});
test("outcome: an ask with slashes, quotes and newlines gets a safe id and reads back as typed", async () => {   // Review Focus
  const k = kit(), ask = "fix \"a/b\"\n  and c's";
  const o = await k.lk.newItem(ask, ["one"]);
  expect(o.item).toMatch(/^[a-z0-9-]{1,45}$/);
  expect((await latest(k)).ask).toBe(ask);
  expect((await k.lk.newItem(ask, ["one"])).item).not.toBe(o.item);
});
test("outcome: a new item is unapproved, with lines d1..dn, a root iteration, and both focused", async () => {
  const k = kit();
  const o = await k.lk.newItem("ask", ["one", "two"]);
  expect(o.approved).toBe(false);
  expect(o.lines.map(l => l.id)).toEqual(["d1", "d2"]);
  const f = await k.lk.focus();
  expect(f.item).toBe(o.item);
  const root = (await k.records()).find(r => r.id === f.iteration);
  expect(root?.kind === "iteration" && root.parents).toEqual([]);
});
test("outcome: an add keeps approval, continues the ids and links the previous version with the why", async () => {
  const k = kit();
  await k.lk.newItem("ask", ["one", "two"]);
  const prev = await k.person.approve();
  const o = await k.lk.changeOutcome({ add: ["three"] }, "found late");
  expect(o.approved).toBe(true);
  expect(o.lines.at(-1)!.id).toBe("d3");
  expect(o.links).toContain(prev.id);
  expect(o.why).toBe("found late");
});
test("outcome: a reword or a removal clears approval until the owner approves again", async () => {
  const k = kit();
  await k.lk.newItem("ask", ["one", "two"]);
  await k.person.approve();
  const d = await k.person.decide("d1", "say it plainer", "clearer");
  const reworded = await k.lk.changeOutcome({ reword: { d1: "uno" } }, "clearer", d.id);
  expect(reworded.approved).toBe(false);
  expect(reworded.lines[0]).toEqual({ id: "d1", text: "uno", set: reworded.id });
  expect((await k.person.approve()).approved).toBe(true);
  const d2 = await k.person.decide("d2", "drop it", "out of scope");
  expect((await k.lk.changeOutcome({ remove: ["d2"] }, "out of scope", d2.id)).approved).toBe(false);
});
test("outcome: a removed id is never reused", async () => {
  const k = kit();
  await k.lk.newItem("ask", ["one", "two"]);
  const d = await k.person.decide("d2", "drop it", "out of scope");
  await k.lk.changeOutcome({ remove: ["d2"] }, "out of scope", d.id);
  const o = await k.lk.changeOutcome({ add: ["three"] }, "found late");
  expect(o.lines.map(l => l.id)).toEqual(["d1", "d3"]);
});
test("at: acts on the given item without moving the focus", async () => {
  const k = kit();
  const first = (await k.lk.newItem("first", ["one"])).item;
  const second = (await k.lk.newItem("second", ["one"])).item;
  const d = await k.lk.at({ item: first }).decide("d1", "keep", "fine");
  expect((await k.store.read(first)).records.map(r => r.id)).toContain(d.id);
  expect((await k.store.read(second)).records.map(r => r.id)).not.toContain(d.id);
  expect((await k.lk.focus()).item).toBe(second);
});
test("cli: item new prints the id and the lines", async () => {
  const k = kit();
  const r = await runCommand(k.lk, ["item", "new", "--ask", "a", "--done", "one"]);
  expect(r.code).toBe(0);
  expect(r.text).toContain((await k.lk.focus()).item!);
  expect(r.text).toContain("d1 one");
});
