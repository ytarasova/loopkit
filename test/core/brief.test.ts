import { afterAll, expect, test } from "bun:test";
import { runCommand } from "../../src/core/commands";
import { AGENT, kit, PERSON, says } from "../support/kit";
import { removeTempRepos, tempRepo } from "../support/repo";
import { repoKit } from "../support/repo-kit";

afterAll(removeTempRepos);

test("brief: a new process with only the repo gets the ask, line status, open findings, decisions and what was closed", async () => {   // P6
  const repo = await tempRepo();
  const ask = "Reset a password\nfrom the login page";
  const a = repoKit(repo.cwd);
  await a.newItem(ask, ["a user can reset a password", "an email is sent"]);
  await repoKit(repo.cwd, PERSON).approve((await a.outcome()).id);
  await a.decide("store", "use refs", "they travel with the repo");
  await a.startIteration("try plain files");
  await a.closeIteration("not-used", "refs are simpler");
  repo.write("spec.md", "v1"); await a.addEvidence("spec.md");
  await repoKit(repo.cwd, AGENT, says({ d1: "delivered", d2: "contradicted" }, { findings: ["no email is sent"] })).modelReview();
  const text = await repoKit(repo.cwd).brief();                        // nothing carried over but the repo
  for (const p of [ask, "d1", "delivered", "d2", "no email is sent", "use refs", "they travel with the repo", "fixture-agent",
    "try plain files", "refs are simpler", "loopkit iter close --done"]) expect(text).toContain(p);
});

test("brief: no focused work item says so and exits 0", async () => {                          // Review Focus
  const k = kit();
  expect(await k.lk.brief()).toBe("loopkit: no work item");
  expect(await runCommand(k.lk, ["brief"])).toEqual({ text: "loopkit: no work item", code: 0 });
});

test("brief: stays within 150 lines for an item with 200 records", async () => {
  const k = kit();
  await k.lk.newItem("ask", ["one"]);
  for (let i = 0; i < 200; i++) await k.lk.decide(`thing ${i}`, "x", "y");
  const text = await k.lk.brief();
  expect(text.split("\n").length).toBeLessThanOrEqual(150);
  expect(text).toContain("thing 199");                                 // the recent ones
  expect(text).toContain("loopkit iter close --done");                 // the commands survive the cut
});

test("brief: status first, then what needs the owner, the next iteration under its open parents, a standing floor judgement and a provenance conflict", async () => {
  const k = kit();
  await k.lk.newItem("Ship the thing", ["one"]);
  const part = await k.lk.startIteration("build the part");
  const leaf = await k.lk.startIteration("the leaf");
  await k.lk.focus({ item: (await k.lk.focus()).item, iteration: part.id });   // focus left on a parent with an open part
  k.world.note = "facts"; k.world.wrote = "human";
  await k.lk.addEvidence("commit:a1");                                 // an agent adds what the source says a person wrote
  k.world.connectors.splice(k.world.connectors.findIndex(c => c.kind === "vcs"), 1,
    { name: "git", kind: "vcs", check: async () => ({ ok: false, detail: "not in a work tree" }) });
  await k.lk.check();                                                  // a manual check: the floor judgement stands
  const text = await k.lk.brief();
  expect(text.split("\n")[0]).toContain("not done");
  const at = (s: string) => { const i = text.indexOf(s); expect(i).toBeGreaterThanOrEqual(0); return i; };
  expect(at("Ship the thing")).toBeLessThan(at("the outcome is not approved"));
  expect(at("the outcome is not approved")).toBeLessThan(at(`Focused: ${part.id} build the part`));
  expect(text).toContain(`Next: ${leaf.id} the leaf`);
  expect(text).toContain("cannot check: vcs: git: not in a work tree");
  expect(text).toContain("commit:a1: provenance conflict");
});

test("brief: open findings and unchecked judgements are newest first together", async () => {
  const k = kit();
  await k.lk.newItem("Ship the thing", ["one"]);
  k.files.set("spec.md", "v1"); await k.lk.addEvidence("spec.md");
  k.world.answer = says({}, { findings: ["the older finding"] });
  await k.lk.modelReview();
  k.world.connectors.splice(k.world.connectors.findIndex(c => c.kind === "vcs"), 1,
    { name: "git", kind: "vcs", check: async () => ({ ok: false, detail: "not in a work tree" }) });
  await k.lk.check();
  const text = await k.lk.brief();
  expect(text.indexOf("cannot check: vcs")).toBeLessThan(text.indexOf("the older finding"));
});
