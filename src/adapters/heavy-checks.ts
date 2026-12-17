// The blueprint's named heavy checks and the test for a Bash command that runs one outside `loopkit heavy`. Pure, so the
// CLI and the mod bundle both import it (no node module here: the mod bundles this for the browser target).

export type HeavyCheck = { name: string; run: string[] };

const words = (s: string) => s.trim().split(/\s+/).filter(Boolean);

/** The named checks of a blueprint's top-level `heavy.checks`: `{ name, run }`, run a command line or a list of words. A bad row is left out. */
export function heavyChecks(blueprint: unknown): HeavyCheck[] {
  const list = (blueprint as { heavy?: { checks?: unknown } } | null)?.heavy?.checks;
  if (!Array.isArray(list)) return [];
  return list.flatMap((c: { name?: unknown; run?: unknown }) => {
    const run = typeof c?.run === "string" ? words(c.run) : Array.isArray(c?.run) && c.run.every(w => typeof w === "string") ? (c.run as string[]) : [];
    return typeof c?.name === "string" && c.name !== "" && run.length ? [{ name: c.name, run }] : [];
  });
}

/**
 * The name of the check a Bash command runs, when it runs one outside `loopkit heavy`; else undefined. Each part of the
 * command (split at `&&`, `||`, `;`, `|`, `&`) is read after its leading `VAR=x` assignments, and matches a check when its
 * words start with the check's `run`. A part that starts `loopkit heavy ...`, `bun src/cli.ts heavy ...` or `heavy ...`
 * is the check under the lock, and an argument (`echo make pre-queue`) is not a command: neither matches.
 * ponytail: splits on the characters, not the quotes, so a quoted `&&` splits a word; a shell parser if that ever bites.
 */
export function runsHeavy(command: string, checks: HeavyCheck[]): string | undefined {
  for (const part of command.split(/&&|\|\||[;|&\n]/)) {
    const w = words(part.replace(/^\s*(?:[A-Za-z_]\w*=\S*\s+)+/, ""));
    if (w[0] === "heavy" || (w[1] === "heavy" && (w[0] === "loopkit" || w[0] === "bun")) || (w[0] === "bun" && w[2] === "heavy")) continue;
    const hit = checks.find(c => c.run.every((x, i) => w[i] === x));
    if (hit) return hit.name;
  }
  return undefined;
}
