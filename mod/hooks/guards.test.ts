import type { On } from "claude-code";
import { expect, mock, test } from "claude-code/testing";
import { shellWrites, trackerWrite } from "./guards";

// The kit runs no process: $.process.run answers the guards' git probe (/repo is a working tree, nothing else is) and the
// log's `sh` (its stdin kept), and every other call is outside a git folder.
const OK = { exitCode: 0, stdout: "", stderr: "", isStdoutTruncated: false, isStderrTruncated: false };
function world(on: On, { env = {}, model = "claude-sonnet-5-5", agents = [] as unknown[] }: { env?: Record<string, string>; model?: string; agents?: unknown[] } = {}) {
  const seen = { log: [] as Record<string, unknown>[], ran: [] as string[] };
  mock.env(on, env);
  mock.store(on, {});
  on("process.run", (_, e) => {
    const [cmd, flag, script] = e.argv;
    if (cmd === "pwd") return { value: { ...OK, stdout: "/repo\n" } };
    if (cmd === "sh" && flag === "-c" && script?.includes("rev-parse") && e.argv[3] === "sh") {   // the guards' probe (the log's script has no $0)
      const dir = e.argv[4] ?? "";
      return { value: dir.startsWith("/repo") ? { ...OK, stdout: "/repo\n/repo/.git\n" } : { ...OK, exitCode: 128 } };
    }
    if (cmd === "sh" && e.init?.stdin?.includes('"kind"')) seen.log.push(...e.init.stdin.split("\n").filter(Boolean).map(l => JSON.parse(l)));
    return { value: OK };
  });
  // What the tool would do: recorded, so a refusal shows as a call that never got here.
  on("tool.call", (_, e) => { seen.ran.push(e.tool); return { result: "ran", text: "ran" } as never; });
  on("session.model", () => ({ value: model }));
  on("agent.list", () => ({ value: agents as never }));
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
const L = (level: string) => ({ LOOPKIT_LEVEL: level, LOOPKIT_SESSION: "orch" });
type Call = (a: Record<string, unknown>) => Promise<{ deny?: string; text?: string; isError?: boolean }>;
// A tool.call hook's { deny } comes back as `deny`; a classic.PreToolUse hook's, as an errored result whose text is the
// reason. Both read as `deny` here.
const call = ($: unknown) => async (a: Record<string, unknown>) => {
  const r = await (($ as { tool: { call: Call } }).tool.call)(a);
  return { deny: r.deny ?? (r.isError ? r.text : undefined) };
};
const OWNER = `"can we make sure we don't use opus models for actual buildin"`;

for (const level of ["L2", "L3"]) {
  test(`guards: a ${level} main thread's Edit of src/x.ts is refused, quoting the owner; plans, loopkit and page files pass`, async ($, on) => {
    const seen = world(on, { env: L(level) });
    const t = call($);
    for (const tool of ["Edit", "Write", "MultiEdit"]) {
      const r = await t({ tool, file_path: "/repo/src/x.ts" });
      expect(r.deny).toContain(`this ${level} session's main thread writes no code`);
      expect(r.deny).toContain(OWNER);
      expect(r.deny).toContain('"that should be part of loopkit"');
    }
    expect((await t({ tool: "NotebookEdit", notebook_path: "/repo/n.ipynb" })).deny).toContain("writes no code");
    expect(seen.ran).toEqual([]);
    for (const file_path of ["/repo/docs/superpowers/plans/x-progress.md", "/repo/.claude/loopkit/n.md", "/repo/.git/loopkit/pages/p.md", "/scratch/x.ts"])
      expect((await t({ tool: "Edit", file_path })).deny).toBeUndefined();
    expect(seen.ran).toHaveLength(4);
    // one refuse line each: the tool and a path, no text
    const refused = seen.log.filter(l => l.kind === "refuse");
    expect(refused).toHaveLength(4);
    expect(refused[0]).toMatchObject({ kind: "refuse", tool: "Edit", path: "/repo/src/x.ts", session: "orch", level });
    expect(typeof refused[0]!.at).toBe("string");
  });

  test(`guards: a ${level}'s subagent may Edit src/x.ts`, async ($, on) => {
    const seen = world(on, { env: L(level) });
    expect((await call($)({ tool: "Edit", file_path: "/repo/src/x.ts", agentId: "a1" })).deny).toBeUndefined();
    expect(seen.ran).toEqual(["Edit"]);
    expect(seen.log.filter(l => l.kind === "refuse")).toEqual([]);
  });
}

test("guards: LOOPKIT_PAGES names the pages folder; L1 and L0 main threads are not code-guarded; no level, nothing is refused", async ($, on) => {
  world(on, { env: { ...L("L2"), LOOPKIT_PAGES: "/repo/out/pages" } });
  expect((await call($)({ tool: "Write", file_path: "/repo/out/pages/p.md" })).deny).toBeUndefined();
  expect((await call($)({ tool: "Write", file_path: "/repo/.git/loopkit/pages/p.md" })).deny).toContain("writes no code");
});
test("guards: an L1 and an L0 may Edit code", async ($, on) => {
  world(on, { env: L("L1") });
  expect((await call($)({ tool: "Edit", file_path: "/repo/src/x.ts" })).deny).toBeUndefined();
});
test("guards: a session with no level is untouched by every guard", async ($, on) => {
  const seen = world(on, { model: "claude-opus-5-5" });
  const t = call($);
  expect((await t({ tool: "Edit", file_path: "/repo/src/x.ts" })).deny).toBeUndefined();
  expect((await t({ tool: "Agent", model: "opus", prompt: "build it" })).deny).toBeUndefined();
  expect((await t({ tool: "mcp__linear__create_issue", title: "t" })).deny).toBeUndefined();
  expect((await t({ tool: "Bash", command: "echo x > f" })).deny).toBeUndefined();
  expect(seen.ran).toHaveLength(4);
  expect(seen.log).toEqual([]);
});

test("guards: Agent on opus or fable with a build prompt is refused; sonnet, haiku, review and design dispatches pass", async ($, on) => {
  const seen = world(on, { env: L("L2") });
  const t = call($);
  const r = await t({ tool: "Agent", model: "opus", prompt: "Build step 3: add guards.ts", description: "d" });
  expect(r.deny).toContain(OWNER);
  expect(r.deny).toContain('model: "sonnet"');
  expect((await t({ tool: "Agent", model: "fable", prompt: "implement the thing" })).deny).toContain("opus or fable");
  expect((await t({ tool: "Agent", model: "sonnet", prompt: "Build step 3" })).deny).toBeUndefined();
  expect((await t({ tool: "Agent", model: "haiku", prompt: "rename files" })).deny).toBeUndefined();
  expect((await t({ tool: "Agent", model: "opus", prompt: "Review PR #53 for correctness" })).deny).toBeUndefined();
  expect((await t({ tool: "Agent", model: "opus", prompt: "x".repeat(450) + " review" })).deny).toContain("opus or fable");   // past 400 characters
  expect((await t({ tool: "Agent", model: "opus", subagent_type: "Explore", prompt: "find the callers" })).deny).toBeUndefined();
  expect((await t({ tool: "Agent", model: "opus", subagent_type: "Plan", prompt: "lay out the steps" })).deny).toBeUndefined();
  expect(seen.log.filter(l => l.kind === "refuse").map(l => l.tool)).toEqual(["Agent", "Agent", "Agent"]);
  expect(JSON.stringify(seen.log)).not.toContain("guards.ts");
});
test("guards: Agent with no model follows the session's model", async ($, on) => {
  world(on, { env: L("L3"), model: "claude-opus-5-5" });
  expect((await call($)({ tool: "Agent", prompt: "Build step 3" })).deny).toContain("opus or fable");
});
test("guards: Agent with no model on a sonnet session passes", async ($, on) => {
  world(on, { env: L("L3"), model: "claude-sonnet-5-5" });
  expect((await call($)({ tool: "Agent", prompt: "Build step 3" })).deny).toBeUndefined();
});

test("guards: a Linear write is refused at L1 to L3 with the hand-off; a read and an L0 write pass", async ($, on) => {
  const seen = world(on, { env: L("L2") });
  const t = call($);
  const r = await t({ tool: "mcp__linear__create_issue", title: "t" });
  expect(r.deny).toContain('"tell chief-of-agents to coordinate with you on linear changes!"');
  expect(r.deny).toContain('ade send chief-of-staff "linear: <what, which issue, why, source link>". Nothing was written.');
  expect((await t({ tool: "mcp__linear__update_issue" })).deny).toContain("ade send");
  expect((await t({ tool: "mcp__claude_ai_Linear__save_comment" })).deny).toContain("ade send");
  for (const tool of ["mcp__linear__get_issue", "mcp__linear__list_issues", "mcp__linear__list_comments", "Read"])
    expect((await t({ tool })).deny).toBeUndefined();
  expect(seen.log.filter(l => l.kind === "refuse").map(l => l.tool)).toEqual(["mcp__linear__create_issue", "mcp__linear__update_issue", "mcp__claude_ai_Linear__save_comment"]);
});
test("guards: an L0 session's Linear write passes", async ($, on) => {
  const seen = world(on, { env: L("L0") });
  expect((await call($)({ tool: "mcp__linear__create_issue" })).deny).toBeUndefined();
  expect(seen.log.filter(l => l.kind === "refuse")).toEqual([]);
});
test("guards: trackerWrite takes a tracker word and a write verb as a word of the name", () => {
  expect(trackerWrite("mcp__linear__create_issue", ["linear"])).toBe(true);
  expect(trackerWrite("mcp__Linear__saveIssue", ["linear"])).toBe(true);
  expect(trackerWrite("mcp__linear__get_issue", ["linear"])).toBe(false);
  expect(trackerWrite("mcp__linear__list_comments", ["linear"])).toBe(false);
  expect(trackerWrite("mcp__jira__create_issue", ["linear"])).toBe(false);
  expect(trackerWrite("mcp__jira__create_issue", ["linear", "jira"])).toBe(true);
});

const REFUSED: [string, string][] = [
  ["sed -i s/a/b/ f", "sed -i"], ["sed -i.bak s/a/b/ f", "sed -i"], ["sed --in-place s/a/b/ f", "sed -i"], ["sed -ni 3p f", "sed -i"],
  ["perl -pi -e 's/a/b/' f", "perl -i"], ["perl -i s/a/b/ f", "perl -i"],
  ["cat > f <<EOF\nx\nEOF", "redirection into a file"], ["echo x >> f", "redirection into a file"], ["cmd &> f", "redirection into a file"],
  ["cmd 2> err.txt", "redirection into a file"], ["echo x >f", "redirection into a file"], ["cmd 2>&1 > out.txt", "redirection into a file"],
  ["cmd | tee f", "tee into a file"], ["cmd | tee -a f", "tee into a file"],
  [`python3 -c "open('f','w').write('x')"`, "python -c writes a file"], [`python -c "from pathlib import Path; Path('f').write_text('x')"`, "python -c writes a file"],
  [`node -e "require('fs').writeFileSync('f','x')"`, "node -e writes a file"], [`node -e "require('fs').appendFileSync('f','x')"`, "node -e writes a file"],
];
const PASSES = [
  "bun test 2>&1", "cmd 2>/dev/null", "cmd &>/dev/null", "cmd > /dev/null 2>&1", "git commit -F- <<'EOF'\nfix a > b\nEOF", 'gh pr create --body "a > b"', "gh pr create --body 'a >> b'",
  "bun build x --outfile y", "bun test --reporter=junit --reporter-outfile=r.xml", "tsc -o out x.ts", "grep -c x f", "cmd | tee /dev/null", "sed -n 3p f", "sed s/a/b/ f",
  "perl -e 'print 1'", "python3 -c \"print(open('f').read())\"", `node -e "console.log(1)"`, "git commit -m \"$(cat <<'EOF'\nuse > not >>\nEOF\n)\"", "cat <<< x", "ls | wc -l",
];
test("guards: shellWrites names the rule for a shell file write", () => {
  for (const [c, rule] of REFUSED) expect([c, shellWrites(c)]).toEqual([c, rule]);
});
test("guards: shellWrites passes program output flags, quoted text, /dev/null, fds and heredocs into a program", () => {
  for (const c of PASSES) expect([c, shellWrites(c)]).toEqual([c, undefined]);
});

test("guards: a Bash write is refused at every level, main loop and subagent; the log names the rule, never the command", async ($, on) => {
  const seen = world(on, { env: L("L3") });
  const t = call($);
  const r = await t({ tool: "Bash", command: "echo SECRET-TEXT >> notes.md" });
  expect(r.deny).toContain("files change through the Read, Edit and Write tools, never the shell");
  expect(r.deny).toContain('"this is SOP! not a one off ask"');
  expect((await t({ tool: "Bash", command: "sed -i s/a/b/ f", agentId: "a1" })).deny).toContain("never the shell");
  expect((await t({ tool: "Bash", command: "bun test 2>&1" })).deny).toBeUndefined();
  expect(seen.ran).toEqual(["Bash"]);
  const refused = seen.log.filter(l => l.kind === "refuse");
  expect(refused).toHaveLength(2);
  expect(refused[0]).toMatchObject({ kind: "refuse", tool: "Bash", why: "shell-write guard: redirection into a file", session: "orch", level: "L3" });
  expect(refused[0]).not.toHaveProperty("path");
  expect(JSON.stringify(seen.log)).not.toContain("SECRET-TEXT");
});

test("guards: a subagent's turn end logs the model it ran on, from the turn's usage or else the agent list", async ($, on) => {
  const seen = world(on, { env: L("L2"), agents: [{ id: "a2", model: "claude-haiku-5-5", type: "x", description: "", status: "completed" }] });
  const usage = { input_tokens: 1, output_tokens: 1, cache_read_input_tokens: 0, cache_creation_input_tokens: 0, model: "claude-sonnet-5-5" };
  await $.turn.complete({ answer: "done", usage, agentId: "a1" } as never);
  await $.turn.complete({ answer: "done", agentId: "a2" } as never);
  await $.turn.complete({ answer: "done", usage } as never);   // the main loop: no model line
  expect(seen.log.filter(l => l.kind === "model")).toEqual([
    expect.objectContaining({ kind: "model", agent: "a1", model: "claude-sonnet-5-5", session: "orch", level: "L2" }),
    expect.objectContaining({ kind: "model", agent: "a2", model: "claude-haiku-5-5" }),
  ]);
});
