import type { Artifacts, Captured, Proc } from "../core/ports";

type Found = Omit<Captured, "provenance">;

/**
 * Artifacts in a git working folder, by address: `commit:<rev>`, `tree:` (the whole working state, untracked files
 * included), a link (anything with `://`, hashed by its text, never fetched) or a path. `provenance` names who wrote a commit.
 */
export function gitArtifacts(proc: Proc, provenance: (version: string) => Promise<Captured["provenance"]>): Artifacts {
  const git = async (args: string[], input?: string) => {
    const r = await proc.run(["git", ...args], { input });
    if (r.code !== 0) throw new Error(`git ${args.find(a => !a.startsWith("-") && !a.includes("="))}: ${r.stderr.trim()}`);
    return r.stdout;
  };
  const lines = (z: string) => z.split("\0").filter(Boolean);

  // The tree of the whole working folder, written through a private index so the real one is untouched.
  const tree = async () => {
    const index = `GIT_INDEX_FILE=${(await git(["rev-parse", "--absolute-git-dir"])).trim()}/loopkit-index`;
    const withIndex = async (args: string[]) => {
      const r = await proc.run(["env", index, "git", ...args]);
      if (r.code !== 0) throw new Error(`git ${args[0]}: ${r.stderr.trim()}`);
      return r.stdout.trim();
    };
    await withIndex(["add", "-A"]);
    return withIndex(["write-tree"]);
  };
  // The merge-base with the default branch (origin/HEAD), else the empty tree.
  const base = async () => {
    const head = await proc.run(["git", "symbolic-ref", "-q", "refs/remotes/origin/HEAD"]);
    const mb = head.code === 0 ? await proc.run(["git", "merge-base", head.stdout.trim(), "HEAD"]) : undefined;
    return mb?.code === 0 ? mb.stdout.trim() : (await git(["hash-object", "-t", "tree", "--stdin"], "")).trim();
  };
  // The paths `git status` names. In -z form a rename or copy entry ("R  new") is followed by its old path alone.
  const status = async () => {
    const out: string[] = [], entries = lines(await git(["status", "--porcelain", "-z", "--untracked-files=all"]));
    for (let i = 0; i < entries.length; i++) {
      out.push(entries[i]!.slice(3));
      if (/[RC]/.test(entries[i]!.slice(0, 2)) && i + 1 < entries.length) out.push(entries[++i]!);
    }
    return out;
  };

  const find = async (address: string): Promise<Found | null> => {
    if (address.startsWith("commit:")) {
      const r = await proc.run(["git", "rev-parse", "-q", "--verify", `${address.slice(7)}^{commit}`]);
      return r.code === 0 ? { what: "commit", hash: r.stdout.trim(), version: r.stdout.trim() } : null;
    }
    if (address === "tree:") return { what: "tree", hash: await tree() };
    if (address.includes("://")) return { what: "link", hash: (await git(["hash-object", "--stdin"], address)).trim() };
    if ((await proc.run(["test", "-f", address])).code !== 0) return null;
    return { what: "file", hash: (await git(["hash-object", "-w", "--", address])).trim() };
  };
  const text = async (address: string, f: Found) => {
    if (f.what === "commit") return git(["show", "--stat", "--patch", f.hash]);
    if (f.what === "link") return address;
    if (f.what === "file") return git(["cat-file", "blob", f.hash]);
    const untracked = lines(await git(["ls-files", "-z", "--others", "--exclude-standard"]));
    return (await git(["diff", "--stat", "--patch", await base(), f.hash]))
      + (untracked.length ? `\nuntracked files:\n${untracked.join("\n")}\n` : "");
  };

  return {
    async capture(address) {
      const f = await find(address);
      return f && (f.version === undefined ? f : { ...f, provenance: await provenance(f.version) });
    },
    hash: async address => (await find(address))?.hash ?? null,
    async read(address, maxChars) {
      const f = await find(address);
      if (!f) throw new Error(`nothing at ${address}`);
      const t = await text(address, f);
      return t.length <= maxChars ? t : `${t.slice(0, maxChars)}\n[cut at ${maxChars} of ${t.length} characters]`;
    },
    async changed() {
      const now = await status();
      const since = lines(await git(["diff", "--name-only", "-z", await base(), "HEAD"]));
      return [...new Set([...now, ...since])].sort();
    },
    async whole() {
      const hash = await tree();
      return { address: "tree:", hash, ...((await status()).length > 0 && { unpinned: "uncommitted changes" }) };
    },
    async config() {
      const f = await find(".loopkit/config.json");
      return f && { text: await git(["cat-file", "blob", f.hash]), hash: f.hash };
    },
    async write(path, text) {
      const r = await proc.run(["sh", "-c", 'mkdir -p "$(dirname "$1")" && cat > "$1"', "sh", path], { input: text });
      if (r.code !== 0) throw new Error(`cannot write ${path}: ${r.stderr.trim()}`);
    },
  };
}
