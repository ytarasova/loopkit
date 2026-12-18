---
name: a2a
description: Use when dispatching subagent tasks through the local A2A daemon via scripts/a2a.py.
---

# A2A subagent routing

Send subagent tasks to the localhost daemon (`127.0.0.1:7401`) through `scripts/a2a.py` (stdlib only; token at `~/.loopkit/a2a/token`).

## Backend routing

- Default to `agy`.
- Use `claude` only when the task:
  - edits loopkit hooks or skills,
  - needs the owner's Claude Code hooks to run, or
  - is an `opus` review/verify step (brief first line must start with `Review`, `Verify`, `Design`, or `Diagnose`).
- The daemon refuses `claude` tasks while `ANTHROPIC_API_KEY` is set.

## Brief and answer caps

- **Brief cap: 2,000 tokens (8,000 chars).** `scripts/a2a.py` refuses longer briefs locally. Keep briefs self-contained and name files by path and line range instead of pasting file contents.
- **Answer cap: 400 tokens.** The daemon returns a short summary, the full output path (`~/.loopkit/a2a/out/<task-id>.md`), and token counts. Read that file only when the summary is not enough.

## Batching and wakes

- For one short task, use blocking `scripts/a2a.py send` (no wake cost).
- For multiple or long tasks, dispatch each with `scripts/a2a.py send --async` and collect all of them with one `scripts/a2a.py wait <id1> <id2> ...` so N tasks cost one wake.

## Commands

```bash
scripts/a2a.py serve
scripts/a2a.py send --cwd /path/to/repo "Inspect hooks/level.py lines 1-60"
scripts/a2a.py send --backend claude --model opus --cwd /path/to/repo "Review hooks/skill_guard.py"
scripts/a2a.py send --async --cwd /path/to/repo --brief-file /tmp/brief.md
scripts/a2a.py wait <task_id_1> <task_id_2>
scripts/a2a.py steer <task_id> "Keep the helper in the same module"
scripts/a2a.py cancel <task_id>
scripts/a2a.py status
scripts/a2a.py smoke --cwd /path/to/repo
```
