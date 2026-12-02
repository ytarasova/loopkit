import { expect, test } from "bun:test";
import { ansi, render, statusLine, width, type Line } from "../../src/adapters/terminal";
import type { StatusFacts, Screen } from "../../src/core/screen";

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

const S: StatusFacts = { delivered: 8, total: 10, needsYou: 1, findings: 2, costUsd: 16.62, costPerHour: 3.1, linesPerHour: 0.4,
  focus: { id: "i-1", title: "Task 11b: Colored, structured terminal output" }, check: { status: "clean", at: new Date(NOW - 4 * 60000).toISOString() },
  etaMs: 100 * 60000, progressAt: new Date(NOW - 10 * 60000).toISOString(), done: false, rework: { rounds: 0, repeating: false } };
const line = (s: StatusFacts, w: number) => ansi([statusLine(s, { width: w, now: NOW })], false);

test("status line: every part when it fits; at zero a count is left out; unknown is --", () => {
  expect(line(S, 200)).toBe("◆ loopkit · needs you 1 · ▰▰▰▰▱ 8/10 · 2 findings · ~1h40m · check ✓ 4m ago · ▸ Task 11b: Colored, stru… · $16.62 ($3.10/h) · 0.4 lines/h");
  const quiet = line({ ...S, needsYou: 0, findings: 0, check: undefined, etaMs: undefined }, 200);
  expect(quiet).not.toContain("needs you");
  expect(quiet).not.toContain("finding");
  expect(quiet).toContain("eta --");
  expect(quiet).toContain("check --");
  const idle = { ...S, progressAt: new Date(NOW - 52 * 60000).toISOString() };
  expect(line(idle, 200)).toContain("stuck 52m");   // from the time drawn: the same facts an hour on say so
  expect(line(idle, 200)).not.toContain("~1h40m");
  expect(line(S, 200)).not.toContain("stuck");
  expect(ansi([statusLine(S, { width: 200, now: NOW + 3600000 })], false)).toContain("stuck 1h10m");
  expect(line({ ...idle, done: true }, 200)).not.toContain("stuck");
});

test("status line: narrowing drops whole parts, pace first and what needs the owner last; never wider than asked", () => {
  const order = ["lines/h", "$16.62", "Task 11b", "check", "~1h40m", "2 findings", "▰", "8/10", "◆ loopkit", "needs you"];
  let gone = 0;
  for (let w = 200; w >= 8; w--) {
    const l = line(S, w);
    expect(width(l)).toBeLessThanOrEqual(w);
    const missing = order.filter(p => !l.includes(p)).length;
    expect(order.slice(0, missing).every(p => !l.includes(p))).toBe(true);   // the missing ones are a prefix of the order
    gone = Math.max(gone, missing);
  }
  expect(gone).toBeGreaterThanOrEqual(8);
  expect(line(S, 120)).toContain("◆ loopkit");
  expect(line(S, 24)).toBe("◆ loopkit · needs you 1");   // the name stays until the narrowest
  expect(line(S, 120)).not.toContain("$16.62");
  expect(line(S, 12)).toBe("needs you 1");
  const colored = ansi([statusLine(S, { width: 200, now: NOW })], true);
  expect(colored).toContain("\x1b[31m2 findings");
  expect(ansi([statusLine(S, { width: 200, now: NOW, charset: "ascii" })], false)).toMatch(/^[\x00-\x7f]*$/);
});

test("terminal: no control character in record text reaches the screen, color on or off", () => {
  const bad = "evil\x1b[2J\x1b]0;owned\x07title\x9b31m\ttab";
  const v = view({ title: bad, meta: [{ text: bad }], counts: [{ mark: "findings", text: bad }],
    blocks: [{ title: bad, rows: [{ mark: "findings", cols: [bad], text: bad, note: bad }] }, { title: "T", tree: true, rows: [{ text: bad }, { text: bad, depth: 1 }] }] });
  const s = { ...S, focus: { id: "i-1", title: bad } };
  for (const color of [false, true]) {
    const out = [ansi(render(v, { width: 60, now: NOW }), color), ansi(render({ ...v, status: s }, { width: 200, now: NOW }), color),
      ansi([statusLine(s, { width: 200, now: NOW })], color)].join("\n");
    const left = color ? out.replace(/\x1b\[[0-9;]*m/g, "") : out;   // only our own SGR codes, when coloring
    expect(left).not.toMatch(/[\x00-\x09\x0b-\x1f\x7f-\x9f]/);
    expect(left).toContain("evil[2J]0;ownedtitle31m tab");
  }
});
