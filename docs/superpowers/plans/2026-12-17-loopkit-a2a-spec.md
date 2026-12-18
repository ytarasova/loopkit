# Spec: A2A for loopkit's subagents, with token spend as a goal

Status: draft for the owner, 2026-12-17. Intent: `2026-12-17-loopkit-a2a-intent.md` (same folder).
Input: `2026-12-17-loopkit-a2a-design-read.md` (same folder, sourced). Nothing is built before the owner's yes to
this spec.

## 1. What phase 1 is, in one paragraph

Measure first, then move subagent work off Claude. Phase 1 ships, in order: (a) a stdlib script that measures Claude
tokens per task and per merged PR from the session transcripts; (b) one localhost daemon built on the official
`a2a-sdk`, with two backends, agy over ACP (`agy acp`) and Claude over `claude-agent-sdk`; (c) a stdlib client script
and a skill that tell a session how to send a task, how to route it and how small the brief and the answer must be.
L1, L2 and L3 keep native cross-session messages in phase 1; they gain the digest and brief rules in (c) at once, and
A2A between levels waits for phase 2 and its numbers. Estimate: about 4 hours of build, not the design read's 2,
because agy goes over ACP in phase 1 (decision D2).

## 2. Decisions for the owner

- D1. Order: measuring script before the daemon. Recommended: yes. It is about an hour, it gives the "before" of the
  Signal, and it tests the riskiest assumption (intent, Proof): if subagents are under a third of Claude tokens per
  merged PR, the digest and brief rules (section 4, choices C3 and C4) are the larger saving and ship first.
- D2. agy over ACP in phase 1, not `agy -p --dangerously-skip-permissions`. Recommended: ACP. agy runs no Claude Code
  hooks. Under `-p` with skipped permissions, nothing checks its tool calls. Under ACP, every tool call agy wants
  arrives at the daemon as a permission request, so the daemon can refuse a destructive command and log every call.
  ACP also gives steering (A4.5) for free. Cost: about 2 more hours. Fallback, if ACP fails its test: `-p` with
  `--mode plan` (no writes) for research tasks only.
- D3. agy as a subagent at all: a new outward channel (briefs and the files agy reads go to Google). Needs the owner's
  word typed in the goal session. Until then the daemon's agy backend is built and tested against a stub only.
- D4. Claude backend billing: the daemon refuses every Claude task while `ANTHROPIC_API_KEY` is set in its own or the
  caller's environment, so Claude subagents only ever run on the owner's login. Recommended: yes.
- D5. Concurrency caps: 2 Claude tasks and 4 agy tasks at once, one queue per backend, the rest wait. Owner's numbers.
- D6. Packaging: loopkit ships the client, the skill and the daemon's source; the daemon runs only when the owner
  starts it (`a2a.py serve`), in a venv `uv` builds from pinned versions. Nothing starts at login. Owner's ruling, 2026-12-17: once the hive is retired, the first loopkit session starts the daemon if it is not running (two starts end with one daemon; a failed start is visible); until then it starts by hand only. Recommended: yes.

## 3. Components (phase 1)

- `scripts/token-spend.py` (stdlib). Reads `~/.claude/projects/<repo dirs>/*.jsonl` and each session's `subagents/`
  transcripts. Per assistant message it takes `usage`: input, cache creation (5 m and 1 h), cache read, output, and the
  model. It classes each turn: a wake (the turn after a cross-session or hive message), a subagent (a `subagents/`
  transcript), the owner's own turn, other. Prints per class: tasks, median and p90 tokens per task, and list-price
  dollars (cache reads at a tenth, cache writes at 1.25x or 2x, prices from the Claude API docs). Merged PRs come
  from `gh pr list --state merged` over the same window. Signal: list-price-weighted Claude tokens per merged PR.
  Weighting keeps cache reads, which are cheap but huge in count, from hiding where the money goes.
- `a2a/server.py` (packages: `a2a-sdk`, `agent-client-protocol`, `claude-agent-sdk`, pinned). One Uvicorn app on
  `127.0.0.1:7401`, one `AgentExecutor` per backend, chosen by the task's `backend` field (`agy` | `claude`), default
  agy. `DefaultRequestHandler` with `InMemoryTaskStore`; push notifications off.
  - agy: `agy acp --stdio --process-per-session --sandbox` per task, `session/new` in the task's cwd,
    `session/prompt` with the brief; each `session/request_permission` goes through the guard (section 6); a
    follow-up A2A message on the same task id becomes another `session/prompt` in the same ACP session (steering).
  - Claude: `claude-agent-sdk` `query()` with `cwd`, `setting_sources=["user","project","local"]` (so the owner's
    hooks run) and loopkit in `plugins`; model from the task, default sonnet; opus refused unless the brief's title
    starts with Review, Verify, Design or Diagnose (the kit's own model rule).
  - Both: the full output goes to `~/.loopkit/a2a/out/<task id>.md` (0600); the A2A artifact is a summary of at most
    400 tokens plus that path and the token counts.
- `scripts/a2a.py` (stdlib, `urllib`). `send` (blocks until done or a timeout, then prints the summary, the path
  and the tokens), `send --async` (prints the task id), `wait <ids...>` (one call that returns when all are done),
  `steer <id> <text>`, `cancel <id>`, `status`, `serve`, `smoke`. Reads the token from `~/.loopkit/a2a/token`.
- `skills/a2a/SKILL.md`. When to use agy, when Claude, the brief cap, the answer shape, the digest rule.

## 4. Token cost per task of each design choice (A4.6)

Estimates for the orchestrating session's Claude tokens; D1's script replaces each with a measured number before
the build goes past (a). "Context" means the calling session's current context size.

- C1. Subagent backend. Agent-tool subagent today: its whole run in Claude tokens (tens of thousands to hundreds of
  thousands, mostly cache reads) plus its full report in the caller's context, read again on every later turn.
  A2A to agy: 0 Claude tokens for the run; the caller pays one tool call and a 400-token summary. A2A to Claude: the
  run costs about what an Agent-tool subagent costs; the saving is only the capped answer.
- C2. Routing (A4.2): agy unless the task needs Claude: it edits loopkit's own hooks or skills, it must run under
  the owner's Claude Code hooks, or it is a review or verify step the kit puts on opus. Saving: C1's agy figure on
  every routed task.
- C3. Wakes (A4.3): each message that wakes a session costs about a tenth of its context in cache reads, plus its
  output (about 10,000 weighted tokens at a 100,000-token context). Rules: `a2a.py send` blocks, so a short task
  costs no wake at all; long tasks go out `--async` together and come back through one `wait` in a background shell,
  so N tasks cost one wake, not N; reports up the levels go in one digest at :00 and :30, with only blockers, the
  owner's decisions and her rulings sent at once.
- C4. Brief cap (A4.4): a brief is at most 2,000 tokens; it names files by path and line instead of pasting them.
  The client refuses a longer brief. Saving: the excess, once in the caller's output and again in every later turn
  that re-reads it.
- C5. Answer cap: 400 tokens back, full output in a file the caller reads only if it must. Saving: the report size
  minus 400, on every later turn of the caller.
- C6. Steering over ACP (A4.5): a correction is one short prompt into the live agy session instead of a new task
  with the whole brief again. Claude saving: the brief, once; the larger saving is agy's quota and time.
- C7. Daemon versus calling `agy` from Bash directly: the same Claude cost. The daemon earns its place with one task
  shape for both backends, cancel and steer, the permission guard, the caps and the audit log, not with tokens.

## 5. The six brief questions

1. Done-check. The intent's Proof items 1 to 4 and 6 pass in phase 1, each with its output kept under the goal's
   evidence folder; item 5 (steering) passes with D2. `a2a.py smoke` and the refused-caller test pass against a live
   daemon.
2. Observability. `a2a.py status` lists tasks with state, backend, age and tokens. The daemon logs one line per task
   start, end and refusal to stderr and to the audit log. `token-spend.py` prints the per-class table and the Signal;
   the goal's page shows the Signal before and after.
3. Data security. The bearer token is 32 random bytes, written once per daemon start to `~/.loopkit/a2a/token` with
   mode 0600; the daemon refuses to start if the file's mode is wider; the token is never logged or put in a brief.
   The daemon passes agy and Claude a short environment allowlist (PATH, HOME, LANG, TMPDIR, the tool's own auth
   location), not the caller's environment. Output files are 0600. The audit log keeps a brief's hash and length,
   never its text. The repo is public: no tracker keys or names in code, tests or fixtures.
4. Access control. Bind `127.0.0.1` only. Every request needs `Authorization: Bearer <token>`, compared in constant
   time. The `Host` header must be `127.0.0.1:7401` or `localhost:7401`, and any request with an `Origin` header is
   refused (stops a web page and DNS rebinding). A task's cwd, resolved through symlinks, must sit under a root in
   `~/.loopkit/a2a/allow.txt` (the owner's repos and their worktrees). Refused-caller test, one case each: no token,
   a wrong token, a foreign Host, an Origin header, a cwd outside the roots, a Claude task with `ANTHROPIC_API_KEY`
   set, an opus task without a review title, and a brief over the cap. Each gets a 401, 403 or a FAILED task with a
   reason, and an audit line.
5. Audit. `~/.loopkit/a2a/audit.jsonl`, append-only, 0600: time, caller session name (the `X-Loopkit-Session`
   header), task id, backend, model, cwd, brief hash and length, every agy permission request with its verdict,
   final state, duration, tokens, output path, and every refusal with its reason.
6. After-deploy check. After the merge and the plugin update: `a2a.py serve`, then `a2a.py smoke` (one agy task and
   one Claude task, each COMPLETED with a summary, a path and token counts), then the refused-caller test against
   the live daemon, then one audit line per case. The Signal is read again after a week of use.

## 6. Risks and their guardrails

- Code runs on an open local port (any local process, or a web page through DNS rebinding): loopback bind, bearer
  token, Host check, Origin refusal, cwd allowlist, push off (section 5, item 4).
- agy runs no Claude Code hooks: ACP permission requests go through the daemon's guard, which refuses force pushes,
  history rewrites, `rm -r` outside the cwd, writes outside the cwd, reading secret files (`.env`, key files, the
  token file) and network tools other than agy's own; `--sandbox` on; every request logged (D2).
- API billing: refuse Claude tasks while `ANTHROPIC_API_KEY` is set (D4); the token counts show any surprise.
- One shared quota per pool: per-backend queues with D5's caps; a task waiting longer than 10 minutes in the queue
  fails with a reason instead of waiting forever.
- `setting_sources=[]` silently turns the owner's hooks off: the daemon sets it explicitly and the smoke test checks
  that a loopkit hook fired in the Claude task.
- A wasted daemon: C7 says the saving is the same without it; if the owner prefers, phase 1 can stop after the
  measuring script, the skill and plain `agy` calls, and the daemon waits for phase 2.

## 7. Phase 2 (not built now)

Decided on phase 1's numbers: L1-L2-L3 on A2A, either as headless Agent SDK sessions behind `a2a-sdk` with a SQL task
store, or through a Channels-to-A2A bridge once Channels leaves research preview. Until then, sessions are A2A
clients only, and native messages carry the levels, under C3's digest rule.
