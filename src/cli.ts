#!/usr/bin/env bun
import { existsSync } from "node:fs";
import { actorFrom } from "./adapters/actor";
import { readers } from "./adapters/checks";
import { bunProc, bunProcConnector } from "./adapters/proc-bun";
import { ansi, clean, fileUrl, render } from "./adapters/terminal";
import { recordsNothing, runCommand } from "./core/commands";
import { createLoopkit } from "./core/index";
import { registry } from "./registry";

/** The person's name: LOOPKIT_NAME, else the GitHub login. Never an email, never the git user.name. */
async function personName(proc: ReturnType<typeof bunProc>): Promise<string> {
  let login = process.env.LOOPKIT_NAME;
  if (login === undefined) {
    const r = await proc.run(["gh", "api", "user", "--jq", ".login"], { timeoutMs: 15000 });
    login = r.code === 0 ? r.stdout.trim() : "";
  }
  if (!login || login.includes("@")) throw new Error("loopkit: set LOOPKIT_NAME to your name (not an email), or log in with `gh auth login`");
  return login;
}

try {
  const proc = bunProc(process.cwd());
  const tty = process.stdin.isTTY === true;
  // The name is looked up only where actorFrom would answer a person and the command adds a record: never for an
  // agent's run, never for a command that only reads (doctor among them).
  // --pr is the summary's name at the terminal; the core holds no code-host word, so it knows it as --summary.
  const args = process.argv.slice(2);
  const argv = args.filter(a => a !== "--no-color").map(a => a === "--pr" ? "--summary" : a);
  const name = !recordsNothing(argv) && actorFrom(process.env, tty, "").kind === "person" ? await personName(proc) : "";
  const actor = actorFrom(process.env, tty, name);
  const lk = createLoopkit({ ...registry(proc, bunProcConnector(proc)), proc, actor, now: () => new Date(), readers });
  const { text, code, screen } = await runCommand(lk, argv);
  // A person at a terminal reads the screen, colored unless NO_COLOR, --no-color or a dumb terminal says not; a pipe
  // gets the plain text programs and agents read, as recorded. Text with no screen, and an error, reach a terminal with
  // every control character stripped, as a screen does: record text cannot retitle or clear it.
  const env = process.env;
  if (screen && process.stdout.isTTY) {
    const color = !env.NO_COLOR && !args.includes("--no-color") && env.TERM !== "dumb";
    // The report page the mod writes beside its log, where there is one: each segment of a path links into it.
    const dir = color ? (await proc.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"])).stdout.trim() : "";
    const page = dir && existsSync(`${dir}/loopkit/report.html`) ? fileUrl(`${dir}/loopkit/report.html`) : undefined;
    console.log(ansi(render(screen, { width: process.stdout.columns || 100, now: Date.now(), ...(page && { page }),
      charset: env.LOOPKIT_CHARSET === "ascii" ? "ascii" : "unicode" }), color));
  } else console.log(process.stdout.isTTY ? clean(text) : text);
  process.exit(code);
} catch (e) {
  console.error(process.stderr.isTTY ? clean((e as Error).message) : (e as Error).message);
  process.exit(1);
}
