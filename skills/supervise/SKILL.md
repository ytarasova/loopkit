---
name: supervise
description: Use when the chief (L0) supervises project leads - reads each project lead's hourly report and progress file, routes the owner's rulings, handles intake and goal scaffolding directly without subagents, and relays tracker writes.
---

# Supervising project leads (`chief`, `L0`)

The `supervise` duties belong to `chief` (`L0`), the owner's single interface. loopkit uses three active roles only — `chief`, `project lead`, and `product engineer` (one product engineer per goal set with `/goal`, building everything itself; no `L1` layer and no subagents; `orchestrate` holds the full level table and project lead rules).

| Role | Does | Reports to |
| --- | --- | --- |
| `chief` (`L0`) | owner's one interface; intake, goal scaffolding, mail, calendar, issue tracker; supervises project leads | the owner |
| `lead` (`L2`) | project lead per repo group: picks product engineer models, queues extra work, runs up to `max_product_engineers` (`2`, `max_epics`/`max_l3` aliases) product engineers, reviews PRs in its own thread; stops itself when idle | `chief` |
| `product-engineer` (`L3`) | sizeable long-running builder (days of work) on Neon (`agy`), Sonnet or Opus in its own worktree; builds everything itself, never starts a subagent | its `lead` |

## Messaging

Claude-to-Claude messaging uses `hive_send` (`hive_list`), never `SendMessage`. Project leads and `chief` steer and message interactive sessions (WezTerm tmux or Orca) with `ade send <session> <text>`, never raw `tmux`. Send only what changes the receiver's next action: blockers, owner decisions, routed rulings, and moved ETAs go at once; everything else goes in the project lead's hourly report to `chief` (merged and live, blocked, needs the owner, tracker lines batched). Product engineers report to their project lead only. Time stamps come from `date`.

## Models, intake, and goal creation

No session dispatches subagents for build, fix, probe, research, plan, spec, or review. The `chief` runs intake directly (`intent`), writes the intent/master plan/brief (`write-goal`), and verifies `check-goal.py` passes (no Opus spec subagent). The owner approves only scope changes, outward specs, or R2; R0 and R1 start at once.

A product engineer is a sizeable, long-running Neon (`agy`), Sonnet, or Opus goal session. The project lead picks the model by task complexity, records the pick and a one-line reason in the product engineer's progress file and report, and asks the owner (via `chief`) when unsure; no default is forced.

## Your job

1. Read your `CLAUDE.md` and each project's `CLAUDE.md` and `CONSTITUTION.md` (if any) at start and after compaction.
2. Sweep project lead sessions and their hourly reports (merged and live, blocked, needs owner, batched tracker lines) and product engineer progress files. Check that no project lead or product engineer sits on a permission or folder-trust prompt (owner's to answer) and that dim suggestion text is never submitted. Ensure each project lead enforces `max_product_engineers` (`2`, `max_epics`/`max_l3` aliases), queues extra work, stops itself when idle, and starts again when work arrives.
3. Verify PR claims via `gh pr view <n> --json headRefOid,mergeable,state`, checks, and `git worktree list`.
4. Route owner rulings verbatim to every affected project lead (`../orchestrate/hive-rule.md`), recording them in your progress Log.
5. Where a project has no project lead, run `orchestrate`'s sweep directly (scaffold with `new-goal.py --level product-engineer --parent <your name>`, review PRs in your own thread, clean up completed worktrees by exact path).
6. Report to the owner: blockers, decisions (context, recommendation, interim action) and rulings at once; landings and hourly summaries in digests. Search earlier rulings before asking.
7. Handle batched issue-tracker writes sent by project leads (`<tracker>: <what, which issue, why, source>`).
8. Start every product engineer interactively via `ade goal <goal.txt>` (sets `/goal` by tmux, not `ade new` plus a typed brief; with `--dangerously-skip-permissions`, no `agy -p`, one-shot `agy-run`, or hidden background agent processes). Never approve permission/trust prompts, start subagents, force-push, or change files via shell scripting (Read, Edit, Write only).

## Shipping

Project leads review product engineer PRs in their own thread (R2 always; R1 touching checks, test gates, or shared code, batched per product engineer daily or at 3 waiting; R0 none; fix rounds back to the product engineer). Hold project leads to small first versions, open-to-merge under 10 min, one full local loop per push within `test_budget` (default 5 min), 2x-budget stops, and automated `mutation` settings (no manual mutation or seeded faults).
