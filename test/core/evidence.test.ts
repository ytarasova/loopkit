import { expect, test } from "bun:test";
import { recordsNothing, runCommand } from "../../src/core/commands";
import { needs } from "../../src/core/connectors";
import { attribution } from "../../src/core/evidence";
import { createLoopkit } from "../../src/core/index";
import type { Artifacts, Connector } from "../../src/core/ports";
import { AGENT, kit, PASS, unsaid } from "../support/kit";

const connector = (name: string, kind: string, ok: boolean, detail = "fine"): Connector =>
  ({ name, kind, check: async () => ({ ok, detail }) });

const started = async () => {
  const k = kit();
  await k.lk.newItem("ask", ["one"]);
  return k;
};

test("evidence: a Markdown spec is captured by path and hash, with no version", async () => {
  const k = await started();
  k.files.set("spec.md", "v1");
  const e = await k.lk.addEvidence("spec.md");
  expect(unsaid(e.what)).toBe("file");
  expect(e.hash).toBeTruthy();
  expect(e.version).toBeUndefined();
  expect(e.iteration).toBe((await k.lk.focus()).iteration!);
  expect((await k.records()).at(-1)).toEqual(e);
});
test("evidence: a commit is captured with its version and its note", async () => {
  const k = await started();
  k.world.note = "agent wrote 12 lines";
  const e = await k.lk.addEvidence("commit:abc123");
  expect(unsaid(e.version)).toBe("abc123");
  expect(unsaid(e.provenance)).toEqual({ source: "git-ai", note: "agent wrote 12 lines" });
});
test("evidence: nothing at the address is refused", async () => {
  const k = await started();
  await expect(k.lk.addEvidence("missing.md")).rejects.toThrow("nothing at missing.md");
});
test("evidence: a note is stored in why and what stays adapter-set", async () => {
  const k = await started();
  k.files.set("spec.md", "v1");
  const e = await k.lk.addEvidence("spec.md", "first draft");
  expect(unsaid(e.why)).toBe("first draft");
  expect(unsaid(e.what)).toBe("file");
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
  expect(r.text).toStartWith("1.e1: “file” “spec.md”");                   // the record by its path
  expect((await k.lk.focus()).iteration).toBe(other.id);
  expect(await runCommand(k.lk, ["evidence", "add", "spec.md", "--iter", "i-nope"])).toEqual({ text: "no iteration i-nope", code: 1 });
  expect((await runCommand(k.lk, ["evidence", "add", "spec.md", "--what", "x"])).code).toBe(1);
});
test("evidence: an unknown iteration is refused before anything is captured", async () => {
  const k = await started();
  let captured = 0;
  const artifacts = { capture: async () => { captured++; return null; } } as unknown as Artifacts;
  const lk = createLoopkit({ store: k.store, artifacts, proc: { run: async () => PASS }, model: { ask: async () => ({ text: "" }) },
    now: () => new Date(), actor: AGENT, readers: {}, connectors: [], modules: [] });
  await expect(lk.at({ iteration: "i-nope" }).addEvidence("missing.md")).rejects.toThrow("no iteration i-nope");
  expect(captured).toBe(0);
});
test("evidence: a human-only note is human only when a person and no agent made the iteration's records", async () => {
  const k = await started();
  k.world.note = "n";
  k.world.wrote = "human";
  const root = (await k.lk.focus()).iteration!;
  await k.lk.addEvidence("commit:a1");                       // the agent adds it: conflict
  const mine = await k.person.startIteration("by hand");
  await k.person.addEvidence("commit:b2");                   // the person, alone on their iteration: human
  k.world.wrote = "agent";
  await k.person.addEvidence("commit:c3");                   // an agent's work, whoever adds it
  k.world.note = undefined;
  await k.lk.at({ iteration: root }).addEvidence("commit:d4");   // no note: none
  expect(attribution(await k.records())).toEqual({ agent: 1, human: 1, conflict: 1, none: 1 });
  await k.lk.at({ iteration: mine.id }).addEvidence("commit:e5");   // the agent's record on the person's iteration
  expect(attribution(await k.records())).toEqual({ agent: 1, human: 0, conflict: 2, none: 2 });
});
test("evidence: the same version added twice counts once, the latest record winning", async () => {
  const k = await started();
  k.world.note = "n";
  k.world.wrote = "agent";
  await k.lk.addEvidence("commit:a1");
  await k.lk.addEvidence("commit:a1");
  expect(attribution(await k.records())).toEqual({ agent: 1, human: 0, conflict: 0, none: 0 });
});
test("connectors: needs gives the reason when a kind has no connector or no healthy one", async () => {
  const throws: Connector = { name: "flaky", kind: "model", check: async () => { throw new Error("timed out"); } };
  const cs = [connector("git-refs", "store", true), connector("git-ai", "provenance", false, "not installed"), throws];
  expect(await needs(cs, ["store"])).toBeUndefined();
  expect(await needs(cs, ["store", "provenance"])).toBe("not installed");
  expect(await needs(cs, ["model"])).toBe("timed out");
  expect(await needs(cs, ["vcs"])).toBe("no vcs is set up");
  expect(await needs([...cs, connector("memory", "provenance", true)], ["provenance"])).toBeUndefined();
});
test("doctor: one line per connector with the modules using it, each module's status, and the authorship counts", async () => {
  const k = await started();
  k.world.connectors.push(connector("git", "vcs", true), connector("git-ai", "provenance", false, "not installed"),
    connector("bun", "process", true));
  const r = await runCommand(k.lk, ["doctor"]);
  expect(r.code).toBe(0);
  expect(r.text.split("\n")).toEqual([
    "store memory: ok: records held in this process only; used by outcome, graph, evidence, check, review, person-review",   // person-review: Task 16a fix 1
    "process fake: ok: fake; used by check",
    "vcs fake: ok: fake; used by evidence, check, review, person-review",
    "tool fake: ok: fake; used by check",
    "model fake: ok: fake; used by review",
    "vcs git: ok: fine; used by evidence, check, review, person-review",
    "provenance git-ai: not ok: not installed; used by evidence",
    "process bun: ok: fine; used by check",
    "kinds:",   // the kinds of module, apart from the modules of the blueprint (Task 19)
    "  outcome: ok",
    "  graph: ok",
    "  evidence: no verdict: provenance (git-ai): not installed",   // doctor names the connector to fix
    "  check: ok",
    "  review: ok",
    "  person-review: ok",
    "host cli: fires nothing of its own (loopkit fire reports any trigger); carries to stdout",   // the hosts in use (Task 16b)
    "host fixture-host: fires turn-end, change, steps, commit; carries to worker, orchestrator",
    "blueprint in use: the base's blueprint (none: the base has no blueprint)",   // where the blueprint comes from (Task 17a)
    "module review (kind review), on close, blocks done: ok",   // no blueprint: the review row it implies (Task 16a)
    "lines written: not known: provenance (git-ai): not installed",
  ]);
  k.world.connectors.splice(6, 1, connector("git-ai", "provenance", true));
  expect((await runCommand(k.lk, ["doctor"])).text).toEndWith("  evidence: ok\n  check: ok\n  review: ok\n  person-review: ok\nhost cli: fires nothing of its own (loopkit fire reports any trigger); carries to stdout\nhost fixture-host: fires turn-end, change, steps, commit; carries to worker, orchestrator\nblueprint in use: the base's blueprint (none: the base has no blueprint)\nmodule review (kind review), on close, blocks done: ok\nlines written: by agents 0, by people 0; conflicting 0 (git-ai says a person wrote them, loopkit's records say an agent); unknown 0 (no author recorded)");
});
test("doctor: one line per blueprint row: its name, module, triggers, mode and health; a refused row says why", async () => {
  const k = await started();
  k.files.set(".loopkit/blueprint.json", JSON.stringify({ checks: [{ name: "tests", tool: "fake", run: ["t"], when: ["src/**"] }],
    modules: [{ name: "lint", uses: "check", with: { tool: "nope", run: ["l"] } }, { name: "odd", uses: "nowhere" }, { name: "bad" }] }));
  const rows = (await runCommand(k.lk, ["doctor"])).text.split("\n").filter(l => l.startsWith("module "));
  expect(rows).toEqual([
    "module tests (kind check), on turn-end, close, blocks done: ok",
    "module lint (kind check), on turn-end, close, blocks done: no verdict: no tool named nope is set up",
    "module odd (kind nowhere), on close, blocks done: no verdict: no kind of module named nowhere",
    "module review (kind review), on close, blocks done: ok",
    "module bad: refused: bad: needs uses, the kind of module it is",
  ]);
});
test("commands: only commands that add no record skip the actor's name", () => {
  for (const argv of [["doctor"], ["item", "show"], ["iter", "list", "--item", "x"], ["focus", "a", "b"], ["check"], ["review", "--model"]]) expect(recordsNothing(argv)).toBe(true);
  for (const argv of [["evidence", "add", "x"], ["item", "approve"], ["iter", "start", "t"], ["decide", "a", "b"], [], ["doctors"], ["review", "--person", "--delivered", "d1"]])
    expect(recordsNothing(argv)).toBe(false);
});
test("doctor: exits 0 whatever the connectors report, and when the store cannot be read", async () => {
  const k = await started();
  k.world.connectors.push({ name: "broken", kind: "provenance", check: async () => { throw new Error("crashed"); } },
    connector("down", "vcs", false, "unreachable"));
  const r = await runCommand(k.lk, ["doctor"]);
  expect(r.code).toBe(0);
  expect(r.text).toContain("provenance broken: not ok: crashed");
  k.store.read = async () => { throw new Error("store unreadable"); };
  const failed = await runCommand(k.lk, ["doctor"]);
  expect(failed.code).toBe(0);
  expect(failed.text).toStartWith("store memory: ok");
  expect(failed.text).toEndWith("lines written: not known: store unreadable");
});

test("needs: with several unhealthy connectors of one kind, each detail names its connector; a lone one speaks for itself", async () => {
  expect(await needs([connector("a", "model", false, "not installed"), connector("b", "model", false, "no model is set")], ["model"]))
    .toBe("model (a): not installed; model (b): no model is set");
  expect(await needs([connector("a", "model", false, "not installed")], ["model"])).toBe("not installed");
  expect(await needs([connector("a", "model", false, "not installed")], ["model"], true)).toBe("model (a): not installed");   // doctor's form
  expect(await needs([connector("a", "model", false, "not installed"), connector("b", "model", true)], ["model"])).toBeUndefined();
});
