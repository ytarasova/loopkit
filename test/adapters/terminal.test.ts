import { expect, test } from "bun:test";
import { ansi, fileUrl, render, statusLine, width, type Line } from "../../src/adapters/terminal";
import type { StatusFacts, Screen } from "../../src/core/screen";
import * as W from "../../src/core/words";

const plain = (ls: Line[]) => ansi(ls, false);
const NOW = Date.parse("2026-12-01T12:00:00Z");
const view = (v: Partial<Screen>): Screen => ({ title: "", meta: [], counts: [], blocks: [], ...v });

test("terminal: each mark has its glyph; color only on a TTY, never an escape when off", () => {
  const v = view({ title: "Ask", blocks: [{ title: "Lines", rows: (["delivered", "not-yet", "findings", "stale", "unchecked", "needs-you", "not-used"] as const)
    .map((mark, i) => ({ mark, cols: [`d${i + 1}`], text: mark })) }] });
  const off = plain(render(v, { width: 80, now: NOW }));
  for (const g of ["✓ d1", "○ d2", "✗ d3", "⟳ d4", "? d5", "⚑ d6", "– d7"]) expect(off).toContain(g);
  expect(off).not.toContain("\x1b");
  const on = ansi(render(v, { width: 80, now: NOW }), true);
  expect(on).toContain("\x1b[32m✓");
  expect(on).toContain("\x1b[31m✗");
  expect(on).toContain("\x1b[1mLines");
  const ascii = plain(render(v, { width: 80, now: NOW, charset: "ascii" }));
  expect(ascii).toMatch(/^[\x00-\x7f]*$/);
  expect(ascii).toContain("x d3");
});

test("terminal: ids line up, long text wraps to the width under itself", () => {
  const text = "the owner starts a work item with an ask and done-when lines and approves it once";
  const out = plain(render(view({ blocks: [{ title: "Done when", rows: [{ mark: "delivered", cols: ["d1"], text }, { mark: "not-yet", cols: ["d10"], text: "short" }] }] }), { width: 40, now: NOW })).split("\n");
  for (const l of out) expect(width(l)).toBeLessThanOrEqual(40);
  expect(out[1]).toStartWith("  ✓ d1  the owner");
  expect(out.at(-1)).toBe("  ○ d10 short");
  const hang = out[1]!.indexOf("the owner");
  for (const l of out.slice(2, -1)) { expect(l.slice(0, hang).trim()).toBe(""); expect(l[hang]).not.toBe(" "); }
  expect(out.slice(1, -1).join(" ").replace(/\s+/g, " ")).toContain(text);
});

test("terminal: a tree block draws its guides from each row's depth", () => {
  const rows = [{ text: "d1", depth: 0 }, { text: "i1", depth: 1 }, { text: "j1", depth: 2 }, { text: "j2", depth: 2 }, { text: "i2", depth: 1 }];
  expect(plain(render(view({ blocks: [{ title: "T", tree: true, rows }] }), { width: 60, now: NOW })).split("\n").slice(1))
    .toEqual(["  d1", "  ├─ i1", "  │  ├─ j1", "  │  └─ j2", "  └─ i2"]);
});

const TITLE = "Task 11b: Colored, structured terminal output";
const S: StatusFacts = { delivered: 8, total: 10, needsYou: 1,
  focus: { id: "i-1", title: TITLE }, check: { status: "findings", at: new Date(NOW - 4 * 60000).toISOString() },
  etaMs: 100 * 60000, done: false };
const rows = (s: StatusFacts, w: number, page?: string) => ansi(statusLine(s, { width: w, now: NOW, ...(page && { page }) }), false).split("\n");

test("status line: two rows, the counts then the focus, in the vocabulary's words; cost and history are the report's", () => {
  expect(rows(S, 200)).toEqual([`↻ loopkit  ▰▰▰▰▱ ${W.done(8, 10)} · ${W.left(100 * 60000)} · ${W.NOT_VERIFIED} · ${W.needYou(1)}`, `  ${TITLE}`]);   // the title under the name
  expect(W.left(100 * 60000)).toBe("ETA ~1h40m");   // the owner, 2026-12-02: "~11h20m left -> ETA ~11h20m"
  expect(rows({ ...S, etaMs: undefined }, 200)[0]).not.toContain("ETA");   // unknown: left out, not "--"
  expect(rows({ ...S, check: { status: "clean", at: S.check!.at } }, 200)[0]).toContain(W.verified(W.ago(4 * 60000)));
  expect(rows({ ...S, check: { status: "running", at: new Date(NOW).toISOString() } }, 200)[0]).toContain(W.VERIFYING);
  expect(rows({ ...S, check: { status: "unchecked", at: new Date(NOW).toISOString() } }, 200)[0]).toContain(W.NOT_VERIFIED);
  expect(rows({ ...S, check: { status: "unchecked", at: new Date(NOW).toISOString() } }, 200)[0]).not.toContain("unchecked");   // the detail is the report's
  expect(rows({ ...S, needsYou: 0 }, 200)[0]).not.toContain(W.needYou(0));   // at zero, left out
  expect(rows({ ...S, needsYou: 2 }, 200)[0]).toContain(W.needYou(2));
  const all = rows(S, 200).join("\n");
  for (const gone of ["$", "no progress", "rework"]) expect(all).not.toContain(gone);
  expect(rows({ ...S, focus: undefined }, 200)).toHaveLength(1);
});

test("status line: the page counts follow what needs you, each only when not zero", () => {
  const first = (pages?: StatusFacts["pages"]) => rows({ ...S, ...(pages && { pages }) }, 300)[0]!;
  expect(first({ outOfDate: 2, decisions: 3, handedOff: 1 })).toEndWith(`${W.needYou(1)} · 2 pages out of date · 3 decisions wait on the owner · 1 finished not cleaned`);
  expect(first({ outOfDate: 0, decisions: 0, handedOff: 0 })).toBe(first());
  expect(first({ outOfDate: 0, decisions: 4, handedOff: 0 })).toEndWith(`${W.needYou(1)} · 4 decisions wait on the owner`);
  expect(first()).not.toMatch(/out of date|wait on the owner|not cleaned/);
});

test("status line: narrowing drops the verification, then the time left, then the bar; what needs the owner stays; never wider than asked", () => {
  expect(rows(S, 54)[0]).toBe(`↻ loopkit  ▰▰▰▰▱ ${W.done(8, 10)} · ${W.left(100 * 60000)} · ${W.needYou(1)}`);
  expect(rows(S, 45)[0]).toBe(`↻ loopkit  ▰▰▰▰▱ ${W.done(8, 10)} · ${W.needYou(1)}`);
  expect(rows(S, 38)[0]).toBe(`↻ loopkit  ${W.done(8, 10)} · ${W.needYou(1)}`);
  for (let w = 200; w >= 12; w--) for (const r of rows(S, w)) expect(width(r)).toBeLessThanOrEqual(w);
  expect(rows(S, 30)[1]).toBe("  Task 11b: Colored, structur…");   // the focus row is cut only past the width
  expect(rows(S, 160)[1]).toBe(`  ${TITLE}`);
  const colored = ansi(statusLine(S, { width: 200, now: NOW }), true);
  expect(colored).toContain(`\x1b[31m${W.NOT_VERIFIED}`);
  expect(colored).toContain(`\x1b[33m${W.needYou(1)}`);
  expect(ansi(statusLine(S, { width: 200, now: NOW, charset: "ascii" }), false)).toMatch(/^[\x00-\x7f]*$/);
});

test("status line: each part's words, and only them, link into the report page; a link changes no width", () => {
  const page = "file:///repo/.git/loopkit/report.html";
  const line = statusLine(S, { width: 200, now: NOW, page });
  const href = (text: string) => line.flat().find(s => s.text.includes(text))?.href;
  expect(href(W.done(8, 10))).toBe(`${page}#done-when`);
  expect(href(W.left(100 * 60000))).toBe(`${page}#numbers`);
  expect(href(W.NOT_VERIFIED)).toBe(`${page}#attention`);
  expect(href(W.needYou(1))).toBe(`${page}#needs-you`);
  expect(href(TITLE)).toBeUndefined();                     // the focus row is plain text
  const linked = line.flat().filter(s => s.href).map(s => s.text);
  expect(linked).toEqual([W.done(8, 10), W.left(100 * 60000), W.NOT_VERIFIED, W.needYou(1)]);   // no bar, separator or space
  expect(line[0]!.slice(0, 3).map(s => s.text)).toEqual([W.BRAND.mark, " ", W.BRAND.name]);   // "↻ loopkit": the mark, its own space
  expect(width(W.BRAND.mark)).toBe(1);
  expect(rows(S, 200, page)).toEqual(rows(S, 200));
  expect(fileUrl("/a b/[x]#?/report.html")).toBe("file:///a%20b/%5Bx%5D%23%3F/report.html");
  expect(fileUrl(`/${"x".repeat(2100)}`)).toBeUndefined();
});

test("terminal: no control character in record text reaches the screen, color on or off", () => {
  const bad = "evil\x1b[2J\x1b]0;owned\x07title\x9b31m\ttab";
  const v = view({ title: bad, meta: [{ text: bad }], counts: [{ mark: "findings", text: bad }],
    blocks: [{ title: bad, rows: [{ mark: "findings", cols: [bad], text: bad, note: bad }] }, { title: "T", tree: true, rows: [{ text: bad }, { text: bad, depth: 1 }] }] });
  const s = { ...S, focus: { id: "i-1", title: bad } };
  for (const color of [false, true]) {
    const out = [ansi(render(v, { width: 60, now: NOW }), color), ansi(render({ ...v, status: s }, { width: 200, now: NOW }), color),
      ansi(statusLine(s, { width: 200, now: NOW }), color)].join("\n");
    const left = color ? out.replace(/\x1b\[[0-9;]*m/g, "") : out;   // only our own SGR codes, when coloring
    expect(left).not.toMatch(/[\x00-\x09\x0b-\x1f\x7f-\x9f]/);
    expect(left).toContain("evil[2J]0;ownedtitle31m tab");
  }
});

test("terminal: with a page, each segment of a path links to its own prefix's anchor; the layout is the same; OSC 8 only with color", () => {
  const page = "file:///repo/.git/loopkit/report.html";
  const v = view({ blocks: [{ title: "Parts", rows: [{ mark: "info", cols: ["1.12.e20.k1"], text: "a decision" }, { mark: "info", cols: ["Time"], text: "4.2 hours" }] }] });
  const lines = render(v, { width: 80, now: NOW, page });
  const spans = lines.flat().filter(s => s.href);
  expect(spans.map(s => [s.text, s.href])).toEqual([["1", `${page}#1`], ["12", `${page}#1.12`], ["e20", `${page}#1.12.e20`], ["k1", `${page}#1.12.e20.k1`]]);
  expect(plain(lines)).toBe(plain(render(v, { width: 80, now: NOW })));   // a link changes no width
  expect(ansi(lines, true)).toContain(`\x1b]8;;${page}#1.12\x1b\\12\x1b]8;;\x1b\\`);
  expect(ansi(lines, false)).not.toContain("\x1b");
});
