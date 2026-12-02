import type { Connector, Proc } from "../core/ports";

/** The Git AI release loopkit reads notes as, and its pinned install. */
export const GIT_AI_PINNED = "1.7.7";
export const GIT_AI_INSTALL = "curl -fsSL https://raw.githubusercontent.com/git-ai-project/git-ai/v1.7.7/install.sh -o install.sh"
  + " && GIT_AI_RELEASE_TAG=v1.7.7 bash install.sh";

type Note = { sessions?: unknown; humans?: unknown };
type Session = { agent_id?: { tool?: unknown; model?: unknown } } | null;

/**
 * What loopkit keeps from a Git AI note, never the note itself: the agent sessions (id, tool, model), the agent's
 * "<file> <session>::<turn> <ranges>" lines, and how many humans it names. No name, email or human id is kept.
 * A note with sessions or agent lines says an agent wrote the commit; one with only humans, a human. Undefined when unreadable.
 */
export function factsOf(note: string): { note: string; wrote: "agent" | "human" } | undefined {
  const all = note.split("\n");
  const cut = all.findIndex(l => l.trim() === "---");
  let json: Note;
  try { json = JSON.parse(all.slice(cut + 1).join("\n")); } catch { return undefined; }
  if (typeof json !== "object" || json === null) return undefined;
  const obj = (x: unknown) => (typeof x === "object" && x !== null ? x as Record<string, unknown> : {});
  const sessions = Object.entries(obj(json.sessions)).map(([id, s]) => {
    const a = (s as Session)?.agent_id;
    return { id, ...(typeof a?.tool === "string" && { tool: a.tool }), ...(typeof a?.model === "string" && { model: a.model }) };
  });
  const lines: string[] = [];
  let file = "";
  for (const l of cut < 0 ? [] : all.slice(0, cut)) {
    if (!l.startsWith(" ")) { file = l; continue; }
    const [id, ...ranges] = l.trim().split(/\s+/);
    if (id?.includes("::")) lines.push(`${file} ${id} ${ranges.join(" ")}`);
  }
  const humans = Object.keys(obj(json.humans)).length;
  const wrote = sessions.length || lines.length ? "agent" : humans ? "human" : undefined;
  return wrote && { note: JSON.stringify({ sessions, lines, humans }), wrote };
}

/**
 * A commit's Git AI provenance, from its note under refs/notes/ai, or "unchecked" with no readable note. Git AI's
 * daemon writes the note a few seconds after the commit, so where this repo has notes and the commit is under ten
 * seconds old, it asks again each second until the commit is ten seconds old, ten times at most.
 */
export async function noteFor(proc: Proc, commit: string, wait = (ms: number) => new Promise(r => setTimeout(r, ms)),
  now = () => Date.now()): Promise<{ source: "git-ai"; note: string; wrote: "agent" | "human" } | "unchecked"> {
  for (let tries = 0; ; tries++) {
    const r = await proc.run(["git", "notes", "--ref=ai", "show", commit]);
    if (r.code === 0) { const f = factsOf(r.stdout); return f ? { source: "git-ai", ...f } : "unchecked"; }
    if ((await proc.run(["git", "rev-parse", "-q", "--verify", "refs/notes/ai"])).code !== 0) return "unchecked";
    const at = await proc.run(["git", "log", "-1", "--format=%ct", commit]);
    // At most ten waits, so a commit dated in the future cannot hold the run.
    if (at.code !== 0 || now() - Number(at.stdout.trim()) * 1000 >= 10000 || tries === 10) return "unchecked";
    await wait(1000);
  }
}

/** Git AI as a connector: installed at the pinned version, hooked into Claude Code, and whether this repo has notes. */
export const gitAiConnector = (proc: Proc): Connector => ({ name: "git-ai", kind: "provenance", async check() {
  const v = await proc.run(["git-ai", "--version"]);
  if (v.code !== 0) return { ok: false, detail: `Git AI is not installed; install with: ${GIT_AI_INSTALL}; then restart the agent` };
  const version = v.stdout.trim();
  const top = (await proc.run(["git", "rev-parse", "--show-toplevel"])).stdout.trim();
  const settings = await proc.run(["sh", "-c", 'for f in "${CLAUDE_CONFIG_DIR:-$HOME/.claude}/settings.json" '
    + '"$1/.claude/settings.json" "$1/.claude/settings.local.json"; do cat "$f" 2>/dev/null; done; true', "sh", top]);
  const hooked = settings.stdout.includes("git-ai checkpoint claude");
  const notes = (await proc.run(["git", "rev-parse", "-q", "--verify", "refs/notes/ai"])).code === 0;
  const problems = [
    version !== GIT_AI_PINNED && `version ${version}, but loopkit reads notes as ${GIT_AI_PINNED} writes them`,
    !hooked && "no git-ai checkpoint hook in the Claude Code settings; reinstall, then restart the agent",
  ].filter(x => typeof x === "string");
  return { ok: !problems.length, version,
    detail: [...problems, ...(hooked ? ["hooked into Claude Code"] : []), notes ? "this repo has notes" : "no notes in this repo yet"].join("; ") };
} });
