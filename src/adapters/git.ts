import type { Artifacts, Captured, Connector, Proc } from "../core/ports";

type Found = Omit<Captured, "provenance">;

/** git as a connector: installed, the working folder is in a work tree, and realpath can resolve its paths. */
export const gitConnector = (proc: Proc): Connector => ({ name: "git", kind: "vcs", async check() {
  const v = await proc.run(["git", "--version"]);
  if (v.code !== 0) return { ok: false, detail: "git is not installed" };
  const version = v.stdout.trim().split(" ")[2];
  const w = await proc.run(["git", "rev-parse", "--is-inside-work-tree"]);
  if (w.code !== 0 || w.stdout.trim() !== "true") return { ok: false, version, detail: "the working folder is not in a git work tree" };
  // Paths are resolved through symlinks with realpath (macOS 13 and later, Linux coreutils).
  if ((await proc.run(["realpath", "."])).code !== 0) return { ok: false, version, detail: "in a work tree; realpath is not available, so paths cannot be resolved" };
  return { ok: true, version, detail: "in a work tree; realpath available" };
} });

/**
 * Artifacts in a git working folder, by address: `commit:<rev>`, `tree:` (the whole working state, untracked files
 * included), a link (anything with `://`, hashed by its text, never fetched) or a path. capture takes a path from the
 * working folder and stores it from the repo's top, and a commit by its full id; hash and read take addresses as stored.
 * `provenance` names who wrote a commit.
 */
export function gitArtifacts(proc: Proc, provenance: (version: string) => Promise<Captured["provenance"]>): Artifacts {
  const git = async (args: string[], input?: string) => {
    const r = await proc.run(["git", ...args], { input });
    if (r.code !== 0) throw new Error(`git ${args.find(a => !a.startsWith("-") && !a.includes("="))}: ${r.stderr.trim()}`);
    return r.stdout;
  };
  const lines = (z: string) => z.split("\0").filter(Boolean);
  let repo: Promise<{ top: string; prefix: string; dir: string }> | undefined;
  const where = () => repo ??= (async () => {
    const [top, prefix, dir] = (await git(["rev-parse", "--show-toplevel", "--show-prefix", "--absolute-git-dir"])).split("\n");
    const real = await proc.run(["realpath", top!]);
    if (real.code !== 0) throw new Error(`cannot resolve the repo's top folder with realpath: ${real.stderr.trim()}`);
    return { top: real.stdout.trim(), prefix: prefix!, dir: dir! };
  })();

  // A relative path from the repo's top, for `path` taken in the folder `prefix`, before symlinks. Refuses one that climbs out.
  const fromTop = (prefix: string, path: string) => {
    const parts: string[] = [];
    for (const p of (prefix + path).split("/")) {
      if (!p || p === ".") continue;
      if (p !== "..") parts.push(p);
      else if (!parts.pop()) throw new Error(`${path} is outside the worktree`);
    }
    return parts.join("/");
  };

  // The tree of the whole working folder: HEAD's tree read into a private index (so force-added ignored files stay),
  // the working folder added over it, written, and the index removed. The real index is untouched.
  const tree = async () => {
    const file = `${(await where()).dir}/loopkit-index-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`;
    const withIndex = async (args: string[]) => {
      const r = await proc.run(["env", `GIT_INDEX_FILE=${file}`, "git", ...args]);
      if (r.code !== 0) throw new Error(`git ${args[0]}: ${r.stderr.trim()}`);
      return r.stdout.trim();
    };
    try {
      if ((await proc.run(["git", "rev-parse", "-q", "--verify", "HEAD"])).code === 0) await withIndex(["read-tree", "HEAD"]);
      await withIndex(["add", "-A"]);
      return await withIndex(["write-tree"]);
    } finally {
      await proc.run(["rm", "-f", file]);
    }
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

  // `given`: an address as a person typed it in the working folder; otherwise as stored. `keep` writes a file's blob.
  const find = async (address: string, given: boolean, keep: boolean): Promise<Found | null> => {
    if (address.startsWith("commit:")) {
      const r = await proc.run(["git", "rev-parse", "-q", "--verify", `${address.slice(7)}^{commit}`]);
      const id = r.stdout.trim();
      return r.code === 0 ? { what: "commit", hash: id, address: `commit:${id}`, version: id } : null;
    }
    if (address === "tree:") return { what: "tree", hash: await tree() };
    if (address.includes("://")) return { what: "link", hash: (await git(["hash-object", "--stdin"], address)).trim() };
    const { top, prefix } = await where();
    const candidate = address.startsWith("/") ? address : `${top}/${fromTop(given ? prefix : "", address)}`;
    if ((await proc.run(["test", "-e", candidate])).code !== 0) return null;
    // Symlinks resolved: one inside pointing outside is refused; a path through a linked folder that lands inside is kept.
    const real = await proc.run(["realpath", candidate]);
    if (real.code !== 0) throw new Error(`cannot resolve ${address}: ${real.stderr.trim()}`);
    const abs = real.stdout.trim();
    if (abs !== top && !abs.startsWith(`${top}/`)) throw new Error(`${address} is outside the worktree`);
    const path = abs.slice(top.length + 1);
    if (!path || (await proc.run(["test", "-d", abs])).code === 0) throw new Error(`${address} is a folder; name a file, or use tree:`);
    return { what: "file", hash: (await git(["hash-object", ...(keep ? ["-w"] : []), "--", abs])).trim(), address: path };
  };
  const text = async (address: string, f: Found) => {
    if (f.what === "commit") return git(["show", "--stat", "--patch", f.hash]);
    if (f.what === "link") return address;
    if (f.what === "file") return git(["cat-file", "blob", f.hash]);
    const untracked = lines(await git(["ls-files", "-z", "--others", "--exclude-standard", "--full-name", ":/"]));
    return (await git(["diff", "--stat", "--patch", await base(), f.hash]))
      + (untracked.length ? `\nuntracked files:\n${untracked.join("\n")}\n` : "");
  };

  return {
    async capture(address) {
      const f = await find(address, true, true);
      return f && (f.version === undefined ? f : { ...f, provenance: await provenance(f.version) });
    },
    hash: async address => (await find(address, false, false))?.hash ?? null,
    async read(address, maxChars) {
      const f = await find(address, false, true);
      if (!f) throw new Error(`nothing at ${address}`);
      const t = await text(address, f);
      return t.length <= maxChars ? t : `${t.slice(0, maxChars)}\n[cut at ${maxChars} of ${t.length} characters]`;
    },
    async changed() {
      const since = lines(await git(["diff", "--name-only", "-z", await base(), "HEAD"]));
      return [...new Set([...(await status()), ...since])].sort();
    },
    async whole() {
      const hash = await tree();
      return { address: "tree:", hash, ...((await status()).length > 0 && { unpinned: "uncommitted changes" }) };
    },
    async config() {
      const f = await find(".loopkit/config.json", false, false);
      if (!f) return null;
      const r = await proc.run(["cat", `${(await where()).top}/.loopkit/config.json`]);
      if (r.code !== 0) throw new Error(`cannot read .loopkit/config.json: ${r.stderr.trim()}`);
      return { text: r.stdout, hash: f.hash };
    },
    async write(path, text) {
      const r = await proc.run(["sh", "-c", 'mkdir -p "$(dirname "$1")" && cat > "$1"', "sh", path], { input: text });
      if (r.code !== 0) throw new Error(`cannot write ${path}: ${r.stderr.trim()}`);
    },
  };
}
