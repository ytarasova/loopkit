import { expect, test } from "bun:test";
import { runCommand } from "../../src/core/commands";
import type { Outcome } from "../../src/core/records";
import * as W from "../../src/core/words";
import { kit, unsaid } from "../support/kit";

const latest = async (k: ReturnType<typeof kit>) => (await k.records()).filter((r): r is Outcome => r.kind === "outcome").at(-1)!;

test("cli: item approve from an agent is refused", async () => {                             // P15
  const k = kit();
  await k.lk.newItem("ask", ["one"]);
  const r = await runCommand(k.lk, ["item", "approve"]);
  expect(r.code).toBe(1);
  expect(r.text).toContain("only a person can do this");
  expect((await latest(k)).approved).toBe(false);
  expect((await runCommand(k.person, ["item", "approve", "--version", (await latest(k)).id])).code).toBe(0);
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
  expect(unsaid((await latest(k)).ask)).toBe(ask);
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
  const prev = await k.person.approve((await latest(k)).id);
  const o = await k.lk.changeOutcome({ add: ["three"] }, "found late");
  expect(o.approved).toBe(true);
  expect(o.lines.at(-1)!.id).toBe("d3");
  expect(o.links).toContain(prev.id);
  expect(unsaid(o.why)).toBe("found late");
});
test("outcome: a reword or a removal clears approval until the owner approves again", async () => {
  const k = kit();
  await k.lk.newItem("ask", ["one", "two"]);
  await k.person.approve((await latest(k)).id);
  const d = await k.person.decide("d1", "say it plainer", "clearer");
  const reworded = await k.lk.changeOutcome({ reword: { d1: "uno" } }, "clearer", d.id);
  expect(reworded.approved).toBe(false);
  expect(unsaid(reworded.lines[0])).toEqual({ id: "d1", text: "uno", set: reworded.id });
  expect((await k.person.approve(reworded.id)).approved).toBe(true);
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
  expect(r.text).toContain("d1 “one”");
});
test("approve: binds to the version the person read; an outcome changed since cannot be approved with the old id", async () => {
  const k = kit();
  await k.lk.newItem("ask", ["one"]);
  const read = (await runCommand(k.person, ["item", "show"])).text;
  const seen = (await latest(k)).id;
  expect(read).toContain("version o1");                              // the version by its path
  await k.lk.changeOutcome({ add: ["two"] }, "found late");
  const now = (await latest(k)).id;
  const stale = await runCommand(k.person, ["item", "approve", "--version", seen]);
  expect(stale.code).toBe(1);
  expect(stale.text).toContain("the current version is o2, not o1");
  expect((await runCommand(k.person, ["item", "approve", "--version", "o1"])).text).toContain("the current version is o2, not o1");
  expect((await latest(k)).approved).toBe(false);
  const bare = await runCommand(k.person, ["item", "approve"]);
  expect(bare.code).toBe(1);
  expect(bare.text).toContain("loopkit item approve --version o2");
  expect(bare.text).toContain("d2 “two”");
  expect(bare.text).toContain("--version");
  expect((await latest(k)).approved).toBe(false);
  expect((await runCommand(k.person, ["item", "approve", "--version", now])).code).toBe(0);
  expect((await latest(k)).approved).toBe(true);
});
test("approve: approving the current, already approved version appends nothing", async () => {
  const k = kit();
  await k.lk.newItem("ask", ["one"]);
  const o = await k.person.approve((await latest(k)).id);
  const n = (await k.records()).length;
  expect((await k.person.approve(o.id)).id).toBe(o.id);
  expect((await k.records()).length).toBe(n);
});
test("outcome: a decision must name each line it rewords or removes; one id cannot be both removed and reworded", async () => {
  const k = kit();
  await k.lk.newItem("ask", ["one", "two"]);
  const d1 = await k.person.decide("d1", "plainer", "clearer");
  await expect(k.lk.changeOutcome({ remove: ["d2"] }, "x", d1.id)).rejects.toThrow("needs a recorded decision");
  const both = await k.person.decide("d1 d2", "rework", "scope");
  await expect(k.lk.changeOutcome({ remove: ["d1"], reword: { d1: "uno" } }, "x", both.id)).rejects.toThrow("both removed and reworded");
  expect(unsaid((await k.lk.changeOutcome({ remove: ["d2"], reword: { d1: "uno" } }, "x", both.id)).lines)).toEqual([{ id: "d1", text: "uno", set: (await latest(k)).id }]);
});
test("at: an iteration alone keeps the focused item", async () => {
  const k = kit();
  const o = await k.lk.newItem("ask", ["one"]);
  expect(await k.lk.at({ iteration: "i-x" }).focus()).toEqual({ item: o.item, iteration: "i-x" });
  const r = await runCommand(k.lk, ["focus", "--iter", (await k.lk.focus()).iteration!]);
  expect(r.code).toBe(0);
  expect(r.text).toContain(o.item);
});
test("cli: unexpected words are refused, not dropped", async () => {
  const k = kit();
  for (const argv of [["item", "new", "--ask", "fix", "the", "bug", "--done", "one"], ["item", "approve", "now"],
    ["item", "change", "extra", "--add", "x", "--why", "y"], ["item", "show", "x"], ["focus", "a", "b", "c"]]) {
    const r = await runCommand(k.lk, argv);
    expect(r.code).toBe(1);
    expect(r.text).toContain("unexpected");
  }
  expect(await k.store.items()).toEqual([]);
});
test("cli: item change parses --add, --remove and --reword id=text, with --decision", async () => {
  const k = kit();
  await runCommand(k.lk, ["item", "new", "--ask", "a", "--done", "one", "--done", "two"]);
  const d = await runCommand(k.person, ["decide", "d1 d2", "rework", "--why", "scope"]);
  expect(d.code).toBe(0);
  const id = d.text.split(":")[0]!;
  expect(id).toBe("1.k1");                                              // about no one record: under the root
  expect((await k.records()).at(-1)).toMatchObject({ kind: "decision", about: "d1 d2", what: "rework", why: "scope" });
  const r = await runCommand(k.lk, ["item", "change", "--reword", "d1=a=b", "--remove", "d2", "--add", "three", "--why", "w", "--decision", id]);
  expect(r.code).toBe(0);
  expect(unsaid((await latest(k)).lines).map(l => `${l.id} ${l.text}`)).toEqual(["d1 a=b", "d3 three"]);
  expect((await runCommand(k.lk, ["item", "change", "--reword", "d1", "--why", "w"])).text).toContain("<id>=<text>");
  expect((await runCommand(k.lk, ["decide", "d1", "x"])).code).toBe(1);   // no --why
});
test("cli: focus sets and reads; --item acts elsewhere without moving it; a taken --id is refused", async () => {
  const k = kit();
  await runCommand(k.lk, ["item", "new", "--ask", "first", "--done", "one", "--id", "first"]);
  await runCommand(k.lk, ["item", "new", "--ask", "second", "--done", "one", "--id", "second"]);
  const shown = await runCommand(k.lk, ["focus"]);
  expect(shown.text).toContain("second");
  expect(shown.text).toBe("second 1\noutcome version o1");
  const d = await runCommand(k.lk, ["decide", "d1", "keep", "--why", "fine", "--item", "first"]);
  expect(d.text).toBe("d1.k1: d1: “keep”");
  expect((await k.store.read("first")).records.at(-1)).toMatchObject({ kind: "decision", about: "d1", what: "keep" });
  expect((await k.lk.focus()).item).toBe("second");
  expect((await runCommand(k.lk, ["focus", "first"])).text).toContain("first");
  expect((await k.lk.focus()).item).toBe("first");
  expect((await runCommand(k.lk, ["focus", "nope"])).code).toBe(1);
  const taken = await runCommand(k.lk, ["item", "new", "--ask", "again", "--done", "one", "--id", "first"]);
  expect(taken.code).toBe(1);
  expect(taken.text).toContain("already exists");
});
test("outcome: --needs person on a line is a tightening: a why, no decision, approval kept; --needs any needs a decision", async () => {   // spec §8
  const k = kit();
  await runCommand(k.lk, ["item", "new", "--ask", "a", "--done", "one", "--done", "two"]);
  await k.person.approve((await latest(k)).id);
  const set = await runCommand(k.lk, ["item", "change", "--needs", "person", "d2", "--why", "the owner looks at it"]);
  expect(set.code).toBe(0);
  const o = await latest(k);
  expect(o.approved).toBe(true);
  expect(unsaid(o.lines[1])).toEqual({ id: "d2", text: "two", set: o.lines[1]!.set, needs: "person" });
  expect(o.lines[1]!.set).not.toBe(o.id);                              // the text did not change: judgements of it stand
  expect(set.text).toContain(`d2 “two” (${W.NEEDS_PERSON})`);            // the person reads it before approving
  const refused = await runCommand(k.lk, ["item", "change", "--needs", "any", "d2", "--why", "a model can judge it"]);
  expect(refused.code).toBe(1);
  expect(refused.text).toContain("needs a recorded decision about d2");
  expect((await latest(k)).lines[1]!.needs).toBe("person");
  await expect(k.lk.changeOutcome({ needs: { d2: "any" } }, "x", "d-nope")).rejects.toThrow("needs a recorded decision");
  const d = await runCommand(k.person, ["decide", "d2", "a model may judge it", "--why", "it is plumbing"]);
  const cleared = await runCommand(k.lk, ["item", "change", "--needs", "any", "d2", "--why", "plumbing", "--decision", d.text.split(":")[0]!]);
  expect(cleared.code).toBe(0);
  expect((await latest(k)).lines[1]).not.toHaveProperty("needs");
  expect((await latest(k)).approved).toBe(false);                       // a weakening, as a reword is
  // A need the line has already changes nothing: refused, and no version is written (Task 17 gate, fixed in Task 19).
  const before = (await latest(k)).id;
  expect(await runCommand(k.lk, ["item", "change", "--needs", "any", "d2", "--why", "again", "--decision", d.text.split(":")[0]!])).toEqual({ text: "nothing to change", code: 1 });
  expect((await latest(k)).id).toBe(before);
  for (const argv of [["item", "change", "--needs", "someone", "d1", "--why", "x"], ["item", "change", "--needs", "person", "--why", "x"],
    ["item", "change", "--needs", "person", "d9", "--why", "x"], ["item", "change", "--needs", "person", "d1", "extra", "--why", "x"]])
    expect((await runCommand(k.lk, argv)).code).toBe(1);
  // A reword keeps what a line needs.
  await runCommand(k.lk, ["item", "change", "--needs", "person", "d1", "--why", "x"]);
  const r = await k.person.decide("d1", "plainer", "clearer");
  expect((await k.lk.changeOutcome({ reword: { d1: "uno" } }, "clearer", r.id)).lines[0]).toMatchObject({ text: "uno", needs: "person" });
});
