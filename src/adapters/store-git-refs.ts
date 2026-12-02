import type { Connector, Focus, Proc, Store } from "../core/ports";
import { isRecord, type LkRecord } from "../core/records";

const PREFIX = "refs/loopkit/items/";
// Local only, never pushed: per item, a tree of the content of its unversioned evidence (a file's blob, the whole
// working state's tree, untracked files included), so git keeps what a record's hash names. A push of refs/loopkit/*
// carries records only: addresses and hashes, no file content.
const LOCAL = "refs/loopkit-local/evidence/";
const FOCUS = "refs/worktree/loopkit/focus";
// The local, never pushed folder under the git common dir (as the mod's host files are): $d in a shell.
const COMMON = 'g="$(git rev-parse --path-format=absolute --git-common-dir)" && d="$g/loopkit" && ';
const HEX = /^[0-9a-f]{40}([0-9a-f]{24})?$/;
// Store commits carry a fixed identity, so pushing these refs never publishes the owner's; the actor is in each record's
// `by`. It is set in the environment: git prefers GIT_AUTHOR_* and GIT_COMMITTER_* over any config, so a caller's
// exported identity would otherwise win.
const AS = ["env", ...["AUTHOR", "COMMITTER"].flatMap(w => [`GIT_${w}_NAME=loopkit`, `GIT_${w}_EMAIL=loopkit@example.invalid`])];

/**
 * A Store in git refs, outside the working folder and the index. Each work item is a ref whose tip tree holds
 * records.jsonl only. The content its unversioned evidence names (a blob or a tree in the repo) is kept under LOCAL.
 */
export function gitRefsStore(proc: Proc): Store {
  const git = async (args: string[], input?: string, env: string[] = []) => {
    const r = await proc.run([...env, "git", ...args], { input });
    if (r.code !== 0) throw new Error(`git ${args.find(a => !a.startsWith("-") && !a.includes("="))}: ${r.stderr.trim()}`);
    return r.stdout;
  };
  // The ref's object id, or "" when the ref does not exist. Anything else (not a repo, a broken store) throws.
  const resolve = async (name: string) => {
    const r = await proc.run(["git", "rev-parse", "-q", "--verify", name]);
    if (r.code === 1) return "";
    if (r.code !== 0) throw new Error(`git rev-parse: ${r.stderr.trim()}`);
    return r.stdout.trim();
  };
  const ref = (item: string) => {
    if (!/^[\w-][\w.-]*$/.test(item)) throw new Error(`not a work item id: ${item}`);
    return PREFIX + item;
  };
  const tipOf = (item: string) => resolve(`${ref(item)}^{commit}`);
  const lines = async (tip: string) => (tip ? await git(["cat-file", "blob", `${tip}:records.jsonl`]) : "");
  // The records in records.jsonl, oldest first; a line that is not a record is skipped and counted.
  const parse = (text: string) => {
    const records: LkRecord[] = [];
    let skipped = 0;
    for (const l of text.split("\n")) {
      if (!l.trim()) continue;
      let r: unknown;
      try { r = JSON.parse(l); } catch { r = null; }
      if (isRecord(r)) records.push(r); else skipped++;
    }
    return { records, skipped };
  };

  // Evidence entries ("<mode> <type> <hash>\t<name>") for the records' unversioned evidence that names a blob or tree.
  const evidenceEntries = async (records: LkRecord[]) => {
    const hashes = [...new Set(records.flatMap(r => r.kind === "evidence" && !r.version && HEX.test(r.hash) ? [r.hash] : []))];
    if (!hashes.length) return [];
    const found = await git(["cat-file", "--batch-check=%(objectname) %(objecttype)"], hashes.join("\n") + "\n");
    return found.split("\n").flatMap(l => {
      const [hash, type] = l.split(" ");
      return type === "blob" ? [`100644 blob ${hash}\t${hash}`] : type === "tree" ? [`040000 tree ${hash}\t${hash}`] : [];
    });
  };

  // Points `name` at make(its old value), compare-and-swap. Only a lost race moves the ref; anything else fails at once.
  // A lost race is retried three times.
  const swap = async (name: string, make: (old: string) => Promise<string>) => {
    for (let attempt = 0; ; attempt++) {
      const old = await resolve(name);
      try { return void await git(["update-ref", name, await make(old), old]); }
      catch (e) {
        if (attempt === 3 || (await resolve(name)) === old) throw e;
        await new Promise(r => setTimeout(r, 10 + Math.random() * 40));
      }
    }
  };
  const entries = async (tree: string) => tree ? (await git(["ls-tree", tree])).split("\n").filter(Boolean) : [];

  return {
    async append(item, records) {
      const name = ref(item), keep = await evidenceEntries(records);
      // The content first, under the local ref, so no record names a hash whose content git may prune.
      if (keep.length) await swap(name.replace(PREFIX, LOCAL), async old =>
        (await git(["mktree"], [...new Set([...await entries(old), ...keep])].join("\n") + "\n")).trim());
      await swap(name, async tip => {
        const text = (await lines(tip)) + records.map(r => JSON.stringify(r) + "\n").join("");
        const blob = (await git(["hash-object", "-w", "--stdin"], text)).trim();
        const tree = (await git(["mktree"], `100644 blob ${blob}\trecords.jsonl\n`)).trim();
        return (await git(["commit-tree", "--no-gpg-sign", tree, ...(tip ? ["-p", tip] : []), "-m", `loopkit: ${item}`], undefined, AS)).trim();
      });
    },
    read: async item => parse(await lines(await tipOf(item))),
    async items() {
      return (await git(["for-each-ref", "--format=%(refname:lstrip=3)", PREFIX])).split("\n").filter(Boolean);
    },
    // The picks are kept in <git common dir>/loopkit/each-<key>.json, local, never pushed: per item, its tip and its
    // pick. One process lists the tips and reads that file; only an item whose tip moved is read again, and the file is
    // written only when one did.
    async each(key, pick) {
      const name = key.replace(/[^a-z0-9-]/gi, "");
      const r = await proc.run(["sh", "-c", `${COMMON}git for-each-ref --format='%(refname:lstrip=3) %(objectname)' ${PREFIX} || exit 1; echo ---; cat "$d/each-$1.json" 2>/dev/null; exit 0`, "sh", name]);
      if (r.code !== 0) throw new Error(`git for-each-ref: ${r.stderr.trim()}`);
      const printed = r.stdout.split("\n"), cut = printed.indexOf("---");
      const refs = printed.slice(0, cut).join("\n"), saved = printed.slice(cut + 1).join("\n");
      let kept: Record<string, { tip: string; value: unknown }> = {};
      try { kept = JSON.parse(saved) ?? {}; } catch { /* none yet, or unreadable: every item is read */ }
      const tips = refs.split("\n").filter(Boolean).map(l => l.split(" ") as [string, string]);
      let moved = false;
      const out = await Promise.all(tips.map(async ([item, tip]) => {
        if (kept[item]?.tip === tip) return { item, value: kept[item]!.value as ReturnType<typeof pick> };
        try {
          const value = pick(parse(await lines(tip)).records);
          kept[item] = { tip, value };
          moved = true;
          return { item, value };
        } catch (e) { return { item, why: (e as Error).message }; }
      }));
      for (const item of Object.keys(kept)) if (!tips.some(([i]) => i === item)) { delete kept[item]; moved = true; }
      if (moved) await proc.run(["sh", "-c", `${COMMON}mkdir -p "$d" && cat > "$d/each-$1.json.$$" && mv "$d/each-$1.json.$$" "$d/each-$1.json"`, "sh", name],
        { input: JSON.stringify(kept) });
      return out;
    },
    async focus() {
      if (!(await resolve(FOCUS))) return {};
      const text = await git(["cat-file", "blob", FOCUS]);
      let f: unknown;
      try { f = JSON.parse(text); } catch { return {}; }
      return typeof f === "object" && f !== null && !Array.isArray(f) ? (f as Focus) : {};
    },
    async setFocus(f) {
      const blob = (await git(["hash-object", "-w", "--stdin"], JSON.stringify(f))).trim();
      await git(["update-ref", FOCUS, blob]);
    },
  };
}

/**
 * One-off, for an item ref written before evidence content moved out (its commits' trees hold evidence/). Records are
 * only added, never edited, so the ref is rebuilt, not edited: the same chain of records.jsonl, commit by commit, with
 * each commit's dates and the loopkit identity, and no evidence/. The old tip is kept, never pushed, at
 * refs/loopkit-local/backup/<item>-<old tip>; its evidence entries join the local evidence ref. A writer that moves the
 * ref meanwhile makes it throw; run it again. Gives the items rebuilt.
 */
export async function moveSnapshots(proc: Proc): Promise<string[]> {
  const git = async (args: string[], input?: string, env: string[] = []) => {
    const r = await proc.run([...env, "git", ...args], { input });
    if (r.code !== 0) throw new Error(`git ${args[0]}: ${r.stderr.trim()}`);
    return r.stdout.trim();
  };
  const moved: string[] = [];
  for (const item of (await git(["for-each-ref", "--format=%(refname:lstrip=3)", PREFIX])).split("\n").filter(Boolean)) {
    const tip = await git(["rev-parse", `${PREFIX}${item}^{commit}`]);
    if (!(await git(["rev-list", "-1", tip, "--", "evidence"]))) continue;
    const local = await git(["rev-parse", "-q", "--verify", LOCAL + item]).catch(() => "");
    const kept = [...new Set([...(local ? (await git(["ls-tree", local])).split("\n") : []),
      ...(await git(["ls-tree", `${tip}:evidence`])).split("\n")].filter(Boolean))];
    await git(["update-ref", `refs/loopkit-local/backup/${item}-${tip}`, tip, ""]);
    await git(["update-ref", LOCAL + item, await git(["mktree"], kept.join("\n") + "\n"), local]);
    let parent = "";
    for (const line of (await git(["log", "--first-parent", "--reverse", "--format=%H %aI %cI", tip])).split("\n")) {
      const [c, authored, committed] = line.split(" ");
      const tree = await git(["mktree"], `100644 blob ${await git(["rev-parse", `${c}:records.jsonl`])}\trecords.jsonl\n`);
      parent = await git(["commit-tree", "--no-gpg-sign", tree, ...(parent ? ["-p", parent] : []), "-m", `loopkit: ${item}`],
        undefined, [...AS, `GIT_AUTHOR_DATE=${authored}`, `GIT_COMMITTER_DATE=${committed}`]);
    }
    await git(["update-ref", PREFIX + item, parent, tip]);
    moved.push(item);
  }
  return moved;
}

/** The git refs store as a connector: its ref namespace reads and an object can be written. */
export const gitRefsConnector = (proc: Proc): Connector => ({ name: "git-refs", kind: "store", async check() {
  const refs = await proc.run(["git", "for-each-ref", "--format=%(refname)", PREFIX]);
  if (refs.code !== 0) return { ok: false, detail: `cannot read ${PREFIX}: ${refs.stderr.trim()}` };
  const w = await proc.run(["git", "hash-object", "-w", "--stdin"], { input: "" });
  if (w.code !== 0) return { ok: false, detail: `cannot write an object: ${w.stderr.trim()}` };
  return { ok: true, detail: `${refs.stdout.split("\n").filter(Boolean).length} work items under ${PREFIX}` };
} });
