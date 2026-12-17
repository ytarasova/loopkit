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

const PREFIX = new Set(["time", "env", "command", "exec", "nice"]);

/**
 * The name of the check a Bash command runs, when it runs one outside `loopkit heavy`; else undefined. Each part of the
 * command (split at `&&`, `||`, `;`, `|`, `&`) is read without a leading `(` or `{` or a closing `)` or `}`, its `VAR=x` assignments and the
 * words time, env, command, exec and nice, and matches a check when its words start with the check's `run`. A part that
 * starts `loopkit heavy ...` or `bun <path>/cli.ts heavy ...` is the check under the lock, and an argument
 * (`echo make pre-queue`) is not a command: neither matches.
 * ponytail: splits on the characters, not the quotes, so a quoted `&&` splits a word. Still slipping past: a check run
 * through `sh -c "..."` or `xargs`, a quoted assignment (`A="x y" make pre-queue`), `nice -n 5`, `sudo`, a path to the
 * program (`./node_modules/.bin/x`). A shell parser if that ever bites.
 */
export function runsHeavy(command: string, checks: HeavyCheck[]): string | undefined {
  for (const part of command.split(/&&|\|\||[;|&\n]/)) {
    let w = words(part.replace(/^\s*[({]+\s*/, "").replace(/[)}\s]+$/, ""));
    while (w[0] !== undefined && (PREFIX.has(w[0]) || /^[A-Za-z_]\w*=\S*$/.test(w[0]))) w = w.slice(1);   // in any order
    if ((w[0] === "loopkit" && w[1] === "heavy") || (w[0] === "bun" && /(^|\/)cli\.ts$/.test(w[1] ?? "") && w[2] === "heavy")) continue;
    const hit = checks.find(c => c.run.every((x, i) => w[i] === x));
    if (hit) return hit.name;
  }
  return undefined;
}
