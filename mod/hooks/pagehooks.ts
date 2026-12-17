import type { On } from "claude-code";
import { agent, loopkit, log, procOf } from "./host";

// A finish, or an iteration closed as done, is refused at the command while the session's page is out of date (the
// core's gate). This refuses it earlier, at the agent's Bash call, with the fix. A classic PreToolUse, not tool.call: a
// tool.call hook holds every Bash call it may match and turns off a call's move to the background.
// Also through `bun <...>/cli.ts`. An iteration closed as not used is not gated by the core, so not here.
const GUARDED = /\b(?:loopkit|cli\.ts)\b[^;&|]*\b(?:send\s+finish|iter\s+close)\b/;
const NOT_USED = /--not-used\b/;

export function pageHooks(on: On) {
  on("classic.PreToolUse", { tool: "Bash" }, async ($, e, next) => {
    if (!GUARDED.test(e.command) || NOT_USED.test(e.command)) return next(e);
    const proc = procOf($);
    try {
      const failures = await loopkit($, proc, await agent($)).pageCheck();
      if (!failures.length) return next(e);
      await log(proc, `page hook: refused \`${e.command.slice(0, 80)}\`: ${failures.join("; ")}`);
      return { deny: `${failures.join("; ")}. Rebuild the page first with loopkit page (a child's page is its own session's to rebuild), then run the command again.` };
    } catch (x) {
      // The check cannot run (no work item, no pages wired, no page to read): the core gate still refuses at the command.
      await log(proc, `page hook: check not run, call allowed: ${(x as Error).message}`);
      return next(e);
    }
  });
}
