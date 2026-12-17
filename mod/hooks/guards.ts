import type { EngineInterface, On, Register } from "claude-code";
import { folderOf, levelOf, levelsLog, type LevelInfo } from "./levels";

// The guards of an agent level (master plan B6 to B9): each acts only when levelOf gives a level, refuses before the tool
// runs (it never writes), and logs one `refuse` line with the tool, a path for a file tool, and the rule's name: never a
// prompt or a command. A tool.call hook holds every call it matches until the tool ends, which turns off a call's move to
// the background (host.ts reports through classic.PostToolUse for that reason). So the guards that need no agentId (the
// dispatch, tracker and shell-write ones) are classic.PreToolUse hooks, which decide before the tool runs and wrap nothing.
// classic.PreToolUse's input is the tool envelope alone: no agent_id, so the code-edit guard, which must tell the main loop
// from a subagent, is a tool.call hook, narrowed to the file tools (quick calls).
type $ = EngineInterface;
type Options = Parameters<Register>[1];

const OWNER = `The owner: "can we make sure we don't use opus models for actual buildin" and "that should be part of loopkit".`;
const WRITERS = /^(Edit|Write|MultiEdit|NotebookEdit)$/;   // MultiEdit is no tool of this build's table; a regex names it anyway

/** Refuses with `text`, logging the rule (and a file tool's path) first. */
async function refuse($: $, info: LevelInfo, tool: string, why: string, text: string, path?: string) {
  await levelsLog($, { kind: "refuse", session: info.session, level: info.level, tool, ...(path && { path }), why });
  return { deny: text };
}

// --- Design 5: the main thread of an L2 or L3 writes no code -------------------------------------------------------------

// The git top and common dir of the nearest existing folder above the path; no output (an error) outside a git tree.
const PROBE = 'd="$1"; while [ ! -d "$d" ] && [ "$d" != "/" ]; do d=$(dirname "$d"); done; '
  + 'git -C "$d" rev-parse --path-format=absolute --show-toplevel --git-common-dir 2>/dev/null';

/** Whether a main-loop write to `file` is the session's own (plans, loopkit's folder, pages) or in no git working tree. */
async function mayWrite($: $, file: string): Promise<boolean> {
  const path = file.startsWith("/") ? file : `${await folderOf($)}/${file}`;
  if (/(^|\/)plans\//.test(path) || path.includes("/.claude/loopkit/")) return true;
  const r = await $.process.run(["sh", "-c", PROBE, "sh", path.slice(0, path.lastIndexOf("/")) || "/"]).catch(() => undefined);
  const [top, common] = (r?.exitCode === 0 ? r.stdout : "").split("\n").map(s => s.trim());
  if (!top) return true;   // not in a git working tree: scratch, memory
  const pages = (await $.env.get("LOOPKIT_PAGES").catch(() => undefined)) || `${common}/loopkit/pages`;
  return path.startsWith(`${pages.replace(/\/+$/, "")}/`);
}

// --- Design 6: no opus or fable builds ------------------------------------------------------------------------------

const OPUSLIKE = /opus|fable/i;
const NOT_BUILD = /\b(review|design|diagnose|investigate|research|explore|audit|plan)/i;
/** Whether an Agent call is a build step: not Explore or Plan, and the prompt's first 400 characters name no other kind of work. */
export const isBuild = (type: string | undefined, prompt: string | undefined) =>
  type !== "Explore" && type !== "Plan" && !NOT_BUILD.test((prompt ?? "").slice(0, 400));

// --- Design 7: tracker writes go to the L0 --------------------------------------------------------------------------

const VERBS = ["create", "update", "delete", "save", "set", "add", "assign", "comment", "archive", "move", "remove"];
/** Whether a tool name is a write of a tracker: it holds one of `trackers` (case ignored) and a write verb as a word of its name. */
export function trackerWrite(tool: string, trackers: string[]): boolean {
  const low = tool.toLowerCase();
  if (!trackers.some(t => low.includes(t.toLowerCase()))) return false;
  const words = tool.replace(/([a-z0-9])([A-Z])/g, "$1_$2").toLowerCase().split(/[^a-z0-9]+/);
  return words.some(w => VERBS.includes(w));
}

// --- Design 9: the shell never writes a file ------------------------------------------------------------------------

/**
 * The rule a Bash command breaks, or undefined: `sed -i`, `perl -i`, a redirection into a file (not /dev/null or an fd),
 * `tee` with a file, `python -c` or `node -e` code that writes a file. Quoted strings are blanked first, so `--body "a > b"`
 * passes, and a heredoc's body is dropped: a heredoc feeding a program passes, one feeding a file is a redirection.
 * ponytail: a word scan, not a shell parser; a write built inside a script file or an eval is out of reach.
 */
export function shellWrites(command: string): string | undefined {
  if (/\b(python3?|node)\s+(-[a-zA-Z]*\s+)*-[ce]\b/.test(command)) {   // the code's text, before quotes are blanked
    if (/open\([^)]*['"][wax]\+?b?['"]|\bwrite_text\(|\bwrite_bytes\(|\bwriteFile(Sync)?\(|\bappendFile(Sync)?\(|\bcreateWriteStream\(/.test(command))
      return /\bnode\b/.test(command) ? "node -e writes a file" : "python -c writes a file";
  }
  const bare = command
    .replace(/(?<!<)<<(?!<)-?[ \t]*(['"]?)([A-Za-z_]\w*)\1([^\n]*)\n[\s\S]*?\n[ \t]*\2[ \t]*(?=\n|$)/g, "<<$2$3")
    .replace(/(?<!<)<<(?!<)-?[ \t]*(['"]?)([A-Za-z_]\w*)\1([^\n]*)\n[\s\S]*$/, "<<$2$3")   // a heredoc never closed
    .replace(/"(?:\\.|[^"\\])*"/g, '""').replace(/'[^']*'/g, "''")
    .replace(/\d*>&(\d+|-)/g, " ");
  if (/\bsed\s(?:[^|;&\n]*\s)?(?:-[nErsuz]*i\S*|--in-place\S*)(?=\s|$)/.test(bare)) return "sed -i";
  if (/\bperl\s(?:[^|;&\n]*\s)?-[0-9plnaswWtTuUCDXx]*i\S*(?=\s|$)/.test(bare)) return "perl -i";
  for (const m of bare.matchAll(/(?<![<>=-])>>?\|?\s*(\S*)/g)) {
    const target = m[1]!.replace(/[;&|)]+$/, "");
    if (target !== "/dev/null" && !target.startsWith("(")) return "redirection into a file";
  }
  for (const m of bare.matchAll(/\btee\b([^|;&\n]*)/g))
    if (m[1]!.split(/\s+/).some(a => a && !a.startsWith("-") && a !== "/dev/null")) return "tee into a file";
  return undefined;
}

// --- the hooks ------------------------------------------------------------------------------------------------------

const list = (v: unknown, d: string) => (typeof v === "string" && v.trim() ? v : d).split(",").map(s => s.trim()).filter(Boolean);

export function guardHooks(on: On, options: Options) {
  const trackers = list(options.trackerTools, "linear");
  const l0 = typeof options.l0 === "string" && options.l0.trim() ? options.l0.trim() : "chief-of-staff";
  const any = new RegExp(trackers.map(t => t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|"), "i");

  on("tool.call", { tool: WRITERS }, async ($, e, next) => {
    const info = await levelOf($);
    if (!info || (info.level !== "L2" && info.level !== "L3") || e.agentId !== undefined) return next(e);
    const a = e as unknown as Record<string, unknown>, file = String(a.file_path ?? a.notebook_path ?? "");
    if (!file || await mayWrite($, file)) return next(e);
    return refuse($, info, e.tool, "code-edit guard", `loopkit: this ${info.level} session's main thread writes no code. ${OWNER} `
      + "Dispatch a sonnet subagent (haiku when mechanical) for this edit; plans, progress, evidence and page files are yours.", file);
  });

  on("classic.PreToolUse", { tool: "Agent" }, async ($, e, next) => {
    const info = await levelOf($);
    if (!info) return next(e);
    const a = e as unknown as { model?: string; subagent_type?: string; prompt?: string };
    const model = a.model ?? await $.session.model().catch(() => "");
    if (!OPUSLIKE.test(model) || !isBuild(a.subagent_type, a.prompt)) return next(e);
    return refuse($, info, "Agent", "dispatch guard", `loopkit: a build step does not run on opus or fable. ${OWNER} `
      + 'Dispatch it with model: "sonnet" (or "haiku" when mechanical); opus is for design, diagnosis and review.');
  });

  on("classic.PreToolUse", { tool: any }, async ($, e, next) => {
    const info = await levelOf($);
    if (!info || info.level === "L0" || !trackerWrite(e.tool, trackers)) return next(e);
    return refuse($, info, e.tool, "tracker guard", `loopkit: issue-tracker writes go to the L0 first. The owner: "tell chief-of-agents to coordinate with you on linear changes!" `
      + `Send it: ade send ${l0} "linear: <what, which issue, why, source link>". Nothing was written.`);
  });

  on("classic.PreToolUse", { tool: "Bash" }, async ($, e, next) => {
    const info = await levelOf($);
    const rule = info && shellWrites(String((e as unknown as { command?: string }).command ?? ""));
    if (!info || !rule) return next(e);
    return refuse($, info, "Bash", `shell-write guard: ${rule}`, 'loopkit: files change through the Read, Edit and Write tools, never the shell. The owner: "this is SOP! not a one off ask". '
      + "A program's own output file (a test report, a build artifact, a tool's -o) is fine.");
  });
}

/** A subagent's turn ended: logs the model it ran on (the turn's usage names it, else the agent list does). */
export async function logModel($: $, e: { agentId?: string; usage?: { model?: string } }) {
  const info = await levelOf($);
  if (!info || e.agentId === undefined) return;
  const model = e.usage?.model || (await $.agent.list().catch(() => [])).find(a => a.id === e.agentId)?.model;
  if (model) await levelsLog($, { kind: "model", session: info.session, level: info.level, agent: e.agentId, model });
}
