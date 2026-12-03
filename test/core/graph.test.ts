import { expect, test } from "bun:test";
import * as W from "../../src/core/words";
import { runCommand } from "../../src/core/commands";
import { used } from "../../src/core/graph";
import { kit, says, unsaid } from "../support/kit";

const started = async () => {
  const k = kit();
  await k.lk.newItem("ask", ["one"]);
  return { k, root: (await k.lk.focus()).iteration! };
};

test("graph: the losing alternative is closed not-used with a decision linking both", async () => {   // P7, first half
  const k = kit();
  await k.lk.newItem("ask", ["one"]);
  const root = (await k.lk.focus()).iteration!;
  const a = await k.lk.startIteration("with refs");
  const b = await k.lk.startIteration("with files", { alternativeTo: a.id });
  expect(b.parents).toEqual(a.parents);
  await k.lk.closeIteration("not-used", "refs travel with the repo", b.id);
  const all = await k.records();
  expect(used(all)).toEqual(new Set([root, a.id]));
  const d = all.find(r => r.kind === "decision")!;
  expect(d.links).toEqual(expect.arrayContaining([a.id, b.id]));
  expect(unsaid(d.why)).toBe("refs travel with the repo");
});
test("graph: an iteration started with one focused becomes its child and takes the focus", async () => {
  const { k } = await started();
  const a = await k.lk.startIteration("a");
  const b = await k.lk.startIteration("b");
  expect(b.parents).toEqual([a.id]);
  expect((await k.lk.focus()).iteration).toBe(b.id);
});
test("graph: an iteration whose only parent is not-used is not used; with a second used parent it is", async () => {
  const { k, root } = await started();
  const a = await k.lk.startIteration("a", { parents: [root] });
  const b = await k.lk.startIteration("b", { parents: [root] });
  const c = await k.lk.startIteration("c", { parents: [a.id, b.id] });
  const d = await k.lk.startIteration("d", { parents: [b.id] });
  await k.lk.closeIteration("not-used", "dropped", b.id);
  const u = used(await k.records());
  expect(u.has(c.id)).toBe(true);
  expect(u.has(d.id)).toBe(false);
});
test("graph: closing without a why is refused", async () => {
  const { k } = await started();
  await k.lk.startIteration("a");
  await expect(k.lk.closeIteration("done", "")).rejects.toThrow();
});
test("graph: an iteration with an open part cannot be closed as done", async () => {
  const { k } = await started();
  const a = await k.lk.startIteration("a");
  await k.lk.startIteration("b");
  await expect(k.lk.closeIteration("done", "x", a.id)).rejects.toThrow("close its open parts first");
});
test("graph: closing not-used with open parts is allowed and drops them", async () => {
  const { k } = await started();
  const a = await k.lk.startIteration("a");
  const b = await k.lk.startIteration("b");
  const { closed } = await k.lk.closeIteration("not-used", "x", a.id);
  expect(closed).toMatchObject({ kind: "close", iteration: a.id, as: "not-used", why: "x" });
  const u = used(await k.records());
  expect(u.has(a.id)).toBe(false);
  expect(u.has(b.id)).toBe(false);
});
// Closing as done passes the gate: evidence to review, and a model answering clean.
const reviewable = async (k: ReturnType<typeof kit>) => {
  k.files.set("a.md", "a");
  await k.lk.addEvidence("a.md");
  k.world.answer = says({});
};
test("graph: closing moves the focus to the first parent", async () => {
  const { k, root } = await started();
  await k.lk.startIteration("a");
  await reviewable(k);
  await k.lk.closeIteration("done", "x");
  expect((await k.lk.focus()).iteration).toBe(root);
});
test("graph: a closed iteration takes no new part and closes once; the root has no alternative", async () => {
  const { k, root } = await started();
  const a = await k.lk.startIteration("a");
  await reviewable(k);
  await k.lk.closeIteration("done", "x");
  await expect(k.lk.startIteration("b", { parents: [a.id] })).rejects.toThrow("closed");
  await expect(k.lk.closeIteration("done", "again", a.id)).rejects.toThrow("already closed");
  await expect(k.lk.startIteration("b", { parents: ["i-nope"] })).rejects.toThrow("no iteration i-nope");
  await expect(k.lk.startIteration("b", { alternativeTo: root })).rejects.toThrow("root");
});
test("cli: iter start, iter close and iter list", async () => {
  const { k, root } = await started();
  const s = await runCommand(k.lk, ["iter", "start", "with refs", "--parent", root]);
  expect(s.code).toBe(0);
  const a = s.text.split(" ")[0]!;
  const b = (await runCommand(k.lk, ["iter", "start", "with files", "--alt-of", a])).text.split(" ")[0]!;
  expect((await runCommand(k.lk, ["iter", "close", b, "--done", "--not-used", "--why", "x"])).code).toBe(1);
  expect((await runCommand(k.lk, ["iter", "close", "--not-used", b, "--why", "x"])).code).toBe(1);   // an id after the flag is not taken
  expect((await runCommand(k.lk, ["iter", "close", b, "--not-used"])).code).toBe(1);                // no --why
  expect((await runCommand(k.lk, ["iter", "close", b, "--not-used", "--why", "refs travel"])).code).toBe(0);
  const list = (await runCommand(k.lk, ["iter", "list"])).text;
  expect(list).toContain(`${a} open`);
  expect(list).toContain(`${b} closed, not used`);
  expect(list).toContain("with files");
  // A part left open under one closed not used is not used: it says so, and never that it is closed.
  const d = (await runCommand(k.lk, ["iter", "start", "with links", "--parent", root])).text.split(" ")[0]!;
  const e = (await runCommand(k.lk, ["iter", "start", "done under links", "--parent", d])).text.split(" ")[0]!;
  k.files.set("spec.md", "v1"); await k.lk.addEvidence("spec.md");
  expect((await runCommand(k.lk, ["iter", "close", e, "--done", "--why", "built"])).code).toBe(0);
  const c = (await runCommand(k.lk, ["iter", "start", "under links", "--parent", d])).text.split(" ")[0]!;
  expect((await runCommand(k.lk, ["iter", "close", d, "--not-used", "--why", "links rot"])).code).toBe(0);
  const again = (await runCommand(k.lk, ["iter", "list"])).text;
  expect(again).toContain(`${c} open, not used: “under links”`);
  expect(again).toContain(`${e} closed done, not used: “done under links”`);   // never the same words as a close as not used
  const rows = (await k.lk.screen("iterations")).blocks[0]!.rows, note = (id: string) => rows.find(r => r.cols?.[0] === id)!.note!;
  expect(note(c)).not.toContain("closed");
  expect(note(e)).toContain(W.UNUSED);
  expect(note(e)).not.toContain(W.MARK["not-used"].word);
});
test("graph: a root closed not-used leaves nothing used", async () => {
  const { k, root } = await started();
  await k.lk.startIteration("a");
  await k.lk.closeIteration("not-used", "dropped", root);
  expect(used(await k.records())).toEqual(new Set());
});
test("graph: a second close of one iteration, as from a second writer at once, is ignored; the first stands", async () => {
  const { k } = await started();
  const a = await k.lk.startIteration("a");
  await reviewable(k);
  await k.lk.closeIteration("done", "x", a.id);
  const item = (await k.lk.focus()).item!;
  const first = (await k.records()).find(r => r.kind === "close")!;
  await k.store.append(item, [{ ...first, id: "c-late-0", as: "not-used" } as typeof first]);
  expect((await k.lk.iterations()).find(i => i.iteration.id === a.id)!.closed!.id).toBe(first.id);
  expect(used(await k.records()).has(a.id)).toBe(true);
});
test("graph: closing an iteration not-used moves the focus off its parts", async () => {
  const { k, root } = await started();
  const a = await k.lk.startIteration("a");
  await k.lk.startIteration("b");
  await k.lk.closeIteration("not-used", "dropped", a.id);
  expect((await k.lk.focus()).iteration).toBe(root);
});
test("graph: of three alternatives, closing one not-used chooses none; closing a second chooses the one left", async () => {
  const { k } = await started();
  const a = await k.lk.startIteration("a");
  const b = await k.lk.startIteration("b", { alternativeTo: a.id });
  const c = await k.lk.startIteration("c", { alternativeTo: a.id });
  await k.lk.closeIteration("not-used", "no", b.id);
  expect((await k.records()).some(r => r.kind === "decision")).toBe(false);
  await k.lk.closeIteration("not-used", "no", c.id);
  expect((await k.records()).find(r => r.kind === "decision")).toMatchObject({ what: "chose a" });
});
test("graph: closing the root not-used leaves the work item focused with no iteration", async () => {
  const { k, root } = await started();
  await k.lk.closeIteration("not-used", "abandoned", root);
  expect((await k.lk.focus()).iteration).toBeUndefined();
  await expect(k.lk.addEvidence("x")).rejects.toThrow("no iteration focused");
});
test("graph: closing a part moves the focus to its first parent still open and used, else the root", async () => {
  const { k, root } = await started();
  const a = await k.lk.startIteration("a", { parents: [root] });
  const b = await k.lk.startIteration("b", { parents: [root] });
  const c = await k.lk.startIteration("c", { parents: [a.id, b.id] });
  await k.lk.closeIteration("not-used", "dropped", a.id);
  await k.lk.focus({ item: (await k.lk.focus()).item, iteration: c.id });
  await k.lk.closeIteration("not-used", "dropped too", c.id);
  expect((await k.lk.focus()).iteration).toBe(b.id);
});
