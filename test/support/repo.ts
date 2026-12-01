import { execSync } from "node:child_process";

/** Runs a shell command in the repo root and returns trimmed stdout. */
export const sh = (cmd: string): string => execSync(cmd, { encoding: "utf8" }).trim();
