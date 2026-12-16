// The pages folder through argv, its HTML, and the CLI's `loopkit page` over a sample hierarchy.
import { afterAll, expect, test } from "bun:test";
import { existsSync, mkdtempSync, readFileSync, realpathSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { bunProc } from "../../src/adapters/proc-bun";
import { hostSession, pageHtml, pagesFrom } from "../../src/adapters/pages";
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

test("round 3: an empty LOOPKIT_PAGE_LAG is an error like any non-number", () => {
  expect(() => pagesFrom({ LOOPKIT_PAGE_LAG: "" }, bunProc(tmpdir()))).toThrow("LOOPKIT_PAGE_LAG is minutes");
});
