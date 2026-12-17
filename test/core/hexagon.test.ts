import { expect, test } from "bun:test";
import { dirname, join } from "node:path";
import { sh } from "../support/repo";

const files = (glob: string) => [...new Bun.Glob(glob).scanSync(".")];
// Static and dynamic specifiers, either quote: from "x", import 'x', import("x").
const imports = (text: string) => [...text.matchAll(/\b(?:from|import)\s*\(?\s*["']([^"']+)["']/g)].map(m => m[1]!);
test("hexagon: the import scan sees every specifier form", () =>
  expect(imports(`import a from "./a"; import './b'; const c = await import("../c"); export * from '../d';`))
    .toEqual(["./a", "./b", "../c", "../d"]));
test("core: no file names git, a code word, a process word or a technology, and none imports from outside the core", () => {
  const core = files("src/core/**/*.ts");
  expect(core.length).toBeGreaterThan(0);
  for (const f of core) {
    const text = sh(`cat ${f}`);
    expect(text).not.toMatch(/\bgit\b|\bcommit|\bbranch|pull request|\bPR\b|pytest|bun test|\btsc\b/i);
    expect(text).not.toMatch(/\bstages?\b|\btiers?\b|\bchain\b/i);
    // Tech-neutral: no runtime, vendor, tool or storage technology.
    expect(text).not.toMatch(/\b(bun|node|deno|claude|anthropic|codex|openai|cursor|github|gh|git-ai|gitai|sqlite|junit|pytest|jest|vitest)\b/i);
    // Relative, and still inside src/core once resolved (src/core/modules/ imports "../records").
    for (const i of imports(text)) expect(i.startsWith(".") && join(dirname(f), i).startsWith("src/core/")).toBe(true);
  }
});
test("core: no file names a branch, a merge-base or the default ref; the adapter owns what the base is (Task 17a)", () => {
  const named = (t: string) => /\bbranch|merge[- ]?base|\borigin\b/i.test(t) || /\bHEAD\b/.test(t);
  for (const w of ["a branch", "merge-base", "mergebase", "merge base", "origin/main", "HEAD"]) expect(named(w)).toBe(true);   // the scan sees each form
  for (const f of files("src/core/**/*.ts")) expect([f, named(sh(`cat ${f}`))]).toEqual([f, false]);
});
// heavy.ts is the other process-bound one: it runs a command under a machine-wide lock (signals, child, folders).
test("adapters: none but proc-bun and heavy uses bun or node, and each imports only the core", () => {
  const adapters = files("src/adapters/*.ts").filter(f => !/\/(proc-bun|heavy)\.ts$/.test(f));
  expect(adapters.length).toBeGreaterThan(0);
  for (const f of adapters) {
    const text = sh(`cat ${f}`);
    expect(text).not.toMatch(/\bBun\.|\bprocess\./);
    for (const i of imports(text)) expect(i).toStartWith("../core/");
  }
});
