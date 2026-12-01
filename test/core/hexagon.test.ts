import { expect, test } from "bun:test";
import { sh } from "../support/repo";

const files = (glob: string) => [...new Bun.Glob(glob).scanSync(".")];
const imports = (text: string) => [...text.matchAll(/(?:from|import)\s+"([^"]+)"/g)].map(m => m[1]!);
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
test("adapters: none but proc-bun imports bun or node, and each imports only the core", () => {
  const adapters = files("src/adapters/*.ts").filter(f => !f.endsWith("proc-bun.ts"));
  expect(adapters.length).toBeGreaterThan(0);
  for (const f of adapters) for (const i of imports(sh(`cat ${f}`)))
    expect(i).toStartWith("../core/");
});
