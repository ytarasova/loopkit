import { execSync } from "node:child_process";
import { mkdirSync, mkdtempSync, realpathSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";

/** Runs a shell command (in cwd, default the process's folder) and returns trimmed stdout. */
export const sh = (cmd: string, cwd?: string): string => execSync(cmd, { encoding: "utf8", cwd }).trim();

/** A fresh git repo with one commit by the fixture identity. */
export async function tempRepo() {
  const cwd = realpathSync(mkdtempSync(join(tmpdir(), "loopkit-")));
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
