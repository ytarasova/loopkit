// The CLI's transport to a work item's parent, and its code host's word on a pull request (core/ports.ts send, merged).
import type { Ports, Proc } from "../core/ports";

/** How long a send may take before it is killed and recorded undelivered. */
export const SEND_TIMEOUT_MS = 30_000;
const last = (s: string) => s.trim().split("\n").at(-1) ?? "";

/**
 * The transport LOOPKIT_SEND names: a JSON list of words, such as ["ade","send"], run as argv with the parent and the
 * text as two more words; never through a shell. Unset: undefined (no transport). Not such a list: every send fails,
 * saying so. A non-zero exit, a timeout or a missing program is not delivered, with the program's last line of stderr.
 */
export function sendFrom(env: Record<string, string | undefined>, proc: Proc): Ports["send"] {
  const set = env.LOOPKIT_SEND;
  if (set === undefined || set === "") return undefined;
  let argv: unknown;
  try { argv = JSON.parse(set); } catch { argv = undefined; }
  if (!Array.isArray(argv) || !argv.length || !argv.every(w => typeof w === "string" && w !== ""))
    return async () => ({ ok: false, detail: 'LOOPKIT_SEND is not a JSON list of words, such as ["ade","send"]' });
  const words = argv as string[];
  return async (to, text) => {
    const r = await proc.run([...words, to, text], { timeoutMs: SEND_TIMEOUT_MS });
    if (r.timedOut) return { ok: false, detail: `${words[0]} took over ${SEND_TIMEOUT_MS / 1000}s and was stopped` };
    const said = last(r.stderr) || last(r.stdout);
    return r.code === 0 ? { ok: true, detail: last(r.stdout) } : { ok: false, detail: `${words[0]} exited ${r.code}${said ? `: ${said}` : ""}` };
  };
}

/** A pull request as `gh` takes it: its number, or its github.com link. */
const PR = /^(?:\d{1,9}|https:\/\/github\.com\/[\w.-]+\/[\w.-]+\/pull\/\d{1,9})$/;

/**
 * GitHub's word, through `gh pr view`, on this worktree's own pull request (its head is the checked-out branch): merged, said with its link, merge commit, and the branch whose worktree is now the
 * parent's to remove (the goal session never removes its own); else why not.
 */
export const ghMerged = (proc: Proc): NonNullable<Ports["merged"]> => async pr => {
  if (!PR.test(pr)) return { why: `${JSON.stringify(pr)} is not a pull request number or github.com link` };
  const r = await proc.run(["gh", "pr", "view", pr, "--json", "state,mergeCommit,url,headRefName"], { timeoutMs: SEND_TIMEOUT_MS });
  if (r.code !== 0) return { why: `gh pr view ${pr} exited ${r.code}: ${last(r.stderr)}` };
  try {
    const v = JSON.parse(r.stdout) as { state?: unknown; mergeCommit?: { oid?: unknown } | null; url?: unknown; headRefName?: unknown };
    if (v.state !== "MERGED") return { why: `pull request ${pr} is ${String(v.state)}, not merged` };
    const commit = v.mergeCommit?.oid;
    if (typeof commit !== "string" || !/^[0-9a-f]{7,64}$/.test(commit) || typeof v.url !== "string" || typeof v.headRefName !== "string")
      return { why: `gh pr view ${pr} gave no merge commit, link or branch` };
    // Only this goal's own pull request: one from its own branch, so a typo never hands the parent another goal's worktree.
    const head = await proc.run(["git", "rev-parse", "--abbrev-ref", "HEAD"]), here = head.stdout.trim();
    if (head.code !== 0 || !here) return { why: "git rev-parse --abbrev-ref HEAD did not name this worktree's branch" };
    if (v.headRefName !== here) return { why: `pull request ${pr} is from branch ${v.headRefName}, not this worktree's branch ${here || "(none)"}` };
    return { text: `merged: ${v.url} at ${commit}` };
  } catch {
    return { why: `gh pr view ${pr} did not answer JSON` };
  }
};

/** Where this goal works: the folder and branch it is in, never a pull request's head branch by name alone. */
export const gitPlace = (proc: Proc): NonNullable<Ports["place"]> => async () => {
  const top = await proc.run(["git", "rev-parse", "--show-toplevel"]);
  if (top.code !== 0 || !top.stdout.trim()) return { why: "git rev-parse --show-toplevel did not name this worktree" };
  const head = await proc.run(["git", "rev-parse", "--abbrev-ref", "HEAD"]);
  if (head.code !== 0 || !head.stdout.trim()) return { why: "git rev-parse --abbrev-ref HEAD did not name this worktree's branch" };
  return { text: `the worktree ${top.stdout.trim()} on branch ${head.stdout.trim()}` };
};
