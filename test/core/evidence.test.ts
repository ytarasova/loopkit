import { expect, test } from "bun:test";
import { runCommand } from "../../src/core/commands";
import { kit } from "../support/kit";

const started = async () => {
  const k = kit();
  await k.lk.newItem("ask", ["one"]);
  return k;
};

test("evidence: a Markdown spec is captured by path and hash, with no version", async () => {
  const k = await started();
  k.files.set("spec.md", "v1");
  const e = await k.lk.addEvidence("spec.md");
  expect(e.what).toBe("file");
  expect(e.hash).toBeTruthy();
  expect(e.version).toBeUndefined();
  expect(e.iteration).toBe((await k.lk.focus()).iteration!);
  expect((await k.records()).at(-1)).toEqual(e);
});
test("evidence: a commit is captured with its version and its note", async () => {
  const k = await started();
  k.world.note = "agent wrote 12 lines";
  const e = await k.lk.addEvidence("commit:abc123");
  expect(e.version).toBe("abc123");
  expect(e.provenance).toEqual({ source: "git-ai", note: "agent wrote 12 lines" });
});
test("evidence: nothing at the address is refused", async () => {
  const k = await started();
  expect(k.lk.addEvidence("missing.md")).rejects.toThrow("nothing at missing.md");
});
test("evidence: a note is stored in why and what stays adapter-set", async () => {
  const k = await started();
  k.files.set("spec.md", "v1");
  const e = await k.lk.addEvidence("spec.md", "first draft");
  expect(e.why).toBe("first draft");
  expect(e.what).toBe("file");
});
test("evidence: the command adds to the iteration --iter names, and refuses an unknown one", async () => {
  const k = await started();
  k.files.set("spec.md", "v1");
  const root = (await k.lk.focus()).iteration!;
  const other = await k.lk.startIteration("other");
  const r = await runCommand(k.lk, ["evidence", "add", "spec.md", "--note", "first draft", "--iter", root]);
  expect(r.code).toBe(0);
  const e = (await k.records()).at(-1)!;
  expect(e).toMatchObject({ kind: "evidence", iteration: root, address: "spec.md", why: "first draft" });
  expect(r.text).toContain(e.id);
  expect((await k.lk.focus()).iteration).toBe(other.id);
  expect(await runCommand(k.lk, ["evidence", "add", "spec.md", "--iter", "i-nope"])).toEqual({ text: "no iteration i-nope", code: 1 });
  expect((await runCommand(k.lk, ["evidence", "add", "spec.md", "--what", "x"])).code).toBe(1);
});
