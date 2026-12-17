import type { On } from "claude-code";
import { agent, loopkit, log, procOf } from "./host";

// A finish, or an iteration closed as done, is refused at the command while the page of the work item is out of date (the
// core's gate: only an item with a parent, in a repo whose pages folder holds a page). This refuses it earlier, at the
// agent's Bash call, with the fix. A classic PreToolUse, not tool.call: a tool.call hook holds every Bash call it may
// match and turns off a call's move to the background. An iteration closed as not used is not gated by the core, so not here.

/** The simple commands of a shell command line, each as its words: quotes removed, so quoted text is one word, never a command. */
export function commandsOf(line: string): string[][] {
  const out: string[][] = [[]];
  let word: string | undefined, quote = "", heredoc: string | undefined;
  const endWord = () => { if (word !== undefined) out.at(-1)!.push(word); word = undefined; };
  const endCommand = () => { endWord(); if (out.at(-1)!.length) out.push([]); };
  for (let i = 0; i < line.length; i++) {
    const c = line[i]!;
    if (quote) {
      if (c === quote) quote = "";
      else if (c === "\\" && quote === '"' && i + 1 < line.length) word = (word ?? "") + line[++i]!;
      else word = (word ?? "") + c;
    } else if (c === "'" || c === '"') { quote = c; word ??= ""; }
    else if (c === "\\" && i + 1 < line.length) word = (word ?? "") + line[++i];
    else if (c === "<" && line[i + 1] === "<" && line[i + 2] !== "<") {   // <<TAG or <<'TAG': the lines to a line of TAG are text
      const m = /^<<-?\s*(['"]?)([A-Za-z_]\w*)\1/.exec(line.slice(i));
      if (m) { heredoc = m[2]; i += m[0].length - 1; endWord(); } else word = (word ?? "") + c;
    }
    else if (c === "\n") {
      endCommand();
      if (heredoc) {
        const lines = line.slice(i + 1).split("\n"), n = lines.findIndex(l => l.trim() === heredoc);
        i += n < 0 ? line.length : lines.slice(0, n + 1).join("\n").length;
        heredoc = undefined;
      }
    }
    else if (";&|()".includes(c)) endCommand();
    else if (/\s/.test(c)) endWord();
    else word = (word ?? "") + c;
  }
  endWord();
  return out.filter(w => w.length);
}

/** What a command does that the hook guards: a finish or a close as done, on which `--item`; undefined for any other command. */
export function guarded(command: string): { finish: boolean; item?: string }[] {
  return commandsOf(command).flatMap(words => {
    const w = [...words];
    while (w[0] && /^[A-Za-z_]\w*=/.test(w[0])) w.shift();
    const program = w.shift()?.replace(/^.*\//, "");
    if (program === "bun" || program === "bunx") { if (w[0] === "run") w.shift(); if (!/(^|\/)cli\.ts$/.test(w.shift() ?? "")) return []; }
    else if (program !== "loopkit") return [];
    let item: string | undefined;
    const rest: string[] = [];
    for (let i = 0; i < w.length; i++) {   // --item's value is not a word of the command
      if (w[i] === "--item") item = w[++i];
      else if (w[i]!.startsWith("--item=")) item = w[i]!.slice(7);
      else rest.push(w[i]!);
    }
    const [x, y] = rest.filter(r => !r.startsWith("--"));
    const finish = x === "send" && y === "finish", close = x === "iter" && y === "close";
    return (finish || close) && !rest.includes("--not-used") ? [{ finish, ...(item && { item }) }] : [];
  });
}

export function pageHooks(on: On) {
  on("classic.PreToolUse", { tool: "Bash" }, async ($, e, next) => {
    const calls = guarded(e.command);
    if (!calls.length) return next(e);
    const proc = procOf($);
    try {
      const lk = loopkit($, proc, await agent($));
      const failures: string[] = [];
      for (const c of calls) failures.push(...await (c.item ? lk.at({ item: c.item }) : lk).pageGate(c.finish));
      if (!failures.length) {
        const notes: string[] = [];
        for (const c of calls) notes.push(...await (c.item ? lk.at({ item: c.item }) : lk).pageNotes());
        if (notes.length) await log(proc, `page hook: allowed \`${e.command.slice(0, 80)}\`: ${notes.join("; ")}`);
        return next(e);
      }
      await log(proc, `page hook: refused \`${e.command.slice(0, 80)}\`: ${failures.join("; ")}`);
      return { deny: `${failures.join("; ")}. Rebuild the page first with loopkit page (a child's page is its own session's to rebuild), then run the command again.` };
    } catch (x) {
      // The check cannot run (no work item, no pages wired, no page to read): the core gate still refuses at the command.
      await log(proc, `page hook: check not run, call allowed: ${(x as Error).message}`);
      return next(e);
    }
  });
}
