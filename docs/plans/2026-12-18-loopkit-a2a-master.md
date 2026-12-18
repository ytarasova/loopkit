# A2A subagent daemon (phase 1b): master plan

Written 2026-12-18 01:18 UTC. Kit: 0.14.79. Ends at: pr. Spec: `docs/superpowers/plans/2026-12-17-loopkit-a2a-spec.md`.
Level: L3. Parent: loopkit-orchestrator.
State lives in [2026-12-18-loopkit-a2a-progress.md](2026-12-18-loopkit-a2a-progress.md); the goal text is
[2026-12-18-loopkit-a2a-goal.md](2026-12-18-loopkit-a2a-goal.md). Baselines below were read at the time above. A fact not read from its
source is marked `(unconfirmed)`, and a step reads it before anything depends on it.

Issue: none (this repo names no tracker in its settings)

## Asks

| Ask | The owner's words | Proven by |
| --- | --- | --- |
| A1 | "claude -> a2a -> claude -> a2s -> subagents (agy / claude)" | UC1, UC2 |
| A2 | "yes, please address systematically" | UC1, UC2, UC3 |
| A3 | "I want to minimize / optimize our tokens spend!" | UC4 |
| A4 | "make sure it is part of the plan for the a2a/acp" | UC3, UC4 |
| A5 | "- yes" (drive agy over ACP, a guard that sees and blocks each agy command, plus mid-run steering) | UC2, UC3 |
| A6 | "3 - no api billing" | UC5 |
| A7 | "also cant we use a2a for our agents here?" | UC1 |
| A8 | "also, hive should be replaced with our a2a / acp solution!" | UC6 |

## Use cases

| UC | Who does what, and what they end up with | Surface (ui, service, cli) |
| --- | --- | --- |
| UC1 | A session starts the daemon by hand and sends a task with `a2a.py send`; it gets a summary of at most 400 tokens, the output file's path and token counts, from agy by default or from Claude when it asks | cli |
| UC2 | A session steers a running agy task with `a2a.py steer`; the same agy session takes the correction, with no restart | cli |
| UC3 | agy asks to run a destructive command or write outside its folder; the daemon refuses it, and the audit log shows the request and the verdict | service |
| UC4 | A session sends tasks async and waits once for all of them, so a batch costs one wake | cli |
| UC5 | A caller with no token, a wrong token, a foreign Host, an Origin header, a folder outside the allowlist, a brief over the cap, or a Claude task while `ANTHROPIC_API_KEY` is set is refused, with a reason and an audit line | service |
| UC6 | A session lists the other sessions and sends one a message with the hive gone: the daemon names the sender from its socket, pane and registration, delivery is native SendMessage, the receiver can tell a parent from a stranger, and every message is audited; an unknown or faked sender is not trusted | cli |

## Models

Orchestrator: Sonnet 5.5, because the owner ruled that orchestrators run on Sonnet ("can you ensure all orchestrators now run sonnet"). Builders, probes and reviewers run on agy through `agy-run`, per `loopkit:agy`: `gemini-pro-orchestrator-neon` to build, `gemini-4-neon-xhigh` to review, `gemini-4-hydrogen-low` to probe. A step names its agy model; Claude sonnet is the fallback only on a quota limit, with the reason logged.

## Order

| # | Plan | Delivers | Deletes | Touches |
| --- | --- | --- | --- | --- |
| 1 | A2A subagent daemon | the daemon, its two backends, the client and the skill | nothing | `a2a_daemon/`, `scripts/a2a.py`, `skills/a2a/`, CI |
| 2 | Retire the hive | the daemon as session registry, verified native messages, skills on the new tools | `hooks/hive.ts` and its two tools | `a2a_daemon/`, `hooks/`, `skills/` |

Each step lands as its own PR to main. Each needs the one before; plan 2 needs plan 1's step 2 and runs beside steps 3 to 5. The daemon runs only when started by hand, so a merged step of plan 1 changes nothing until then. The hive stays on until step 2.4.

## Decisions, answered

| Decision | Answer the run uses |
| --- | --- |
| A2A between levels (L1, L2, L3) | The daemon is the registry and verifies senders; delivery into a live session stays native SendMessage until inbound A2A into a live session is supported (Channels, general availability). Plan 2 |
| Daemon down, with the hive gone | No message is trusted as binding: fail closed, and the sender's words are information only (run's ruling; the start rule is open, under Waiting on) |
| agy protocol | `agy acp --stdio --process-per-session --sandbox`, without `--dangerously-skip-permissions`, so each tool call reaches the guard (owner, "- yes") |
| If agy acp sends no permission request for a tool (step 1 finds it) | Stop before the backend, report to the parent as a blocker: the guard the owner approved would not exist |
| API billing | Claude tasks refused while `ANTHROPIC_API_KEY` is set (owner, "3 - no api billing") |
| Caps | 2 Claude, 4 agy, the rest queue; a task queued over 10 minutes fails with a reason (owner, "4 - yes") |
| Start | By hand only while the hive is on (owner, "5 - yes"). From the switch-off on, the first loopkit session starts it if it is not running; two sessions starting at once end with one daemon, and a failed start is visible (owner, "yes" to "Let the A2A service start by itself once the hive is off?", 2026-12-18 01:55 UTC). Never at login |
| Packages | Pinned in the daemon's own `uv` venv; the client stays stdlib |
| Tests that need packages | A separate CI job runs them with `uv`; the kit suite stays stdlib (run's ruling) |
| Data | Brief text is never logged: the audit keeps its hash and length. Output and audit files are mode 0600 under `~/.loopkit/a2a/`. Nothing is deleted by the daemon |
| Data sharing | A brief and the files agy reads go to Google, the same channel every agy worker already uses; Claude tasks go to Anthropic as today |

## Plan 1: A2A subagent daemon

**Measured facts (each with its source and when it was read, from `date -u`)**

- Claude list-price dollars per merged PR: 13.59, 98 PRs, window 7 days (`token-spend.py --days 7`, 2026-12-18 01:05 UTC).
- agy 1.6.0 has `agy acp` with `--stdio`, `--process-per-session`, `--sandbox` (`agy acp --help`, 2026-12-18 00:32 UTC).
- `a2a-sdk` 1.4.1 and `claude-agent-sdk` 0.2.194 are current (unconfirmed, from the design read); step 1 reads them before pinning.
- agy sends `session/request_permission` for its tool calls over ACP (unconfirmed); step 1 reads it.

**Steps**

1. Diagnose agy over ACP: a throwaway client drives `agy acp` in a scratch folder and records which tools raise `session/request_permission`, what a refusal does, and whether a second prompt steers the same session; also read the three packages' current versions. Proves UC2, UC3. Model: gemini-4-neon-xhigh, a diagnosis that decides the design. Estimate: 45m. Risk: R0 because it adds one notes file. Lands: main.
2. Daemon shell: `a2a/server.py` on `127.0.0.1:7401` with a stub backend, bearer token in a 0600 file, Host and Origin checks, folder allowlist, brief cap, queues and caps, audit log, the refused-caller test and its CI job. Proves UC5. Model: gemini-pro-orchestrator-neon, the build. Estimate: 1h. Risk: R2 because it opens a local port that runs work. Lands: main.
3. agy backend: ACP session, the permission guard (it also refuses a heavy command, such as a test suite or a build, that does not run through `heavy <worktree> <command>`, when `heavy` is installed, with a test for both), steering, output file and 400-token summary. Every brief it sends carries the same heavy rule. Proves UC1, UC2, UC3. Model: gemini-pro-orchestrator-neon, the build. Estimate: 1h 30m. Risk: R2 because the guard decides what agy may run. Lands: main.
4. Claude backend: `claude-agent-sdk` with the owner's settings and hooks, refused while `ANTHROPIC_API_KEY` is set, opus only for review titles. Proves UC1, UC5. Model: gemini-pro-orchestrator-neon, the build. Estimate: 1h. Risk: R2 because a mistake bills the owner or runs without hooks. Lands: main.
5. Client and skill: `scripts/a2a.py` (serve, send, wait, steer, cancel, status, smoke) and `skills/a2a/SKILL.md`, then a live smoke against the daemon. Proves UC1, UC2, UC4. Model: gemini-pro-orchestrator-neon, the build. Estimate: 1h. Risk: R1 because it is a stdlib client. Lands: main.

**Gates**

- **G1 Refused callers.** Every refusal case of UC5 is refused and audited, 8 of 8, on the last code commit. Baseline: 0 (no daemon, 2026-12-18). Source: the daemon test's output.
- **G2 Guard.** Each destructive case of UC3 is refused and audited against a live `agy acp`, 0 run, on the last code commit. Baseline: 0 cases guarded (agy workers run with permissions skipped today). Source: the audit log from the smoke run.
- **G3 Cost of a task.** One agy task through `a2a.py send` costs the caller one tool call and at most 400 tokens of answer, on the last code commit. Baseline: a subagent's median 0.59 dollars of Claude list price (`token-spend.py`, 2026-12-18). Source: the smoke run's output.

**Failures.** No permission requests in step 1: blocker to the parent. A package API differs from the design read: step 1 records it and step 2 pins what works. A quota limit on agy: the brief reruns on Claude sonnet, logged.

**Coverage.** The daemon tests cover refusals, the guard's cases and the queue; the kit suite covers the rest.

**Rollback.** Revert the PR and stop the daemon. No data migration; files under `~/.loopkit/a2a/` stay.

**Human steps.** None expected. `agy --login` only if the ACP server is not signed in.

## Plan 2: Retire the hive

**Measured facts (each with its source and when it was read, from `date -u`)**

- The hive is `hooks/hive.ts` plus `skills/orchestrate/hive-rule.md` (agy probe of the repo, 2026-12-18 01:33 UTC).
- Option B (trust a native message by its sender's socket, process, tmux pane and registered session) ships first as a separate loopkit PR; plan 2 moves that check into the daemon (the owner, 2026-12-18 01:28 UTC).

**What the hive does today, and where it goes**

| Today | Goes to |
| --- | --- |
| `hive_send`, `hive_list` | client `send-session` and `sessions`, same tool names until the skills move |
| Session registry files, liveness by `kill -0` | the daemon's registry, one agent card per session |
| Name, level, parent discovery | registration with the daemon, same sources (env, level files) |
| Orca session id lookup | a field of the card |
| Join on session start and each prompt; system prompt section | a small hook that registers and adds the rule text |
| Message wrapping with a random code | stays in the small hook, on receive |
| Sender marking: above, not above, unknown | the daemon's verify call (option B's chain) |
| Ruling rule and exceptions list (`hive-rule.md`) | kept, reworded to name the daemon's mark |
| Skills that name the hive (orchestrate, supervise, agy, write-goal) | updated in step 2.3 |
| `[hive ` wake detection in `token-spend.py` | reads both stamps |

**Steps**

1. Registry: the daemon holds one agent card per session and verifies a sender by socket, process, pane and registration; audit of every message. Proves UC6. Model: gemini-pro-orchestrator-neon, the build. Estimate: 1h 30m. Risk: R2 because it decides whose words bind a session. Lands: main.
2. Send and list: `a2a.py sessions` and `a2a.py send-session` stamp a native message the receiver can verify. Proves UC6. Model: gemini-pro-orchestrator-neon, the build. Estimate: 1h 30m. Risk: R2 because it marks the sender. Lands: main.
3. Rule, wrapping and skills move to the daemon's mark. Proves UC6. Model: gemini-pro-orchestrator-neon, the build. Estimate: 1h. Risk: R2 because it is the ruling rule. Lands: main.
4. Start by itself: when the hive setting is off, a loopkit session starts the daemon if none answers; a lock makes two starts end with one daemon; a failed start says so in the session and stops nothing else. Off while the hive is on. Tests: two starts at once, a start that fails. Proves UC6. Model: gemini-pro-orchestrator-neon, the build. Estimate: 45m. Risk: R2 because it runs a local server without a person starting it. Lands: main.
5. Switch off by one setting, target 2026-12-18 12:00 EST (the owner on the slower date: "yes, too slow!"), once G5 holds; `hooks/hive.ts` stays one setting away for a day, then is deleted. Under 100 matches by 12:00: report the count and do not switch. Proves UC6. Model: gemini-pro-orchestrator-neon, the build. Estimate: 45m. Risk: R2 because it removes the trust path. Lands: main.

**Gates**

- **G4 Sender trust.** A known parent is marked above; an unknown sender, a faked name and a copied stamp are not, 0 wrong on the last code commit. Baseline: option B's tests (unconfirmed; step 1 reads them). Source: the daemon tests.

- **G5 Agreement.** Hive and daemon name the same sender for at least 100 consecutive live messages, covering every live session and both `hive_send` and native sends, 0 mismatches, and the spoof cases (wrong pid, fake name, unknown sender) are all refused, before step 5. A mismatch restarts the count. Baseline: 0 messages compared, 2026-12-18. Source: the daemon's audit log. Recorded messages are replayed through both first where their data allows (unconfirmed: a dead sender's pid may no longer resolve; step 1 reads it).

**Failures.** The chain from socket to pane does not hold for a session: it stays unverified, never trusted by name. A disagreement between hive and daemon marks: fix, and the count restarts.

**Coverage.** Daemon tests for the registry and verify; the hook's existing tests for wrapping.

**Rollback.** Revert the step's PR; for a day after step 5 the hive is one setting away.

**Human steps.** None expected.
