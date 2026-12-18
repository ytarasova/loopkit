---
name: agy
description: Use in a repo whose subagents setting is "agy" when spawning a worker (builder, reviewer, probe), or when the user says agy, Gemini or Antigravity. R2 review runs on gemini-4-neon-xhigh via agy, or on Claude Opus or Fable via the Agent tool; intake, goal drafting and design decisions run on Claude Opus.
---

# agy subagents

Workers (build, review, probe) run on `agy` through `/loopkit:agy` and `agy-run` (not the `Agent` tool; never fork to build), with a fallback to Claude Code Sonnet on 429, in a repo whose `.claude/loopkit.json` `subagents` setting is `"agy"`; otherwise Claude Code Sonnet (the public default is `"claude"`; Haiku when mechanical). Intake, goal drafting and design decisions never route to `agy`: they run on Claude Opus via the `Agent` tool; an R2 review runs on `agy` (`gemini-4-neon-xhigh`) or on Opus or Fable via the `Agent` tool. Orchestrators (L1, L2) and an L3 goal session's own thread stay Claude. Using `agy` needs no extra word from the owner; the hive rule's exceptions do not cover it.

`agy-run`'s default models are `gemini-pro-orchestrator-neon` (`build`), `gemini-4-neon-xhigh` (`review`), and `gemini-4-hydrogen-low` (`probe`); a repo may override `build` (as one model id or per risk level `R0`/`R1`/`R2`) via `subagent_models.build` in `.claude/loopkit.json` (see Repo settings and `--risk` below). Every call passes `--model` explicitly; never use `agy`'s default model.

`agy` always runs with `--dangerously-skip-permissions` (passed by `agy-run`), and Claude sessions run in bypass mode (`claude --dangerously-skip-permissions`, or `"permissions": {"defaultMode": "bypassPermissions"}` in `~/.claude/settings.json`), because a permission prompt in an unattended session leaves it stuck. Bypass mode does not skip Claude Code's own "can't parse this command" check (for example zsh `${=VAR}` expansions), so callers and briefs use plain separate commands.

## Levels

| Level | Model | Use for |
| --- | --- | --- |
| `build` | `gemini-pro-orchestrator-neon` | Builders (default, overridden by `subagent_models.build` in `.claude/loopkit.json` with `--risk R0\|R1\|R2`): `agy` routes Neon for planning and review and Hydrogen for edits and tests |
| `review` | `gemini-4-neon-xhigh` | Every review, R2's and the UX review included |
| `probe` | `gemini-4-hydrogen-low` | Read-only lookups and counts |

`agy-run` defaults to `build` (`gemini-pro-orchestrator-neon`, or the repo's `subagent_models.build` entry when set and selected with `--risk R0|R1|R2`). Every review (security, the UX review and R2 included) runs on `review` (`gemini-4-neon-xhigh`), or an R2 review on Claude Opus or Fable via the `Agent` tool. Read-only lookups and counts use `probe` (`gemini-4-hydrogen-low`).

## Running a subagent

The wrapper script lives at `<base>/scripts/agy-run` (where `<base>` is this skill's base directory shown when the skill loads). Always start `agy` through `agy-run`, never a direct `agy` call (`agy-run` prepends the fixed preamble: "Run whole-repo checks (the full lint, type check or test tier) as `heavy <worktree> <command>`, never bare. Run checks on named files directly, without heavy." when `heavy` is on `PATH`, stop background servers by pid, read no `.env` or credential). Write each brief file with the `Write` tool using a unique path per parallel run (never shell redirection):

```bash
python3 <base>/scripts/agy-run --level build --cwd /path/to/repo --brief-file /tmp/agy-brief-task.md
python3 <base>/scripts/agy-run --level review --cwd /path/to/repo --brief-file /tmp/agy-review-task.md
python3 <base>/scripts/agy-run --level probe --cwd /path/to/repo "Find where X is defined."
```

Usage: `agy-run [--level build|review|probe] [--risk R0|R1|R2] [--cwd DIR] [--timeout SECONDS] [--json] [--add-dir DIR ...] (--brief-file FILE | PROMPT...)`. Use `--brief-file -` to read the brief from stdin, and `--` before a positional prompt starting with `-`. Defaults are `--level build`, `--timeout 1800` (`0` waits with no limit), and `--cwd .`.

`agy-run` always passes `--model`, `--dangerously-skip-permissions`, and `--print-timeout <SECONDS>s`, never passes `--mode`, closes `agy`'s stdin (`/dev/null`), and puts `-p` last with the prompt right after it. It prints the log path (`${TMPDIR:-/tmp}/loopkit-agy/<timestamp>-<pid>-<level>.log`, created mode `0600`) first, streams `agy`'s combined stdout and stderr to stdout while writing it to that log (continuing to log even if stdout closes), and exits with `agy`'s exit code (`128 + signal` when signalled, `127` if `agy` is missing, `126` if not executable, `124` if the watchdog stops a hung run after `--timeout` plus grace, or `2` on bad usage). For long jobs (builds, reviews), invoke the Bash tool with `run_in_background: true` and read the log file afterwards with the `Read` tool.

The one-shot `agy -p` call is the route today. If a long `agy` run ever needs steering mid-run, `agy acp` (Agent Client Protocol over stdio) is the standard way to add it.

### Repo settings and `--risk`

A repo's `.claude/loopkit.json` accepts `"subagents"` (`"claude"` by default, or `"agy"` so `code_edit_guard.py` names `/loopkit:agy` and `agy-run --level build` in its refusal) and `"subagent_models"` (default `{}`, only key `"build"`): either one model id (e.g. `"model-fast"`) or a table `{"R0": "model-fast", "R1": "model-fast", "R2": "model-strong"}`, with ids matching `[A-Za-z0-9][A-Za-z0-9._:@/-]*`.

For `--level build`, `--risk R0|R1|R2` picks the matching `subagent_models.build` entry from the `--cwd` repo (a single-id `subagent_models.build` also applies without `--risk`); missing settings or no `build` entry keep `gemini-pro-orchestrator-neon`, bad settings exit `2` with one line and launch nothing, and `--risk` with `review` or `probe` changes nothing.

## Credentials, production, and quota

Any session or subagent, Claude or agy, reads anything without asking; production writes stay the owner's; nothing secret or personal is written to PRs, logs or messages. If an `agy` run fails on 429 (quota; `agy usage` shows what is left), rerun that brief at once as a Claude Code Sonnet subagent and tell the orchestrator; never wait for the reset.

## Brief rules

loopkit's guards are Claude Code hooks and do not run inside `agy` (force-push, pattern kills, shell writes, code edits, heavy-check locks, page gate, and tracker writes are not enforced automatically), so every brief carries the rules:

- Keep every brief self-contained: `agy` starts fresh with none of the caller's conversation context.
- Name the target folder, the goal, the checks to run, and what to print at the end.
- Write no `.env` value, keychain entry, token or credential into a file, a PR, a log or a message.
- No force-push, no production writes, no deleting outside the worktree, no `pkill` or `killall`, and no issue-tracker writes. Include the host's heavy-check lock rule if it has one.
- Instruct `agy` to edit files with its file tools only (never shell redirection, heredocs, `sed -i`, or python/node file writes) and to run plain separate shell commands (no zsh `${=VAR}` or other one-liners Claude Code's parser refuses).
- Tell `agy` to report in its final reply, message no other session, and avoid committing, pushing, or opening a PR unless the brief grants it.

## PR review line

Record an `agy` review in a PR body as:

`self-review, by a fresh gemini-4-neon-xhigh context`
