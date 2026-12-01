#!/usr/bin/env bun
import { actorFrom } from "./adapters/actor";
import { bunProc } from "./adapters/proc-bun";
import { gitRefsStore } from "./adapters/store-git-refs";
import { runCommand } from "./core/commands";
import { createLoopkit } from "./core/index";
import type { Artifacts } from "./core/ports";

// ponytail: null Artifacts, Model and readers until Tasks 5 to 7 wire the real ones.
const artifacts: Artifacts = {
  capture: async () => null, hash: async () => null, read: async () => "", changed: async () => [],
  whole: async () => ({ address: "", hash: "" }), config: async () => null,
  write: async () => { throw new Error("loopkit cannot write files yet"); },
};

/** The person's name: LOOPKIT_NAME, else the GitHub login. Never an email, never the git user.name. */
async function personName(proc: ReturnType<typeof bunProc>): Promise<string> {
  const login = process.env.LOOPKIT_NAME
    ?? (await proc.run(["gh", "api", "user", "--jq", ".login"], { timeoutMs: 15000 })).stdout.trim();
  if (!login || login.includes("@")) throw new Error("loopkit: set LOOPKIT_NAME to your name (not an email), or log in with `gh auth login`");
  return login;
}

try {
  const proc = bunProc(process.cwd());
  const actor = actorFrom(process.env, process.stdin.isTTY === true, "");
  if (actor.kind === "person") actor.name = await personName(proc);   // an agent's run never calls out for a name
  const lk = createLoopkit({ store: gitRefsStore(proc), artifacts, proc, actor, now: () => new Date(),
    model: { ask: async () => ({ text: "" }) }, readers: {} });
  const { text, code } = await runCommand(lk, process.argv.slice(2));
  console.log(text);
  process.exit(code);
} catch (e) {
  console.error((e as Error).message);
  process.exit(1);
}
