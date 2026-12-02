import type { Artifacts, Captured, Connector, Proc } from "../core/ports";

type Found = Omit<Captured, "provenance">;
const CONFIG = ".loopkit/blueprint.json", OLD_CONFIG = ".loopkit/config.json";
// What doctor says of the two names (the new one wins when both exist; the rename is the person's to make).
const RENAME = `the blueprint is read from ${OLD_CONFIG}; rename it: git mv ${OLD_CONFIG} ${CONFIG}`;
const BOTH = `${CONFIG} and ${OLD_CONFIG} both exist; ${CONFIG} is used and ${OLD_CONFIG} is ignored; remove ${OLD_CONFIG}`;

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
  // The work's base: the merge-base of HEAD with the default branch, and which ref named it. The default branch is
  // origin/HEAD; with none, the first of init.defaultBranch, main and master that exists (origin's, else the local
  // one). The branch HEAD is on is never the base: it moves with the work, so a blueprint committed there would be its
  // own blueprint. Undefined when none is known. Read once.
  let found: Promise<{ rev: string; ref: string } | undefined> | undefined;
  const located = () => found ??= (async () => {
    const head = await proc.run(["git", "symbolic-ref", "-q", "refs/remotes/origin/HEAD"]);
    const init = (await proc.run(["git", "config", "--get", "init.defaultBranch"])).stdout.trim();
    const on = (await proc.run(["git", "symbolic-ref", "-q", "HEAD"])).stdout.trim();
    const names = [...new Set([init, "main", "master"].filter(Boolean))];
    const refs = [...head.code === 0 ? [head.stdout.trim()] : [], ...names.flatMap(n => [`refs/remotes/origin/${n}`, `refs/heads/${n}`])]
      .filter(r => r !== on);
    for (const ref of refs) {
      const mb = await proc.run(["git", "merge-base", ref, "HEAD"]);
      if (mb.code === 0) return { rev: mb.stdout.trim(), ref: ref.replace(/^refs\/(remotes\/|heads\/)/, "") };
    }
    return undefined;
  })();
  const known = async () => (await located())?.rev;
  // The base to diff against: the merge-base, else the empty tree.
  const base = async () => (await known()) ?? (await git(["hash-object", "-t", "tree", "--stdin"], "")).trim();
  // A file as the commit `rev` holds it, by its path from the repo's top; null when absent.
  const at = async (rev: string, path: string) => {
    const b = await proc.run(["git", "rev-parse", "-q", "--verify", `${rev}:${path}`]);
    return b.code === 0 ? { text: await git(["cat-file", "blob", b.stdout.trim()]), hash: b.stdout.trim() } : null;
  };
  // A file of the working folder by its path from the repo's top, as text; null when absent.
  // `keep` writes its blob, so a blueprint accepted by this hash can be read back by it.
  const here = async (path: string, keep = false) => {
    const f = await find(path, false, keep);
    if (!f) return null;
    const r = await proc.run(["cat", `${(await where()).top}/${path}`]);
    if (r.code !== 0) throw new Error(`cannot read ${path}: ${r.stderr.trim()}`);
    return { text: r.stdout, hash: f.hash };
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
    async base() {
      const l = await located();
      return l && `the merge-base with ${l.ref} (${l.rev.slice(0, 7)})`;
    },
    // The working blueprint's blob is written when read, so the blueprint accepted by its hash can be read back by it later.
    // A blueprint read by its hash (an accepted blueprint) is kept under refs/loopkit-local/blueprint/<hash>, never pushed, so
    // `git gc` cannot prune it once it has been the blueprint in use.
    async config(from) {
      if (from === "work") {
        const fresh = await here(CONFIG, true), old = await here(OLD_CONFIG, !fresh);
        return fresh ? { ...fresh, ...(old && { note: BOTH }) } : old ? { ...old, note: RENAME } : null;
      }
      if (typeof from === "object") {
        if (!/^[0-9a-f]{40}([0-9a-f]{24})?$/.test(from.hash)) return undefined;
        // Kept already: the ref is read, never locked. Else the blob is checked and kept; firings at once can race for the
        // ref's lock, and a lost race (or a stale lock) fails only the keeping, never the read.
        const pin = `refs/loopkit-local/blueprint/${from.hash}`;
        if ((await proc.run(["git", "rev-parse", "-q", "--verify", pin])).stdout.trim() !== from.hash) {
          const t = await proc.run(["git", "cat-file", "-t", from.hash]);
          if (t.code !== 0 || t.stdout.trim() !== "blob") return undefined;
          await proc.run(["git", "update-ref", pin, from.hash]);
        }
        return { text: await git(["cat-file", "blob", from.hash]), hash: from.hash };
      }
      const b = await known();
      return b === undefined ? undefined : (await at(b, CONFIG)) ?? at(b, OLD_CONFIG);
    },
    async text(path) {
      const b = await known();
      return (await (b === undefined ? here(path) : at(b, path)))?.text ?? null;
    },
    // The base checked out in a folder of its own, made at the first run and removed by done(). Programs run there
    // through `sh`, so any Proc can run them.
    async baseline() {
      const b = await known();
      if (b === undefined) return null;
      const hash = (await git(["rev-parse", `${b}^{tree}`])).trim();
      let made: Promise<{ tmp: string; dir: string }> | undefined;
      const folder = () => made ??= (async () => {
        const t = await proc.run(["mktemp", "-d"]);
        if (t.code !== 0) throw new Error(`cannot make a folder for the base: ${t.stderr.trim()}`);
        const tmp = t.stdout.trim(), dir = `${tmp}/base`;
        await git(["worktree", "add", "--detach", dir, b]);
        // ponytail: the base runs with the working folder's installed dependencies (node_modules linked), not its own;
        // install per base if a dependency change makes a base run fail.
        await proc.run(["sh", "-c", '[ -d "$1/node_modules" ] && [ ! -e "$2/node_modules" ] && ln -s "$1/node_modules" "$2/node_modules"; true', "sh", (await where()).top, dir]);
        return { tmp, dir };
      })();
      return { hash,
        proc: { run: async (argv, opts) => proc.run(["sh", "-c", 'cd "$0" && exec "$@"', (await folder()).dir, ...argv], opts) },
        async done() {
          const m = await made?.catch(() => undefined);
          if (!m) return;
          await proc.run(["git", "worktree", "remove", "--force", m.dir]);
          await proc.run(["rm", "-rf", m.tmp]);
        } };
    },
    async write(path, text) {
      const r = await proc.run(["sh", "-c", 'mkdir -p "$(dirname "$1")" && cat > "$1"', "sh", path], { input: text });
      if (r.code !== 0) throw new Error(`cannot write ${path}: ${r.stderr.trim()}`);
    },
  };
}
