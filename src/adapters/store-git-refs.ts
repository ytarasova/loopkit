import type { Focus, Proc, Store } from "../core/ports";
import { isRecord, type LkRecord } from "../core/records";

const PREFIX = "refs/loopkit/items/";
const FOCUS = "refs/worktree/loopkit/focus";
const HEX = /^[0-9a-f]{40}([0-9a-f]{24})?$/;

/**
 * A Store in git refs, outside the working folder and the index. Each work item is a ref whose tip tree holds
 * records.jsonl and evidence/<hash> for unversioned evidence whose hash names a blob or tree in the repo.
 */
export function gitRefsStore(proc: Proc): Store {
  const git = async (args: string[], input?: string) => {
    const r = await proc.run(["git", ...args], { input });
    if (r.code !== 0) throw new Error(`git ${args[0]}: ${r.stderr.trim()}`);
    return r.stdout;
  };
  const tryGit = (args: string[]) => git(args).then(s => s, () => null);
  const ref = (item: string) => {
    if (!/^[\w-][\w.-]*$/.test(item)) throw new Error(`not a work item id: ${item}`);
    return PREFIX + item;
  };
  const tipOf = async (item: string) => (await tryGit(["rev-parse", "-q", "--verify", `${ref(item)}^{commit}`]))?.trim() ?? "";
  const lines = async (tip: string) => (tip ? await git(["cat-file", "blob", `${tip}:records.jsonl`]) : "");

  // Kept evidence entries ("<mode> <type> <hash>\t<name>") for the records' unversioned evidence that names an object.
  const evidenceEntries = async (records: LkRecord[]) => {
    const hashes = [...new Set(records.flatMap(r => r.kind === "evidence" && !r.version && HEX.test(r.hash) ? [r.hash] : []))];
    if (!hashes.length) return [];
    const found = await git(["cat-file", "--batch-check=%(objectname) %(objecttype)"], hashes.join("\n") + "\n");
    return found.split("\n").flatMap(l => {
      const [hash, type] = l.split(" ");
      return type === "blob" ? [`100644 blob ${hash}\t${hash}`] : type === "tree" ? [`040000 tree ${hash}\t${hash}`] : [];
    });
  };

  const write = async (item: string, records: LkRecord[]) => {
    const tip = await tipOf(item);
    const text = (await lines(tip)) + records.map(r => JSON.stringify(r) + "\n").join("");
    const blob = (await git(["hash-object", "-w", "--stdin"], text)).trim();
    const kept = tip ? (await git(["ls-tree", tip, "evidence/"])).split("\n").filter(Boolean).map(l => l.replace("\tevidence/", "\t")) : [];
    const entries = [...new Set([...kept, ...(await evidenceEntries(records))])];
    const root = [`100644 blob ${blob}\trecords.jsonl`];
    if (entries.length) root.push(`040000 tree ${(await git(["mktree"], entries.join("\n") + "\n")).trim()}\tevidence`);
    const tree = (await git(["mktree"], root.join("\n") + "\n")).trim();
    const commit = (await git(["commit-tree", "--no-gpg-sign", tree, ...(tip ? ["-p", tip] : []), "-m", `loopkit: ${item}`])).trim();
    await git(["update-ref", ref(item), commit, tip]);
  };

  return {
    async append(item, records) {
      for (let attempt = 0; ; attempt++) {
        try { return await write(item, records); }
        catch (e) { if (attempt === 3) throw e; }   // lost a race: re-read and retry, three times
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
      const text = await tryGit(["cat-file", "blob", FOCUS]);
      try { return text ? (JSON.parse(text) as Focus) : {}; } catch { return {}; }
    },
    async setFocus(f) {
      const blob = (await git(["hash-object", "-w", "--stdin"], JSON.stringify(f))).trim();
      await git(["update-ref", FOCUS, blob]);
    },
  };
}
