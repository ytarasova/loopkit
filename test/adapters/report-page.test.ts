import { expect, test } from "bun:test";
import { existsSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { reportPage } from "../../src/adapters/report-page";
import { runCommand } from "../../src/core/commands";
import { view } from "../../src/core/view";
import { everyState } from "../support/fixture";
import { kit, says } from "../support/kit";
import { VOCABULARY } from "../../src/core/words";

const scripts = (page: string) => [...page.matchAll(/<script([^>]*)>([\s\S]*?)<\/script>/g)].map(m => ({ attrs: m[1]!, body: m[2]! }));

test("page: ask, finding and model text cannot leave the data block or become markup", async () => {
  const k = kit({ page: reportPage });
  await k.lk.newItem(`<b>x</b> & "q" </script><script>alert(1)</script>`, ["one"]);
  k.files.set("spec.md", "v1"); await k.lk.addEvidence("spec.md");
  k.world.answer = says({}, { findings: ["<img onerror=1>"], extras: ["<script>x()</script>", "a\u2028b"] });
  await k.lk.modelReview();
  const page = await k.lk.report("html");
  expect(page).not.toContain("<img onerror");
  expect(page).not.toContain("<b>x</b>");
  expect(page).not.toMatch(/<script>(alert|x\(\))/);
  expect(page.match(/<script/g)!.length).toBe(2);                     // the data block and the page's own script
  expect(page).toContain("<title>&lt;b&gt;x&lt;/b&gt; &amp; &quot;q&quot; &lt;/script&gt;");
  const [data] = scripts(page);
  expect(data!.attrs).toContain('type="application/json"');
  const back = JSON.parse(data!.body);                                  // the text comes back as recorded
  expect(back.outcome.ask).toBe(`<b>x</b> & "q" </script><script>alert(1)</script>`);
  expect(back.judgements[0].findings).toEqual(["<img onerror=1>"]);
  expect(back.judgements[0].extras).toEqual(["<script>x()</script>", "a\u2028b"]);
});

test("page: one file, nothing fetched, and the script draws with text nodes only", async () => {
  const page = await (await everyState({ page: reportPage })).lk.report("html");
  expect(page).toStartWith("<!doctype html>");
  expect(page).toContain('name="viewport"');
  expect(page).not.toMatch(/\ssrc=|<link|@import|url\(|fetch\(|XMLHttpRequest|import\(/);
  expect([...page.matchAll(/https?:\/\/[^\s"')]+/g)].map(m => m[0])).toEqual(["http://www.w3.org/2000/svg"]);   // a name, not a request
  const code = scripts(page)[1]!.body;
  expect(code).not.toMatch(/innerHTML|outerHTML|insertAdjacentHTML|document\.write|\beval\(|new Function/);
  expect(() => new Function(code)).not.toThrow();                      // it parses
});

test("page: light and dark from the system or a switch, laid out for a phone, and for print", async () => {
  const k = await everyState();
  const page = reportPage(view(await k.lk.state(), await k.records()));
  expect(page).toContain("@media (prefers-color-scheme:dark)");
  expect(page).toContain(":root[data-theme=dark]");
  expect(page).toMatch(/@media \(max-width:640px\)/);
  expect(page).toContain("@media print");
  expect(page).toContain("prefers-reduced-motion");
});

test("page: with no page port, a page is refused", async () => {
  const k = kit();
  await k.lk.newItem("ask", ["one"]);
  await expect(k.lk.report("html")).rejects.toThrow("report --html: no page renderer is wired here");
  expect((await runCommand(k.lk, ["report", "--html"])).code).toBe(1);
  expect(await k.lk.report("md")).toStartWith("# Outcomes");
});

// The page's script run, not only parsed: headless Chrome draws the page and the DOM it leaves is read back. Skipped
// where Chrome is not installed.
const CHROME = ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "/usr/bin/google-chrome", "/usr/bin/chromium"].find(p => existsSync(p));
test.skipIf(!CHROME)("page: the script runs in a browser and draws the outcome, the done-when lines and the numbers, with no error", async () => {
  const k = await everyState({ page: reportPage });
  const page = await k.lk.report("html");
  const dir = mkdtempSync(join(tmpdir(), "loopkit-page-")), file = join(dir, "report.html");
  writeFileSync(file, page);
  const r = Bun.spawnSync([CHROME!, "--headless", "--disable-gpu", "--no-first-run", "--enable-logging=stderr", "--v=0",
    `--user-data-dir=${join(dir, "profile")}`, "--dump-dom", `file://${file}`], { timeout: 60000 });
  rmSync(dir, { recursive: true, force: true });
  const dom = r.stdout.toString(), log = r.stderr.toString();
  expect(dom).toContain('<h1 class="ask">');
  expect(dom).toContain('id="done-when"');
  expect(dom).toContain('id="numbers"');
  expect(dom).toContain('id="needs-you"');
  expect(dom.match(/id="lk-line-d\d+"/g)?.length).toBe(JSON.parse(scripts(page)[0]!.body).lines.length);
  expect(log).not.toMatch(/Uncaught|TypeError|ReferenceError/);
}, 90000);

test("page: the status line's anchors are there, and a link into the page opens what it names", async () => {
  const k = kit({ page: reportPage });
  await k.lk.newItem("ask", ["one"]);
  const page = await k.lk.report("html");
  for (const id of ["needs-you", "numbers"]) expect(page).toContain(`id: "${id}"`);
  for (const id of ["done-when", "attention", "verification", "iterations"]) expect(page).toContain(`section("${id}"`);
  expect(page).toContain('addEventListener("hashchange", follow)');
  expect(JSON.parse(scripts(page)[0]!.body).words).toEqual(JSON.parse(JSON.stringify(VOCABULARY)));   // the labels' words
});
