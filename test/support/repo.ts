import { execSync } from "node:child_process";
import { mkdirSync, mkdtempSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";

// Every git run from the tests, through sh or a spawned Proc, sees no global or system config.
// Bun hands a child these runtime changes only when env is passed explicitly, as sh and bunProc do.
process.env.GIT_CONFIG_GLOBAL = "/dev/null";
process.env.GIT_CONFIG_NOSYSTEM = "1";

/** Runs a shell command (in cwd, default the process's folder) and returns trimmed stdout. */
export const sh = (cmd: string, cwd?: string): string => execSync(cmd, { encoding: "utf8", cwd, env: process.env }).trim();

const made: string[] = [];
/** Removes every folder tempRepo made, with any `${cwd}-wt` worktree beside the repo. Call from afterAll. */
export const removeTempRepos = () => { for (const d of made.splice(0)) rmSync(d, { recursive: true, force: true }); };

/** A fresh git repo with one commit by the fixture identity. */
export async function tempRepo() {
  const parent = realpathSync(mkdtempSync(join(tmpdir(), "loopkit-")));
  made.push(parent);
  const cwd = join(parent, "repo");
  mkdirSync(cwd);
  const run = (cmd: string) => sh(cmd, cwd);
  const write = (path: string, text: string) => {
    mkdirSync(dirname(join(cwd, path)), { recursive: true });
    writeFileSync(join(cwd, path), text);
  };
  run("git init -q && git config user.name fixture && git config user.email fixture@example.invalid && git config commit.gpgsign false");
  write("README.md", "fixture\n");
  run("git add -A && git commit -q -m init");
  return { cwd, sh: run, write };
}
