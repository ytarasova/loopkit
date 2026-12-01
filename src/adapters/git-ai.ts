import type { Proc } from "../core/ports";

/**
 * A commit's Git AI note (refs/notes/ai), or "unchecked" when it has none. A note with a `sessions` key marks a commit
 * an agent wrote, one with only `humans` a commit by hand; either way the note text is the provenance.
 * Git AI's background daemon writes a note a few seconds after the commit, so where notes exist and this commit has
 * none yet, it asks again for up to about five seconds.
 */
export async function noteFor(proc: Proc, commit: string): Promise<{ source: "git-ai"; note: string } | "unchecked"> {
  for (let tries = 0; ; tries++) {
    const r = await proc.run(["git", "notes", "--ref=ai", "show", commit]);
    if (r.code === 0) return { source: "git-ai", note: r.stdout.trimEnd() };
    // ponytail: a fixed wait, every time a noted repo has an un-noted commit; ask Git AI's daemon directly if it shows.
    if (tries === 5 || (await proc.run(["git", "rev-parse", "-q", "--verify", "refs/notes/ai"])).code !== 0) return "unchecked";
    await new Promise(r => setTimeout(r, 1000));
  }
}
