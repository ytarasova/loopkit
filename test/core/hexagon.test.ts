import { expect, test } from "bun:test";
import { sh } from "../support/repo";

const files = (glob: string) => [...new Bun.Glob(glob).scanSync(".")];
// Static and dynamic specifiers, either quote: from "x", import 'x', import("x").
const imports = (text: string) => [...text.matchAll(/\b(?:from|import)\s*\(?\s*["']([^"']+)["']/g)].map(m => m[1]!);
test("hexagon: the import scan sees every specifier form", () =>
  expect(imports(`import a from "./a"; import './b'; const c = await import("../c"); export * from '../d';`))
    .toEqual(["./a", "./b", "../c", "../d"]));
test("core: no file names git, a code word or a process word, and none imports from outside the core", () => {
  const core = files("src/core/**/*.ts");
  expect(core.length).toBeGreaterThan(0);
  for (const f of core) {
    const text = sh(`cat ${f}`);
    expect(text).not.toMatch(/\bgit\b|\bcommit|\bbranch|pull request|\bPR\b|pytest|bun test|\btsc\b/i);
    expect(text).not.toMatch(/\bstages?\b|\btiers?\b|\bchain\b/i);
    for (const i of imports(text)) expect(i.startsWith("./")).toBe(true);
  }
});
test("adapters: none but proc-bun uses bun or node, and each imports only the core", () => {
  const adapters = files("src/adapters/*.ts").filter(f => !f.endsWith("proc-bun.ts"));
  expect(adapters.length).toBeGreaterThan(0);
  for (const f of adapters) {
    const text = sh(`cat ${f}`);
    expect(text).not.toMatch(/\bBun\.|\bprocess\./);
    for (const i of imports(text)) expect(i).toStartWith("../core/");
  }
});
