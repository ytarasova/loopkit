import { afterAll, expect, test } from "bun:test";
import { gitArtifacts } from "../../src/adapters/git";
import { noteFor } from "../../src/adapters/git-ai";
import { bunProc } from "../../src/adapters/proc-bun";
import type { Proc } from "../../src/core/ports";
import { removeTempRepos, tempRepo } from "../support/repo";

afterAll(removeTempRepos);

test("git-ai: a commit with no note is provenance unchecked", async () => {                    // P14
  const repo = await tempRepo();
  const proc = bunProc(repo.cwd);
  const sha = repo.sh("git rev-parse HEAD");
  expect(await noteFor(proc, sha)).toBe("unchecked");
  const c = await gitArtifacts(proc, v => noteFor(proc, v)).capture("commit:HEAD");
  expect(c).toEqual({ what: "commit", hash: sha, version: sha, provenance: "unchecked" });
});
test("git: the whole-state hash survives a commit, changes on an edit, and counts an untracked file", async () => {
  const repo = await tempRepo();
  const g = gitArtifacts(bunProc(repo.cwd), async () => "unchecked");
  const clean = await g.whole();
  expect(clean.unpinned).toBeUndefined();
  repo.write("src/a.ts", "1");
  const dirty = await g.whole();
  expect(dirty.hash).not.toBe(clean.hash);
  expect(dirty.unpinned).toBe("uncommitted changes");
  repo.sh("git add -A && git commit -q -m x");
  const committed = await g.whole();
  expect(committed.hash).toBe(dirty.hash);
  expect(committed.unpinned).toBeUndefined();
  expect(repo.sh("git status --porcelain")).toBe("");
});
test("git: a file's hash is null once deleted and differs after an edit", async () => {
  const repo = await tempRepo();
  const g = gitArtifacts(bunProc(repo.cwd), async () => "unchecked");
  repo.write("spec.md", "v1");
  const first = await g.hash("spec.md");
  expect((await g.capture("spec.md"))?.what).toBe("file");
  repo.write("spec.md", "v2");
  const second = await g.hash("spec.md");
  repo.sh("rm spec.md");
  const third = await g.hash("spec.md");
  expect(first).toBeTruthy();
  expect(second).not.toBe(first);
  expect(third).toBeNull();
  expect(await g.capture("spec.md")).toBeNull();
});
test("git: a link is hashed by its address and never changes", async () => {
  const repo = await tempRepo();
  const g = gitArtifacts(bunProc(repo.cwd), async () => "unchecked");
  const a = await g.capture("https://example.invalid/doc");
  const b = await g.capture("https://example.invalid/doc");
  expect(a?.what).toBe("link");
  expect(a?.hash).toBe(b!.hash);
  expect(await g.read("https://example.invalid/doc", 100)).toBe("https://example.invalid/doc");
});
test("git: a tree read lists untracked files, and falls back to the empty tree with no default branch", async () => {
  const repo = await tempRepo();
  const g = gitArtifacts(bunProc(repo.cwd), async () => "unchecked");
  repo.write("new.txt", "hello\n");
  const text = await g.read("tree:", 200000);
  expect(text).toContain("new.txt");
  expect(text).toContain("README.md");   // against the empty tree, every file is new
  expect(repo.sh("git status --porcelain")).toBe("?? new.txt");
});
test("git: a tree read diffs against the merge-base with the default branch", async () => {
  const repo = await tempRepo();
  repo.sh("git update-ref refs/remotes/origin/main HEAD && git symbolic-ref refs/remotes/origin/HEAD refs/remotes/origin/main");
  const g = gitArtifacts(bunProc(repo.cwd), async () => "unchecked");
  repo.write("src/a.ts", "1");
  repo.sh("git add -A && git commit -q -m a");
  repo.write("b.txt", "2");
  const text = await g.read("tree:", 200000);
  expect(text).toContain("src/a.ts");
  expect(text).toContain("b.txt");
  expect(text).not.toContain("README.md");
  expect(await g.changed()).toEqual(["b.txt", "src/a.ts"]);
});
test("git: a read past maxChars is cut with a note saying so", async () => {
  const repo = await tempRepo();
  const g = gitArtifacts(bunProc(repo.cwd), async () => "unchecked");
  repo.write("big.md", "x".repeat(50));
  const text = await g.read("big.md", 10);
  expect(text).toStartWith("x".repeat(10) + "\n");
  expect(text).toContain("cut at 10 of 50 characters");
});
test("git: a commit read shows its patch, and an unknown commit is nothing", async () => {
  const repo = await tempRepo();
  const g = gitArtifacts(bunProc(repo.cwd), async () => "unchecked");
  expect(await g.read("commit:HEAD", 100000)).toContain("README.md");
  expect(await g.capture("commit:nope")).toBeNull();
});
test("git: config reads .loopkit/config.json, and is null without one", async () => {
  const repo = await tempRepo();
  const g = gitArtifacts(bunProc(repo.cwd), async () => "unchecked");
  expect(await g.config()).toBeNull();
  repo.write(".loopkit/config.json", "{}");
  expect(await g.config()).toEqual({ text: "{}", hash: repo.sh("git hash-object .loopkit/config.json") });
});
test("git-ai: a note with sessions reads as agent-written and one with only humans as hand-written", async () => {
  const stub = (note: string): Proc => ({ run: async () => ({ code: 0, stdout: note + "\n", stderr: "", timedOut: false }) });
  const agent = '{"sessions":{}}', hand = '{"humans":{}}';
  const a = await noteFor(stub(agent), "abc");
  const h = await noteFor(stub(hand), "abc");
  expect(a).toEqual({ source: "git-ai", note: agent });
  expect(h).toEqual({ source: "git-ai", note: hand });
  expect(a !== "unchecked" && a.note).toContain("sessions");
  expect(h !== "unchecked" && h.note).not.toContain("sessions");
});
test("git: write puts the text at the path, making folders", async () => {
  const repo = await tempRepo();
  const g = gitArtifacts(bunProc(repo.cwd), async () => "unchecked");
  await g.write(".loopkit/report.html", "x");
  expect(repo.sh("cat .loopkit/report.html")).toBe("x");
});
test("git: changed names both sides of a staged rename, and a path with spaces whole", async () => {
  const repo = await tempRepo();
  repo.sh("git update-ref refs/remotes/origin/main HEAD && git symbolic-ref refs/remotes/origin/HEAD refs/remotes/origin/main");
  const g = gitArtifacts(bunProc(repo.cwd), async () => "unchecked");
  repo.sh("git mv README.md 'ab cd.md'");
  expect(await g.changed()).toEqual(["README.md", "ab cd.md"]);
});
