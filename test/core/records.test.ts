import { expect, test } from "bun:test";
import { isRecord, newId, type LkRecord } from "../../src/core/records";
import { sh } from "../support/repo";

const by = { kind: "agent", name: "a" } as const;
const base = { id: "x-1", at: "2026-12-01T00:00:00Z", by, links: [] };
const each: LkRecord[] = [
  { ...base, kind: "outcome", item: "i", ask: "a", lines: [], approved: false },
  { ...base, kind: "iteration", item: "i", title: "t", parents: [] },
  { ...base, kind: "close", iteration: "x", as: "done" },
  { ...base, kind: "evidence", iteration: "x", what: "file", address: "a.md", hash: "h" },
  { ...base, kind: "judgement", iteration: "x", judge: { kind: "model", name: "review" }, status: "clean", findings: [], evidence: [], lines: [], extras: [], ms: 1 },
  { ...base, kind: "decision", about: "x", what: "y" },
  { ...base, kind: "usage", item: "i", tokens: 1, costUsd: 0 },
];
test("records: isRecord accepts each kind and rejects a missing id, by, links or an unknown kind", () => {
  for (const r of each) expect(isRecord(r)).toBe(true);
  for (const k of ["id", "by", "links"]) { const r: any = { ...each[0] }; delete r[k]; expect(isRecord(r)).toBe(false); }
  expect(isRecord({ ...each[0], kind: "proof" })).toBe(false);
  const usage = each.at(-1)!;
  expect(isRecord({ ...usage, corrects: "u-1", why: "wrong", baselineUsd: 1 })).toBe(true);   // a field no code reads is kept
  for (const wrong of [{ costUsd: "1" }, { costUsd: undefined }, { tokens: null }, { corrects: 1 }, { why: {} }]) expect(isRecord({ ...usage, ...wrong })).toBe(false);
});
test("records: newId is unique for the same instant and different n, and ends in two random base36 characters", () => {
  const now = new Date(0);
  expect(newId("judgement", now, 1)).not.toBe(newId("judgement", now, 2));
  expect(newId("judgement", now, 1)).toMatch(/^j-0-1-[0-9a-z]{2}$/);
  const many = new Set(Array.from({ length: 200 }, () => newId("judgement", now, 1)));
  expect(many.size).toBeGreaterThan(1);   // two writers at the same instant and n still differ, almost always
});
test("repo: no Python file is tracked", () => expect(sh("git ls-files '*.py'")).toBe(""));
const DELETED = "python3|\\.py([^a-zA-Z0-9_]|$)|PYTHONDONTWRITEBYTECODE|check-pr|check-goal|new-goal|land-stack|\\.claude/loopkit\\.json";
test("repo: the deleted-script pattern bites on macOS grep too", () => {
  for (const s of ["scripts/config.py", "run x.py now", "python3 a", "check-pr", "x.py"])
    expect(sh(`echo '${s}' | grep -E '${DELETED}' || true`)).not.toBe("");
  expect(sh(`echo 'a.pyramid' | grep -E '${DELETED}' || true`)).toBe("");
});
test("repo: no skill, README or workflow line names a deleted script or runs Python", () =>
  expect(sh(`git grep -n -E '${DELETED}' -- skills README.md .github || true`)).toBe(""));
test("package: bin names loopkit and build:cli compiles the CLI", () => {
  const pkg = JSON.parse(sh("cat package.json"));
  expect(pkg.bin.loopkit).toBe("src/cli.ts");
  expect(pkg.scripts["build:cli"]).toContain("--compile");
});
