import { expect, test } from "bun:test";
import { readers, toolConnectors } from "../../src/adapters/checks";
import { bunProc } from "../../src/adapters/proc-bun";
import { parseConfig } from "../../src/core/judge";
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
    .toEqual({ status: "findings", findings: ["(fail) x"] });
  const crashed = readers["bun-test"]({ code: 1, stdout: "", stderr: "error: Cannot find module './gone'\n", timedOut: false });
  expect(crashed.status).toBe("unchecked");
  expect(crashed.findings.join("\n")).toContain("Cannot find module");
});
test("bun-test: two runs differing only in timing read as the same findings", () => {
  const run = (t: string) => readers["bun-test"]({ code: 1, stdout: "", stderr: `(fail) adds two numbers [${t}]\n 0 pass\n 1 fail\n`, timedOut: false });
  expect(run("0.19ms")).toEqual(run("1.20s"));
  expect(run("0.19ms").findings).toEqual(["(fail) adds two numbers"]);
});
test("bun-test: clean needs a positive pass count; skip or todo alone is unchecked", () => {
  const run = (stdout: string) => readers["bun-test"]({ code: 0, stdout, stderr: "", timedOut: false }).status;
  expect(run("")).toBe("unchecked");
  expect(run("all good\n")).toBe("unchecked");
  expect(run(" 0 pass\n 2 skip\n 1 todo\n 0 fail\n")).toBe("unchecked");
  expect(run(" 3 pass\n 1 skip\n 0 fail\n")).toBe("clean");
});
test("bun-test: the tool connector is healthy where bun runs and says why where it does not", async () => {
  const [c] = toolConnectors(bunProc(process.cwd()));
  expect(c).toMatchObject({ name: "bun-test", kind: "tool" });
  expect(await c!.check()).toMatchObject({ ok: true, version: Bun.version });
  const missing: Proc = { run: async () => ({ code: 127, stdout: "", stderr: "bun: not found", timedOut: false }) };
  expect(await toolConnectors(missing)[0]!.check()).toEqual({ ok: false, detail: "bun is not installed: bun: not found" });
});
test("loopkit's own blueprint: one bun-test row over the engine's paths, five minutes at most", async () => {
  const c = parseConfig(await Bun.file(".loopkit/blueprint.json").text());
  expect(c.unreadable).toBeUndefined();
  expect(c.checks).toEqual([{ name: "engine-tests", tool: "bun-test", run: ["bun", "test"], when: ["src/**", "test/**", "mod/**", "package.json"], timeoutMs: 300000 }]);
  expect(Object.keys(readers)).toContain(c.checks[0]!.tool);
});
test("readers: exit-code is clean on 0, else a finding with the code and the last lines", () => {
  const read = (code: number, stdout = "") => readers["exit-code"]({ code, stdout, stderr: "", timedOut: false });
  expect(read(0, "anything")).toEqual({ status: "clean", findings: [] });
  expect(read(3, "a\nb\n")).toEqual({ status: "findings", findings: ["exited 3", "a", "b"] });
});
test("readers: result-json reads the Result a program prints; anything else is unchecked", () => {
  const read = (stdout: string) => readers["result-json"]({ code: 0, stdout, stderr: "", timedOut: false });
  expect(read(JSON.stringify({ status: "findings", findings: ["plain", { text: "weighed", severity: "nit" }] })))
    .toEqual({ status: "findings", findings: ["plain", { text: "weighed", severity: "nit" }] });
  expect(read(JSON.stringify({ status: "unchecked", findings: [] }))).toEqual({ status: "unchecked", findings: [] });
  for (const bad of ["ok", "null", JSON.stringify({ status: "great", findings: [] }), JSON.stringify({ status: "findings", findings: [{ text: 1 }] }),
    JSON.stringify({ status: "findings", findings: [{ text: "x", extra: "y" }] }),
    JSON.stringify({ status: "findings", findings: [{ text: "x", severity: "huge" }] }),
    JSON.stringify({ status: "findings", findings: [{ text: "x", to: "everyone" }] }),
    JSON.stringify({ status: "findings", findings: [] }), JSON.stringify({ status: "clean", findings: ["but this"] })])
    expect(read(bad)).toMatchObject({ status: "unchecked", findings: [expect.stringContaining("did not print a Result")] });
});
