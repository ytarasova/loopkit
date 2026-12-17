#!/usr/bin/env bun
import { readFileSync } from "node:fs";
import { actorFrom, interactiveFrom } from "./adapters/actor";
import { heavy } from "./heavy";
import { acceptancesIn, used } from "./core/blueprint";
import { readers } from "./adapters/checks";
import { bunProc, bunProcConnector } from "./adapters/proc-bun";
import { ghMerged, gitPlace, sendFrom } from "./adapters/send";
import { hostSession, pagesFrom } from "./adapters/pages";
import { ansi, clean, render } from "./adapters/terminal";
import { recordsNothing, runCommand } from "./core/commands";
import { createLoopkit } from "./core/index";
import { planCheck } from "./core/plan";
import { NAME } from "./core/records";
import { PLAN } from "./core/words";
import { registry } from "./registry";

/** The person's name: LOOPKIT_NAME, else the GitHub login. Never an email, never the git user.name. */
async function personName(proc: ReturnType<typeof bunProc>): Promise<string> {
  let login = process.env.LOOPKIT_NAME;
  if (login === undefined) {
    const r = await proc.run(["gh", "api", "user", "--jq", ".login"], { timeoutMs: 15000 });
    login = r.code === 0 ? r.stdout.trim() : "";
  }
  if (!login || !NAME.test(login)) throw new Error("loopkit: set LOOPKIT_NAME to your name (not an email: letters, digits, spaces and - ' . _, at most 64), or log in with `gh auth login`");
  return login;
}

/**
 * The report page as the mod's server serves it on 127.0.0.1 (mod/serve/serve.ts writes its port and token to
 * <git common dir>/loopkit/serve.json), when that server answers; else undefined.
 */
async function servedPage(proc: ReturnType<typeof bunProc>): Promise<string | undefined> {
  try {
    const dir = (await proc.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"])).stdout.trim();
    const s = JSON.parse(readFileSync(`${dir}/loopkit/serve.json`, "utf8")) as { port: unknown; token: unknown };
    if (!Number.isInteger(s.port) || typeof s.token !== "string" || !/^[0-9a-f-]{36}$/.test(s.token)) return undefined;
    const url = `http://127.0.0.1:${s.port}/${s.token}/report.html`;
    return (await fetch(url, { method: "HEAD", signal: AbortSignal.timeout(800) })).ok ? url : undefined;
  } catch {
    return undefined;
  }
}

try {
  // `plan --check <file>`: the core checks the text; this reads the file.
  if (process.argv[2] === "plan") {
    const file = process.argv[3] === "--check" ? process.argv[4] : undefined;
    if (!file) throw new Error(`usage: loopkit ${PLAN.usage}`);
    const why = planCheck(readFileSync(file, "utf8"));
    console.log(why.length ? why.join("\n") : PLAN.ok);
    process.exit(why.length ? 1 : 0);
  }
  const proc = bunProc(process.cwd());
  // `heavy`: a machine-wide slot for a heavy check. The slot count is HEAVY_SLOTS, else the shared `<lock>.slots`
  // file, else LOOPKIT_HEAVY_SLOTS, read at every poll; the repo's, from the blueprint in use (the accepted one, else the
  // base's; none known: the working file), is read once and only when none of those gives it.
  if (process.argv[2] === "heavy") {
    const repoSlots = async () => {
      const r = registry(proc, bunProcConnector(proc));
      // The accepted blueprint, else the base's, else the working file; each step falls to the next when it cannot be read.
      const text = (await used(r.artifacts, acceptancesIn(r.store), r.styles).then(u => u.config?.text).catch(() => undefined))
        ?? (await r.artifacts.config("work").then(c => c?.text).catch(() => undefined))
        ?? readFileSync(".loopkit/blueprint.json", "utf8");
      return (JSON.parse(text) as { heavy?: { slots?: unknown } }).heavy?.slots;   // heavy() checks it is a count
    };
    process.exit(await heavy(process.argv.slice(3), process.env, repoSlots));
  }
  const tty = process.stdin.isTTY === true;
  // The name is looked up only where actorFrom would answer a person and the command adds a record: never for an
  // agent's run, never for a command that only reads (doctor among them).
  // --pr is the summary's name at the terminal; the core holds no code-host word, so it knows it as --summary.
  const args = process.argv.slice(2);
  const argv = args.filter(a => a !== "--no-color").map(a => a === "--pr" ? "--summary" : a);
  const name = !recordsNothing(argv) && actorFrom(process.env, tty, "").kind === "person" ? await personName(proc) : "";
  const actor = actorFrom(process.env, tty, name);
  const person = interactiveFrom(process.env, tty, argv[0]);   // a person at this terminal, outside CI and tick
  const send = sendFrom(process.env, proc);   // the transport to a parent: a host setting, LOOPKIT_SEND
  const lk = createLoopkit({ ...registry(proc, bunProcConnector(proc)), proc, actor, now: () => new Date(), readers, interactive: async () => person,
    ...(send && { send }), merged: ghMerged(proc), place: gitPlace(proc), pages: pagesFrom(process.env, proc, text => void new Bun.Transpiler({ loader: "js" }).scan(text)),
    host: () => hostSession(process.env, proc),   // the terminal session, asked only when it matters (tmux may hang)
    ...(process.env.LOOPKIT_SESSION && { session: process.env.LOOPKIT_SESSION }) });   // the session this shell works for
  const { text, code, screen } = await runCommand(lk, argv);
  // A person at a terminal reads the screen, colored unless NO_COLOR, --no-color or a dumb terminal says not; a pipe
  // gets the plain text programs and agents read, as recorded. Text with no screen, and an error, reach a terminal with
  // every control character stripped, as a screen does: record text cannot retitle or clear it.
  const env = process.env;
  if (screen && process.stdout.isTTY) {
    const color = !env.NO_COLOR && !args.includes("--no-color") && env.TERM !== "dumb";
    // Links (each segment of a path, each part of the status line) go into the served page only: escapes are drawn
    // (color) and a server answers. Without one the screen is plain text: a file:// link does not open in every terminal.
    const page = color ? await servedPage(proc) : undefined;
    console.log(ansi(render(screen, { width: process.stdout.columns || 100, now: Date.now(), ...(page && { page }),
      charset: env.LOOPKIT_CHARSET === "ascii" ? "ascii" : "unicode" }), color));
  } else console.log(process.stdout.isTTY ? clean(text) : text);
  process.exit(code);
} catch (e) {
  console.error(process.stderr.isTTY ? clean((e as Error).message) : (e as Error).message);
  process.exit(1);
}
