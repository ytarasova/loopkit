import { afterAll, expect, test } from "bun:test";
import { readFileSync } from "node:fs";
import { bunProc } from "../../src/adapters/proc-bun";
import { AGENT } from "../support/kit";
import { removeTempRepos, tempRepo } from "../support/repo";

afterAll(removeTempRepos);

test("cli: check from a terminal writes the same judgement the mod path writes", async () => {   // P13
  const repo = await tempRepo();
  // The blueprint is the base's (origin/main has it), so it judges wherever no person drives: an agent's CLI here.
  repo.write(".loopkit/blueprint.json", JSON.stringify({ checks: [{ name: "tests", tool: "bun-test",
    run: ["sh", "-c", "echo ' 1 pass'; echo ' 0 fail'"], when: ["src/**"] }], model: { argv: [] } }));
  repo.sh("git add -A && git commit -q -m blueprint && git update-ref refs/remotes/origin/main HEAD && git checkout -q -b work");
  repo.write("src/a.ts", "1");
  const cli = `LOOPKIT_ACTOR=agent bun ${import.meta.dir}/../../src/cli.ts`;
  repo.sh(`${cli} item new --ask parity --done one`);
  repo.sh(`${cli} check`);
  const core = await import("../../mod/hooks/core.js");                 // the bundle the mod runs
  const proc = bunProc(repo.cwd);                                        // stands in for $.process.run
  const store = core.gitRefsStore(proc);
  const lk = core.createLoopkit({ ...core.registry(proc, { name: "bun", kind: "process", check: async () => ({ ok: true, detail: "" }) }),
    store, proc, artifacts: core.gitArtifacts(proc, (v: string) => core.noteFor(proc, v)),
    model: { ask: async () => ({ text: "" }) }, now: () => new Date(), actor: AGENT, readers: core.readers });
  const read = async () => (await store.read((await store.focus()).item!)).records;
  const before = await read();
  const fromCli = before.filter(r => r.kind === "judgement");
  // The bundle computes the same working state and blueprint, so the terminal's judgement stands for it: no run, no record.
  expect(await lk.check()).toEqual(fromCli);
  expect(fromCli).toMatchObject([{ status: "clean" }]);
  expect(await read()).toEqual(before);
  // On a changed working state the bundle runs the check itself, and judges as the terminal did.
  repo.write("src/a.ts", "2");
  const [own] = await lk.check();
  const fields = (j: typeof own) => ({ judge: j!.judge, status: j!.status, findings: j!.findings, lines: j!.lines, blueprint: j!.blueprint,
    unpinned: j!.unpinned, startedBy: j!.startedBy, iteration: j!.iteration });
  expect(own!.id).not.toBe(fromCli[0]!.id);
  expect(own!.evidence).not.toEqual(fromCli[0]!.evidence);   // a new working state, recorded as its own evidence
  expect(fields(own)).toEqual(fields(fromCli[0] as typeof own));
});

test("mod: neither the hook module nor the bundle uses a process global", () => {
  for (const f of ["hooks/loopkit.ts", "hooks/core.js"])
    expect(readFileSync(`${import.meta.dir}/../../mod/${f}`, "utf8")).not.toMatch(/(^|[^$\w.])process\./m);
});
