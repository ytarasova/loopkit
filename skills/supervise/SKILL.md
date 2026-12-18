---
name: supervise
description: Use when the chief (L0) supervises project leads - reads each lead's hourly report and progress file, routes the owner's rulings, handles intake and goal scaffolding directly without subagents, and relays tracker writes.
---

# Supervising leads (`chief`, `L0`)

The `supervise` duties belong to `chief` (`L0`), the owner's single interface. loopkit uses three active roles only — `chief`, `lead`, and `epic` (one epic per goal set with `/goal`; each epic builds everything itself; no `L1` layer, no worker sessions, and no subagents; `orchestrate` holds the full level table and lead rules).

| Role | Does | Reports to |
| --- | --- | --- |
| `chief` (`L0`) | owner's one interface; intake, goal scaffolding, mail, calendar, issue tracker; supervises leads | the owner |
| `lead` (`L2`) | per repo group: picks epic models, queues extra work, runs up to `max_epics` (2, `max_l3` fallback) epics, reviews PRs in its own thread; stops itself when idle | `chief` |
| `epic` (`L3`) | sizeable long-running builder (days of work) on Neon (`agy`), Sonnet or Opus in its own worktree; builds everything itself, never starts a worker session or subagent | its `lead` |

## Messaging

Claude-to-Claude messaging uses `hive_send` (`hive_list`), never `SendMessage`. Leads and `chief` steer and message interactive sessions (WezTerm tmux or Orca) with `ade send <session> <text>`, never raw `tmux`. Send only what changes the receiver's next action: blockers, owner decisions, routed rulings, and moved ETAs go at once; everything else goes in the lead's hourly report to `chief` (merged and live, blocked, needs the owner, tracker lines batched). Epics report to their lead only. Time stamps come from `date`.

## Models, intake, and goal creation

No session dispatches subagents for build, fix, probe, research, plan, spec, or review. The `chief` runs intake directly (`intent`), writes the intent/master plan/brief (`write-goal`), and verifies `check-goal.py` passes (no Opus spec subagent). The owner approves only scope changes, outward specs, or R2; R0 and R1 start at once.

An epic is a sizeable, long-running Neon (`agy`), Sonnet, or Opus goal session. The project lead picks the model by task complexity, records the pick and a one-line reason in the epic's progress file and report, and asks the owner (via `chief`) when unsure; no default is forced.

## Your job

1. Read your `CLAUDE.md` and each project's `CLAUDE.md` and `CONSTITUTION.md` (if any) at start and after compaction.
2. Sweep lead sessions and their hourly reports (merged and live, blocked, needs owner, batched tracker lines) and epic progress files. Check that no lead or epic sits on a permission or folder-trust prompt (owner's to answer) and that dim suggestion text is never submitted. Ensure each lead enforces `max_epics` (2, `max_l3` fallback), queues extra work, stops itself when idle, and starts again when work arrives.
3. Verify PR claims via `gh pr view <n> --json headRefOid,mergeable,state`, checks, and `git worktree list`.
4. Route owner rulings verbatim to every affected lead (`../orchestrate/hive-rule.md`), recording them in your progress Log.
5. Where a project has no lead, run `orchestrate`'s sweep directly (scaffold with `new-goal.py --level epic --parent <your name>`, review PRs in your own thread, clean up completed worktrees by exact path).
6. Report to the owner: blockers, decisions (context, recommendation, interim action) and rulings at once; landings and hourly summaries in digests. Search earlier rulings before asking.
7. Handle batched issue-tracker writes sent by leads (`<tracker>: <what, which issue, why, source>`).
8. Start every epic interactively via `ade goal <goal.txt>` (sets `/goal` by tmux, not `ade new` plus a typed brief; with `--dangerously-skip-permissions`, no `agy -p`, one-shot `agy-run`, worker sessions, or hidden background agent processes). Never approve permission/trust prompts, start subagents, force-push, or change files via shell scripting (Read, Edit, Write only).

## Shipping

Leads review epic PRs in their own thread (R2 always; R1 touching checks, test gates, or shared code, batched per epic daily or at 3 waiting; R0 none; fix rounds back to the epic). Hold leads to small first versions, open-to-merge under 10 min, one full local loop per push within `test_budget` (default 5 min), 2x-budget stops, and automated `mutation` settings (no manual mutation or seeded faults).
