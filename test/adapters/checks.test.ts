import { expect, test } from "bun:test";
import { readers, toolConnectors } from "../../src/adapters/checks";
import { bunProc } from "../../src/adapters/proc-bun";
import type { Proc } from "../../src/core/ports";

test("check: zero tests collected is unchecked", () => {                                      // P2
  const run = (stdout: string, code = 0) => readers["bun-test"]({ code, stdout, stderr: "", timedOut: false });
  expect(run(" 0 pass\n 0 fail\n").status).toBe("unchecked");
  expect(run("No tests found!", 1).status).toBe("unchecked");
  expect(run(" 3 pass\n 0 fail\n").status).toBe("clean");
  expect(run("(fail) adds two numbers\n 2 pass\n 1 fail\n", 1)).toEqual({ status: "findings", findings: ["(fail) adds two numbers"] });
});
test("bun-test: the report is read from stderr too, and a failed run with no (fail) line is unchecked", () => {
  expect(readers["bun-test"]({ code: 1, stdout: "", stderr: "(fail) x [1.2ms]\n 0 pass\n 1 fail\n", timedOut: false }))
    .toEqual({ status: "findings", findings: ["(fail) x [1.2ms]"] });
  const crashed = readers["bun-test"]({ code: 1, stdout: "", stderr: "error: Cannot find module './gone'\n", timedOut: false });
  expect(crashed.status).toBe("unchecked");
  expect(crashed.findings.join("\n")).toContain("Cannot find module");
});
test("bun-test: the tool connector is healthy where bun runs and says why where it does not", async () => {
  const [c] = toolConnectors(bunProc(process.cwd()));
  expect(c).toMatchObject({ name: "bun-test", kind: "tool" });
  expect(await c!.check()).toMatchObject({ ok: true, version: Bun.version });
  const missing: Proc = { run: async () => ({ code: 127, stdout: "", stderr: "bun: not found", timedOut: false }) };
  expect(await toolConnectors(missing)[0]!.check()).toEqual({ ok: false, detail: "bun is not installed: bun: not found" });
});
