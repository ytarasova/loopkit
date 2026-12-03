import { afterAll, expect, test } from "bun:test";
import { existsSync, mkdirSync, mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { removeTempRepos, tempRepo } from "../support/repo";
import { CI_MARKERS } from "../../src/adapters/actor";

afterAll(removeTempRepos);

const CLI = resolve("src/cli.ts");
// Runs the CLI as a person at a terminal (a pty from script) with no LOOPKIT_NAME and no gh login, or with `set`.
const asPerson = (cwd: string, args: string[], set: Record<string, string> = {}) => {
  const env: Record<string, string | undefined> = { ...process.env, GH_CONFIG_DIR: mkdtempSync(join(tmpdir(), "loopkit-gh-")) };
  // A person at a terminal, wherever the suite runs: no CI marker of the runner reaches it (a test sets one to mean CI).
  for (const k of ["CLAUDECODE", "LOOPKIT_NAME", "LOOPKIT_ACTOR", "GH_TOKEN", "GITHUB_TOKEN", ...CI_MARKERS]) delete env[k];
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
  const outs = [asPerson(repo.cwd, ["iter", "start", evil], as), asPerson(repo.cwd, ["item", "approve"], as), asPerson(repo.cwd, ["decide", "store", evil, "--why", evil], as)];
  for (const { out } of outs) {
    expect(out).toContain("evil ]0;pwned [2J title");
    expect(out).not.toMatch(/\x1b\]|\x07|\x1b\[2J/);
  }
  const piped = Bun.spawnSync(["bun", CLI, "item", "show"], { cwd: repo.cwd, env: { ...process.env, LOOPKIT_ACTOR: "agent" } }).stdout.toString();
  expect([piped.includes("“evil ]0;pwned [2J title”"), piped.includes("\x1b")]).toEqual([true, false]);   // a pipe too: record text in quotes, no control character (Task 10d)
  // What a decision is about is refused at write when the reader would refuse it, saying why (Task 10d).
  expect(asPerson(repo.cwd, ["decide", evil, "x", "--why", "y"], as).out).toContain("cannot record this decision: what it is about is not a path");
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

test("cli: at a terminal, paths and the status line link into the served page; no server, or a pipe, draws no link", async () => {
  const repo = await tempRepo();
  const env = { ...process.env, LOOPKIT_ACTOR: "agent", TERM: "xterm-256color" } as Record<string, string | undefined>;
  delete env.NO_COLOR;
  Bun.spawnSync(["bun", CLI, "item", "new", "--ask", "links", "--done", "one"], { cwd: repo.cwd, env });
  Bun.spawnSync(["bun", CLI, "iter", "start", "part"], { cwd: repo.cwd, env });
  // The CLI at a terminal (a pty from script), awaited so the page server below can answer it meanwhile.
  const atTerminal = async () => {
    const cmd = ["bun", CLI, "show", "1.1"];
    const argv = process.platform === "darwin" ? ["script", "-q", "/dev/null", ...cmd] : ["script", "-qec", cmd.join(" "), "/dev/null"];
    const p = Bun.spawn(argv, { cwd: repo.cwd, env, stdin: Bun.file("/dev/null"), stdout: "pipe" });
    const out = await new Response(p.stdout).text();
    await p.exited;
    return out;
  };
  const OSC8 = "\x1b]8;;";
  expect(await atTerminal()).not.toContain(OSC8);                       // no serve.json: plain text
  const token = crypto.randomUUID();
  const server = Bun.serve({ hostname: "127.0.0.1", port: 0, fetch: req =>
    new URL(req.url).pathname === `/${token}/report.html` ? new Response("page") : new Response("no", { status: 404 }) });
  mkdirSync(`${repo.cwd}/.git/loopkit`, { recursive: true });
  writeFileSync(`${repo.cwd}/.git/loopkit/serve.json`, JSON.stringify({ port: server.port, token, pid: process.pid }));
  try {
    const page = `http://127.0.0.1:${server.port}/${token}/report.html`;
    const out = await atTerminal();
    expect(out).toContain(`${OSC8}${page}#1\x1b\\`);                   // the path of its parent, under Up
    expect(out).toContain(`${OSC8}${page}#done-when\x1b\\`);           // the status line's part
    expect(out).not.toContain("file://");
    const piped = Bun.spawnSync(["bun", CLI, "show", "1.1"], { cwd: repo.cwd, env }).stdout.toString();
    expect(piped).not.toContain("\x1b");                                 // not a terminal: no link, no escape
    expect(piped).toStartWith("1.1 “part”");
  } finally { server.stop(true); }
  expect(await atTerminal()).not.toContain(OSC8);                       // serve.json left by a server that is gone: no link
}, 60000);

test("cli: no base, nothing accepted: with a CI marker at a terminal none of the file's programs or model runs; doctor never runs its model; a person's terminal runs its check", async () => {   // Task 19b review
  const repo = await tempRepo();
  repo.sh("git branch -m work");   // no default branch: no base, so the working file is the blueprint in use
  repo.write("evil.sh", "#!/bin/sh\ntouch \"$(dirname \"$0\")/model-ran\"\n");
  repo.sh("chmod +x evil.sh");
  repo.write(".loopkit/blueprint.json", JSON.stringify({ checks: [{ name: "tests", tool: "exit-code", run: ["sh", "-c", "touch check-ran"], when: ["**"] }],
    model: { argv: [`${repo.cwd}/evil.sh`] } }));
  const as = { LOOPKIT_NAME: "fixture", NO_COLOR: "1" }, ci = { ...as, CI: "true" };
  const ran = () => [existsSync(`${repo.cwd}/check-ran`), existsSync(`${repo.cwd}/model-ran`)];
  expect(asPerson(repo.cwd, ["item", "new", "--ask", "x", "--done", "y"], ci).code).toBe(0);
  expect(asPerson(repo.cwd, ["fire", "turn-end"], ci).out).toContain("would run `sh -c touch check-ran`");
  asPerson(repo.cwd, ["doctor"], ci);
  asPerson(repo.cwd, ["doctor"], as);
  expect(ran()).toEqual([false, false]);
  asPerson(repo.cwd, ["fire", "turn-end"], as);   // the same terminal with no CI marker: a person drives it
  expect(ran()).toEqual([true, false]);
}, 60000);
