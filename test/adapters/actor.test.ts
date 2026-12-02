import { expect, test } from "bun:test";
import { actorFrom, CI_MARKERS, CI_PROBE, ciIn, interactiveFrom } from "../../src/adapters/actor";

test("CI probe: on the real shell, any one marker set, the last among them included, reads as CI; none set does not", () => {   // Task 19b
  const probe = (env: Record<string, string>) => {
    const r = Bun.spawnSync(CI_PROBE, { env: { PATH: process.env.PATH ?? "/usr/bin:/bin", ...env } });
    return ciIn({ code: r.exitCode, stdout: r.stdout.toString() });
  };
  expect(probe({})).toBe(false);
  for (const k of [CI_MARKERS[0]!, "GITHUB_ACTIONS", CI_MARKERS.at(-1)!]) expect([k, probe({ [k]: "true" })]).toEqual([k, true]);
  expect(ciIn({ code: 127, stdout: "" })).toBe(true);   // the probe could not run: CI, for want of knowing
});

test("interactive: a person drives loopkit only at a terminal, with no CI marker set, and never through tick", () => {   // Task 19b
  expect(interactiveFrom({}, true, "fire")).toBe(true);
  expect(interactiveFrom({}, false, "fire")).toBe(false);
  expect(interactiveFrom({}, true, "tick")).toBe(false);
  expect(interactiveFrom({ CLAUDECODE: "1" }, true, "check")).toBe(false);   // an agent's shell with a terminal (review nit)
  expect(interactiveFrom({ LOOPKIT_ACTOR: "agent" }, true, "check")).toBe(false);
  for (const k of CI_MARKERS) expect(interactiveFrom({ [k]: "1" }, true, "check")).toBe(false);
  expect(interactiveFrom({ CI: "" }, true, "check")).toBe(true);   // set but empty marks nothing
  expect(CI_MARKERS).toEqual(expect.arrayContaining(["CI", "GITHUB_ACTIONS"]));
});

test("actor: an agent's shell is never a person", () => {                                   // P15
  expect(actorFrom({ CLAUDECODE: "1" }, true, "fixture").kind).toBe("agent");
  expect(actorFrom({ LOOPKIT_ACTOR: "agent" }, true, "fixture").kind).toBe("agent");
  expect(actorFrom({}, false, "fixture").kind).toBe("agent");
  expect(actorFrom({ CLAUDECODE: "1", LOOPKIT_ACTOR: "person" }, true, "fixture").kind).toBe("agent");
  expect(actorFrom({}, true, "fixture")).toEqual({ kind: "person", name: "fixture" });
});
