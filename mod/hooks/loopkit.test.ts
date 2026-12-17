import type { On } from "claude-code";
import { expect, mock, test } from "claude-code/testing";
import { BRAND, CORE_MODULES, createLoopkit, ERROR, gitArtifacts, gitRefsStore, readers, runCommand, words, type Proc, type ProcResult } from "./core.js";

// The test kit runs no process: each test answers $.process.run from a fake git working folder at /repo, holding the
// files given, its refs and objects in memory. Ids are not hex, so the store keeps no evidence tree.
const h = (s: string) => { let n = 5381; for (const c of s) n = (n * 33 + c.charCodeAt(0)) >>> 0; return `h${n.toString(36)}`; };
const BLUEPRINT = JSON.stringify({ checks: [{ name: "tests", tool: "bun-test", run: ["bun", "test"], when: ["src/**"] }], model: { argv: [] } });
const COMPOSE = { model: "m", promptModel: "m", surfaces: [], tools: [], outputStyle: null, traits: [] };
const TOKEN = "0f8a2c4e-1b3d-4e5f-9a7b-6c5d4e3f2a1b";   // the page server's token, as serve.ts prints it
const PASS = " 1 pass\n 0 fail\n", FAIL = "(fail) adds two numbers [0.20ms]\n 0 pass\n 1 fail\n";

// `root`: the working folder's top. With `share`, a second worktree of that repo: the objects and refs are shared, the
// focus (refs/worktree/*) and the files are its own.
function fakeRepo(files: Record<string, string> = {}, root = "/repo", share?: { db: { objects: Map<string, string>; refs: Map<string, string>; n: number } }) {
  const db = share?.db ?? { objects: new Map<string, string>(), refs: new Map<string, string>(), n: 0 }, objects = db.objects;
  const own = new Map<string, string>(), mine = (r: string) => r.startsWith("refs/worktree/") ? own : db.refs;
  const refs = { get: (r: string) => mine(r).get(r), set: (r: string, v: string) => mine(r).set(r, v), keys: () => db.refs.keys() };
  const inside = (p: string) => p.slice(root.length + 1);   // a path under the top, from the top
  // costUsd: the session's whole cost. state: what the host holds for the session, kept through a reload of the mod.
  // agents: what $.agent.list answers. base: the blueprint origin/main holds (none is ever accepted here): by default the
  // working folder's, as when it was merged; given as text, that one; null, none. ci: a CI marker is set in the environment
  // the session's programs inherit. surfaces: where the session draws (none: -p).
  const world = { tests: PASS, written: [] as string[], modLog: "", costUsd: 0.25, state: new Map<string, unknown>(), stateDown: false, setDown: false, session: "s1", served: true,
    base: undefined as string | null | undefined, ci: false,
    surfaces: ["terminal"] as string[], env: {} as Record<string, string>,   // env: what $.env.get answers (LOOPKIT_NAME: "fixture" unless set)
    agents: [] as { id: string; cwd: string; status: string; parentId?: string }[] };
  const put = (text: string) => { const id = `o${++db.n}`; objects.set(id, text); return id; };
  const out = (code: number, stdout = "", stderr = "") => ({ code, stdout, stderr, timedOut: false });
  const tree = (id: string) => Object.fromEntries(objects.get(id)!.split("\n").filter(Boolean).map(l => [l.split("\t")[1], l.split("\t")[0]!.split(" ")[2]]));
  const blob = (spec: string) => {
    const [rev, path] = spec.split(":");
    const id = refs.get(rev!) ?? rev!;
    return path === undefined ? objects.get(id) : objects.get(tree(JSON.parse(objects.get(id)!).tree)[path]!);
  };
  const git = (a: string[], input: string, cwd?: string): ProcResult => {   // cwd: where in the folder it runs
    const c = a.join(" ");
    if (c === "--version") return out(0, "git version 2.54.0");
    if (c === "rev-parse --is-inside-work-tree") return out(0, "true");
    if (c === "rev-parse --show-toplevel --show-prefix --absolute-git-dir") return out(0, `${root}\n\n${root}/.git`);
    if (c === "rev-parse --show-toplevel") return out(0, root);
    if (c === "rev-parse --show-toplevel --show-prefix") return out(0, `${root}\n${cwd && cwd !== root ? `${inside(cwd)}/` : ""}\n`);
    if (c === "rev-parse --path-format=absolute --git-common-dir") return out(0, "/repo/.git");
    const based = world.base === undefined ? files[".loopkit/blueprint.json"] : world.base;
    if (c === "rev-parse -q --verify base0:.loopkit/blueprint.json" && based) {
      const id = h(based);   // by its content, as git names a blob: the same blueprint has one hash in every repo
      objects.set(id, based);
      return out(0, id);
    }
    if (c.startsWith("rev-parse -q --verify ")) { const r = refs.get(a[3]!.replace("^{commit}", "")); return r ? out(0, r) : out(1); }
    if (c.startsWith("cat-file blob ")) { const b = blob(a[2]!); return b === undefined ? out(128, "", "no such object") : out(0, b); }
    if (c === "hash-object -w --stdin") return out(0, put(input));
    if (c.startsWith("hash-object -t tree")) return out(0, h(""));
    if (c.startsWith("hash-object")) return out(0, h(files[inside(a.at(-1)!)] ?? input));
    if (c === "mktree") return out(0, put(input));
    if (a.includes("commit-tree")) { const i = a.indexOf("commit-tree"); return out(0, put(JSON.stringify({ tree: a[i + 2], parent: a[i + 4] }))); }
    if (c.startsWith("update-ref ")) { if (a[3] !== undefined && (refs.get(a[1]!) ?? "") !== a[3]) return out(1, "", "cannot lock ref"); refs.set(a[1]!, a[2]!); return out(0); }
    if (c.startsWith("ls-tree ")) return out(0);
    if (c.startsWith("for-each-ref")) return out(0, [...refs.keys()].filter(r => r.startsWith("refs/loopkit/items/")).map(r => r.slice(19)).join("\n"));
    if (c === "symbolic-ref -q refs/remotes/origin/HEAD") return out(1);
    if (c === "merge-base refs/remotes/origin/main HEAD") return out(0, "base0");
    if (c.startsWith("diff --name-only")) return out(0);
    if (c.startsWith("status --porcelain")) return out(0, Object.keys(files).map(f => `?? ${f}\0`).join(""));
    if (c === "add -A") return out(0);
    if (c === "write-tree") return out(0, h(JSON.stringify(files)));
    return out(1, "", `fake git: ${c}`);
  };
  const proc: Proc = { async run(argv, opts = {}) {
    const [cmd, ...a] = argv;
    if (cmd === "git") return git(a.filter((x, i) => x !== "-c" && a[i - 1] !== "-c"), opts.input ?? "", (opts as { cwd?: string }).cwd);
    if (cmd === "sh" && a[1]?.includes("printenv")) return out(0, world.ci ? "true\n" : "");   // the CI markers set, of those named: one, or none
    if (cmd === "env") return git(a.slice(a.indexOf("git") + 1), "");   // env VAR=value... git <args>
    if (cmd === "test") return out(a[0] === "-e" && inside(a[1]!) in files ? 0 : 1);
    if (cmd === "realpath") return out(0, a[0] === "." ? root : a[0]!);
    // A page's HTML not planted is a whole page (its sections marked), so the render check passes unless a test plants another.
    if (cmd === "cat") { const f = inside(a.find(x => x !== "--")!); return out(0, files[f] ?? (f.endsWith(".html") ? '<p data-loopkit="header"></p><div data-loopkit="own"></div><div data-loopkit="children"></div>' : "")); }
    if (cmd === "bun" && a[0]?.endsWith("/mod/serve/serve.ts")) return world.served ? out(0, `4321 ${TOKEN}\n`) : out(1, "", "no server");   // the page server
    if (cmd === "bun") return a[0] === "--version" ? out(0, "1.3.0") : out(world.tests === PASS ? 0 : 1, world.tests);
    // The store's kept picks (Store.each, Task 17a): listed as no item with nothing kept; written nowhere. The blueprint's
    // acceptances are the core's tests; these tests accept no blueprint.
    if (cmd === "sh" && a[1]?.includes("/each-")) return out(0, "---\n");
    // The pages folder: its *.json files, the ones of `files` under it.
    if (cmd === "sh" && a[1]?.includes("for f in *.json")) return out(0, Object.keys(files).filter(f => `/${f.slice(0, f.lastIndexOf("/"))}` === a[3]!.slice(root.length) && f.endsWith(".json")).map(f => f.slice(f.lastIndexOf("/") + 1)).join("\n"));
    if (cmd === "sh" && a[1]?.includes("mod.log")) world.modLog += opts.input ?? "";   // the log's lines, for a test to read
    if (cmd === "sh" && a[3] !== undefined) {   // a page written to a path: one in the working folder becomes a file there
      world.written.push(a[3]);
      if (!a[3].startsWith("/repo/.git/")) files[inside(a[3])] = opts.input ?? "";
    }
    if (cmd === "sh" || cmd === "rm") return out(0);
    return out(127, "", `${cmd}: not found`);
  } };
  return { files, world, proc, refs, db, root };
}

// The engine beneath the mod: $.process.run answered by the fake (by the worktree a cwd names, else `repo`), what the
// mod shows and submits kept.
// links: another spelling of a folder (a symbolic link), as /tmp is of /private/tmp.
function engine(on: On, repo: ReturnType<typeof fakeRepo>, { worktrees = [], clock = false, links = {} }: { worktrees?: ReturnType<typeof fakeRepo>[]; clock?: boolean; links?: Record<string, string> } = {}) {
  const seen = { status: [] as (string | undefined)[], submitted: [] as string[], runs: [] as string[][], clock: clock ? mock.clock(on, { now: Date.now() }) : undefined };
  on("process.run", async (_, e) => {
    seen.runs.push([...e.argv]);
    const link = Object.keys(links).find(l => e.init?.cwd === l || e.init?.cwd?.startsWith(`${l}/`));
    const cwd = link ? `${links[link]}${e.init!.cwd!.slice(link.length)}` : e.init?.cwd;
    const within = (w: ReturnType<typeof fakeRepo>) => cwd === w.root || cwd!.startsWith(`${w.root}/`);
    const at = cwd === undefined || within(repo) ? repo : worktrees.find(within);
    // A folder no fake repo holds is not a git working folder.
    if (!at) return { value: { exitCode: 128, stdout: "", stderr: "fatal: not a git repository", isStdoutTruncated: false, isStderrTruncated: false } };
    const r = await at.proc.run([...e.argv], { input: e.init?.stdin, timeoutMs: e.init?.timeoutMs, cwd } as never);
    return { value: { exitCode: r.code, stdout: r.stdout, stderr: r.stderr, isStdoutTruncated: false, isStderrTruncated: false } };
  });
  on("ui.status", (_, e) => (seen.status.push(e.text), { value: undefined }));
  on("prompt.submit", (_, e) => (seen.submitted.push(e.text), { text: e.text }));
  on("command.register", () => ({ value: { command: "loopkit" } }));
  on("session.id", () => ({ value: repo.world.session }));
  on("session.surfaces", () => ({ value: repo.world.surfaces as never }));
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
  on("env.get", (_, e) => ({ value: repo.world.env[e.name] ?? (e.name === "LOOPKIT_NAME" ? "fixture" : undefined) }));
  on("prompt.compose", () => ({ sections: [{ id: "intro", text: "engine", scope: "shared" }] }));
  on("turn.complete", (_, e) => ({ text: e.answer }));
  on("session.start", (_, e) => ({ cwd: e.cwd }));
  on("ui.render", ($, e) => $.ui.resolve(e).Text({ children: "engine" }));
  if (!clock) on("clock.now", () => ({ value: Date.now() }));
  on("agent.list", () => ({ value: repo.world.agents as never }));
  on("classic.PostToolUse", () => ({}));   // no settings hook beneath
  on("tool.run", () => ({ result: { stdout: "", stderr: "", interrupted: false } as never }));   // a Bash call that ran: the page hook sits above
  return seen;
}
// An item made outside the mod, as the CLI would: in the fake repo, by the actor given.
const AGENT = { kind: "agent", name: "fixture-agent" } as const, PERSON = { kind: "person", name: "fixture" } as const;
const OK = [...["store", "vcs", "model", "process", "tool"].map(kind => ({ name: kind, kind })), { name: "bun-test", kind: "tool" }].map(c => ({ ...c, check: async () => ({ ok: true, detail: "" }) }));
const outside = (repo: ReturnType<typeof fakeRepo>, actor: { kind: "agent" | "person"; name: string; session?: string } = AGENT, person = false) => createLoopkit({ ...storeAndArtifacts(repo.proc),
  proc: repo.proc, actor, now: () => new Date(), readers, connectors: OK, modules: CORE_MODULES, model: { ask: async () => ({ text: "" }) }, interactive: async () => person });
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
  const brief = sections.find(s => s.id === "loopkit:brief");
  expect(brief?.scope).toBe("session");
  expect(brief?.text).toContain("make the fixture");
  expect(brief?.text).toContain("d1");
});

// A blueprint whose check row also runs on each change, with no wait: a firing settles on the mocked clock.
const BLUEPRINT_CHANGE = JSON.stringify({ modules: [{ name: "tests", uses: "check", when: ["src/**"], with: { tool: "bun-test", run: ["bun", "test"] },
  on: ["turn-end", "close", "change"] }], model: { argv: [] } });
// A tool call's end, as the engine raises it: by the session's own loop, or by an agent in its folder.
const post = ($: { classic: { PostToolUse(e: never): Promise<{ additionalContext?: string[] }> } }, at: { agent?: string; cwd?: string; tool?: string; input?: Record<string, unknown> } = {}) =>
  $.classic.PostToolUse({ tool_name: at.tool ?? "Read", tool_input: at.input ?? {}, tool_response: {}, tool_use_id: "u1", cwd: at.cwd ?? "/repo",
    ...(at.agent && { agent_id: at.agent }) } as never).then(r => (r.additionalContext ?? []).join("\n"));
const bunTests = (seen: { runs: string[][] }) => seen.runs.filter(r => r.join(" ") === "bun test").length;

test("mod: the session's own failing test waits for its next tool result; no turn is submitted; fixed, clean again, once", async ($, on) => {   // P1
  const repo = fakeRepo({ ".loopkit/blueprint.json": BLUEPRINT, "src/a.ts": "1" });
  const seen = engine(on, repo, { clock: true }), appended = mock.session(on);
  await outside(repo).newItem("ask", ["one"]);
  repo.world.tests = FAIL;
  await $.turn.complete(turn);
  expect(seen.submitted).toEqual([]);
  // The line waits in the session's state, which a reload of the mod keeps.
  expect((repo.world.state.get("queues") as Record<string, { worker: string[] }>)[""]!.worker[0]).toContain("tests: not clean:");
  const told = await post($);
  expect(told).toContain("loopkit: tests: not clean:");
  expect(told).toContain("(fail) adds two numbers");
  expect(await post($)).toBe("");   // carried once
  repo.world.tests = PASS; repo.files["src/a.ts"] = "fixed";
  await $.turn.complete(turn);
  expect(await post($)).toBe("loopkit: tests: clean again");
  expect(appended.appended()).toEqual([]);   // the session is its own orchestrator: no line to itself
  expect(seen.submitted).toEqual([]);
});

test("mod: a person drives the mod, so a blueprint no person accepted yet runs its tests as feedback, to the worker", async ($, on) => {   // Task 19b
  const repo = fakeRepo({ ".loopkit/blueprint.json": BLUEPRINT, "src/a.ts": "1" });
  repo.world.base = null;
  const seen = engine(on, repo, { clock: true });
  await outside(repo).newItem("ask", ["one"]);
  repo.world.tests = FAIL;
  await $.turn.complete(turn);
  expect(bunTests(seen)).toBe(1);
  expect((await records(repo)).findLast(r => r.kind === "judgement")).toMatchObject({ judge: { name: "tests" }, mode: "observe", status: "findings" });
  expect(await post($)).toContain("loopkit: tests (not yet accepted): not clean:");
});

test("mod: in a session headless in CI no person drives it, so a blueprint no person accepted is listed, not run", async ($, on) => {   // Task 19b, review
  const repo = fakeRepo({ ".loopkit/blueprint.json": BLUEPRINT, "src/a.ts": "1" });
  repo.world.base = null; repo.world.ci = true;
  const seen = engine(on, repo, { clock: true });
  await outside(repo).newItem("ask", ["one"]);
  await $.turn.complete(turn);
  expect(bunTests(seen)).toBe(0);
  expect((await records(repo)).findLast(r => r.kind === "judgement")).toMatchObject({ judge: { name: "tests" }, mode: "observe", status: "unchecked",
    findings: [words.wouldRun("tests", "bun test")] });
});

test("mod: a headless -p run draws nowhere, so no person drives it: a blueprint no person accepted is listed, not run", async ($, on) => {   // Task 19b review
  const repo = fakeRepo({ ".loopkit/blueprint.json": BLUEPRINT, "src/a.ts": "1" });
  repo.world.base = null; repo.world.surfaces = [];
  const seen = engine(on, repo, { clock: true });
  await outside(repo).newItem("ask", ["one"]);
  await $.turn.complete(turn);
  expect(bunTests(seen)).toBe(0);
  expect((await records(repo)).findLast(r => r.kind === "judgement")).toMatchObject({ mode: "observe", status: "unchecked",
    findings: [words.wouldRun("tests", "bun test")] });
});

test("mod: on an unchanged working state the tests run once and the findings are carried once", async ($, on) => {
  const repo = fakeRepo({ ".loopkit/blueprint.json": BLUEPRINT, "src/a.ts": "1" });
  const seen = engine(on, repo, { clock: true });
  await outside(repo).newItem("ask", ["one"]);
  repo.world.tests = FAIL;
  for (let i = 0; i < 3; i++) await $.turn.complete(turn);
  expect([await post($), await post($)].filter(Boolean)).toHaveLength(1);
  expect(bunTests(seen)).toBe(1);
});

test("mod: the same findings on a moved working state are carried once; the status line still moves", async ($, on) => {
  const repo = fakeRepo({ ".loopkit/blueprint.json": BLUEPRINT, "src/a.ts": "1" });
  const seen = engine(on, repo, { clock: true });
  await outside(repo).newItem("ask", ["one"]);
  repo.world.tests = FAIL;
  await $.turn.complete(turn);
  repo.files["src/a.ts"] = "2";   // a new run, the same failure
  await $.turn.complete(turn);
  expect([await post($), await post($)].filter(Boolean)).toHaveLength(1);
  expect(bunTests(seen)).toBe(2);
  const ui = await $.ui.mount(STATUSLINE(160));
  expect(await texts(ui)).toContain(words.NOT_VERIFIED);
  await ui.unmount();
});

test("mod: a failure that comes back after the work turned clean is carried again", async ($, on) => {
  const repo = fakeRepo({ ".loopkit/blueprint.json": BLUEPRINT, "src/a.ts": "1" });
  engine(on, repo, { clock: true });
  await outside(repo).newItem("ask", ["one"]);
  const told: string[] = [];
  for (const [tests, a] of [[FAIL, "1"], [PASS, "fixed"], [FAIL, "broken again"]] as const) {
    repo.world.tests = tests; repo.files["src/a.ts"] = a;
    await $.turn.complete(turn);
    told.push(await post($));
  }
  expect(told[0]).toContain("(fail) adds two numbers");
  expect(told).toEqual([told[0], "loopkit: tests: clean again", told[0]]);
});

test("mod: a subagent breaks a test in its worktree: its next tool result says so; the session and the person get nothing; "
  + "fixed: it hears clean, the session one line at its turn end; nothing twice", async ($, on) => {   // the case of 16b
  const repo = fakeRepo({ ".loopkit/blueprint.json": BLUEPRINT_CHANGE, "src/a.ts": "1" });
  const wt = fakeRepo({ ".loopkit/blueprint.json": BLUEPRINT_CHANGE, "src/a.ts": "1" }, "/wt", repo);
  const seen = engine(on, repo, { worktrees: [wt], clock: true }), clock = seen.clock!, rows = mock.session(on);
  await outside(repo).newItem("ask", ["one"]);
  await outside(wt).focus(await outside(repo).focus());
  const part = await outside(wt).startIteration("the builder's part");   // the builder works a part, in its worktree
  repo.world.agents = [{ id: "a1", cwd: "/wt", status: "running" }];
  const edit = async (text: string) => {
    wt.files["src/a.ts"] = text;
    await post($, { agent: "a1", cwd: "/wt", tool: "Edit", input: { file_path: "/wt/src/a.ts", old_string: "x", new_string: text } });
    await clock.settle();
  };
  const needsBefore = (await outside(repo).state()).needsYou;
  wt.world.tests = FAIL;
  await edit("broken");
  const told = await post($, { agent: "a1", cwd: "/wt" });
  expect(told).toContain("loopkit: tests: not clean:");
  expect(told).toContain("(fail) adds two numbers");
  expect(await post($)).toBe("");          // the session's own tool result: nothing
  const ui = await $.ui.mount(STATUSLINE(160));   // the status line is the session's: its focus, not the builder's part
  expect(await ui.find({ type: "Text", text: /^  ask$/ })).toBeDefined();
  expect(await ui.find({ type: "Text", text: /builder's part/ })).toBeUndefined();
  await ui.unmount();
  await $.turn.complete(turn);             // the session's turn ends meanwhile: its own folder is checked, clean
  expect(seen.submitted).toEqual([]);
  expect(rows.appended()).toEqual([]);
  expect((await outside(repo).state()).needsYou).toEqual(needsBefore);   // the person: nothing new under Needs you
  wt.world.tests = PASS;
  await edit("fixed");
  expect(await post($, { agent: "a1", cwd: "/wt" })).toBe("loopkit: tests: clean again");
  await $.turn.complete({ ...turn, agentId: "a1" });
  repo.world.agents = [];
  await $.turn.complete(turn);
  const lines = () => rows.appended().map(r => JSON.stringify(r.message.content));
  expect(lines()).toHaveLength(1);
  expect(lines()[0]).toContain(JSON.stringify("loopkit: 1.1 \"the builder's part\": tests clean again").slice(1, -1));   // whose work, by path and title, quoted
  // Nothing twice.
  expect(await post($, { agent: "a1", cwd: "/wt" })).toBe("");
  await $.turn.complete(turn);
  expect(lines()).toHaveLength(1);
  expect(seen.submitted).toEqual([]);
  const judged = (await records(wt)).filter(r => r.kind === "judgement" && r.iteration === part.id);   // the session's own turn ends judged the root
  expect(judged).toMatchObject([{ iteration: part.id, trigger: "change", status: "findings" }, { iteration: part.id, trigger: "change", status: "clean" }]);
});

test("mod: three red-then-clean cycles of a builder before the session's turn end: one line to the session, naming whose work", async ($, on) => {
  const repo = fakeRepo({ ".loopkit/blueprint.json": BLUEPRINT_CHANGE, "src/a.ts": "1" });
  const wt = fakeRepo({ ".loopkit/blueprint.json": BLUEPRINT_CHANGE, "src/a.ts": "1" }, "/wt", repo);
  const seen = engine(on, repo, { worktrees: [wt], clock: true }), clock = seen.clock!, rows = mock.session(on);
  await outside(repo).newItem("ask", ["one"]);
  await outside(wt).focus(await outside(repo).focus());
  await outside(wt).startIteration("the builder's part");
  repo.world.agents = [{ id: "b1", cwd: "/wt", status: "running" }];
  for (let i = 0; i < 3; i++) for (const [tests, text] of [[FAIL, `red ${i}`], [PASS, `green ${i}`]] as const) {
    wt.world.tests = tests; wt.files["src/a.ts"] = text;
    await post($, { agent: "b1", cwd: "/wt", tool: "Edit", input: { file_path: "/wt/src/a.ts" } });
    await clock.settle();
  }
  expect(bunTests(seen)).toBe(6);
  await $.turn.complete(turn);
  expect(rows.appended().map(r => JSON.stringify(r.message.content))).toEqual([JSON.stringify([{ type: "text", text: "loopkit: 1.1 \"the builder's part\": tests clean again" }])]);
  expect(seen.submitted).toEqual([]);   // a row it reads at its next request: no turn of its own
  await $.turn.complete(turn);
  expect(rows.appended()).toHaveLength(1);
  // A queue an earlier copy of the mod left (lines of text) meets this one after a reload: dropped, nothing breaks.
  repo.world.state.set("queues", { "": { worker: [], orchestrator: ["loopkit: tests: clean again"], steps: 9 } });
  expect((await $.turn.complete(turn)).text).toBe("done");
  const ui = await $.ui.mount(STATUSLINE(160));
  expect(await texts(ui)).not.toContain(ERROR);
  await ui.unmount();
  expect(rows.appended()).toHaveLength(1);
});

test("mod: a worker under a subagent: clean again reaches that subagent on its next tool result, not the session", async ($, on) => {
  const repo = fakeRepo({ ".loopkit/blueprint.json": BLUEPRINT_CHANGE, "src/a.ts": "1" });
  const wt = fakeRepo({ ".loopkit/blueprint.json": BLUEPRINT_CHANGE, "src/a.ts": "1" }, "/wt", repo);
  const seen = engine(on, repo, { worktrees: [wt], clock: true }), clock = seen.clock!, rows = mock.session(on);
  await outside(repo).newItem("ask", ["one"]);
  await outside(wt).focus(await outside(repo).focus());
  await outside(wt).startIteration("the builder's part");
  repo.world.agents = [{ id: "lead", cwd: "/repo", status: "running" }, { id: "b1", cwd: "/wt", status: "running", parentId: "lead" }];
  expect(await post($, { agent: "lead" })).toBe("");   // the lead is at work (its calls began its queue) when it starts b1
  for (const [tests, text] of [[FAIL, "broken"], [PASS, "fixed"]] as const) {
    wt.world.tests = tests; wt.files["src/a.ts"] = text;
    await post($, { agent: "b1", cwd: "/wt", tool: "Edit", input: { file_path: "/wt/src/a.ts" } });
    await clock.settle();
  }
  // The worker's records cannot be read when the lead's line is carried: the call goes on, the line waits for the next.
  const ref = [...repo.db.refs.keys()].find(r => r.startsWith("refs/loopkit/items/"))!, kept = repo.db.refs.get(ref)!;
  repo.db.refs.set(ref, "gone");
  expect(await post($, { agent: "lead" })).toBe("");
  repo.db.refs.set(ref, kept);
  expect(await post($, { agent: "lead" })).toBe("loopkit: 1.1 \"the builder's part\": tests clean again");
  expect(await post($, { agent: "lead" })).toBe("");
  // A worktree removed for good: what it told the lead is dropped, not carried round for ever.
  const qs = repo.world.state.get("queues") as Record<string, { orchestrator: unknown[] }>;
  repo.world.state.set("queues", { ...qs, lead: { ...qs.lead!, orchestrator: [{ top: "/removed", iteration: "1.1", row: "tests" }] } });
  expect(await post($, { agent: "lead" })).toBe("");
  expect((repo.world.state.get("queues") as typeof qs).lead!.orchestrator).toEqual([]);
  await $.turn.complete(turn);
  expect(rows.appended()).toEqual([]);
  // The lead ends; b1's next clean again has no lead to reach, and no queue is made for it.
  await $.turn.complete({ ...turn, agentId: "lead" });
  for (const [tests, text] of [[FAIL, "broken again"], [PASS, "fixed again"]] as const) {
    wt.world.tests = tests; wt.files["src/a.ts"] = text;
    await post($, { agent: "b1", cwd: "/wt", tool: "Edit", input: { file_path: "/wt/src/a.ts" } });
    await clock.settle();
  }
  expect(Object.keys(repo.world.state.get("queues") as object)).not.toContain("lead");
});

test("mod: a subagent with no worktree of its own, in a folder that is not a git folder, works the session's folder", async ($, on) => {
  const repo = fakeRepo({ ".loopkit/blueprint.json": BLUEPRINT_CHANGE, "src/a.ts": "1" });
  const seen = engine(on, repo, { clock: true }), clock = seen.clock!;
  await outside(repo).newItem("ask", ["one"]);
  repo.world.agents = [{ id: "a2", cwd: "/elsewhere", status: "running" }];
  repo.world.tests = FAIL; repo.files["src/a.ts"] = "broken";
  await post($, { agent: "a2", cwd: "/elsewhere", tool: "Edit", input: { file_path: "/repo/src/a.ts" } });
  await clock.settle();
  expect(await post($, { agent: "a2", cwd: "/elsewhere" })).toContain("loopkit: tests: not clean:");
  await $.turn.complete(turn);   // a2 works the session's folder: the session's turn end leaves it to a2
  repo.files["src/a.ts"] = "the session's edit";   // and so do the session's own tool calls
  await post($, { tool: "Edit", input: { file_path: "/repo/src/a.ts" } });
  await clock.settle();
  expect(bunTests(seen)).toBe(1);
  expect(await post($)).toBe("");
});

test("mod: the session's turn end leaves a folder to a live agent that wrote there; a worker that ended hears nothing more", async ($, on) => {
  const repo = fakeRepo({ ".loopkit/blueprint.json": BLUEPRINT_CHANGE, "src/a.ts": "1" });
  const seen = engine(on, repo, { clock: true }), clock = seen.clock!;
  await outside(repo).newItem("ask", ["one"]);
  repo.world.agents = [{ id: "a1", cwd: "/repo", status: "running" }];
  repo.world.tests = FAIL;
  const write = async (text: string) => {
    repo.files["src/a.ts"] = text;
    await post($, { agent: "a1", tool: "Write", input: { file_path: "/repo/src/a.ts", content: text } });
  };
  await write("broken");
  await clock.settle();
  expect(bunTests(seen)).toBe(1);   // a1's own run
  await $.turn.complete(turn);
  expect(bunTests(seen)).toBe(1);   // the session's turn end leaves the folder to a1
  repo.world.agents = [{ id: "a1", cwd: "/repo", status: "idle" }];   // listed, but at work no more: the session's own again
  repo.files["src/a.ts"] = "the session's turn";
  await $.turn.complete(turn);
  expect(bunTests(seen)).toBe(2);
  repo.world.agents = [{ id: "a1", cwd: "/repo", status: "running" }];
  await write("broken twice");
  await $.turn.complete({ ...turn, agentId: "a1" });   // it ends before its run is carried back
  await clock.settle();
  expect(bunTests(seen)).toBe(3);
  expect(await post($, { agent: "a1" })).toBe("");
  expect(await post($)).toBe("");
});

test("mod: builders in two worktrees, neither the folder option, each hear their own; a read-only agent holds no folder", { options: { folder: "/repo" } }, async ($, on) => {
  const repo = fakeRepo({ ".loopkit/blueprint.json": BLUEPRINT_CHANGE, "src/a.ts": "1" });
  const wt1 = fakeRepo({ ".loopkit/blueprint.json": BLUEPRINT_CHANGE, "src/a.ts": "1" }, "/wt1", repo);
  const wt2 = fakeRepo({ ".loopkit/blueprint.json": BLUEPRINT_CHANGE, "src/a.ts": "1" }, "/wt2", repo);
  const seen = engine(on, repo, { worktrees: [wt1, wt2], clock: true }), clock = seen.clock!;
  await outside(repo).newItem("ask", ["one"]);
  for (const w of [wt1, wt2]) { await outside(w).focus(await outside(repo).focus()); await outside(w).startIteration(`part in ${w.root}`); }
  // Every subagent starts in the session's own folder, which is no git folder; the builders reach their worktrees by path.
  repo.world.agents = ["b1", "b2", "reader"].map(id => ({ id, cwd: "/session", status: "running" }));
  wt1.world.tests = FAIL;
  wt1.files["src/a.ts"] = "broken";
  wt2.files["src/a.ts"] = "fine";
  await post($, { agent: "b1", cwd: "/session", tool: "Edit", input: { file_path: "/wt1/src/a.ts" } });
  await post($, { agent: "b2", cwd: "/session", tool: "Edit", input: { file_path: "/wt2/src/a.ts" } });
  await post($, { agent: "reader", cwd: "/session", tool: "Read", input: { file_path: "/repo/src/a.ts" } });
  await clock.settle();
  expect(await post($, { agent: "b1", cwd: "/session" })).toContain("loopkit: tests: not clean:");
  expect(await post($, { agent: "b2", cwd: "/session" })).toBe("");   // its first run, clean: nothing to say
  expect(await post($, { agent: "reader", cwd: "/session" })).toBe("");
  // Each builder's run judged its own part, in its own worktree.
  const onPart = async (w: ReturnType<typeof fakeRepo>) => {
    const part = (await outside(w).focus()).iteration;
    return (await records(w)).flatMap(r => r.kind === "judgement" && r.iteration === part ? [[r.status, r.trigger]] : []);
  };
  expect(await onPart(wt1)).toEqual([["findings", "change"]]);
  expect(await onPart(wt2)).toEqual([["clean", "change"]]);
  // The read-only agent beside the session's turn end: the session's own folder is still checked.
  repo.world.tests = FAIL;
  await $.turn.complete(turn);
  expect(bunTests(seen)).toBe(3);
  expect(await post($)).toContain("loopkit: tests: not clean:");
});

test("mod: a file written through a link to the worktree (/tmp for /private/tmp) is named from the worktree's top", async ($, on) => {
  const repo = fakeRepo({ ".loopkit/blueprint.json": BLUEPRINT_CHANGE, "src/a.ts": "1" });
  const wt = fakeRepo({ ".loopkit/blueprint.json": BLUEPRINT_CHANGE, "src/a.ts": "1" }, "/private/wt", repo);
  const seen = engine(on, repo, { worktrees: [wt], clock: true, links: { "/wt": "/private/wt" } }), clock = seen.clock!;
  await outside(repo).newItem("ask", ["one"]);
  await outside(wt).focus(await outside(repo).focus());
  repo.world.agents = [{ id: "b1", cwd: "/session", status: "running" }];
  wt.world.tests = FAIL; wt.files["src/a.ts"] = "broken";
  await post($, { agent: "b1", cwd: "/session", tool: "Edit", input: { file_path: "/wt/src/a.ts" } });
  await clock.settle();
  expect(bunTests(seen)).toBe(1);   // `when: src/**` matched src/a.ts, not /wt/src/a.ts
  expect(await post($, { agent: "b1", cwd: "/session" })).toContain("loopkit: tests: not clean:");
});

test("mod: a subagent that only reads fires no steps and hears nothing; the session's steps run in its own folder", async ($, on) => {
  const blueprint = JSON.stringify({ modules: [{ name: "tests", uses: "check", with: { tool: "bun-test", run: ["bun", "test"] }, on: ["steps"] }], model: { argv: [] } });
  const repo = fakeRepo({ ".loopkit/blueprint.json": blueprint, "src/a.ts": "1" });
  const seen = engine(on, repo, { clock: true }), clock = seen.clock!;
  await outside(repo).newItem("ask", ["one"]);
  repo.world.agents = [{ id: "reader", cwd: "/repo", status: "running" }];
  repo.world.tests = FAIL;
  await post($, { agent: "reader", tool: "Read", input: { file_path: "/repo/src/a.ts" } });
  await clock.settle();
  expect(bunTests(seen)).toBe(0);
  expect(await post($, { agent: "reader" })).toBe("");
  await clock.settle();
  expect(bunTests(seen)).toBe(0);
  await post($, { tool: "Read", input: { file_path: "/repo/src/a.ts" } });   // the session's own step
  await clock.settle();
  expect(bunTests(seen)).toBe(1);
  expect(await post($)).toContain("loopkit: tests: not clean:");
});

test("mod: a write outside every git folder is logged, not judged; only a real commit fires commit", async ($, on) => {
  const blueprint = JSON.stringify({ modules: [{ name: "tests", uses: "check", with: { tool: "bun-test", run: ["bun", "test"] }, on: ["commit"] }], model: { argv: [] } });
  const repo = fakeRepo({ ".loopkit/blueprint.json": blueprint, "src/a.ts": "1" });
  const seen = engine(on, repo, { clock: true }), clock = seen.clock!;
  await outside(repo).newItem("ask", ["one"]);
  await post($, { tool: "Write", input: { file_path: "/tmp-elsewhere/notes.md" } });
  await clock.settle();
  const logged = () => seen.runs.filter(r => r[0] === "sh" && r[2]?.includes("mod.log")).length;
  expect(logged()).toBeGreaterThan(0);
  for (const command of ["git commit-tree abc -m x", "git log --grep commit", "git show HEAD -- commit.ts", "echo git commit"]) {
    repo.files["src/a.ts"] = command;
    await post($, { tool: "Bash", input: { command } });
    await clock.settle();
  }
  expect(bunTests(seen)).toBe(0);
  for (const command of ["git commit -m 'a; b'", "cd /repo && git -c user.name=x -C . commit -am y"]) {
    repo.files["src/a.ts"] = command;
    await post($, { tool: "Bash", input: { command } });
    await clock.settle();
  }
  expect(bunTests(seen)).toBe(2);
});

test("mod: loopkit fire turn-end from a plain shell writes the judgement the mod's turn end writes", async ($, on) => {   // P13
  const files = { ".loopkit/blueprint.json": BLUEPRINT, "src/a.ts": "1" };
  const byMod = fakeRepo({ ...files }), byShell = fakeRepo({ ...files });
  engine(on, byMod);
  // The blueprint is the base's (the fake's default), so it judges wherever no person drives: an agent's plain shell here.
  for (const r of [byMod, byShell]) { await outside(r).newItem("ask", ["one"]); r.world.tests = FAIL; }
  await $.turn.complete(turn);
  expect((await runCommand(outside(byShell), ["fire", "turn-end"])).code).toBe(0);
  const judged = async (r: ReturnType<typeof fakeRepo>) => {
    const all = await records(r), j = all.findLast(x => x.kind === "judgement")! as Record<string, unknown> & { evidence: string[] };
    const e = all.find(x => x.id === j.evidence[0]) as unknown as { what: string; hash: string };
    const { id: _i, at: _a, ms: _m, evidence: _e, links: _l, iteration: _it, ...rest } = j;   // two fresh items: their ids differ
    return { ...rest, evidence: { what: e.what, hash: e.hash } };
  };
  expect(await judged(byMod)).toEqual(await judged(byShell));
  expect(await judged(byShell)).toMatchObject({ trigger: "turn-end", status: "findings", judge: { name: "tests" } });
});

test("mod: a turn end leaves the working folder as it was; the page goes beside mod.log", async ($, on) => {
  const repo = fakeRepo({ ".loopkit/blueprint.json": BLUEPRINT, "src/a.ts": "1" });   // nothing here ignores .loopkit/
  engine(on, repo);
  await outside(repo).newItem("ask", ["one"]);
  const status = async () => (await repo.proc.run(["git", "status", "--porcelain", "-z"])).stdout;
  const before = await status();
  await $.turn.complete(turn);
  expect(await status()).toBe(before);
  expect(repo.world.written).toEqual(["/repo/.git/loopkit/report.html"]);
});

test("mod: with no focused work item no hook runs a process or prints", async ($, on) => {   // Review Focus
  const repo = fakeRepo({ ".loopkit/blueprint.json": BLUEPRINT, "src/a.ts": "1" });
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
  const repo = fakeRepo({ ".loopkit/blueprint.json": BLUEPRINT, "src/a.ts": "1" });
  const seen = engine(on, repo);
  await outside(repo).newItem("ask", ["one"]);
  const before = (await records(repo)).length;
  await $.turn.complete({ ...turn, agentId: "a1" });
  expect((await records(repo)).length).toBe(before);
  expect(seen.runs).toEqual([]);
});

// The StatusLine as the terminal asks for it, `columns` wide.
const STATUSLINE = (columns: number, maxRows = 3) => ({ plugin: "loopkit", component: "StatusLine", requestId: "status", surface: "terminal",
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
  expect(r.text).toContain("d1 “one”");
  expect(r.text).not.toContain("\x1b[");
  const ui = await $.ui.mount({ plugin: "loopkit", component: "CommandOutput", requestId: "m1", surface: "terminal",
    props: { command: "loopkit", args: "item show", text: r.text!, isErrored: false } } as never);
  expect(await ui.find({ type: "Text", text: /Done when/ })).toBeDefined();
  expect(await ui.find({ type: "Text", text: /○ d1\s+“one”/ })).toBeDefined();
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

test("mod: with no page server, the status line draws no link: a file:// link does not open in every terminal", async ($, on) => {
  const repo = fakeRepo({ "spec.md": "v1" });
  engine(on, repo);
  repo.world.served = false;
  await outside(repo).newItem("ask", ["one"]);
  await $.turn.complete(turn);
  const ui = await $.ui.mount(STATUSLINE(160));
  expect(await ui.findAll({ type: "Link" })).toEqual([]);
  expect(await texts(ui)).toContain(words.done(0, 1));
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
  expect(r.text).toContain("1.1.e1 “file” “spec.md”");
  expect(r.text).not.toMatch(/\b[oiecjdu]-[a-z0-9]+-\d+(?:-[a-z0-9]{2})?\b/);   // never a stored id: the core tests' STORED shape
  const ui = await $.ui.mount({ plugin: "loopkit", component: "CommandOutput", requestId: "p1", surface: "terminal",
    props: { command: "loopkit", args: "show 1.1", text: r.text!, isErrored: false } } as never);
  const page = `http://127.0.0.1:4321/${TOKEN}/report.html`;
  const hrefs = (await ui.findAll({ type: "Link" })).map(l => String(l.props.href));
  for (const anchor of ["#1", "#1.1", "#1.1.e1"]) expect(hrefs).toContain(`${page}${anchor}`);
  await ui.unmount();
});

// The page hook: a classic PreToolUse on Bash, as the engine raises it beneath every tool.call hook.
// A refusal comes back as the call's error result, its text the reason; a call that ran has none.
const bash = ($: { tool: { call(e: never): Promise<{ isError?: boolean; text?: string }> } }, command: string) =>
  $.tool.call({ tool: "Bash", command } as never).then(r => r.isError ? { deny: r.text } : {});
const FINISH = "loopkit send finish done --merged 7";

// A pages folder in the fake repo (LOOPKIT_PAGES=/repo/pages): the session "orch" and its child "goal-a". Each count is
// planted: goal-a's last event is past what orch lists (orch out of date), a decision waits on goal-a's page, and a
// finished goal handed its worktree to orch.
const FAR = "2099-01-01T00:00:00Z", LONG_AGO = "2020-01-01T00:00:00Z";
const note = (what: string, to: string, text: string, id: string) => ({ id, from: "x", to, what, text, at: LONG_AGO, delivered: true });
function pagesIn(repo: ReturnType<typeof fakeRepo>, { counts = true }: { counts?: boolean } = {}) {
  repo.world.env.LOOPKIT_PAGES = "/repo/pages";
  const finish = note("finish", "orch", "done; the worktree /w on branch kit/a is yours to remove", "goal-a/x/1.r1");
  repo.files["pages/orch.json"] = JSON.stringify({ session: "orch", parent: "chief", asOf: FAR, items: [], sent: [], received: counts ? [finish] : [],
    children: [{ session: "goal-a", asOf: FAR, ...(counts ? {} : { last: { kind: "merge", at: LONG_AGO, ref: "goal-a/x/1" } }), items: [] }] });
  repo.files["pages/goal-a.json"] = JSON.stringify({ session: "goal-a", parent: "orch", asOf: FAR, last: { kind: "merge", at: LONG_AGO, ref: "goal-a/x/1" },
    items: [], children: [], sent: counts ? [finish] : [], received: counts ? [note("decision", "goal-a", "merge now?", "orch/y/1.r1")] : [] });
}
const l2 = (repo: ReturnType<typeof fakeRepo>) => outside(repo).newItem("orchestrate", ["pages current"], "l2", "chief", "orch");
const statusRow = async ($: Parameters<Parameters<typeof test>[1]>[0]) => {
  const ui = await $.ui.mount(STATUSLINE(300));
  const row = await texts(ui);
  await ui.unmount();
  return row;
};

test("mod: the status line counts the pages out of date, the decisions waiting and the finished goals not cleaned, each only when not zero", async ($, on) => {
  const repo = fakeRepo();
  engine(on, repo);
  await l2(repo);
  pagesIn(repo);
  await $.turn.complete(turn);
  const row = await statusRow($);
  for (const part of ["1 pages out of date", "1 decisions wait on the owner", "1 finished not cleaned"]) expect(row).toContain(part);
  pagesIn(repo, { counts: false });   // nothing out of date, no decision, no finished: all three are left out
  repo.files["pages/orch.json"] = JSON.stringify({ ...JSON.parse(repo.files["pages/orch.json"]!), children: [{ session: "goal-a", asOf: FAR, last: { kind: "merge", at: LONG_AGO, ref: "goal-a/x/1" }, items: [] }] });
  await $.turn.complete(turn);
  const none = await statusRow($);
  for (const gone of ["out of date", "wait on the owner", "not cleaned"]) expect(none).not.toContain(gone);
});

test("mod: with no pages in the folder, the status line draws no page counts and the turn goes on", async ($, on) => {
  const repo = fakeRepo();
  engine(on, repo);
  await l2(repo);
  await $.turn.complete(turn);
  const row = await statusRow($);
  expect(row).toContain(words.done(0, 1));
  for (const gone of ["out of date", "wait on the owner", "not cleaned"]) expect(row).not.toContain(gone);
  repo.world.env.LOOPKIT_PAGE_LAG = "soon";   // pages that cannot be read: the counts are left out, the turn is not blocked
  pagesIn(repo);
  await $.turn.complete(turn);
  expect(await statusRow($)).not.toContain("wait on the owner");
  expect(await statusRow($)).toContain(words.done(0, 1));
});

test("mod: a known L3 draws only the pages out of date; an L1, an L2 and an unknown level draw decisions and finished too", async ($, on) => {
  const repo = fakeRepo();
  engine(on, repo);
  await l2(repo);
  pagesIn(repo);
  for (const [level, drawn] of [["L3", false], ["L2", true], ["L1", true], [undefined, true]] as const) {
    if (level) repo.world.env.LOOPKIT_LEVEL = level; else delete repo.world.env.LOOPKIT_LEVEL;
    await $.turn.complete(turn);
    const row = await statusRow($);
    expect(row).toContain("1 pages out of date");
    expect(row.includes("1 decisions wait on the owner")).toBe(drawn);
    expect(row.includes("1 finished not cleaned")).toBe(drawn);
  }
});

const logs = (seen: { runs: string[][] }) => seen.runs.filter(r => r[0] === "sh" && r[2]?.includes("mod.log")).length;

test("mod: a finish or an iteration close on an out-of-date page is denied with the failures and the fix; on a current page it is allowed", async ($, on) => {
  const repo = fakeRepo();
  const seen = engine(on, repo);
  await l2(repo);
  pagesIn(repo);
  for (const cmd of [FINISH, "loopkit iter close --done --why built", "bun /x/loopkit/src/cli.ts send finish done --merged 7", "cd /w && loopkit iter close --done --why x"]) {
    const before = logs(seen), r = await bash($, cmd);
    expect(r.deny ?? `no deny for ${cmd}`).toContain('page "orch" is out of date');
    expect(r.deny).toContain("loopkit page");
    expect(logs(seen)).toBeGreaterThan(before);   // every refusal is a line in the log
  }
  expect((await bash($, "loopkit iter close --not-used --why x")).deny).toBeUndefined();   // a close as not used is not gated
  pagesIn(repo, { counts: false });
  repo.files["pages/orch.json"] = JSON.stringify({ ...JSON.parse(repo.files["pages/orch.json"]!), children: [{ session: "goal-a", asOf: FAR, last: { kind: "merge", at: LONG_AGO, ref: "goal-a/x/1" }, items: [] }] });
  expect((await bash($, FINISH)).deny).toContain('page "chief" is missing');   // a finish checks the parent's page too
  repo.files["pages/chief.json"] = JSON.stringify({ session: "chief", asOf: FAR, items: [], sent: [], received: [],
    children: [{ session: "orch", asOf: FAR, items: [] }] });
  expect((await bash($, FINISH)).deny).toBeUndefined();
});

test("mod: a command that is neither a finish nor an iteration close passes untouched, the page checked or not", async ($, on) => {
  const repo = fakeRepo();
  const seen = engine(on, repo);
  await l2(repo);
  pagesIn(repo);
  const runs = seen.runs.length;
  for (const cmd of ["git status", "loopkit brief", "loopkit send decision x", "loopkit iter start part", "echo finish",
    "git commit -m \"loopkit send finish\"", "git commit -m 'iter close'", "grep -rn \"loopkit iter close\" docs", "grep 'send finish' docs",
    "git commit -m \"$(cat <<'EOF'\nfix: loopkit iter close --done\n\nloopkit send finish x --merged 7\nEOF\n)\"",
    "cat <<'EOF'\nloopkit iter close --done\nEOF", "echo loopkit iter close"]) expect(await bash($, cmd)).toEqual({});
  expect(seen.runs.length).toBe(runs);   // not even a program was run
});

test("mod: the program is the one the command runs: after an assignment, a ; & | ( or a newline, or through bun and a cli.ts", async ($, on) => {
  const repo = fakeRepo();
  engine(on, repo);
  await l2(repo);
  pagesIn(repo);
  for (const cmd of ["loopkit iter close --done", "X=1 loopkit send finish x --merged 7", "cd a && bun src/cli.ts iter close", "echo hi; loopkit iter close --done",
    "echo hi\nloopkit send finish x --merged 7", "(loopkit iter close --done)", "bunx /p/loopkit/src/cli.ts iter close --done", "bun run /p/src/cli.ts send finish x --merged 7"])
    expect((await bash($, cmd)).deny ?? `no deny for ${cmd}`).toContain("is out of date");
});

test("mod: pages do not apply to a root item or with no page in the folder; an --item names the item checked", async ($, on) => {
  const repo = fakeRepo();
  engine(on, repo);
  const o = outside(repo);
  await o.newItem("solo goal", ["x"], "solo");   // a root item: no parent
  await l2(repo);                                 // focused: an item with a parent
  pagesIn(repo);
  expect((await bash($, "loopkit iter close --done --why x")).deny).toContain("is out of date");
  expect((await bash($, "loopkit iter close --item solo --done --why x")).deny).toBeUndefined();   // the named item is a root
  expect((await bash($, "loopkit send finish x --merged 7 --item=solo")).deny).toBeUndefined();
  await o.focus({ item: "solo" });
  expect((await bash($, "loopkit iter close --done --why x")).deny).toBeUndefined();              // the focused item is a root
  expect((await bash($, "loopkit iter close --item l2 --done --why x")).deny).toContain("is out of date");   // an --item with a parent is the one checked
  delete repo.files["pages/orch.json"]; delete repo.files["pages/goal-a.json"];                    // a repo with no page in its folder
  expect((await bash($, "loopkit iter close --item l2 --done --why x")).deny).toBeUndefined();
});

test("mod: a finish also checks the parent's page, a close does not", async ($, on) => {
  const repo = fakeRepo();
  engine(on, repo);
  await l2(repo);
  pagesIn(repo, { counts: false });
  repo.files["pages/orch.json"] = JSON.stringify({ ...JSON.parse(repo.files["pages/orch.json"]!), children: [{ session: "goal-a", asOf: FAR, last: { kind: "merge", at: LONG_AGO, ref: "goal-a/x/1" }, items: [] }] });
  repo.files["pages/chief.json"] = JSON.stringify({ session: "chief", asOf: FAR, items: [], sent: [], received: [],
    children: [], last: undefined });   // chief does not list its child orch: its page is not whole
  expect((await bash($, "loopkit iter close --done --why x")).deny).toBeUndefined();
  expect((await bash($, FINISH)).deny ?? "no deny").toContain('page "chief"');
});

test("mod: a finish the page check allows with notes (a page with no marks, a script it cannot parse) carries them in the allow line of the log", async ($, on) => {
  const repo = fakeRepo();
  const seen = engine(on, repo);
  await l2(repo);
  pagesIn(repo, { counts: false });
  repo.files["pages/orch.json"] = JSON.stringify({ ...JSON.parse(repo.files["pages/orch.json"]!), children: [{ session: "goal-a", asOf: FAR, last: { kind: "merge", at: LONG_AGO, ref: "goal-a/x/1" }, items: [] }] });
  repo.files["pages/chief.json"] = JSON.stringify({ session: "chief", asOf: FAR, items: [], sent: [], received: [], children: [{ session: "orch", asOf: FAR, items: [] }] });
  repo.files["pages/orch.html"] = '<title>orch: loopkit page</title><script type="text/x-template">x</script>';
  repo.world.modLog = "";
  expect((await bash($, FINISH)).deny).toBeUndefined();
  const line = repo.world.modLog;
  expect(line).toContain("allowed");
  expect(line).toContain("built before they existed");
  expect(line).toContain("script 1 of type text/x-template not checked");
});

test("mod: a check that cannot run (no work item, no pages wired) allows the call and logs one line", async ($, on) => {
  const repo = fakeRepo();
  const seen = engine(on, repo);
  const before = logs(seen);
  expect((await bash($, FINISH)).deny).toBeUndefined();   // no work item focused
  expect(logs(seen)).toBeGreaterThan(before);
  await l2(repo);
  pagesIn(repo);
  repo.world.env.LOOPKIT_PAGE_LAG = "soon";   // the pages cannot be wired: the core gate refuses at the command
  const again = logs(seen);
  expect((await bash($, FINISH)).deny).toBeUndefined();
  expect(logs(seen)).toBeGreaterThan(again);
});
