import type { Connector, Focus, Proc, Store } from "../core/ports";
import { isRecord, type LkRecord } from "../core/records";

const PREFIX = "refs/loopkit/items/";
const FOCUS = "refs/worktree/loopkit/focus";
const HEX = /^[0-9a-f]{40}([0-9a-f]{24})?$/;
// Store commits carry a fixed identity, so pushing these refs never publishes the owner's; the actor is in each record's
// `by`. It is set in the environment: git prefers GIT_AUTHOR_* and GIT_COMMITTER_* over any config, so a caller's
// exported identity would otherwise win.
const AS = ["env", ...["AUTHOR", "COMMITTER"].flatMap(w => [`GIT_${w}_NAME=loopkit`, `GIT_${w}_EMAIL=loopkit@example.invalid`])];

/**
 * A Store in git refs, outside the working folder and the index. Each work item is a ref whose tip tree holds
 * records.jsonl and evidence/<hash> for unversioned evidence whose hash names a blob or tree in the repo.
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

  const write = async (item: string, tip: string, records: LkRecord[]) => {
    const text = (await lines(tip)) + records.map(r => JSON.stringify(r) + "\n").join("");
    const blob = (await git(["hash-object", "-w", "--stdin"], text)).trim();
    const kept = tip ? (await git(["ls-tree", tip, "evidence/"])).split("\n").filter(Boolean).map(l => l.replace("\tevidence/", "\t")) : [];
    const entries = [...new Set([...kept, ...(await evidenceEntries(records))])];
    const root = [`100644 blob ${blob}\trecords.jsonl`];
    if (entries.length) root.push(`040000 tree ${(await git(["mktree"], entries.join("\n") + "\n")).trim()}\tevidence`);
    const tree = (await git(["mktree"], root.join("\n") + "\n")).trim();
    const commit = (await git(["commit-tree", "--no-gpg-sign", tree, ...(tip ? ["-p", tip] : []), "-m", `loopkit: ${item}`], undefined, AS)).trim();
    await git(["update-ref", ref(item), commit, tip]);
  };

  return {
    async append(item, records) {
      for (let attempt = 0; ; attempt++) {
        const tip = await tipOf(item);
        try { return await write(item, tip, records); }
        catch (e) {
          // Only a lost race moves the tip; anything else fails at once. Retry three times.
          if (attempt === 3 || (await tipOf(item)) === tip) throw e;
          await new Promise(r => setTimeout(r, 10 + Math.random() * 40));
        }
      }
    },
    async read(item) {
      const records: LkRecord[] = [];
      let skipped = 0;
      for (const l of (await lines(await tipOf(item))).split("\n")) {
        if (!l.trim()) continue;
        let r: unknown;
        try { r = JSON.parse(l); } catch { r = null; }
        if (isRecord(r)) records.push(r); else skipped++;
      }
      return { records, skipped };
    },
    async items() {
      return (await git(["for-each-ref", "--format=%(refname:lstrip=3)", PREFIX])).split("\n").filter(Boolean);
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

/** The git refs store as a connector: its ref namespace reads and an object can be written. */
export const gitRefsConnector = (proc: Proc): Connector => ({ name: "git-refs", kind: "store", async check() {
  const refs = await proc.run(["git", "for-each-ref", "--format=%(refname)", PREFIX]);
  if (refs.code !== 0) return { ok: false, detail: `cannot read ${PREFIX}: ${refs.stderr.trim()}` };
  const w = await proc.run(["git", "hash-object", "-w", "--stdin"], { input: "" });
  if (w.code !== 0) return { ok: false, detail: `cannot write an object: ${w.stderr.trim()}` };
  return { ok: true, detail: `${refs.stdout.split("\n").filter(Boolean).length} work items under ${PREFIX}` };
} });
