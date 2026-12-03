import { afterAll, expect, test } from "bun:test";
import { brief } from "../../src/core/brief";
import { done, judgeName, LINE } from "../../src/core/words";
import { runCommand } from "../../src/core/commands";
import { AGENT, kit, PERSON, says, stored } from "../support/kit";
import type { LkRecord } from "../../src/core/records";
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
  for (const p of ["`Reset a password`\n`from the login page`", "d1", done(0, 2), `d2 \`an email is sent\`: ${LINE.findings.mark} ${LINE.findings.word}`, "no email is sent", "use refs", "they travel with the repo", "fixture-agent",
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

test("brief: status first, then what needs the owner, the next iteration under its open parents, a standing blueprint judgement and a provenance conflict", async () => {
  const k = kit();
  await k.lk.newItem("Ship the thing", ["one"]);
  const part = await k.lk.startIteration("build the part");
  const leaf = await k.lk.startIteration("the leaf");
  await k.lk.focus({ item: (await k.lk.focus()).item, iteration: part.id });   // focus left on a parent with an open part
  k.world.note = "facts"; k.world.wrote = "human";
  await k.lk.addEvidence("commit:a1");                                 // an agent adds what the source says a person wrote
  k.world.connectors.splice(k.world.connectors.findIndex(c => c.kind === "vcs"), 1,
    { name: "git", kind: "vcs", check: async () => ({ ok: false, detail: "not in a work tree" }) });
  await k.lk.check();                                                  // a manual check: the blueprint judgement stands
  const text = await k.lk.brief();
  expect(text.split("\n")[0]).toContain("not done");
  const at = (s: string) => { const i = text.indexOf(s); expect(i).toBeGreaterThanOrEqual(0); return i; };
  expect(at("Ship the thing")).toBeLessThan(at("the outcome is not approved"));
  expect(at("the outcome is not approved")).toBeLessThan(at("Focused: 1.1 `build the part`"));
  expect(text).toContain("Next: 1.1.1 `the leaf`");
  expect(text).toContain("cannot check: not in a work tree");
  expect(text).toContain("`commit:a1`: who wrote it is in doubt");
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

test("brief: with only the root open, nothing is planned: the lines not delivered and how to start one", async () => {
  const k = kit();
  await k.lk.newItem("Ship the thing\nand more", ["one", "two"]);
  const s = await k.lk.state();
  const text = await k.lk.brief();
  expect(text.split("\n")[0]).toBe("# `Ship the thing`: not done");                        // the ask's first line, not the item id
  expect(text).toContain(`Next: nothing planned in the records. Lines not yet: d1, d2. Start one with \`loopkit iter start <title> --parent 1\`.`);
  expect(text).toContain("the owner runs loopkit item approve --version o1; an agent cannot");
  expect(s.outcome.id).not.toBe("o1");                                   // the stored id stays in the records
  expect(text).toContain("loopkit report                          the whole picture; loopkit trace");
});

test("brief: a part closed under the focus still shows the open iterations above it, and recently closed shows the why", async () => {
  const k = kit();
  await k.lk.newItem("Ship the thing", ["one"]);
  const mid = await k.lk.startIteration("mid");
  const leaf = await k.lk.startIteration("leaf");
  const item = (await k.lk.focus()).item!;
  // A close the gate would refuse, written straight to the store: the walk goes past it to the root.
  await k.store.append(item, stored<LkRecord[]>([{ kind: "close", iteration: mid.id, as: "done", why: "mid built", id: "c-mid-0", at: "2026-12-01T05:00:00.000Z", by: { kind: "agent", name: "x" }, links: [mid.id] }]));
  const text = await k.lk.brief();
  expect(text).toContain("Focused: 1.1.1 `leaf`");
  expect(text).toContain("  under: 1 `Ship the thing`");
  expect(text).toContain("## Recently closed, done\n- 1.1 `mid`: `mid built`");
});

test("brief: stale evidence and work judged unpinned are listed to look at again", async () => {
  const k = kit();
  await k.lk.newItem("Ship the thing", ["one"]);
  k.files.set("spec.md", "v1"); await k.lk.addEvidence("spec.md");
  k.world.unpinned = "uncommitted changes";
  await k.lk.modelReview();
  k.files.set("spec.md", "v2");
  const text = await k.lk.brief();
  expect(text).toMatch(/: out of date: the work changed since it was reviewed; add the evidence again/);   // the cause, always (owner, 2026-12-02)
  expect(text).toContain(`${judgeName({ judge: { kind: "model", name: "review" } })} judged work that could still change (\`uncommitted changes\`)`);
});

test("brief: a judgement id the records do not hold is left out, not thrown on", async () => {
  const k = kit();
  await k.lk.newItem("Ship the thing", ["one"]);
  k.files.set("spec.md", "v1"); await k.lk.addEvidence("spec.md");
  k.world.answer = says({}, { findings: ["a finding"] });
  await k.lk.modelReview();
  const s = await k.lk.state(), records = await k.records();
  expect(() => brief(s, records.filter(r => r.kind !== "judgement"), s.iterations[0]!.iteration.id)).not.toThrow();
});

test("brief: every section full past its cap stays within 150 lines and keeps the commands", async () => {
  const k = kit();
  await k.lk.newItem(Array.from({ length: 12 }, (_, i) => `ask line ${i}`).join("\n"), Array.from({ length: 22 }, (_, i) => `line ${i}`));
  for (let i = 0; i < 11; i++) await k.lk.decide(`thing ${i}`, "x", "y");
  for (let i = 0; i < 9; i++) { await k.lk.startIteration(`dropped ${i}`); await k.lk.closeIteration("not-used", "no"); }
  k.world.answer = says({});
  for (let i = 0; i < 6; i++) {
    await k.lk.startIteration(`done ${i}`); k.files.set(`done${i}.md`, "v1"); await k.lk.addEvidence(`done${i}.md`);
    expect((await k.lk.closeIteration("done", "built")).closed).toBeDefined();
  }
  k.world.unpinned = "uncommitted changes";
  for (let i = 0; i < 9; i++) {                                         // a chain, each under the last
    await k.lk.startIteration(`deep ${i}`); k.files.set(`deep${i}.md`, "v1"); await k.lk.addEvidence(`deep${i}.md`);
    k.world.answer = says({}, { findings: [`finding ${i}a`, `finding ${i}b`], extras: [`extra ${i}`] });
    await k.lk.modelReview();
  }
  const text = await k.lk.brief();
  expect(text.split("\n").length).toBeLessThanOrEqual(150);
  for (const p of ["… (loopkit item show)", "- … 2 more: loopkit trace", "more across", "- … 3 more: loopkit report\n",
    "- … 1 more: loopkit iter list", "- … 1 more: loopkit trace", "loopkit iter close --done"]) expect(text).toContain(p);
});

test("brief: a focused iteration closed not used, and the close itself, say so in words, never the raw close kind", async () => {
  const k = kit();
  await k.lk.newItem("ask", ["one"]);
  const it = await k.lk.startIteration("a try");
  const closed = await runCommand(k.lk, ["iter", "close", "--not-used", "--why", "went another way"]);
  expect(closed.text).toBe("1.1 closed, not used");
  await k.lk.focus({ item: (await k.lk.focus()).item, iteration: it.id });
  const text = await k.lk.brief();
  expect(text).toContain("Focused: 1.1 `a try` (");
  expect(text).toContain("), closed, not used");
  expect(text).not.toMatch(/(?<![-\w])not-used\b/);
});

test("brief: every line of record text is at most 240 characters as Markdown shows it, the heading's ask included", async () => {
  const k = kit();
  await k.lk.newItem(`${"a".repeat(400)} \`x\`\n${"b".repeat(400)}`, [`${"c".repeat(400)} \`y\``]);
  const [heading, ...rest] = (await k.lk.brief()).split("\n");
  expect(heading!.length).toBeLessThanOrEqual("# ".length + 240 + ": not done".length);   // the ask's first line, cut, under its mark and before its status
  expect(rest.filter(l => l.length > "- ".length + 240)).toEqual([]);   // a list mark, then the item cut to 240
});

test("brief: a blank line of the ask shows as a blank line, never an empty quote, as item show and the report show it", async () => {
  const k = kit();
  await k.lk.newItem("Ship the thing\n\nand more", ["one"]);
  const brief = await k.lk.brief(), show = (await runCommand(k.lk, ["item", "show"])).text;
  expect(brief).toContain("## Ask\n`Ship the thing`\n\n`and more`\n");
  expect(show).toContain("  “Ship the thing”\n\n  “and more”\n");
  for (const t of [brief, show, await k.lk.report("md")]) expect(t).not.toMatch(/“”|(?<!`)``(?!`)/);   // an empty quote or code span; a fence is three
});
