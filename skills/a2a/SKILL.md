---
name: a2a
description: Use when dispatching subagent tasks through the local A2A daemon.
---

# A2A subagent routing

Send subagent tasks to the localhost daemon (`127.0.0.1:7401`) through `<base>/../../scripts/a2a.py` (where `<base>` is this skill's base directory shown when the skill loads; stdlib only; token at `~/.loopkit/a2a/token`).

## Setup

Create `~/.loopkit/a2a/allow.txt` with one allowed workspace root path per line (`#` comments and blank lines are ignored; `~` is expanded). The daemon refuses tasks whose `--cwd` is outside the listed roots or when `~/.loopkit/a2a/allow.txt` has no roots.

## Backend routing

- Default to `agy`.
- Use `claude` only when the task:
  - edits loopkit hooks or skills,
  - needs the owner's Claude Code hooks to run, or
  - is an `opus` review/verify step (brief first line must start with `Review`, `Verify`, `Design`, or `Diagnose`).
- The daemon refuses `claude` tasks while `ANTHROPIC_API_KEY` is set.

## Brief and answer caps

- **Brief cap: 2,000 tokens (8,000 chars).** `<base>/../../scripts/a2a.py` refuses longer briefs locally (and encoded JSON bodies over 64 KiB). Keep briefs self-contained and name files by path and line range instead of pasting file contents.
- **Answer cap: 400 tokens.** The daemon returns a short summary, the full output path (`~/.loopkit/a2a/out/<task-id>.md`), and token counts. Read that file only when the summary is not enough.

## Batching and wakes

- For one short task, use blocking `<base>/../../scripts/a2a.py send` (no wake cost).
- For multiple or long tasks, dispatch each with `<base>/../../scripts/a2a.py send --async` and collect all of them with one `<base>/../../scripts/a2a.py wait <id1> <id2> ...` so N tasks cost one wake.

## Commands

```bash
<base>/../../scripts/a2a.py serve
<base>/../../scripts/a2a.py send --cwd /path/to/repo "Inspect hooks/level.py lines 1-60"
<base>/../../scripts/a2a.py send --backend claude --model opus --cwd /path/to/repo "Review hooks/skill_guard.py"
<base>/../../scripts/a2a.py send --async --cwd /path/to/repo --brief-file /tmp/brief.md
<base>/../../scripts/a2a.py wait <task_id_1> <task_id_2>
<base>/../../scripts/a2a.py steer <task_id> "Keep the helper in the same module"
<base>/../../scripts/a2a.py cancel <task_id>
<base>/../../scripts/a2a.py status
<base>/../../scripts/a2a.py smoke --cwd /path/to/repo
```
