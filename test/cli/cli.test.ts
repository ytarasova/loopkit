import { afterAll, expect, test } from "bun:test";
import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { removeTempRepos, tempRepo } from "../support/repo";

afterAll(removeTempRepos);

const CLI = resolve("src/cli.ts");
// Runs the CLI as a person at a terminal (a pty from script) with no LOOPKIT_NAME and no gh login, or with `set`.
const asPerson = (cwd: string, args: string[], set: Record<string, string> = {}) => {
  const env: Record<string, string | undefined> = { ...process.env, GH_CONFIG_DIR: mkdtempSync(join(tmpdir(), "loopkit-gh-")) };
  for (const k of ["CLAUDECODE", "LOOPKIT_NAME", "LOOPKIT_ACTOR", "GH_TOKEN", "GITHUB_TOKEN"]) delete env[k];
  Object.assign(env, set);
  const cmd = ["bun", CLI, ...args];
  const argv = process.platform === "darwin" ? ["script", "-q", "/dev/null", ...cmd]
    : ["script", "-qec", cmd.map(a => `'${a}'`).join(" "), "/dev/null"];
  const r = Bun.spawnSync(argv, { cwd, env, stdin: Bun.file("/dev/null") });
  return { code: r.exitCode, out: r.stdout.toString() };
};

test("cli: doctor runs for a person with no name set; a command that records still asks for one", async () => {
  const repo = await tempRepo();
  const doctor = asPerson(repo.cwd, ["doctor"]);
  expect(doctor.out).not.toContain("LOOPKIT_NAME");
  expect(doctor.code).toBe(0);
  const recording = asPerson(repo.cwd, ["item", "new", "--ask", "x", "--done", "y"]);
  expect(recording.out).toContain("set LOOPKIT_NAME");
  expect(recording.code).toBe(1);
});

test("cli: at a terminal, a command with no screen and a refusal print no control character from record text", async () => {
  const repo = await tempRepo();
  const evil = "evil \x1b]0;pwned\x07 \x1b[2J title";
  const as = { LOOPKIT_NAME: "fixture", NO_COLOR: "1" };
  expect(asPerson(repo.cwd, ["item", "new", "--ask", evil, "--done", "one"], as).code).toBe(0);
  const outs = [asPerson(repo.cwd, ["iter", "start", evil], as), asPerson(repo.cwd, ["item", "approve"], as), asPerson(repo.cwd, ["decide", evil, evil, "--why", evil], as)];
  for (const { out } of outs) {
    expect(out).toContain("evil ]0;pwned [2J title");
    expect(out).not.toMatch(/\x1b\]|\x07|\x1b\[2J/);
  }
  const piped = Bun.spawnSync(["bun", CLI, "item", "show"], { cwd: repo.cwd, env: { ...process.env, LOOPKIT_ACTOR: "agent" } }).stdout.toString();
  expect(piped).toContain(evil);                                                  // a pipe gets the text as recorded
});

test("cli: through a pipe, brief, report and report --summary print the plain text, whatever the color settings", async () => {
  const repo = await tempRepo();
  const env = { ...process.env, LOOPKIT_ACTOR: "agent", FORCE_COLOR: "1", NO_COLOR: "", TERM: "xterm-256color" };
  const run = (args: string[], extra = {}) => Bun.spawnSync(["bun", CLI, ...args], { cwd: repo.cwd, env: { ...env, ...extra } }).stdout.toString();
  run(["item", "new", "--ask", "pipe\nsecond line", "--done", "one", "--done", "two"]);
  const { repoKit } = await import("../support/repo-kit");
  const { runCommand } = await import("../../src/core/commands");
  for (const args of [["brief"], ["report"], ["report", "--summary"]])
    for (const extra of [{}, { NO_COLOR: "1" }]) {
      const out = run(args, extra);
      expect(out).not.toContain("\x1b");
      expect(out).toBe(`${(await runCommand(repoKit(repo.cwd), args)).text}\n`);
    }
}, 60000);
