---
name: agy
description: Use when running an interactive Neon (agy) product engineer session (`product-engineer`) via ade, or when the user says agy, Gemini or Antigravity. No subagents anywhere; review is done by the project lead in its own thread.
---

# agy (interactive Neon sessions)

Start each Neon product engineer interactively with `ade goal <goal.txt>` (sets `/goal` by tmux, not `ade new` plus a typed brief): no `agy -p`, no one-shot `agy-run`, and no hidden background agent processes. Each product engineer builds everything itself with no subagents for build, fix, probe, research, plan, spec, or review; the project lead reviews PRs in its own thread. Project leads steer and message Neon sessions with `ade send <session> <text>` (works in WezTerm tmux and Orca; never raw `tmux`; `hive_send` stays Claude-to-Claude).

The project lead picks each product engineer's model — Neon (`agy`), Sonnet, or Opus — by task complexity, records the pick and a one-line reason in the progress file and report, and confirms with the owner (via `chief`) when unsure (no default is forced). Every `agy` call passes `--model` and `--dangerously-skip-permissions`.

## Credentials, production, and quota

Any session, Claude or `agy`, reads anything without asking; production writes stay the owner's; nothing secret or personal is written to PRs, logs, or messages. On a 429 quota error (`agy usage` shows what is left), report to the lead rather than waiting silently.

## Brief rules (required for every Neon session)

loopkit's guards are Claude Code hooks and do not run inside `agy` (force-push, pattern kills, shell writes, code edits, heavy-check locks, page gate, and tracker writes are not enforced automatically), so every brief carries the rules:

- Keep every brief self-contained: `agy` starts fresh with none of the caller's conversation context.
- Name the target folder, the goal/progress files, the checks to run (including any heavy-check lock rule), and the stop/report conditions.
- Never start a subagent of any kind.
- Write no `.env` value, keychain entry, token or credential into a file, a PR, a log, or a message.
- No force-push, no production writes, no deleting outside the worktree, no `pkill` or `killall`, no tmux commands, and no issue-tracker writes.
- Edit files with file tools only (never shell redirection, heredocs, `sed -i`, or python/node file writes) and run plain separate shell commands (no zsh `${=VAR}` or other one-liners).
- Report blockers and decisions to the project lead, update the progress file, and never merge or mark a PR ready without permission.
