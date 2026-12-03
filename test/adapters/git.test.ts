import { afterAll, expect, test } from "bun:test";
import { gitArtifacts } from "../../src/adapters/git";
import { factsOf, gitAiConnector, noteFor } from "../../src/adapters/git-ai";
import { bunProc } from "../../src/adapters/proc-bun";
import { memoryStore } from "../../src/adapters/store-memory";
import { createLoopkit } from "../../src/core/index";
import { raw } from "../../src/core/said";
import type { Proc, ProcResult } from "../../src/core/ports";
import { removeTempRepos, tempRepo } from "../support/repo";

afterAll(removeTempRepos);

test("git-ai: a commit with no note is provenance unchecked", async () => {                    // P14
  const repo = await tempRepo();
  const proc = bunProc(repo.cwd);
  const sha = repo.sh("git rev-parse HEAD");
  expect(await noteFor(proc, sha)).toBe("unchecked");
  const c = await gitArtifacts(proc, v => noteFor(proc, v)).capture("commit:HEAD");
  expect(c).toEqual({ what: "commit", hash: sha, address: `commit:${sha}`, version: sha, provenance: "unchecked" });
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
  repo.sh("git branch -m work");   // neither origin/HEAD nor init.defaultBranch, main or master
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
test("git: config reads .loopkit/blueprint.json, and is null without one", async () => {
  const repo = await tempRepo();
  const g = gitArtifacts(bunProc(repo.cwd), async () => "unchecked");
  expect(await g.config("work")).toBeNull();
  repo.write(".loopkit/blueprint.json", "{}");
  expect(await g.config("work")).toEqual({ text: "{}", hash: repo.sh("git hash-object .loopkit/blueprint.json") });
});
test("git: the base is the merge-base with origin/HEAD: config and text from it; none known gives undefined and the working folder's text", async () => {
  const repo = await tempRepo();
  repo.sh("git branch -m work");   // no default branch known
  const g = () => gitArtifacts(bunProc(repo.cwd), async () => "unchecked");
  repo.write(".loopkit/blueprint.json", "{}"); repo.write("angles/a.md", "work");
  expect(await g().config("base")).toBeUndefined();
  expect(await g().text("angles/a.md")).toBe("work");
  repo.sh("git add -A && git commit -q -m base && git update-ref refs/remotes/origin/main HEAD && git symbolic-ref refs/remotes/origin/HEAD refs/remotes/origin/main");
  repo.sh("git checkout -q -b feature");
  repo.write(".loopkit/blueprint.json", '{"checks":[]}'); repo.write("angles/a.md", "changed"); repo.sh("git commit -qam change");
  expect(await g().config("base")).toEqual({ text: "{}", hash: repo.sh("git rev-parse origin/main:.loopkit/blueprint.json") });
  expect(await g().config("work")).toEqual({ text: '{"checks":[]}', hash: repo.sh("git hash-object .loopkit/blueprint.json") });
  expect(await g().text("angles/a.md")).toBe("work");
  expect(await g().text("angles/none.md")).toBeNull();
});
test("git: with no origin/HEAD the base falls back to init.defaultBranch, then main, then master; base() says which", async () => {
  const repo = await tempRepo();
  const g = () => gitArtifacts(bunProc(repo.cwd), async () => "unchecked");
  const first = repo.sh("git rev-parse --short=7 HEAD");
  repo.sh("git branch -m master && git checkout -q -b feature"); repo.write("x.md", "x"); repo.sh("git add -A && git commit -qm x");
  expect(await g().base()).toBe(`the merge-base with master (${first})`);
  repo.sh("git branch main master && git commit -q --allow-empty -m y");
  expect(await g().base()).toBe(`the merge-base with main (${first})`);   // main before master
  repo.sh("git branch trunk HEAD~1 && git config init.defaultBranch trunk");
  expect(await g().base()).toBe(`the merge-base with trunk (${repo.sh("git rev-parse --short=7 HEAD~1")})`);
  repo.sh("git update-ref refs/remotes/origin/dev HEAD && git symbolic-ref refs/remotes/origin/HEAD refs/remotes/origin/dev");
  expect(await g().base()).toBe(`the merge-base with origin/dev (${repo.sh("git rev-parse --short=7 HEAD")})`);   // origin/HEAD first
  repo.sh("git symbolic-ref --delete refs/remotes/origin/HEAD && git branch -m feature work && git branch -D main master trunk && git config --unset init.defaultBranch");
  expect(await g().base()).toBeUndefined();
});
test("git: the branch HEAD is on is never the base: a blueprint committed on main is not its own blueprint", async () => {
  const repo = await tempRepo();
  const g = () => gitArtifacts(bunProc(repo.cwd), async () => "unchecked");
  repo.sh("git branch -m main"); repo.write(".loopkit/blueprint.json", "{}"); repo.sh("git add -A && git commit -qm blueprint");
  expect(await g().base()).toBeUndefined();   // on main itself: no base known, and doctor says so
  repo.sh("git checkout -q -b feature");
  expect(await g().base()).toBe(`the merge-base with main (${repo.sh("git rev-parse --short=7 main")})`);
});
test("git: baseline runs programs on the base tree in a folder of its own, made at the first run and removed by done", async () => {
  const repo = await tempRepo();
  repo.sh("git branch -m work");   // no default branch known
  expect(await gitArtifacts(bunProc(repo.cwd), async () => "unchecked").baseline()).toBeNull();
  repo.sh("git update-ref refs/remotes/origin/main HEAD && git symbolic-ref refs/remotes/origin/HEAD refs/remotes/origin/main && git checkout -q -b feature");
  repo.write("README.md", "changed\n"); repo.sh("git commit -qam change");
  const b = (await gitArtifacts(bunProc(repo.cwd), async () => "unchecked").baseline())!;
  expect(b.hash).toBe(repo.sh("git rev-parse origin/main^{tree}"));
  expect(repo.sh("git worktree list")).not.toContain("base");   // nothing made until a run
  const r = await b.proc.run(["sh", "-c", "cat README.md; pwd"]);
  expect(r.stdout.split("\n")[0]).toBe("fixture");
  const dir = r.stdout.split("\n")[1]!;
  expect(repo.sh("git worktree list")).toContain(dir);
  await b.done();
  expect(repo.sh("git worktree list")).not.toContain(dir);
  expect(repo.sh(`test -e ${dir} && echo there || echo gone`)).toBe("gone");
});
// The spike's notes (Git AI 1.7.7), with a name and an email where it had <redacted>.
const AGENT_NOTE = `agent.txt
  s_e25e1af58555c8::t_5fd92b79575001 1-3
---
{"schema_version":"authorship/3.0.0","git_ai_version":"1.7.7","base_commit_sha":"abc","prompts":{},
 "sessions":{"s_e25e1af58555c8":{"agent_id":{"tool":"claude","id":"s1","model":"unknown"},"human_author":"Fixture Person <fixture@example.invalid>"}}}
`;
const HAND_NOTE = `hand.txt
  h_a9f42b0aca4fad 1
---
{"schema_version":"authorship/3.0.0","git_ai_version":"1.7.7","base_commit_sha":"abc","prompts":{},
 "humans":{"h_a9f42b0aca4fad":{"author":"Fixture Person <fixture@example.invalid>"}}}
`;
const answers = (by: (argv: string[]) => Partial<ProcResult> | undefined): Proc =>
  ({ run: async argv => ({ code: 1, stdout: "", stderr: "", timedOut: false, ...by(argv) }) });
const notes = (note: string) => answers(a => (a[1] === "notes" ? { code: 0, stdout: note } : undefined));

test("git-ai: a note with sessions reads as agent-written and one with only humans as hand-written", async () => {
  const a = await noteFor(notes(AGENT_NOTE), "abc");
  const h = await noteFor(notes(HAND_NOTE), "abc");
  expect(a).toMatchObject({ source: "git-ai", wrote: "agent" });
  expect(h).toMatchObject({ source: "git-ai", wrote: "human" });
  expect(JSON.parse((a as { note: string }).note)).toEqual({ sessions: [{ id: "s_e25e1af58555c8", tool: "claude", model: "unknown" }],
    lines: ["agent.txt s_e25e1af58555c8::t_5fd92b79575001 1-3"], humans: 0 });
  expect(JSON.parse((h as { note: string }).note)).toEqual({ sessions: [], lines: [], humans: 1 });
});
test("git-ai: the stored provenance holds no name, email, author or raw note", async () => {
  for (const note of [AGENT_NOTE, HAND_NOTE]) {
    const text = JSON.stringify(await noteFor(notes(note), "abc"));
    for (const secret of ["Fixture Person", "fixture@example.invalid", "human_author", "author", "h_a9f42b0aca4fad", "---"])
      expect(text).not.toContain(secret);
  }
  expect(factsOf("not a note")).toBeUndefined();
  expect(await noteFor(notes("not a note"), "abc")).toBe("unchecked");
});
test("git-ai: a missing note is waited for only while the commit is under ten seconds old", async () => {
  const now = Date.parse("2026-12-01T00:00:10Z");
  const run = (age: number, noteOnTry: number) => {
    let tries = 0, slept = 0;
    const proc = answers(a => a[1] === "notes" ? (++tries === noteOnTry ? { code: 0, stdout: AGENT_NOTE } : undefined)
      : a[1] === "rev-parse" ? { code: 0, stdout: "x\n" }
      : a[1] === "log" ? { code: 0, stdout: `${(now - age) / 1000}\n` } : undefined);
    return { got: noteFor(proc, "abc", async () => { slept++; }, () => now + slept * 1000), slept: () => slept };
  };
  const fresh = run(2000, 3);
  expect(await fresh.got).toMatchObject({ wrote: "agent" });
  expect(fresh.slept()).toBe(2);
  const old = run(60000, 3);
  expect(await old.got).toBe("unchecked");
  expect(old.slept()).toBe(0);
  const never = run(2000, 99);
  expect(await never.got).toBe("unchecked");
  expect(never.slept()).toBe(8);
});
test("git-ai: the connector reports install, pinned version, the agent hook and the notes ref", async () => {
  const healthy = await gitAiConnector(answers(a => a[0] === "git-ai" ? { code: 0, stdout: "1.7.7\n" }
    : a[0] === "sh" ? { code: 0, stdout: '{"command":"/x/git-ai checkpoint claude --hook-input stdin"}' }
    : a[1] === "rev-parse" ? { code: 0, stdout: "x\n" } : undefined)).check();
  expect(healthy).toEqual({ ok: true, version: "1.7.7", detail: "hooked into Claude Code; this repo has notes" });
  const newer = await gitAiConnector(answers(a => a[0] === "git-ai" ? { code: 0, stdout: "1.8.0\n" } : undefined)).check();
  expect(newer.ok).toBe(false);
  expect(newer.detail).toContain("version 1.8.0, but loopkit reads notes as 1.7.7 writes them");
  expect(newer.detail).toContain("no git-ai checkpoint hook");
  const missing = await gitAiConnector(answers(() => ({ code: 127 }))).check();
  expect(missing.ok).toBe(false);
  expect(missing.detail).toContain("GIT_AI_RELEASE_TAG=v1.7.7 bash install.sh");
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
test("evidence: a commit is stored by its full id and a path from the repo's top, from a subfolder", async () => {
  const repo = await tempRepo();
  repo.write("sub/x.md", "x");
  const sub = bunProc(`${repo.cwd}/sub`);
  const g = gitArtifacts(sub, async () => "unchecked");
  const lk = createLoopkit({ store: memoryStore(), artifacts: g, proc: sub, model: { ask: async () => ({ text: "" }) },
    now: () => new Date(), actor: { kind: "agent", name: "fixture-agent" }, readers: {}, connectors: [], modules: [] });
  await lk.newItem("ask", ["one"]);
  const sha = repo.sh("git rev-parse HEAD");
  const c = await lk.addEvidence("commit:HEAD");
  expect(raw(c.address)).toBe(`commit:${sha}`);
  expect(raw((await lk.addEvidence(`commit:${sha.slice(0, 7)}`)).address)).toBe(`commit:${sha}`);
  const f = await lk.addEvidence("x.md");
  expect(raw(f.address)).toBe("sub/x.md");
  repo.sh("git add -A && git commit -q -m next");
  expect(await g.hash(raw(c.address))).toBe(c.hash);
  expect(await g.hash(raw(f.address))).toBe(f.hash);
  expect(await g.read(raw(f.address), 100)).toBe("x");
});
test("git: a folder and a path outside the worktree are refused", async () => {
  const repo = await tempRepo();
  repo.write("sub/x.md", "x");
  const g = gitArtifacts(bunProc(`${repo.cwd}/sub`), async () => "unchecked");
  await expect(g.capture(".")).rejects.toThrow(". is a folder; name a file, or use tree:");
  await expect(g.capture("../sub")).rejects.toThrow("../sub is a folder; name a file, or use tree:");
  await expect(g.capture("../../outside.md")).rejects.toThrow("../../outside.md is outside the worktree");
  await expect(g.capture("/etc/hosts")).rejects.toThrow("/etc/hosts is outside the worktree");
  expect((await g.capture(`${repo.cwd}/README.md`))?.address).toBe("README.md");
});
test("git: a force-added ignored file counts in the whole-state hash, and the private index is removed", async () => {
  const repo = await tempRepo();
  repo.write(".gitignore", "secret.txt\n");
  repo.write("secret.txt", "1");
  repo.sh("git add -A && git add -f secret.txt && git commit -q -m s");
  const g = gitArtifacts(bunProc(repo.cwd), async () => "unchecked");
  const before = await g.whole();
  repo.write("secret.txt", "2");
  expect((await g.whole()).hash).not.toBe(before.hash);
  expect(repo.sh("ls .git").split("\n").filter(f => f.startsWith("loopkit-index"))).toEqual([]);
});
test("git: hash does not write the file's object; capture does; the working blueprint's is written, so an accepted blueprint reads back by hash", async () => {
  const repo = await tempRepo();
  const g = gitArtifacts(bunProc(repo.cwd), async () => "unchecked");
  repo.write("a.md", "only here");
  repo.write(".loopkit/blueprint.json", "{}");
  const h = (await g.hash("a.md"))!;
  await g.config("work");
  const has = (x: string) => { try { repo.sh(`git cat-file -e ${x}`); return true; } catch { return false; } };
  expect(has(h)).toBe(false);
  const blueprint = repo.sh("git hash-object .loopkit/blueprint.json");
  expect(has(blueprint)).toBe(true);   // Task 17a ruling: the blueprint a person accepts is read back by its hash
  expect(await g.config({ hash: blueprint })).toEqual({ text: "{}", hash: blueprint });
  repo.write(".loopkit/blueprint.json", "{\"edited\":1}"); repo.sh("git gc -q --prune=now");   // read by its hash, it is kept
  expect(await g.config({ hash: blueprint })).toEqual({ text: "{}", hash: blueprint });
  expect(await g.config({ hash: "0".repeat(40) })).toBeUndefined();
  await g.capture("a.md");
  expect(has(h)).toBe(true);
});
test("git: reading an accepted blueprint never fails on the keeping ref's lock, and takes no lock once kept", async () => {
  const repo = await tempRepo();
  const proc = bunProc(repo.cwd), runs: string[] = [];
  const g = gitArtifacts({ run: (argv, o) => (runs.push(argv.join(" ")), proc.run(argv, o)) }, async () => "unchecked");
  repo.write(".loopkit/blueprint.json", "{}");
  const hash = (await g.config("work"))!.hash;
  const lock = `${repo.cwd}/.git/refs/loopkit-local/blueprint/${hash}.lock`;
  repo.sh(`mkdir -p ${repo.cwd}/.git/refs/loopkit-local/blueprint && touch ${lock}`);   // a stale lock, or another firing's
  expect(await g.config({ hash })).toEqual({ text: "{}", hash });                      // read anyway; not kept yet
  repo.sh(`rm ${lock}`);
  expect(await g.config({ hash })).toEqual({ text: "{}", hash });                      // now kept
  runs.length = 0;
  repo.sh(`touch ${lock}`);
  expect(await g.config({ hash })).toEqual({ text: "{}", hash });
  expect(runs.filter(r => r.includes("update-ref"))).toEqual([]);                      // kept already: no lock taken
});
test("git: the connectors of the registry check out in a repo", async () => {
  const repo = await tempRepo();
  const { registry } = await import("../../src/registry");
  const { bunProcConnector } = await import("../../src/adapters/proc-bun");
  const proc = bunProc(repo.cwd);
  const r = registry(proc, bunProcConnector(proc));
  const byName = Object.fromEntries(await Promise.all(r.connectors.map(async c => [c.name, { kind: c.kind, ...(await c.check()) }])));
  expect(byName.git).toMatchObject({ kind: "vcs", ok: true, detail: "in a work tree; realpath available" });
  expect(byName["git-refs"]).toMatchObject({ kind: "store", ok: true, detail: "0 work items under refs/loopkit/items/" });
  expect(byName.bun).toMatchObject({ kind: "process", ok: true });
  expect(byName["git-ai"].kind).toBe("provenance");
});
test("git: symlinks are resolved: one pointing outside is refused, a linked folder landing inside is kept", async () => {
  const repo = await tempRepo();
  const parent = repo.cwd.slice(0, repo.cwd.lastIndexOf("/"));
  repo.sh(`printf secret > ${parent}/outside.md && ln -s ${parent}/outside.md out.md && ln -s ${repo.cwd} ${parent}/alias`);
  const g = gitArtifacts(bunProc(repo.cwd), async () => "unchecked");
  await expect(g.capture("out.md")).rejects.toThrow("out.md is outside the worktree");
  expect((await g.capture(`${parent}/alias/README.md`))?.address).toBe("README.md");
});
test("git-ai: a commit dated in the future waits ten times at most", async () => {
  let slept = 0;
  const proc = answers(a => a[1] === "rev-parse" ? { code: 0, stdout: "x\n" } : a[1] === "log" ? { code: 0, stdout: "99999999999\n" } : undefined);
  expect(await noteFor(proc, "abc", async () => { slept++; }, () => 0)).toBe("unchecked");
  expect(slept).toBe(10);
});
test("git: the connector says when realpath is missing, and paths are then refused, not left unresolved", async () => {
  const repo = await tempRepo();
  const real = bunProc(repo.cwd);
  const noRealpath: Proc = { run: async (argv, opts) => argv[0] === "realpath" ? { code: 127, stdout: "", stderr: "realpath: not found", timedOut: false } : real.run(argv, opts) };
  const { gitConnector } = await import("../../src/adapters/git");
  expect(await gitConnector(noRealpath).check()).toMatchObject({ ok: false, detail: "in a work tree; realpath is not available, so paths cannot be resolved" });
  await expect(gitArtifacts(noRealpath, async () => "unchecked").capture("README.md")).rejects.toThrow("cannot resolve the repo's top folder with realpath");
});
test("git: only the old .loopkit/config.json is read as before, and doctor's note says to rename it; both files: blueprint.json wins, and the note says so", async () => {
  const repo = await tempRepo();
  const g = gitArtifacts(bunProc(repo.cwd), async () => "unchecked");
  repo.write(".loopkit/config.json", '{"old":1}');
  const old = await g.config("work");
  expect(old).toEqual({ text: '{"old":1}', hash: repo.sh("git hash-object .loopkit/config.json"), note: expect.stringContaining("git mv .loopkit/config.json .loopkit/blueprint.json") });
  repo.write(".loopkit/blueprint.json", '{"new":1}');
  const both = await g.config("work");
  expect(both?.text).toBe('{"new":1}');
  expect(both?.note).toContain("both exist");
  expect(both?.note).toContain(".loopkit/blueprint.json is used");
});
test("git: the base's old .loopkit/config.json is read when the base has no blueprint.json", async () => {
  const repo = await tempRepo();
  repo.sh("git branch -m work");
  repo.write(".loopkit/config.json", '{"old":1}');
  repo.sh("git add -A && git commit -q -m base && git update-ref refs/remotes/origin/main HEAD && git symbolic-ref refs/remotes/origin/HEAD refs/remotes/origin/main");
  const g = gitArtifacts(bunProc(repo.cwd), async () => "unchecked");
  expect((await g.config("base"))?.text).toBe('{"old":1}');
});
test("git: an accepted hash names content, so it still reads after the file is renamed", async () => {
  const repo = await tempRepo();
  const g = gitArtifacts(bunProc(repo.cwd), async () => "unchecked");
  repo.write(".loopkit/config.json", '{"checks":[]}');
  const hash = (await g.config("work"))!.hash;
  repo.sh("mkdir -p .loopkit && mv .loopkit/config.json .loopkit/blueprint.json");   // what `git mv` leaves in the working folder
  const renamed = await g.config("work");
  expect(renamed?.hash).toBe(hash);
  expect(renamed?.note).toBeUndefined();
  expect(await g.config({ hash })).toEqual({ text: '{"checks":[]}', hash });
});
