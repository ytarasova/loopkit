import type { On } from "claude-code";
import { expect, mock, test } from "claude-code/testing";
import { due, slotOf } from "./levels";

// The test kit runs no process: $.process.run answers `pwd` and the log's `sh` (its stdin kept), and says every git
// call is outside a git folder, so the mod's other hooks find no work item and do nothing.
const at = (h: number, m: number, s = 0) => new Date(2026, 11, 16, h, m, s).getTime();
const MIN = 60_000;
function world(on: On, { env = {}, store = {}, now = at(10, 2, 30) }: { env?: Record<string, string>; store?: Record<string, unknown>; now?: number } = {}) {
  const seen = { submitted: [] as string[], commands: [] as string[], log: [] as Record<string, unknown>[], drop: false, clock: mock.clock(on, { now }) as ReturnType<typeof mock.clock> };
  mock.env(on, env);
  mock.store(on, store);
  on("process.run", (_, e) => {
    const [cmd] = e.argv;
    if (cmd === "pwd") return { value: { exitCode: 0, stdout: "/w\n", stderr: "", isStdoutTruncated: false, isStderrTruncated: false } };
    if (cmd === "sh" && e.init?.stdin?.includes('"kind"')) seen.log.push(...e.init.stdin.split("\n").filter(Boolean).map(l => JSON.parse(l)));
    const git = cmd === "git";
    return { value: { exitCode: git ? 128 : 0, stdout: "", stderr: git ? "fatal: not a git repository" : "", isStdoutTruncated: false, isStderrTruncated: false } };
  });
  on("prompt.submit", (_, e) => {
    if (seen.drop) return { drop: "interrupted" } as never;
    seen.submitted.push(e.text);
    return { text: e.text };
  });
  // The loop never runs a command: a $.command.run of a loopkit skill would be recorded here.
  on("command.run", { command: /^loopkit:/ } as never, (_, e) => { seen.commands.push(e.command); return { text: "" }; });
  on("command.register", () => ({ value: { command: "loopkit" } }));
  on("session.id", () => ({ value: "s1" }));
  on("session.surfaces", () => ({ value: ["terminal"] as never }));
  on("session.usage", () => ({ value: { startedAt: 0, context: {}, rateLimits: [], cost: { usd: 0 } } as never }));
  on("state.get", () => ({ value: { value: undefined, version: 0 } as never }));
  on("state.set", () => ({ value: { isSet: true, version: 1 } }));
  on("prompt.compose", () => ({ sections: [] }));
  on("turn.complete", (_, e) => ({ text: e.answer }));
  on("session.start", (_, e) => ({ cwd: e.cwd }));
  on("ui.status", () => ({ value: undefined }));
  return seen;
}
const go = async (seen: { clock: { advance: (ms: number) => Promise<void>; settle: () => Promise<void> } }, ms: number) => { await seen.clock.advance(ms); await seen.clock.settle(); };
const sweep = (slot: string) => `Scheduled by the loopkit mod (L2 sweep, slot ${slot}): run the loopkit:orchestrate skill's sweep, as /loopkit:orchestrate sweep would.`;
const roll = (slot: string) => `Scheduled by the loopkit mod (L1 roll call, slot ${slot}): run the loopkit:supervise skill's roll call, as /loopkit:supervise roll call would.`;
const L2 = { LOOPKIT_LEVEL: "L2", LOOPKIT_SESSION: "orch", LOOPKIT_PARENT: "boss" };
const start = ($: { session: { start: (a: never) => Promise<unknown> } }) => $.session.start({ cwd: "/w" } as never);
const turn = { answer: "done", usage: { input_tokens: 1, output_tokens: 1, cache_read_input_tokens: 0, cache_creation_input_tokens: 0 } } as never;

test("levels: slotOf puts L2 at minutes 3,13,..., L1 at 7,17,..., and an L3 or L0 nowhere", () => {
  const d = (m: number) => new Date(2026, 11, 16, 9, m);
  expect(slotOf("L2", d(3))).toBe("2026-12-16 09:03");
  expect(slotOf("L2", d(53))).toBe("2026-12-16 09:53");
  expect(slotOf("L2", d(7))).toBeUndefined();
  expect(slotOf("L2", d(0))).toBeUndefined();
  expect(slotOf("L2", d(30))).toBeUndefined();
  expect(slotOf("L1", d(7))).toBe("2026-12-16 09:07");
  expect(slotOf("L1", d(57))).toBe("2026-12-16 09:57");
  expect(slotOf("L1", d(3))).toBeUndefined();
  for (const l of ["L3", "L0"] as const) for (const m of [0, 3, 7, 30]) expect(slotOf(l, d(m))).toBeUndefined();
});

test("levels: due when nothing was submitted, a main turn ended after the submit, or the submit is over an hour old", () => {
  expect(due(1000)).toBe(true);
  expect(due(1000, 500)).toBe(false);
  expect(due(1000, 500, 400)).toBe(false);
  expect(due(1000, 500, 600)).toBe(true);
  expect(due(500 + 60 * MIN, 500)).toBe(false);
  expect(due(501 + 60 * MIN, 500)).toBe(true);
});

test("levels: an L2 fires /loopkit:orchestrate sweep at :03, not at :00 or :30, once a slot; each fire is one log line", async ($, on) => {
  const seen = world(on, { env: L2, now: at(9, 58, 30) });
  await start($);
  await go(seen, MIN);    // 9:59
  await go(seen, MIN);    // 10:00
  expect(seen.submitted).toEqual([]);
  await go(seen, 3 * MIN);   // 10:01, 10:02, 10:03
  expect(seen.submitted).toEqual([sweep("2026-12-16 10:03")]);
  expect(seen.submitted[0]!.startsWith("/")).toBe(false);
  expect(seen.commands).toEqual([]);
  await go(seen, 27 * MIN);    // up to 10:30: later slots find the last fire not run, and :30 is no slot
  expect(seen.submitted).toHaveLength(1);
  const fire = seen.log.filter(l => l.kind === "fire");
  expect(fire).toEqual([expect.objectContaining({ kind: "fire", slot: "2026-12-16 10:03", session: "orch", level: "L2" })]);
  expect(seen.log[0]).toMatchObject({ kind: "level", level: "L2", session: "orch", parent: "boss" });
  for (const l of seen.log) { expect(typeof l.at).toBe("string"); expect(JSON.stringify(l)).not.toContain("sweep"); }
});

test("levels: a restart in the minute a slot already fired in does not submit again", async ($, on) => {
  const seen = world(on, { env: L2, store: { "slot:/w": "2026-12-16 10:03" }, now: at(10, 2, 30) });
  await start($);
  await go(seen, MIN);   // 10:03:30
  expect(seen.submitted).toEqual([]);
});

test("levels: an L1 fires /loopkit:supervise roll call at :07; an L3 and an L0 never", async ($, on) => {
  const seen = world(on, { env: { LOOPKIT_LEVEL: "L1", LOOPKIT_SESSION: "sup" }, now: at(10, 5, 30) });
  await start($);
  await go(seen, MIN);
  expect(seen.submitted).toEqual([]);   // :06
  await go(seen, MIN);        // :07
  expect(seen.submitted).toEqual([roll("2026-12-16 10:07")]);
});
for (const level of ["L3", "L0"]) {
  test(`levels: an ${level} never fires`, async ($, on) => {
    const seen = world(on, { env: { LOOPKIT_LEVEL: level, LOOPKIT_SESSION: "w" }, now: at(10, 0, 30) });
    await start($);
    await go(seen, 120 * MIN);
    expect(seen.submitted).toEqual([]);
    expect(seen.log).toEqual([expect.objectContaining({ kind: "level", level, session: "w" })]);
  });
}

test("levels: a restart in the same slot does not fire again; one in a later slot does", async ($, on) => {
  const seen = world(on, { env: L2, now: at(10, 2, 30) });
  await start($);
  await go(seen, MIN);    // 10:03:30 fires
  expect(seen.submitted).toHaveLength(1);
  await start($);                   // restart: a new session.start in the same minute
  await go(seen, MIN);    // 10:04:30
  expect(seen.submitted).toHaveLength(1);
  await go(seen, 9 * MIN);    // 10:13:30: the last fire has not run, so it is skipped
  expect(seen.submitted).toHaveLength(1);
  expect(seen.log.filter(l => l.kind === "skip")).toEqual([expect.objectContaining({ slot: "2026-12-16 10:13", why: "last fire has not run" })]);
  await $.turn.complete(turn);      // the main loop ran
  await start($);                   // restart with a ran mark after the submit
  await go(seen, 10 * MIN);    // 10:23:30
  expect(seen.submitted).toHaveLength(2);
});

test("levels: a busy session is skipped until a main turn ends, and after an hour regardless", async ($, on) => {
  const seen = world(on, { env: L2, now: at(10, 2, 30) });
  await start($);
  await go(seen, MIN);       // 10:03 fires
  await go(seen, 10 * MIN);  // 10:13 skips
  await go(seen, 10 * MIN);  // 10:23 skips
  expect(seen.submitted).toHaveLength(1);
  expect(seen.log.filter(l => l.kind === "skip")).toHaveLength(2);
  await $.turn.complete(turn);
  await go(seen, 10 * MIN);  // 10:33 fires
  expect(seen.submitted).toHaveLength(2);
  await go(seen, 70 * MIN);  // skips until the fire of 10:33 is over an hour old: 11:43
  expect(seen.submitted).toHaveLength(3);
});

test("levels: a refused submit releases the slot and logs a skip", async ($, on) => {
  const seen = world(on, { env: L2, now: at(10, 2, 30) });
  seen.drop = true;
  await start($);
  await go(seen, MIN);
  await seen.clock.settle();
  expect(seen.log.filter(l => l.kind === "skip")).toEqual([expect.objectContaining({ slot: "2026-12-16 10:03", why: "dropped" })]);
  seen.drop = false;
  await go(seen, 10 * MIN);   // 10:13: the dropped fire left nothing submitted, so this one goes
  expect(seen.submitted).toEqual([sweep("2026-12-16 10:13")]);
});

test("levels: /loopkit level L2 stores the level and a fresh load reads it; level shows it; off clears it", async ($, on) => {
  const store: Record<string, unknown> = {};
  const seen = world(on, { store, now: at(10, 2, 30) });
  const run = (args: string) => $.command.run({ command: "loopkit", args, presentation: { isFullscreen: false, columns: 80 }, origin: { kind: "composer" } } as never);
  expect((await run("level")).text).toContain("no level set");
  expect((await run("level L2 --session a --parent b")).text).toBe("level L2, session a, parent b, kept for this folder");
  expect((await run("level")).text).toBe("level L2, session a, parent b (from /loopkit level, kept for this folder)");
  await start($);                   // a fresh load of the session reads it and runs its loop
  await go(seen, MIN);
  expect(seen.submitted).toEqual([sweep("2026-12-16 10:03")]);
  expect(seen.log.filter(l => l.kind === "level").map(l => l.level)).toEqual(["L2", "L2"]);
  expect((await run("level off")).text).toBe("level cleared");
  expect((await run("level")).text).toContain("no level set");
});

test("levels: an invalid level or name is refused and nothing is stored; an invalid environment value is ignored and logged", async ($, on) => {
  const seen = world(on, { env: { LOOPKIT_LEVEL: "L9", LOOPKIT_SESSION: "x" } });
  const run = (args: string) => $.command.run({ command: "loopkit", args, presentation: { isFullscreen: false, columns: 80 }, origin: { kind: "composer" } } as never);
  expect((await run("level L2 --session a@b.com")).text).toContain("--session and --parent take a name");
  expect((await run("level L2")).text).toContain("--session and --parent take a name");
  expect((await run("level L7 --session a")).text).toContain("the level is L0, L1, L2 or L3");
  expect((await run("level")).text).toContain("no level set");
  await start($);
  await go(seen, 60 * MIN);
  expect(seen.submitted).toEqual([]);
  expect(seen.log.filter(l => l.kind === "refuse").length).toBeGreaterThan(3);
  expect(JSON.stringify(seen.log)).not.toContain("a@b.com");
});
