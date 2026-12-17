// The pages folder through argv, its HTML, and the CLI's `loopkit page` over a sample hierarchy.
import { afterAll, expect, test } from "bun:test";
import { existsSync, mkdtempSync, readFileSync, realpathSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { bunProc } from "../../src/adapters/proc-bun";
import { hostSession, pageHtml, pagesFrom, renders } from "../../src/adapters/pages";
import type { Page } from "../../src/core/page";
import type { Proc } from "../../src/core/ports";
import { removeTempRepos, tempRepo } from "../support/repo";

afterAll(removeTempRepos);
const page = (session: string, more: Partial<Page> = {}): Page => ({ session, asOf: "2026-12-16T22:00:00.000Z", items: [], children: [], sent: [], received: [], ...more });

test("pages: written and read back by session; a file that is not a page, or named for another session, is left out", async () => {
  const dir = realpathSync(mkdtempSync(join(tmpdir(), "loopkit-pages-")));
  const pages = pagesFrom({ LOOPKIT_PAGES: dir }, bunProc(tmpdir()));
  await pages.write(page("goal a's", { parent: "orch" }), "<p>x</p>");
  expect(existsSync(join(dir, "goal%20a%27s.json"))).toBe(true);
  expect(readFileSync(join(dir, "goal%20a%27s.html"), "utf8")).toBe("<p>x</p>");
  writeFileSync(join(dir, "junk.json"), "{nope");
  writeFileSync(join(dir, "other.json"), JSON.stringify(page("orch")));   // its name is not its session's
  writeFileSync(join(dir, "bad.json"), JSON.stringify(page("$(id)")));
  expect((await pages.read()).map(p => p.session)).toEqual(["goal a's"]);
  expect(pages.lagMs).toBe(30 * 60_000);
  expect(pagesFrom({ LOOPKIT_PAGES: dir, LOOPKIT_PAGE_LAG: "5" }, bunProc(tmpdir())).lagMs).toBe(5 * 60_000);
  expect(() => pagesFrom({ LOOPKIT_PAGE_LAG: "soon" }, bunProc(tmpdir()))).toThrow("LOOPKIT_PAGE_LAG is minutes");
});

test("pages: the HTML escapes every text and links only https evidence", () => {
  const html = pageHtml(page("orch", { children: [{ session: "goal-a", asOf: "t", items: [{ item: "a", ask: "<script>x</script>", delivered: 0, total: 1, status: "working",
    evidence: ["https://example.test/pr/1", "javascript:alert(1)"], merges: [] }] }], sent: [{ id: "orch/a/1.r1", from: "orch", to: "goal-a", what: "correction", text: "<b>split</b>", at: "t", delivered: true, acked: true }] }));
  expect(html).not.toContain("<script>x");
  expect(html).not.toContain("<b>split");
  expect(html).toContain('<a href="https://example.test/pr/1">');
  expect(html).not.toContain('href="javascript');
  expect(html).toContain("acknowledged");
});

test("cli: loopkit page builds L2 and two L3 pages in the shared folder; page --check passes, and fails with a child's page removed", async () => {
  const repo = await tempRepo(), dir = realpathSync(mkdtempSync(join(tmpdir(), "loopkit-pages-")));
  const cli = (args: string[], env: Record<string, string> = {}) => {
    const r = Bun.spawnSync(["bun", resolve("src/cli.ts"), ...args], { cwd: repo.cwd, env: { ...process.env, CLAUDECODE: "1", TMUX: "", LOOPKIT_PAGES: dir, ...env }, stdin: "ignore" });
    return { code: r.exitCode, out: r.stdout.toString() + r.stderr.toString() };
  };
  expect(cli(["item", "new", "--ask", "orchestrate", "--done", "x", "--id", "l2", "--parent", "chief"], { LOOPKIT_SESSION: "orch" }).code).toBe(0);
  for (const g of ["goal-a", "goal-b"]) {
    expect(cli(["item", "new", "--ask", g, "--done", "x", "--id", g, "--parent", "orch"], { LOOPKIT_SESSION: g }).code).toBe(0);
    expect(cli(["page"], { LOOPKIT_SESSION: g }).code).toBe(0);
  }
  const built = cli(["page"], { LOOPKIT_SESSION: "orch" });
  expect(built).toMatchObject({ code: 0 });
  expect(built.out).toContain("page orch as of");
  expect(built.out).toContain("1 own, 2 children");
  expect(cli(["page", "--check", "orch"])).toEqual({ code: 0, out: "page whole and current\n" });
  Bun.spawnSync(["rm", join(dir, "goal-b.json")]);
  expect(cli(["page", "--check", "orch"])).toEqual({ code: 1, out: 'page "orch" links its child "goal-b", which has no page\n' });
}, 60000);

test("pages: a page with a malformed entry is left out", async () => {
  const dir = realpathSync(mkdtempSync(join(tmpdir(), "loopkit-pages-")));
  const pages = pagesFrom({ LOOPKIT_PAGES: dir }, bunProc(tmpdir()));
  const item = { item: "a", ask: "x", status: "working", delivered: 0, total: 1, evidence: [], merges: [] };
  await pages.write(page("good", { items: [item] }), "");
  await pages.write(page("noMerges", { items: [{ ...item, merges: undefined } as never] }), "");
  await pages.write(page("badSent", { sent: [{ id: 1 } as never] }), "");
  await pages.write(page("badChild", { children: [{ session: "x", asOf: "t" } as never] }), "");
  await pages.write(page("badUrl", { url: 5 as never }), "");
  await pages.write(page("badPublished", { url: "https://x.test/a", published: 5 as never }), "");
  await pages.write(page("badLast", { last: { kind: "work", at: 5 } as never }), "");
  await pages.write(page("goodLast", { last: { kind: "work", at: "2026-12-01T00:00:00Z", ref: "r" }, url: "https://x.test/a", published: "2026-12-01T00:00:00Z" }), "");
  expect((await pages.read()).map(p => p.session).sort()).toEqual(["good", "goodLast"]);
});

test("hostSession: the tmux session name when TMUX is set, through argv; nothing when it is unset, fails or prints nothing", async () => {
  const seen: string[][] = [];
  const proc = (code: number, stdout: string): Proc => ({ run: async argv => (seen.push(argv), { code, stdout, stderr: "", timedOut: false }) });
  const env = { TMUX: "/tmp/x,1,0", TMUX_PANE: "%3" };
  expect(await hostSession(env, proc(0, "goal-a\n"))).toBe("goal-a");
  expect(seen).toEqual([["tmux", "display-message", "-t", "%3", "-p", "#S"]]);
  expect(await hostSession({}, proc(0, "goal-a\n"))).toBeUndefined();
  expect(await hostSession({ TMUX: "x" }, proc(0, "goal-a\n"))).toBeUndefined();   // no pane: tmux would name the most recent session
  expect(await hostSession({ TMUX_PANE: "%3" }, proc(0, "goal-a\n"))).toBeUndefined();
  expect(await hostSession({ ...env, TMUX: "x" }, proc(1, "goal-a\n"))).toBeUndefined();
  expect(await hostSession(env, proc(0, "\n"))).toBeUndefined();
  const timed: Proc = { run: async argv => (seen.push(argv), { code: 0, stdout: "goal-a\n", stderr: "", timedOut: true }) };
  expect(await hostSession(env, timed)).toBeUndefined();
  expect(seen.at(-1)).toEqual(["tmux", "display-message", "-t", "%3", "-p", "#S"]);
});

test("pages: no git repository and no LOOPKIT_PAGES is an error that says so", async () => {
  const dir = realpathSync(mkdtempSync(join(tmpdir(), "loopkit-nogit-")));
  await expect(pagesFrom({}, bunProc(dir)).read()).rejects.toThrow("no pages folder: not in a git repository; set LOOPKIT_PAGES");
});

test("pages: the child link is double-encoded, and each merge renders with its go-live and signal or their absence", () => {
  const merges = [{ change: "47", merged: "merged: https://example.test/47", live: "live at abc1234" }, { change: "48" }];
  const html = pageHtml(page("orch", { children: [{ session: "goal a's", asOf: "t", items: [{ item: "a", ask: "x", delivered: 0, total: 1, status: "working", evidence: [], merges }] }],
    items: [{ item: "o", ask: "y", delivered: 0, total: 1, status: "working", evidence: [], merges }] }));
  expect(html).toContain('href="goal%2520a%2527s.html"');
  expect(html).toContain("live at abc1234");
  expect(html).toContain("no signal read yet");
  expect(html).toContain("not live yet");
  expect(html).toContain("not merged");
});

test("round 3: a malformed merge, child url or last, and a bad date, leave the page out; the parent still builds", async () => {
  const dir = realpathSync(mkdtempSync(join(tmpdir(), "loopkit-pages-")));
  const pages = pagesFrom({ LOOPKIT_PAGES: dir }, bunProc(tmpdir()));
  const item = { item: "a", ask: "x", status: "working", delivered: 0, total: 1, evidence: [], merges: [] };
  const rep = { id: "p/a/1.r1", from: "p", to: "q", what: "feedback", text: "t", at: "2026-12-01T00:00:00Z", delivered: true };
  const child = { session: "c", asOf: "2026-12-01T00:00:00Z", items: [item] };
  await pages.write(page("good", { items: [{ ...item, merges: [{ change: "7", merged: "m" }] }], sent: [rep as never], children: [child] }), "");
  await pages.write(page("badMerge", { items: [{ ...item, merges: [{ change: 7 }] }] as never }), "");
  await pages.write(page("badMergeField", { items: [{ ...item, merges: [{ change: "7", live: 1 }] }] as never }), "");
  await pages.write(page("badChildUrl", { children: [{ ...child, url: 1 }] as never }), "");
  await pages.write(page("badChildLast", { children: [{ ...child, last: { kind: "w", at: "garbage", ref: "r" } }] as never }), "");
  await pages.write(page("badChildAsOf", { children: [{ ...child, asOf: "garbage" }] as never }), "");
  await pages.write(page("badLastAt", { last: { kind: "work", at: "garbage", ref: "r" } }), "");
  await pages.write(page("badPublishedAt", { url: "https://x.test/a", published: "garbage" }), "");
  await pages.write(page("badRepAt", { sent: [{ ...rep, at: "garbage" }] as never }), "");
  await pages.write(page("badAnswers", { sent: [{ ...rep, answers: 5 }] as never }), "");
  await pages.write(page("badChange", { sent: [{ ...rep, change: 5 }] as never }), "");
  await pages.write(page("badAcked", { sent: [{ ...rep, acked: "yes" }] as never }), "");
  expect((await pages.read()).map(p => p.session)).toEqual(["good"]);
  expect(() => pageHtml(page("x", { items: [{ ...item, ask: 5, merges: [{ change: 7 }] }] as never, children: [{ session: "c", asOf: 5, url: 1, items: [] }] as never }))).not.toThrow();
});

const parseModule = (text: string) => void new Bun.Transpiler({ loader: "js" }).scan(text);
const withScripts = (...s: string[]) => pageHtml(page("orch")).replace("</body>", `${s.join("")}</body>`);

test("F5 renders: a classic script that does not parse fails, naming the script and the parser's message; it is never run", () => {
  (globalThis as Record<string, unknown>).ran = false;
  const r = renders(withScripts("<script>globalThis.ran = true;</script>", '<script id="data">const data = [1, 2 3];</script>'));
  expect(r.scripts).toHaveLength(1);
  expect(r.scripts[0]).toMatchObject({ n: 2, id: "data" });
  expect(r.scripts[0]!.error.length).toBeGreaterThan(0);
  expect((globalThis as Record<string, unknown>).ran).toBe(false);
});

test("F5 renders: a JSON block with a missing comma fails; a good one and a script with a src pass", () => {
  const bad = renders(withScripts('<script type="application/json">{"a": 1 "b": 2}</script>'));
  expect(bad.scripts).toMatchObject([{ n: 1 }]);
  expect(renders(withScripts('<script type="application/ld+json">{"a": 1}</script>', '<script src="x.js"></script>', "<SCRIPT>const a = 1;</SCRIPT>")).scripts).toEqual([]);
});

test("F5 renders: a page from pageHtml passes; a removed children mark is named; no marks at all is a note, not a failure", () => {
  const ok = renders(pageHtml(page("orch")));
  expect(ok).toEqual({ scripts: [], missing: [], unmarked: false, unchecked: [] });
  expect(renders(pageHtml(page("orch")).replace('data-loopkit="children"', "")).missing).toEqual(["children"]);
  const other = renders("<html><body><script>const a = 1;</script></body></html>");
  expect(other).toMatchObject({ scripts: [], missing: [], unmarked: true });
});

test("F5 renders: a module script with a syntax error fails through a given parser; without one it is listed as not checked", () => {
  const mod = withScripts('<script type="module">import x from "y"; const a = [1, 2 3];</script>', '<script type="module">const b = 1;</script>');
  const r = renders(mod, parseModule);
  expect(r.scripts).toMatchObject([{ n: 1 }]);
  expect(r.unchecked).toEqual([]);
  expect(renders(mod)).toMatchObject({ scripts: [], unchecked: [1, 2] });
});

test("F5 port: renders reads <session>.html or the file --html names; a missing html is noHtml", async () => {
  const dir = realpathSync(mkdtempSync(join(tmpdir(), "loopkit-pages-")));
  const pages = pagesFrom({ LOOPKIT_PAGES: dir }, bunProc(tmpdir()), parseModule);
  await pages.write(page("orch"), withScripts("<script>const d = [1 2];</script>"));
  expect((await pages.renders!("orch")).scripts).toMatchObject([{ n: 1 }]);
  const copy = join(dir, "copy.txt");
  writeFileSync(copy, pageHtml(page("orch")));
  expect(await pages.renders!("orch", copy)).toMatchObject({ scripts: [], missing: [] });
  expect(await pages.renders!("orch", join(dir, "nope.html"))).toMatchObject({ noHtml: true });
  expect(await pages.renders!("nobody")).toMatchObject({ noHtml: true });
});

// Round 2 (the review of PR #58 at a7d8b8e)
const marked = '<p data-loopkit="header"></p><div data-loopkit="own"></div><div data-loopkit="children"></div>';
const rr = (s: string) => renders(marked + s, parseModule);

test("F5 round 2: a script or a mark inside an HTML comment is not checked; a script holding `<!--` still is", () => {
  expect(rr("<!-- old: <script>const rows = [1, 2 3];</script> -->").scripts).toEqual([]);
  expect(renders('<!-- <div data-loopkit="children"></div> -->' + marked.replace(/<div data-loopkit="children"><\/div>/, "")).missing).toEqual(["children"]);
  expect(rr('<script>const a = "<!--"; const b = [1 2];</script>').scripts).toMatchObject([{ n: 1 }]);
});

test("F5 round 2: src, type and id match as whole attribute names, not data-src or data-type", () => {
  expect(rr('<script data-src="x">const a = [1 2];</script>').scripts).toMatchObject([{ n: 1 }]);
  expect(rr('<script data-type="x">const a = [1 2];</script>').scripts).toMatchObject([{ n: 1 }]);
  expect(rr('<script data-id="x" id="real">const a = [1 2];</script>').scripts).toMatchObject([{ id: "real" }]);
  expect(rr('<script src="x.js">const a = [1 2];</script>').scripts).toEqual([]);
});

test("F5 round 2: JavaScript types are classic, importmap is JSON, any other type is noted, never silent", () => {
  for (const t of ["application/javascript", "text/ecmascript", "application/ecmascript", "text/javascript;charset=utf-8"])
    expect(rr(`<script type="${t}">const a = [1 2];</script>`).scripts).toMatchObject([{ n: 1 }]);
  expect(rr('<script type="importmap">{"imports": {"a": "b" "c": "d"}}</script>').scripts).toMatchObject([{ n: 1 }]);
  expect(rr('<script type="importmap">{"imports": {"a": "b"}}</script>').scripts).toEqual([]);
  expect(rr('<script type="text/x-template">not js [</script>')).toMatchObject({ scripts: [], skipped: [{ n: 1, type: "text/x-template" }] });
});

test("F5 round 2: marks count only as an attribute of an element, not in text", () => {
  const text = '<p>Mark sections with <code>data-loopkit="header"</code></p><script>const a = 1;</script>';
  expect(renders(text, parseModule)).toMatchObject({ unmarked: true, missing: [] });
  expect(renders(`<p title='x'>data-loopkit="header"</p>${marked}`, parseModule).missing).toEqual([]);
});

test("F5 round 2: a page of loopkit's own title with no marks (built before 0.15.5) is flagged old; another tool's page is not", () => {
  expect(renders("<html><head><title>orch: loopkit page</title></head><body></body></html>")).toMatchObject({ unmarked: true, old: true });
  expect(renders("<html><head><title>mine</title></head></html>").old).toBeUndefined();
});

test("F5 round 2: a compile error that is not a SyntaxError is a note, not a failure", () => {
  const real = globalThis.Function;
  (globalThis as Record<string, unknown>).Function = function () { throw new EvalError("code generation disallowed"); };
  try { expect(rr("<script>const a = [1 2];</script>")).toMatchObject({ scripts: [], skipped: [{ n: 1 }] }); }
  finally { (globalThis as Record<string, unknown>).Function = real; }
});

test("F5 round 2: the parser's message loses its BuildMessage prefix and names the line", () => {
  const r = rr('<script type="module">const a = 1;\nconst d = [1, 2 3];</script>');
  expect(r.scripts[0]!.error).toStartWith("Parse error on line 2: ");
  expect(r.scripts[0]!.error).not.toContain("BuildMessage");
  const odd = renders(marked + '<script type="module">x</script>', () => { throw new Error("BuildMessage: Expected x"); });
  expect(odd.scripts[0]!.error).toBe("Expected x");
});

test("F5 round 2: --html - and --html -n name files that do not exist and fail; an empty or blank HTML fails", async () => {
  const dir = realpathSync(mkdtempSync(join(tmpdir(), "loopkit-pages-")));
  const pages = pagesFrom({ LOOPKIT_PAGES: dir }, bunProc(dir), parseModule);
  expect(await pages.renders!("orch", "-")).toMatchObject({ noHtml: true });
  expect(await pages.renders!("orch", "-n")).toMatchObject({ noHtml: true });
  writeFileSync(join(dir, "-n"), pageHtml(page("orch")));   // a file named -n is read as a file, not as cat's flag
  expect(await pages.renders!("orch", "-n")).toMatchObject({ scripts: [], missing: [] });
  writeFileSync(join(dir, "empty.html"), "  \n");
  expect(await pages.renders!("orch", join(dir, "empty.html"))).toMatchObject({ empty: true });
  expect(renders("")).toMatchObject({ empty: true });
});

test("round 3: an empty LOOPKIT_PAGE_LAG is an error like any non-number", () => {
  expect(() => pagesFrom({ LOOPKIT_PAGE_LAG: "" }, bunProc(tmpdir()))).toThrow("LOOPKIT_PAGE_LAG is minutes");
});
