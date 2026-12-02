import type { On } from "claude-code";
import { expect, test } from "claude-code/testing";
import { BRAND, CORE_MODULES, createLoopkit, ERROR, gitArtifacts, gitRefsStore, readers, words, type Proc, type ProcResult } from "./core.js";

// The test kit runs no process: each test answers $.process.run from a fake git working folder at /repo, holding the
// files given, its refs and objects in memory. Ids are not hex, so the store keeps no evidence tree.
const h = (s: string) => { let n = 5381; for (const c of s) n = (n * 33 + c.charCodeAt(0)) >>> 0; return `h${n.toString(36)}`; };
const FLOOR = JSON.stringify({ checks: [{ name: "tests", tool: "bun-test", run: ["bun", "test"], when: ["src/**"] }], model: { argv: [] } });
const COMPOSE = { model: "m", promptModel: "m", surfaces: [], tools: [], outputStyle: null, traits: [] };
const TOKEN = "0f8a2c4e-1b3d-4e5f-9a7b-6c5d4e3f2a1b";   // the page server's token, as serve.ts prints it
const PASS = " 1 pass\n 0 fail\n", FAIL = "(fail) adds two numbers [0.20ms]\n 0 pass\n 1 fail\n";

function fakeRepo(files: Record<string, string> = {}) {
  const objects = new Map<string, string>(), refs = new Map<string, string>();
  // costUsd: the session's whole cost. state: what the host holds for the session, kept through a reload of the mod.
  const world = { tests: PASS, written: [] as string[], costUsd: 0.25, state: new Map<string, unknown>(), stateDown: false, setDown: false, session: "s1", served: true };
  let n = 0;
  const put = (text: string) => { const id = `o${++n}`; objects.set(id, text); return id; };
  const out = (code: number, stdout = "", stderr = "") => ({ code, stdout, stderr, timedOut: false });
  const tree = (id: string) => Object.fromEntries(objects.get(id)!.split("\n").filter(Boolean).map(l => [l.split("\t")[1], l.split("\t")[0]!.split(" ")[2]]));
  const blob = (spec: string) => {
    const [rev, path] = spec.split(":");
    const id = refs.get(rev!) ?? rev!;
    return path === undefined ? objects.get(id) : objects.get(tree(JSON.parse(objects.get(id)!).tree)[path]!);
  };
  const git = (a: string[], input: string): ProcResult => {
    const c = a.join(" ");
    if (c === "--version") return out(0, "git version 2.54.0");
    if (c === "rev-parse --is-inside-work-tree") return out(0, "true");
    if (c === "rev-parse --show-toplevel --show-prefix --absolute-git-dir") return out(0, "/repo\n\n/repo/.git");
    if (c === "rev-parse --show-toplevel") return out(0, "/repo");
    if (c === "rev-parse --path-format=absolute --git-common-dir") return out(0, "/repo/.git");
    if (c.startsWith("rev-parse -q --verify ")) { const r = refs.get(a[3]!.replace("^{commit}", "")); return r ? out(0, r) : out(1); }
    if (c.startsWith("cat-file blob ")) { const b = blob(a[2]!); return b === undefined ? out(128, "", "no such object") : out(0, b); }
    if (c === "hash-object -w --stdin") return out(0, put(input));
    if (c.startsWith("hash-object -t tree")) return out(0, h(""));
    if (c.startsWith("hash-object")) return out(0, h(files[a.at(-1)!.slice(6)] ?? input));
    if (c === "mktree") return out(0, put(input));
    if (a.includes("commit-tree")) { const i = a.indexOf("commit-tree"); return out(0, put(JSON.stringify({ tree: a[i + 2], parent: a[i + 4] }))); }
    if (c.startsWith("update-ref ")) { if (a[3] !== undefined && (refs.get(a[1]!) ?? "") !== a[3]) return out(1, "", "cannot lock ref"); refs.set(a[1]!, a[2]!); return out(0); }
    if (c.startsWith("ls-tree ")) return out(0);
    if (c.startsWith("for-each-ref")) return out(0, [...refs.keys()].filter(r => r.startsWith("refs/loopkit/items/")).map(r => r.slice(19)).join("\n"));
    if (c === "symbolic-ref -q refs/remotes/origin/HEAD") return out(1);
    if (c.startsWith("diff --name-only")) return out(0);
    if (c.startsWith("status --porcelain")) return out(0, Object.keys(files).map(f => `?? ${f}\0`).join(""));
    if (c === "add -A") return out(0);
    if (c === "write-tree") return out(0, h(JSON.stringify(files)));
    return out(1, "", `fake git: ${c}`);
  };
  const proc: Proc = { async run(argv, opts = {}) {
    const [cmd, ...a] = argv;
    if (cmd === "git") return git(a.filter((x, i) => x !== "-c" && a[i - 1] !== "-c"), opts.input ?? "");
    if (cmd === "env") return git(a.slice(a.indexOf("git") + 1), "");   // env VAR=value... git <args>
    if (cmd === "test") return out(a[0] === "-e" && a[1]!.slice(6) in files ? 0 : 1);
    if (cmd === "realpath") return out(0, a[0] === "." ? "/repo" : a[0]!);
    if (cmd === "cat") return out(0, files[a[0]!.slice(6)] ?? "");
    if (cmd === "bun" && a[0]?.endsWith("/serve/serve.ts")) return world.served ? out(0, `4321 ${TOKEN}\n`) : out(1, "", "no server");   // the page server
    if (cmd === "bun") return a[0] === "--version" ? out(0, "1.3.0") : out(world.tests === PASS ? 0 : 1, world.tests);
    if (cmd === "sh" && a[3] !== undefined) {   // a page written to a path: one in the working folder becomes a file there
      world.written.push(a[3]);
      if (!a[3].startsWith("/repo/.git/")) files[a[3].replace(/^\/repo\//, "")] = opts.input ?? "";
    }
    if (cmd === "sh" || cmd === "rm") return out(0);
    return out(127, "", `${cmd}: not found`);
  } };
  return { files, world, proc, refs };
}

// The engine beneath the mod: $.process.run answered by the fake, what the mod shows and submits kept.
function engine(on: On, repo: ReturnType<typeof fakeRepo>) {
  const seen = { status: [] as (string | undefined)[], submitted: [] as string[], runs: [] as string[][] };
  on("process.run", async (_, e) => {
    seen.runs.push([...e.argv]);
    const r = await repo.proc.run([...e.argv], { input: e.init?.stdin, timeoutMs: e.init?.timeoutMs });
    return { value: { exitCode: r.code, stdout: r.stdout, stderr: r.stderr, isStdoutTruncated: false, isStderrTruncated: false } };
  });
  on("ui.status", (_, e) => (seen.status.push(e.text), { value: undefined }));
  on("prompt.submit", (_, e) => (seen.submitted.push(e.text), { text: e.text }));
  on("command.register", () => ({ value: { command: "loopkit" } }));
  on("session.id", () => ({ value: repo.world.session }));
  on("session.usage", () => ({ value: { startedAt: 0, context: {}, rateLimits: [], cost: { usd: repo.world.costUsd } } as never }));
  on("state.get", (_, e) => {
    if (repo.world.stateDown) throw new Error("no state");
    return { value: { value: repo.world.state.get(e.key), version: 0 } as never };
  });
  on("state.set", (_, e) => {
    if (repo.world.setDown) return { value: { isSet: false, version: 1 } };   // the write did not land
    repo.world.state.set(e.key, e.value);
    return { value: { isSet: true, version: 1 } };
  });
  on("env.get", () => ({ value: "fixture" }));
  on("prompt.compose", () => ({ sections: [{ id: "intro", text: "engine", scope: "shared" }] }));
  on("turn.complete", (_, e) => ({ text: e.answer }));
  on("session.start", (_, e) => ({ cwd: e.cwd }));
  on("ui.render", ($, e) => $.ui.resolve(e).Text({ children: "engine" }));
  on("clock.now", () => ({ value: Date.now() }));
  return seen;
}
// An item made outside the mod, as the CLI would: in the fake repo, by the actor given.
const AGENT = { kind: "agent", name: "fixture-agent" } as const, PERSON = { kind: "person", name: "fixture" } as const;
const OK = ["store", "vcs", "model", "process", "tool"].map(kind => ({ name: kind, kind, check: async () => ({ ok: true, detail: "" }) }));
const outside = (repo: ReturnType<typeof fakeRepo>, actor: { kind: "agent" | "person"; name: string; session?: string } = AGENT) => createLoopkit({ ...storeAndArtifacts(repo.proc),
  proc: repo.proc, actor, now: () => new Date(), readers, connectors: OK, modules: CORE_MODULES, model: { ask: async () => ({ text: "" }) } });
const storeAndArtifacts = (proc: Proc) => ({ store: gitRefsStore(proc), artifacts: gitArtifacts(proc, async () => "unchecked" as const) });
const turn = { answer: "done", durationMs: 1, isAborted: false, turnId: "t1", reason: "answer", usage: { input_tokens: 100, output_tokens: 20, cache_read_input_tokens: 0, cache_creation_input_tokens: 0, model: "m" } } as const;
const records = async (repo: ReturnType<typeof fakeRepo>) => {
  const s = storeAndArtifacts(repo.proc).store;
  return (await s.read((await s.focus()).item!)).records;
};

test("mod: prompt.compose appends the brief of the focused work item", async ($, on) => {
  const repo = fakeRepo();
  engine(on, repo);
  await outside(repo).newItem("make the fixture", ["one", "two"]);
  const { sections } = await $.prompt.compose(COMPOSE);
  const brief = sections.find(s => s.id === "loopkit-mod:brief");
  expect(brief?.scope).toBe("session");
  expect(brief?.text).toContain("make the fixture");
  expect(brief?.text).toContain("d1");
});

test("mod: turn.complete submits findings from a failing test, and nothing once it passes", async ($, on) => {   // P1
  const repo = fakeRepo({ ".loopkit/config.json": FLOOR, "src/a.ts": "1" });
  const seen = engine(on, repo);
  await outside(repo).newItem("ask", ["one"]);
  repo.world.tests = FAIL;
  await $.turn.complete(turn);
  expect(seen.submitted).toHaveLength(1);
  expect(seen.submitted[0]).toContain("(fail) adds two numbers");
  repo.world.tests = PASS; repo.files["src/a.ts"] = "fixed";
  await $.turn.complete(turn);
  expect(seen.submitted).toHaveLength(1);
});

test("mod: on an unchanged working state the findings are submitted once and the tests run once", async ($, on) => {
  const repo = fakeRepo({ ".loopkit/config.json": FLOOR, "src/a.ts": "1" });
  const seen = engine(on, repo);
  await outside(repo).newItem("ask", ["one"]);
  repo.world.tests = FAIL;
  for (let i = 0; i < 3; i++) await $.turn.complete(turn);
  expect(seen.submitted).toHaveLength(1);
  expect(seen.runs.filter(r => r.join(" ") === "bun test")).toHaveLength(1);
});

test("mod: the same findings are not sent again in a session, though the work changed; the status line still moves", async ($, on) => {
  const repo = fakeRepo({ ".loopkit/config.json": FLOOR, "src/a.ts": "1" });
  const seen = engine(on, repo);
  await outside(repo).newItem("ask", ["one"]);
  repo.world.tests = FAIL;
  await $.turn.complete(turn);
  repo.files["src/a.ts"] = "2";   // a new run, the same failure
  await $.turn.complete(turn);
  expect(seen.submitted).toHaveLength(1);
  expect(seen.runs.filter(r => r.join(" ") === "bun test")).toHaveLength(2);
  const ui = await $.ui.mount(STATUSLINE(160));
  expect(await texts(ui)).toContain(words.NOT_VERIFIED);
  await ui.unmount();
});

test("mod: a failure that comes back after the work turned clean is sent again", async ($, on) => {   // feedback delivery
  const repo = fakeRepo({ ".loopkit/config.json": FLOOR, "src/a.ts": "1" });
  const seen = engine(on, repo);
  await outside(repo).newItem("ask", ["one"]);
  repo.world.tests = FAIL;
  await $.turn.complete(turn);
  repo.world.tests = PASS; repo.files["src/a.ts"] = "fixed";
  await $.turn.complete(turn);
  repo.world.tests = FAIL; repo.files["src/a.ts"] = "broken again";
  await $.turn.complete(turn);
  expect(seen.submitted).toHaveLength(2);
  expect(seen.submitted[1]).toBe(seen.submitted[0]!);
});

test("mod: a failure that comes back after its tests passed, with the work not clean (a review finding), is sent again", async ($, on) => {
  const repo = fakeRepo({ ".loopkit/config.json": FLOOR, "src/a.ts": "1" });
  const seen = engine(on, repo);
  await outside(repo).newItem("ask", ["one"]);
  repo.world.tests = FAIL;
  await $.turn.complete(turn);
  // A review finds something on the work: the focused work stays not clean while its tests pass.
  const reviewer = createLoopkit({ ...storeAndArtifacts(repo.proc), proc: repo.proc, actor: AGENT, now: () => new Date(), readers, connectors: OK, modules: CORE_MODULES,
    model: { ask: async () => ({ text: JSON.stringify({ lines: [], extras: [], findings: ["the docs are missing"] }) }) } });
  await reviewer.addEvidence("src/a.ts");
  expect((await reviewer.modelReview()).status).toBe("findings");
  repo.world.tests = PASS; repo.files["src/a.ts"] = "fixed";
  await $.turn.complete(turn);
  repo.world.tests = FAIL; repo.files["src/a.ts"] = "broken again";
  await $.turn.complete(turn);
  expect(seen.submitted.filter(t => t.includes("(fail) adds two numbers"))).toHaveLength(2);
});

test("mod: a turn end leaves the working folder as it was; the page goes beside mod.log", async ($, on) => {
  const repo = fakeRepo({ ".loopkit/config.json": FLOOR, "src/a.ts": "1" });   // nothing here ignores .loopkit/
  engine(on, repo);
  await outside(repo).newItem("ask", ["one"]);
  const status = async () => (await repo.proc.run(["git", "status", "--porcelain", "-z"])).stdout;
  const before = await status();
  await $.turn.complete(turn);
  expect(await status()).toBe(before);
  expect(repo.world.written).toEqual(["/repo/.git/loopkit/report.html"]);
});

test("mod: with no focused work item no hook runs a process or prints", async ($, on) => {   // Review Focus
  const repo = fakeRepo({ ".loopkit/config.json": FLOOR, "src/a.ts": "1" });
  const seen = engine(on, repo);
  await $.session.start({ cwd: "/repo", surface: "terminal", isInteractive: true });
  const composed = await $.prompt.compose(COMPOSE);
  const done = await $.turn.complete(turn);
  expect(seen.runs.length).toBeGreaterThan(0);
  expect(seen.runs.every(r => r.join(" ") === "git rev-parse -q --verify refs/worktree/loopkit/focus")).toBe(true);
  expect(seen.status).toEqual([]);
  expect(seen.submitted).toEqual([]);
  expect(composed.sections.map(s => s.id)).toEqual(["intro"]);
  expect(done.text).toBe("done");
});

test("mod: a subagent's turn end is ignored", async ($, on) => {
  const repo = fakeRepo({ ".loopkit/config.json": FLOOR, "src/a.ts": "1" });
  const seen = engine(on, repo);
  await outside(repo).newItem("ask", ["one"]);
  const before = (await records(repo)).length;
  await $.turn.complete({ ...turn, agentId: "a1" });
  expect((await records(repo)).length).toBe(before);
  expect(seen.runs).toEqual([]);
});

// The StatusLine as the terminal asks for it, `columns` wide.
const STATUSLINE = (columns: number, maxRows = 3) => ({ plugin: "loopkit-mod", component: "StatusLine", requestId: "status", surface: "terminal",
  props: { text: null, isManaged: false, isWorking: false, maxRows, columns } }) as const;
type Found = { text?: string; props: Record<string, unknown> };
type Mounted = { find(q: object): Promise<Found | undefined>; findAll(q: object): Promise<Found[]> };
// A row's words, without the URLs a Link shows beside them where the surface cannot draw a link.
const shown = (f: Found | undefined, links: Found[]) => links.reduce((t, l) => t.split(String(l.props.href)).join(""), f?.text ?? "");
const texts = async (ui: Mounted) => shown(await ui.find({ type: "Text", text: /loopkit/ }), await ui.findAll({ type: "Link" }));

test("mod: the status line is loopkit's two rows, the counts linking into the report, above the engine's; cut to the width", async ($, on) => {
  const repo = fakeRepo({ "spec.md": "v1" });
  const seen = engine(on, repo);
  await outside(repo).newItem("ask", ["one", "two"]);
  await outside(repo).addEvidence("spec.md");
  await outside(repo, PERSON).personReview([], ["d1"]);
  await $.turn.complete(turn);
  const wide = await $.ui.mount(STATUSLINE(160));
  const row = await texts(wide);
  for (const part of [`${BRAND.mark} ${BRAND.name}`, words.done(1, 2), words.needYou(1)]) expect(row).toContain(part);
  expect((await wide.find({ type: "Text", text: /^  ask$/ }))?.text).toBe("  ask");   // the focus, plain text under the name
  const hrefs = (await wide.findAll({ type: "Link" })).map(l => String(l.props.href));
  for (const anchor of ["#done-when", "#needs-you", "#verification"])
    expect(hrefs.some(h => h === `http://127.0.0.1:4321/${TOKEN}/report.html${anchor}`)).toBe(true);   // served on 127.0.0.1, behind the token
  expect(hrefs).toHaveLength(3);   // the words of each part, nothing else: the focus row links nowhere
  expect(await wide.find({ type: "Text", text: /engine/ })).toBeDefined();
  await wide.unmount();
  const one = await $.ui.mount(STATUSLINE(160, 1));   // one row to spare: loopkit's first row alone
  expect(await texts(one)).toContain(words.done(1, 2));
  expect(await one.find({ type: "Text", text: /engine|^  ask$/ })).toBeUndefined();
  await one.unmount();
  const narrow = await $.ui.mount(STATUSLINE(36));
  const cut = await texts(narrow);
  expect(cut).toContain(words.needYou(1));
  expect(cut).not.toContain(words.NOT_VERIFIED);
  expect(cut.length).toBeLessThanOrEqual(36);
  await narrow.unmount();
  expect(seen.status).toEqual([undefined]);   // on the terminal the pinned notice an earlier load left is cleared, once
  // The mod's first sight of the session: what it spent before is no item's.
  expect((await records(repo)).filter(r => r.kind === "usage")).toMatchObject([{ tokens: 120, costUsd: 0 }]);
  repo.world.costUsd = 1.25;
  await $.turn.complete(turn);
  await $.turn.complete(turn);   // the session's cost has not moved: the turn's tokens are kept at no cost
  expect((await records(repo)).filter(r => r.kind === "usage").slice(1)).toMatchObject([{ tokens: 120, costUsd: 1 }, { tokens: 120, costUsd: 0 }]);
});

test("mod: /loopkit's output with no screen, and a refusal, carry no control character from record text", async ($, on) => {
  const repo = fakeRepo();
  engine(on, repo);
  const evil = "evil \x1b]0;pwned\x07 \x1b[2J title";
  await outside(repo).newItem(evil, ["one"]);
  for (const args of ["iter start 'evil \x1b]0;pwned\x07 \x1b[2J title'", "item approve"]) {
    const r = await $.command.run({ command: "loopkit", args, presentation: { isFullscreen: false, columns: 80 }, origin: { kind: "composer" } } as never);
    expect(r.text).toContain("evil ]0;pwned [2J title");
    expect(r.text).not.toMatch(/\x1b|\x07/);
  }
});

test("mod: /loopkit's output row is drawn from its view; the text the model reads stays plain", async ($, on) => {
  const repo = fakeRepo();
  engine(on, repo);
  await outside(repo).newItem("make the fixture", ["one", "two"]);
  const r = await $.command.run({ command: "loopkit", args: "item show", presentation: { isFullscreen: false, columns: 80 } } as never);
  expect(r.text).toContain("d1 one");
  expect(r.text).not.toContain("\x1b[");
  const ui = await $.ui.mount({ plugin: "loopkit-mod", component: "CommandOutput", requestId: "m1", surface: "terminal",
    props: { command: "loopkit", args: "item show", text: r.text!, isErrored: false } } as never);
  expect(await ui.find({ type: "Text", text: /Done when/ })).toBeDefined();
  expect(await ui.find({ type: "Text", text: /○ d1\s+one/ })).toBeDefined();
  expect(await ui.find({ type: "Text", text: /engine/ })).toBeUndefined();
  await ui.unmount();
});

test("mod: /loopkit from the owner is recorded as a person; anything else as an agent", async ($, on) => {
  const repo = fakeRepo();
  engine(on, repo);
  const o = await outside(repo).newItem("ask", ["one"]);
  const approve = (origin?: { kind: string }) => $.command.run({ command: "loopkit", args: `item approve --version ${o.id}`,
    presentation: { isFullscreen: false, columns: 80 }, ...(origin && { origin }) } as never);
  for (const origin of [undefined, { kind: "plugin", name: "other" }, { kind: "sdk" }]) {
    const r = await approve(origin);
    expect(r.text).toContain("person");
    expect((await outside(repo).outcome()).approved).toBe(false);
  }
  await approve({ kind: "composer" });
  const now = await outside(repo).outcome();
  expect(now.approved).toBe(true);
  expect(now.by).toMatchObject({ kind: "person", name: "fixture" });
});


test("mod: a hook that throws sets the error status and passes through", async ($, on) => {
  const repo = fakeRepo();
  const seen = engine(on, repo);
  const o = await outside(repo).newItem("ask", ["one"]);
  repo.refs.set(`refs/loopkit/items/${o.item}`, "gone");   // the item's records cannot be read
  const done = await $.turn.complete(turn);
  const ui = await $.ui.mount(STATUSLINE(120));
  expect(await texts(ui)).toContain(ERROR);
  await ui.unmount();
  expect(seen.status).toEqual([undefined]);   // only the clearing of an earlier load's notice: the error is loopkit's row
  expect(done.text).toBe("done");
});

const usageOf = async (repo: ReturnType<typeof fakeRepo>, item: string) =>
  (await storeAndArtifacts(repo.proc).store.read(item)).records.flatMap(r => r.kind === "usage" ? [r.costUsd] : []);

test("mod: a session that switches items charges each item only its own turns", async ($, on) => {
  const repo = fakeRepo();
  engine(on, repo);
  const a = (await outside(repo).newItem("ask a", ["one"])).item, b = (await outside(repo).newItem("ask b", ["one"])).item;
  const spend = async (item: string, to: number) => { await outside(repo).focus({ item }); repo.world.costUsd = to; await $.turn.complete(turn); };
  await $.session.start({ cwd: "/repo" } as never);   // $0.25 spent before the mod saw the session
  await spend(a, 1.25);
  await spend(b, 11.25);
  await spend(a, 13.25);
  expect(await usageOf(repo, a)).toEqual([1, 2]);
  expect(await usageOf(repo, b)).toEqual([10]);
});

test("mod: after a reload a turn is charged only what was spent since the cost last seen; with no state, nothing", async ($, on) => {
  const repo = fakeRepo();
  engine(on, repo);
  const item = (await outside(repo).newItem("ask", ["one"])).item;
  repo.world.state.set("costSeenUsd", { session: "s1", usd: 100 });   // kept by the code before the reload
  repo.world.costUsd = 103;
  await $.session.start({ cwd: "/repo" } as never);   // the reloaded mod's start does not swallow the turn's spend
  await $.turn.complete(turn);
  expect(await usageOf(repo, item)).toEqual([3]);
  repo.world.stateDown = true;                // the state cannot be read: the turn is charged nothing, never the whole
  repo.world.costUsd = 110;
  await $.turn.complete(turn);
  expect(await usageOf(repo, item)).toEqual([3, 0]);
});

test("mod: a correction by another actor does not charge the session again", async ($, on) => {
  const repo = fakeRepo();
  engine(on, repo);
  const item = (await outside(repo).newItem("ask", ["one"])).item;
  await $.turn.complete(turn);
  repo.world.costUsd = 100.25;
  await $.turn.complete(turn);                // $100 charged in one turn
  const bad = (await records(repo)).at(-1)!;
  await outside(repo, { kind: "agent", name: "other", session: "s2" }).noteUsage({ tokens: 0, costUsd: 0, corrects: bad.id, why: "not this item's" });
  repo.world.costUsd = 102.25;
  await $.turn.complete(turn);
  expect(await usageOf(repo, item)).toEqual([0, 100, 0, 2]);
  const s = await outside(repo).state();
  expect(s.numbers.costUsd).toBe(2);
  expect(s.withdrawals).toMatchObject([{ corrects: bad.id, usd: 100, by: "other", why: "not this item's" }]);
});

test("mod: a resumed session, a cleared one, or a state that cannot be written charges that turn nothing", async ($, on) => {
  const repo = fakeRepo();
  engine(on, repo);
  const item = (await outside(repo).newItem("ask", ["one"])).item;
  const spend = async (to: number) => { repo.world.costUsd = to; await $.turn.complete(turn); };
  await spend(1);
  await spend(3);
  repo.world.session = "s2";   // /resume: another session, its whole cost higher, and no session.start
  await spend(500);
  await spend(504);
  await spend(0.5);            // /clear: the same session, its cost starts again
  await spend(2.5);
  repo.world.setDown = true;   // the cost now cannot be kept: charged nothing, not again from the cost last kept
  await spend(10);
  repo.world.setDown = false;
  await spend(11);
  expect(await usageOf(repo, item)).toEqual([0, 2, 0, 4, 0, 2, 0, 8.5]);   // the unkept turn's spend is charged once, at the next
});

test("mod: with no page server, the status line links to the page as a file", async ($, on) => {
  const repo = fakeRepo({ "spec.md": "v1" });
  engine(on, repo);
  repo.world.served = false;
  await outside(repo).newItem("ask", ["one"]);
  await $.turn.complete(turn);
  const ui = await $.ui.mount(STATUSLINE(160));
  const hrefs = (await ui.findAll({ type: "Link" })).map(l => String(l.props.href));
  expect(hrefs.length).toBeGreaterThan(0);
  expect(hrefs.every(h => h.startsWith("file:///repo/.git/loopkit/report.html#"))).toBe(true);
  await ui.unmount();
});

test("mod: /loopkit speaks in paths; each segment of a path in its output row links to that prefix in the report page", async ($, on) => {
  const repo = fakeRepo({ "spec.md": "v1" });
  engine(on, repo);
  await outside(repo).newItem("ask", ["one"]);
  await outside(repo).startIteration("part");
  await outside(repo).addEvidence("spec.md");
  await $.turn.complete(turn);                                         // the page is written: links have somewhere to go
  const r = await $.command.run({ command: "loopkit", args: "show 1.1", presentation: { isFullscreen: false, columns: 100 } } as never);
  expect(r.text).toContain("1.1.e1 file spec.md");
  expect(r.text).not.toMatch(/\b[oiecjdu]-[a-z0-9]+-\d+(?:-[a-z0-9]{2})?\b/);   // never a stored id: the core tests' STORED shape
  const ui = await $.ui.mount({ plugin: "loopkit-mod", component: "CommandOutput", requestId: "p1", surface: "terminal",
    props: { command: "loopkit", args: "show 1.1", text: r.text!, isErrored: false } } as never);
  const page = `http://127.0.0.1:4321/${TOKEN}/report.html`;
  const hrefs = (await ui.findAll({ type: "Link" })).map(l => String(l.props.href));
  for (const anchor of ["#1", "#1.1", "#1.1.e1"]) expect(hrefs).toContain(`${page}${anchor}`);
  await ui.unmount();
});
