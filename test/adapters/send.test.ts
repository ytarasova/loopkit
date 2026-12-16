// The CLI's transport to a parent (LOOPKIT_SEND) and its code host's word on a pull request (gh).
import { afterAll, expect, test } from "bun:test";
import { existsSync, mkdtempSync, realpathSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { bunProc } from "../../src/adapters/proc-bun";
import { ghMerged, sendFrom } from "../../src/adapters/send";
import type { Proc, ProcResult } from "../../src/core/ports";
import { removeTempRepos, tempRepo } from "../support/repo";

afterAll(removeTempRepos);

test("send: LOOPKIT_SEND runs as argv with the parent and the text as two more words; nothing reaches a shell", async () => {
  const dir = realpathSync(mkdtempSync(join(tmpdir(), "loopkit-send-")));
  const send = sendFrom({ LOOPKIT_SEND: '["echo"]' }, bunProc(dir))!;
  const r = await send("loopkit-orchestrator", "x; touch pwned $(touch pwned2) `touch pwned3`");
  expect(r).toEqual({ ok: true, detail: "loopkit-orchestrator x; touch pwned $(touch pwned2) `touch pwned3`" });
  for (const f of ["pwned", "pwned2", "pwned3"]) expect(existsSync(join(dir, f))).toBe(false);
});

test("send: unset is no transport; a bad setting, a failing or missing program is not delivered, saying why", async () => {
  const proc = bunProc(tmpdir());
  expect(sendFrom({}, proc)).toBeUndefined();
  expect(sendFrom({ LOOPKIT_SEND: "" }, proc)).toBeUndefined();
  for (const bad of ["ade send", "[]", '["ade", 1]', '[""]', "{}"])
    expect((await sendFrom({ LOOPKIT_SEND: bad }, proc)!("p", "t")).detail).toContain("not a JSON list of words");
  expect(await sendFrom({ LOOPKIT_SEND: '["sh", "-c", "echo no session named $0 >&2; exit 3"]' }, proc)!("p", "t"))
    .toEqual({ ok: false, detail: "sh exited 3: no session named p" });
  expect(await sendFrom({ LOOPKIT_SEND: '["no-such-program-loopkit"]' }, proc)!("p", "t"))
    .toEqual({ ok: false, detail: "no-such-program-loopkit exited 127: no-such-program-loopkit: not found" });
});

// gh answers r; git says the top-level folder is /w/x and the checked-out branch is `branch`.
const answering = (r: Partial<ProcResult>, seen: string[][] = [], branch = "kit/x"): Proc => ({ run: async argv => (seen.push(argv),
  argv[0] === "git" ? { code: 0, stdout: argv.includes("--show-toplevel") ? "/w/x\n" : `${branch}\n`, stderr: "", timedOut: false } : { code: 0, stdout: "", stderr: "", timedOut: false, ...r }) });

test("merged: gh pr view MERGED gives the link, the merge commit and the branch to hand over; anything else, why not", async () => {
  const seen: string[][] = [];
  const merged = JSON.stringify({ state: "MERGED", mergeCommit: { oid: "0123456789abcdef0123456789abcdef01234567" }, url: "https://github.com/o/r/pull/7", headRefName: "kit/x" });
  expect(await ghMerged(answering({ stdout: merged }, seen))("7")).toEqual({ text: "merged: https://github.com/o/r/pull/7 at 0123456789abcdef0123456789abcdef01234567", place: "the worktree /w/x on branch kit/x" });
  expect(seen).toEqual([["gh", "pr", "view", "7", "--json", "state,mergeCommit,url,headRefName"], ["git", "rev-parse", "--abbrev-ref", "HEAD"], ["git", "rev-parse", "--show-toplevel"]]);
  // the place is where this goal works, not the pull request's head branch
  const other = JSON.stringify({ state: "MERGED", mergeCommit: { oid: "0123456789abcdef0123456789abcdef01234567" }, url: "https://github.com/o/r/pull/7", headRefName: "kit/x" });
  expect(await ghMerged(answering({ stdout: other }, [], "kit/x"))("7")).toMatchObject({ place: expect.stringContaining("/w/x") });
  const failing: Proc = { run: async argv => argv[0] === "git" && argv.includes("--show-toplevel") ? { code: 128, stdout: "", stderr: "", timedOut: false } : answering({ stdout: merged }).run(argv) };
  expect("why" in await ghMerged(failing)("7")).toBe(true);
  expect(await ghMerged(answering({ stdout: merged }, [], "kit/other"))("7")).toEqual({ why: "pull request 7 is from branch kit/x, not this worktree's branch kit/other" });
  expect(await ghMerged(answering({ stdout: JSON.stringify({ state: "OPEN", mergeCommit: null }) }))("7")).toEqual({ why: "pull request 7 is OPEN, not merged" });
  expect(await ghMerged(answering({ code: 1, stderr: "no pull requests found" }))("7")).toEqual({ why: "gh pr view 7 exited 1: no pull requests found" });
  expect(await ghMerged(answering({ stdout: "nope" }))("7")).toEqual({ why: "gh pr view 7 did not answer JSON" });
  expect(await ghMerged(answering({ stdout: JSON.stringify({ state: "MERGED", mergeCommit: { oid: "$(x)" }, url: "u", headRefName: "b" }) }))("7"))
    .toEqual({ why: "gh pr view 7 gave no merge commit, link or branch" });
  const never: string[][] = [];
  for (const bad of ["--web", "7; rm -rf /", "https://evil.example/pull/7"]) expect("why" in await ghMerged(answering({}, never))(bad)).toBe(true);
  expect(never).toEqual([]);
});

test("cli: an agent's goal with a parent sends through LOOPKIT_SEND; a failing transport exits 1 and the report says undelivered", async () => {
  const repo = await tempRepo();
  const cli = (args: string[], env: Record<string, string> = {}) => {
    const r = Bun.spawnSync(["bun", resolve("src/cli.ts"), ...args], { cwd: repo.cwd, env: { ...process.env, CLAUDECODE: "1", TMUX: "", ...env }, stdin: "ignore" });
    return { code: r.exitCode, out: r.stdout.toString() + r.stderr.toString() };
  };
  expect(cli(["item", "new", "--ask", "a", "--done", "b", "--id", "goal-x", "--parent", "loopkit-orchestrator"]).code).toBe(0);
  const ok = cli(["send", "decision", "merge now?"], { LOOPKIT_SEND: '["echo"]' });
  expect(ok).toEqual({ code: 0, out: "1.r1 decision to “loopkit-orchestrator”: delivered\n" });
  const bad = cli(["send", "blocker", "stuck"], { LOOPKIT_SEND: '["false"]' });
  expect(bad.code).toBe(1);
  expect(bad.out).toContain("undelivered");
  expect(cli(["send", "blocker", "x", "--to", "chief-of-staff"], { LOOPKIT_SEND: '["echo"]' }).code).toBe(1);
  const brief = cli(["brief"]).out;
  expect(brief).toContain("parent: `loopkit-orchestrator`");
  expect(brief).toContain("last report: 1.r2 blocker to `loopkit-orchestrator`: undelivered: `false exited 1`, at ");
}, 60000);
