import { afterAll, beforeEach, describe, expect, test } from "bun:test";
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { gitRefsStore, moveSnapshots } from "../../src/adapters/store-git-refs";
import { memoryStore } from "../../src/adapters/store-memory";
import { repoKit } from "../support/repo-kit";
import { AGENT, says, stored, unsaid } from "../support/kit";
import { bunProc } from "../../src/adapters/proc-bun";
import type { Store } from "../../src/core/ports";
import type { Evidence, LkRecord } from "../../src/core/records";
import { storeContract } from "../support/store-contract";
import { removeTempRepos, tempRepo } from "../support/repo";

afterAll(removeTempRepos);

const by = { kind: "agent", name: "fixture-agent" } as const;
const decision = (id: string): LkRecord => stored<LkRecord>({ id, at: "2026-12-01T00:00:00Z", by, links: [], kind: "decision", about: "x", what: "y" });
const evidence = (id: string, what: string, hash: string): Evidence => stored<Evidence>
  ({ id, at: "2026-12-01T00:00:00Z", by, links: [], kind: "evidence", iteration: "i-1-0", what, address: what, hash });

describe("memory", () => {
  let s: Store;
  beforeEach(() => { s = memoryStore(); });
  storeContract(async () => s);
});

describe("git-refs", () => {
  let repo: Awaited<ReturnType<typeof tempRepo>>;
  beforeEach(async () => { repo = await tempRepo(); });
  storeContract(async () => gitRefsStore(bunProc(repo.cwd)));
});

test("git-refs: each reads only the items written since: a second call with no new write reads no records", async () => {
  const repo = await tempRepo();
  const proc = bunProc(repo.cwd), reads: string[] = [];
  const counted = { run: (argv: string[], o?: { input?: string; timeoutMs?: number }) => (argv.join(" ").includes(":records.jsonl") && reads.push(argv.join(" ")), proc.run(argv, o)) };
  const s = gitRefsStore(counted);
  await s.append("x", [decision("d-1-0")]); await s.append("y", [decision("d-2-0")]);
  const ids = (rs: LkRecord[]) => rs.map(r => r.id);
  reads.length = 0;
  expect(await s.each("k", ids)).toEqual([{ item: "x", value: ["d-1-0"] }, { item: "y", value: ["d-2-0"] }]);
  expect(reads.length).toBe(2);
  reads.length = 0;
  expect(await gitRefsStore(counted).each("k", ids)).toEqual([{ item: "x", value: ["d-1-0"] }, { item: "y", value: ["d-2-0"] }]);   // a new instance: kept on disk
  expect(reads).toEqual([]);
  await s.append("y", [decision("d-3-0")]);
  reads.length = 0;
  expect(await s.each("k", ids)).toEqual([{ item: "x", value: ["d-1-0"] }, { item: "y", value: ["d-2-0", "d-3-0"] }]);
  expect(reads.length).toBe(1);   // y only
});

test("git-refs: each gives an item that cannot be read with why; the others still are", async () => {
  const repo = await tempRepo();
  const s = gitRefsStore(bunProc(repo.cwd));
  await s.append("x", [decision("d-1-0")]);
  repo.sh("git update-ref refs/loopkit/items/broken HEAD");   // a commit with no records.jsonl
  const out = await s.each("k", rs => rs.length);
  expect(out.find(e => e.item === "x")).toEqual({ item: "x", value: 1 });
  expect(out.find(e => e.item === "broken")).toMatchObject({ item: "broken", why: expect.stringContaining("records.jsonl") });
});

test("git-refs: the working folder and the index are untouched by a write", async () => {
  const repo = await tempRepo();
  await gitRefsStore(bunProc(repo.cwd)).append("x", [decision("d-1-0")]);
  expect(repo.sh("git status --porcelain")).toBe("");
});

test("git-refs: two writers at once both land", async () => {
  const repo = await tempRepo();
  const wt = `${repo.cwd}-wt`;
  repo.sh(`git worktree add -q ${wt} -b other`);
  const a = gitRefsStore(bunProc(repo.cwd)), b = gitRefsStore(bunProc(wt));
  await Promise.all([a.append("x", [decision("d-1-0")]), b.append("x", [decision("d-2-0")])]);
  expect((await a.read("x")).records.map(r => r.id).sort()).toEqual(["d-1-0", "d-2-0"]);
});

test("git-refs: two worktrees keep two focuses and share the records", async () => {      // P19
  const repo = await tempRepo();
  const wt = `${repo.cwd}-wt`;
  repo.sh(`git worktree add -q ${wt} -b other`);
  const a = gitRefsStore(bunProc(repo.cwd)), b = gitRefsStore(bunProc(wt));
  await a.setFocus({ item: "x", iteration: "i-1" });
  await b.setFocus({ item: "x", iteration: "i-2" });
  expect(await a.focus()).toEqual({ item: "x", iteration: "i-1" });
  expect(await b.focus()).toEqual({ item: "x", iteration: "i-2" });
  await a.append("x", stored<LkRecord[]>([{ id: "d-1-0", at: "2026-12-01T00:00:00Z", by: { kind: "agent", name: "fixture-agent" }, links: [], kind: "decision", about: "x", what: "y" }]));
  expect((await b.read("x")).records.map(r => r.id)).toEqual(["d-1-0"]);
});

test("git-refs: an evidence blob with no version is reachable from the local evidence ref", async () => {
  const repo = await tempRepo();
  repo.write("a.md", "hello\n");
  const hash = repo.sh("git hash-object -w a.md");
  await gitRefsStore(bunProc(repo.cwd)).append("x", [evidence("e-1-0", "file", hash)]);
  expect(repo.sh(`git cat-file -t refs/loopkit-local/evidence/x:${hash}`)).toBe("blob");
});

test("git-refs: a line that is not a record is skipped and counted", async () => {
  const repo = await tempRepo();
  repo.write("records.jsonl", `${JSON.stringify(decision("d-1-0"))}\n{}\n`);
  const blob = repo.sh("git hash-object -w records.jsonl");
  const tree = repo.sh(`printf '100644 blob ${blob}\\trecords.jsonl\\n' | git mktree`);
  repo.sh(`git update-ref refs/loopkit/items/x $(git commit-tree ${tree} -m t)`);
  const { records, skipped } = await gitRefsStore(bunProc(repo.cwd)).read("x");
  expect(records).toHaveLength(1);
  expect(skipped).toBe(1);
});

test("git-refs: tree evidence is kept as a tree entry under the local evidence ref", async () => {
  const repo = await tempRepo();
  const hash = repo.sh("git write-tree");
  await gitRefsStore(bunProc(repo.cwd)).append("x", [evidence("e-1-0", "tree", hash)]);
  expect(repo.sh(`git cat-file -t refs/loopkit-local/evidence/x:${hash}`)).toBe("tree");
});

test("git-refs: link evidence is skipped and the append succeeds", async () => {
  const repo = await tempRepo();
  const hash = "0123456789abcdef0123456789abcdef01234567";   // names no object
  const s = gitRefsStore(bunProc(repo.cwd));
  await s.append("x", [evidence("e-1-0", "link", hash)]);
  expect(repo.sh("git rev-parse -q --verify refs/loopkit-local/evidence/x || true")).toBe("");
  expect((await s.read("x")).records.map(r => r.id)).toEqual(["e-1-0"]);
});

// Every object reachable from a ref namespace, by id.
const reachable = (repo: { sh: (c: string) => string }, glob: string) =>
  new Set(repo.sh(`git rev-list --objects --glob=${glob}`).split("\n").map(l => l.split(" ")[0]));

test("git-refs: after a check on untracked files, nothing reachable from refs/loopkit/* holds their content", async () => {
  const repo = await tempRepo();
  repo.sh("git branch -m work");   // no default branch: no base, so the blueprint written here is the blueprint
  repo.write(".loopkit/blueprint.json", JSON.stringify({ checks: [{ name: "tests", tool: "bun-test", run: ["true"], when: ["src/**"] }], model: { argv: [] } }));
  repo.write("src/notes.txt", "an untracked scratch note\n");
  const lk = repoKit(repo.cwd, AGENT, says({}), true);   // a person drives it: with no base, the file's check runs only then
  await lk.newItem("ask", ["one"]);
  await lk.check();
  const records = await gitRefsStore(bunProc(repo.cwd)).read((await lk.focus()).item!);
  const tree = records.records.find((r): r is Evidence => r.kind === "evidence" && unsaid(r.what) === "tree")!;
  const note = repo.sh("git hash-object src/notes.txt");
  expect(repo.sh(`git ls-tree -r ${tree.hash}`)).toContain(note);                    // the judged state holds the note
  const pushed = reachable(repo, "refs/loopkit");
  expect(pushed.has(note)).toBe(false);
  expect(pushed.has(tree.hash)).toBe(false);
  expect(repo.sh(`git ls-tree -r refs/loopkit/items/${(await lk.focus()).item}`)).not.toContain(note);
  expect(reachable(repo, "refs/loopkit-local").has(note)).toBe(true);               // kept, locally
  expect(tree.hash).toMatch(/^[0-9a-f]{40}$/);                                       // the record still names what it judged
});

test("git-refs: moveSnapshots rebuilds an old item ref with every record, its content moved to local refs", async () => {
  const repo = await tempRepo();
  repo.write("a.md", "hello\n");
  const blob = repo.sh("git hash-object -w a.md");
  // The old layout: each commit's tree holds records.jsonl and evidence/<hash>.
  const commit = (lines: string, parent: string, date: string) => {
    repo.write("records.jsonl", lines);
    const r = repo.sh("git hash-object -w records.jsonl"), ev = repo.sh(`printf '100644 blob ${blob}\\t${blob}\\n' | git mktree`);
    const t = repo.sh(`printf '100644 blob ${r}\\trecords.jsonl\\n040000 tree ${ev}\\tevidence\\n' | git mktree`);
    return repo.sh(`GIT_AUTHOR_DATE=${date} GIT_COMMITTER_DATE=${date} git commit-tree ${t} ${parent ? `-p ${parent}` : ""} -m 'loopkit: x'`);
  };
  const one = `${JSON.stringify(evidence("e-1-0", "file", blob))}\n`, two = `${one}${JSON.stringify(decision("d-1-0"))}\n`;
  const old = commit(two, commit(one, "", "2026-12-01T01:00:00Z"), "2026-12-01T02:00:00Z");
  repo.sh(`git update-ref refs/loopkit/items/x ${old}`);
  const proc = bunProc(repo.cwd);
  expect(await moveSnapshots(proc)).toEqual(["x"]);
  expect((await gitRefsStore(proc).read("x")).records.map(r => r.id)).toEqual(["e-1-0", "d-1-0"]);
  expect(repo.sh("git log --format='%aI %an' refs/loopkit/items/x").split("\n")).toEqual(["2026-12-01T02:00:00Z loopkit", "2026-12-01T01:00:00Z loopkit"]);
  expect(reachable(repo, "refs/loopkit").has(blob)).toBe(false);
  expect(repo.sh(`git rev-parse refs/loopkit-local/backup/x-${old}`)).toBe(old);
  expect(repo.sh(`git cat-file -t refs/loopkit-local/evidence/x:${blob}`)).toBe("blob");
  expect(await moveSnapshots(proc)).toEqual([]);                                     // once is enough
});

test("proc: a program that is not found answers 127", async () => {
  const r = await bunProc(process.cwd()).run(["no-such-program-xyz"]);
  expect(r.code).toBe(127);
  expect(r.stderr).toContain("not found");
});

test("proc: a run past its timeout is killed and says so", async () => {
  const t = Date.now();
  const r = await bunProc(process.cwd()).run(["sleep", "5"], { timeoutMs: 100 });
  expect(r.timedOut).toBe(true);
  expect(Date.now() - t).toBeLessThan(2000);
});

test("proc: a grandchild holding the pipes does not outlast the timeout", async () => {
  const t = Date.now();
  const r = await bunProc(process.cwd()).run(["sh", "-c", "sleep 5; true"], { timeoutMs: 200 });
  expect(r.timedOut).toBe(true);
  expect(Date.now() - t).toBeLessThan(2000);
});

test("proc: a child that ignores TERM does not outlast the timeout", async () => {
  const t = Date.now();
  const r = await bunProc(process.cwd()).run(["sh", "-c", "trap '' TERM; sleep 5; true"], { timeoutMs: 200 });
  expect(r.timedOut).toBe(true);
  expect(Date.now() - t).toBeLessThan(2000);
});

const LOOPKIT = "loopkit <loopkit@example.invalid>";
test("git-refs: a store commit is by loopkit, not the repo's identity", async () => {
  const repo = await tempRepo();
  await gitRefsStore(bunProc(repo.cwd)).append("x", [decision("d-1-0")]);
  expect(repo.sh("git log -1 --format='%an <%ae>|%cn <%ce>' refs/loopkit/items/x")).toBe(`${LOOPKIT}|${LOOPKIT}`);
});

test("git-refs: a store commit is by loopkit even with GIT_AUTHOR_* and GIT_COMMITTER_* set", async () => {
  const repo = await tempRepo();
  const keys = ["GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL"] as const;
  for (const k of keys) process.env[k] = k.endsWith("NAME") ? "Real Person" : "real@person.test";
  try { await gitRefsStore(bunProc(repo.cwd)).append("x", [decision("d-1-0")]); }
  finally { for (const k of keys) delete process.env[k]; }
  expect(repo.sh("git log -1 --format='%an <%ae>|%cn <%ce>' refs/loopkit/items/x")).toBe(`${LOOPKIT}|${LOOPKIT}`);
});

test("tests: a temp repo never writes the fixture identity into the repo the tests run from, under a hook's GIT_DIR", async () => {
  const real = await tempRepo();                                                  // stands in for the repo the tests run from
  real.sh("git config user.name owner && git config user.email owner@example.invalid");
  const head = real.sh("git rev-parse HEAD");
  process.env.GIT_DIR = `${real.cwd}/.git`; process.env.GIT_INDEX_FILE = `${real.cwd}/.git/index`;   // as a pre-commit hook exports them
  try {
    const temp = await tempRepo();
    temp.write("b.md", "b\n");
    temp.sh("git add -A && git commit -q -m b");
  } finally { delete process.env.GIT_DIR; delete process.env.GIT_INDEX_FILE; }
  expect(real.sh("git config user.name")).toBe("owner");
  expect(real.sh("git rev-parse HEAD")).toBe(head);
});

test("git-refs: append works in a repo with no identity", async () => {
  const repo = await tempRepo();
  repo.sh("git config --unset user.name && git config --unset user.email && git config user.useConfigOnly true");
  expect(() => repo.sh("git commit-tree $(git write-tree) -m t 2>/dev/null")).toThrow();   // the repo really has none
  const s = gitRefsStore(bunProc(repo.cwd));
  await s.append("x", [decision("d-1-0")]);
  expect((await s.read("x")).records.map(r => r.id)).toEqual(["d-1-0"]);
});

test("git-refs: read and focus in a folder that is not a repo throw", async () => {
  const dir = mkdtempSync(join(tmpdir(), "loopkit-norepo-"));
  try {
    const s = gitRefsStore(bunProc(dir));
    await expect(s.read("x")).rejects.toThrow();
    await expect(s.focus()).rejects.toThrow();
  } finally { rmSync(dir, { recursive: true, force: true }); }
});

test("git-refs: a focus that is not a JSON object reads as none", async () => {
  const repo = await tempRepo();
  repo.sh("git update-ref refs/worktree/loopkit/focus $(echo '[1]' | git hash-object -w --stdin)");
  expect(await gitRefsStore(bunProc(repo.cwd)).focus()).toEqual({});
});
