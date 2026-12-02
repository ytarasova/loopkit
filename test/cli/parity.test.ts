import { afterAll, expect, test } from "bun:test";
import { readFileSync } from "node:fs";
import { bunProc } from "../../src/adapters/proc-bun";
import { AGENT } from "../support/kit";
import { removeTempRepos, tempRepo } from "../support/repo";

afterAll(removeTempRepos);

test("cli: check from a terminal writes the same judgement the mod path writes", async () => {   // P13
  const repo = await tempRepo();
  repo.write(".loopkit/config.json", JSON.stringify({ checks: [{ name: "tests", tool: "bun-test",
    run: ["sh", "-c", "echo ' 1 pass'; echo ' 0 fail'"], when: ["src/**"] }], model: { argv: [] } }));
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
  await lk.check();
  const all = (await store.read((await store.focus()).item!)).records;
  const [a, b] = all.filter(r => r.kind === "judgement").map(j =>
    ({ judge: j.judge, status: j.status, findings: j.findings, lines: j.lines, evidence: j.evidence, floor: j.floor, unpinned: j.unpinned }));
  expect(a!.status).toBe("clean");
  expect(b).toEqual(a);
});

test("mod: neither the hook module nor the bundle uses a process global", () => {
  for (const f of ["hooks/loopkit.ts", "hooks/core.js"])
    expect(readFileSync(`${import.meta.dir}/../../mod/${f}`, "utf8")).not.toMatch(/(^|[^$\w.])process\./m);
});
