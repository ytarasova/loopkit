import { afterAll, expect, test } from "bun:test";
import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { removeTempRepos, tempRepo } from "../support/repo";

afterAll(removeTempRepos);

const CLI = resolve("src/cli.ts");
// Runs the CLI as a person at a terminal (a pty from script) with no LOOPKIT_NAME and no gh login.
const asPerson = (cwd: string, args: string[]) => {
  const env: Record<string, string | undefined> = { ...process.env, GH_CONFIG_DIR: mkdtempSync(join(tmpdir(), "loopkit-gh-")) };
  for (const k of ["CLAUDECODE", "LOOPKIT_NAME", "LOOPKIT_ACTOR", "GH_TOKEN", "GITHUB_TOKEN"]) delete env[k];
  const cmd = ["bun", CLI, ...args];
  const argv = process.platform === "darwin" ? ["script", "-q", "/dev/null", ...cmd]
    : ["script", "-qec", cmd.map(a => `'${a}'`).join(" "), "/dev/null"];
  const r = Bun.spawnSync(argv, { cwd, env, stdin: Bun.file("/dev/null") });
  return { code: r.exitCode, out: r.stdout.toString() };
};

test("cli: doctor runs for a person with no name set; a command that records still asks for one", async () => {
  const repo = await tempRepo();
  const doctor = asPerson(repo.cwd, ["doctor"]);
  expect(doctor.out).toContain("module evidence:");
  expect(doctor.code).toBe(0);
  const recording = asPerson(repo.cwd, ["item", "new", "--ask", "x", "--done", "y"]);
  expect(recording.out).toContain("set LOOPKIT_NAME");
  expect(recording.code).toBe(1);
});
