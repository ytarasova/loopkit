# Intent: use A2A for our agents, and spend fewer Claude tokens doing it

Author: the owner (originator) with Claude, through the loopkit orchestrator's brief. Status: draft, 2026-12-17 19:45 EST.
Accepted: not yet; the owner accepts it with the spec.
Ticket: none yet (the orchestrator files it; loopkit is public, so no tracker key goes in repo text).

## Problem

Loopkit's agent levels (L1 chief of agents, L2 orchestrator, L3 goal session) talk through native cross-session
messages, and each session runs its subagents through the Agent tool, so every subagent and every wake of a session
spends Claude tokens, most of them on Opus. Nothing measures that spend today: no one can say what a message that
wakes a session, an Agent-tool subagent or an agy run costs, or what a merged PR costs in Claude tokens. agy (Gemini,
a separate quota) is installed (agy 1.6.0, with `agy acp`) but loopkit has no way to hand it work, so all work lands
on Claude. (Lookups: the repo has no mention of agy, A2A, ACP or the Agent SDK; the design read beside this file.)

## Proposed outcome

A session hands a task to a subagent through one standard call (A2A), and the task runs on agy by default or on Claude
only where the task needs it. The session gets back a short summary and a path to the full output, not the output. The
owner sees, on one page, Claude tokens per task for each kind of hop and Claude tokens per merged PR, before and after.

## Affected users and systems

- The owner: one person, who pays the Claude tokens and the Gemini quota and reads the reports.
- The owner's sessions: one L1, one L2 per repo, a few L3s each, and their subagents (Claude today; agy after).
- loopkit (this public repo): a client script and skill; a local daemon. The owner's laptop: a localhost port.
- External: the A2A SDK, the ACP SDK and the Claude Agent SDK (open-source packages); Google (agy) and Anthropic
  (Claude) accounts.

## Asks

In the owner's words (typed 2026-12-17 19:02-19:31 EST, in the chief of agents' session, relayed by the orchestrator):

- A1. "also cant we use a2a for our agents here?": A2A between agent levels L1, L2, L3.
- A2. "claude -> a2a -> claude -> a2s -> subagents (agy / claude)": A2A from a session to its subagents, agy through
  ACP, Claude through the Claude Agent SDK (not `claude -p`).
- A3. "yes, please address systematically": standard tools first (the official `a2a-sdk`; `agy acp` for agy), a
  spec before a build.
- A4. "I want to minimize / optimize our tokens spend!": token spend is a goal of its own. Under it:
  - A4.1 measure tokens per task today: a native message that wakes a session, an Agent-tool subagent, an agy run;
  - A4.2 route by cost: agy (Gemini quota) by default, Claude only where needed;
  - A4.3 keep messages that wake an Opus session to a minimum: batching, digests, short summaries back with the
    full output in files;
  - A4.4 cap the context passed in briefs;
  - A4.6 state the token cost per task of each design choice;
  - A4.7 one Signal: Claude tokens per merged PR, before and after.
- A5. "make sure it is part of the plan for the a2a/acp": ACP for agy, so a run is steered rather than restarted
  (A4.5), and the token asks above sit inside the A2A/ACP plan, not beside it.

## Out of scope and assumptions

Out of scope for phase 1: inbound A2A into a live interactive Claude session (no supported way exists today; the
design read, section 3); moving L2 or L3 to headless daemons; Claude Code Channels (research preview); any remote or
non-localhost A2A; push webhooks.

Assumptions, each for the owner to confirm with the spec:

- Phase 1 is the subagent hop only (A2): one localhost daemon with an agy backend and a Claude Agent SDK backend.
  L1-L2-L3 (A1) stays on native messages until phase 2, decided on phase 1's numbers.
- Claude subagents run on the owner's own login, never on an API key: the daemon refuses to start a Claude task
  while `ANTHROPIC_API_KEY` is set (it is not set in this session today).
- The client script is Python stdlib, like the rest of the kit; only the daemon has packages, in its own venv.

## Constraints

- No build before the owner's yes to the spec (the orchestrator's brief, quoting the owner's ruling).
- agy as a subagent is a new outward channel: it needs the owner's word typed in this session. Until then this
  session's own subagents are Claude (sonnet for research). The orchestrator's brief.
- Files only through Read, Edit and Write; heavy checks through `heavy`; no mutation tests (owner rulings, CLAUDE.md
  and this repo's config).
- loopkit is public: no tracker keys, names or company names in repo text.
- Do not slow tonight's loopkit release train.
- Limits that exist: one Claude account pool and one Gemini quota shared by every level and every parallel subagent.
  agy runs no Claude Code hooks, so loopkit's hook guards do not cover it.

## People and their data

- Task text and output: a brief goes from a session to the daemon to agy or Claude; the output lands in a file under
  the goal's folder or the scratchpad. Change: the owner's own repos only, inside a cwd allowlist. Sharing: agy sends
  the brief and the files it reads to Google, as the Claude path sends them to Anthropic today. That is the new
  sharing, and why agy needs the owner's word. Removal: output files follow the scratchpad and the goal folder's
  life. Failure: a failed task returns FAILED with the path to its log, never a silent empty result.
- The bearer token: a random per-boot secret in a 0600 file, never printed, logged or put in a brief.
- Token logs: counts per task, no task text.

## Grants

None for a build yet. Proposed, for the owner's yes with the spec: open PRs; merge them when their checks hold, by
the repo's rules; install `a2a-sdk`, `agent-client-protocol` and `claude-agent-sdk` into a venv the daemon owns; run
the daemon on `127.0.0.1`; send agy tasks on the owner's Gemini quota. Not proposed: any paid API call, any port
outside loopback, any change to the owner's Claude or Google settings.

## Proof

1. Baseline measured (A4.1): Claude tokens per task for a wake message, an Agent-tool subagent and an agy run, and
   Claude tokens per merged PR over the last week, from session transcripts' usage fields. A script's output, kept.
2. Subagent hop works (A2): a session sends one task through the stdlib client; agy runs it and Claude runs it; each
   returns COMPLETED with a summary and a file path. A test against the live daemon, its output kept.
3. Refused callers (access control): no token, a wrong token, a non-loopback Host header, a cwd outside the allowlist,
   and a Claude task with `ANTHROPIC_API_KEY` set: each refused, and each refusal in the audit log. A test.
4. Routing (A4.2): a task with no backend named goes to agy; a log line says which backend and why.
5. Steering (A4.5, phase 2): an agy run over ACP takes a second prompt in the same session without a restart. A test.
6. Signal (A4.7): Claude tokens per merged PR, before and after, on the owner's page.

Riskiest assumption: that subagents are where the Claude tokens go. If most of the spend is the Opus sessions' own
context (wakes, re-reads, long briefs), moving subagents to agy saves little, and batching and brief caps (A4.3,
A4.4) are the real work. Proof 1 shows it false: if Agent-tool subagents are under a third of Claude tokens per
merged PR, the plan leads with A4.3 and A4.4 and makes the daemon second.

## How it should run

This is best handled by Opus 5.5, because the plans are clear once the spec answers the design, and the gates
(tests against a live daemon, a measuring script) are mechanical. Opus: the spec, the security review of the daemon
(an open local port that runs code), and the whole-branch review. Sonnet: the build, the measuring script, research.
Haiku: copying numbers onto the page.

## Open questions

- Q1. May agy run this goal's subagents and the daemon's agy tasks (a new outward channel to Google)? The owner, typed
  in this session.
- Q2. Phase 2 for L1-L2-L3: stay on native messages with A2A client calls only, or move L2 and L3 to headless Agent
  SDK daemons (loses the tmux panes), or wait for Channels? The owner, after phase 1's numbers.
- Q3. Concurrency caps per pool (Claude login, Gemini quota): how many tasks at once? The owner; the spec proposes 2
  Claude and 4 agy.
- Q4. Does loopkit ship the daemon, or only the client and skill with the daemon as an opt-in install? The owner or
  the orchestrator; the spec recommends opt-in.
- Q5. Does `agy -p --output-format stream-json` report token usage per run? A lookup, for the spec, not the owner.
