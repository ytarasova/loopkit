# The levels mod: master plan

The facts. State lives in `2026-12-16-levels-mod-progress.md`; this file does not change because a step ran.

Parent: `loopkit-orchestrator` (L2). Sibling: `kit-agent-levels` (plan 2, PR #48). Spec: the agent-levels master plan
(`2026-12-16-agent-levels-master.md`, A18, A19, A20, UC22-UC24, "Plan 3 additions") and its design
(`2026-12-16-agent-levels-plan3-design.md`), both on `kit/agent-levels-pages` at `56f7b70`.

## Asks

| # | The owner's words, or the brief's | Use cases |
| --- | --- | --- |
| B1 | The owner: "yes, build a claude mod for this" and "should be part of loopkit". A session declares its level (L1, L2, L3) and its parent. | UC-M1 |
| B2 | The mod schedules that level's loop: the L1 roll call and the L2 sweep every 10 min, off :00 and :30. The loop survives restarts with no session cron. | UC-M2, UC-M3 |
| B3 | Status line: decisions waiting on the owner, and finished worktrees not cleaned up. (Stale pages wait for plan 2.) | UC-M4 |
| B4 | The L1 role skill: supervise L2s, route the owner's rulings verbatim, clean up where a project has no L2. Generalized: "the owner", no private paths. Aligned with `skills/orchestrate`. | UC-M5 |
| B5 | The mod ships inside loopkit: one install step for the skills and the mod; an old `loopkit-mod` install kept working, or the CHANGELOG says how to move off it. | UC-M6 |
| B6 | Two PreToolUse hooks quoting the owner's words ("can we make sure we don't use opus models for actual buildin", "that should be part of loopkit"): (a) Edit, Write and NotebookEdit of a code file on an L2 or L3 session's main thread refused; subagents, plan, progress, evidence and page files allowed. (b) An Agent dispatch for a build step on opus or fable, or with no model while the session runs on opus, refused. | UC-M7, UC-M8, UC-M9 |
| B7 | A Linear write without the chief-of-staff hand-off refused, quoting the rule's words ("tell chief-of-agents to coordinate with you on linear changes!"). It blocks and never writes. | UC-M10 |
| B8 | The mod logs each fire, each refusal, and the model each subagent ran on (into the step evidence). | UC-M11 |
| B9 | The owner, 2026-12-16 (via chief-of-agents): "this is SOP! not a one off ask", "if needed enforce in loop kit": agents edit files with the Read, Edit and Write tools only. A PreToolUse hook on Bash refuses a command that writes a file through the shell (`sed -i`, `perl -i`, a heredoc or `>`/`>>`/`tee` into a file, `python -c`/`node -e` opening a file for writing), naming Read/Edit/Write and quoting "this is SOP! not a one off ask". A program's own output file (a test report, a build artifact, a tool's `-o`) is allowed. | UC-M12 |
| B10 | The owner, 2026-12-16 (via chief-of-agents): "yes" to adding the heavy-check lock (slots) to loopkit. `loopkit heavy <who> <command...>` replaces `~/.local/bin/heavy` (the reference): N slots (per repo or machine, default 2), a free slot taken, the command run, the slot always released on exit, kill or failure, a dead owner's slot taken over, the exit code passed, `loopkit heavy status` lists every slot, the owner name carries the worktree. The repo setting names its heavy checks and the slot count (Ark: typed-lint, monorepo eslint, tsc, pre-queue, e2e). The mod refuses a named heavy check run on Bash without `loopkit heavy`. Test: two checks at once and a third waits; a dead owner's slot taken over; released on kill; exit code passed. | UC-M13, UC-M14 |
| Q | The six questions: observability (each fire and refusal logged); data security (hooks read only loopkit state and pages; no secrets or emails in logs); access control (each refusal tested; a refused caller is refused); audit (refusals and fires are records with time and session); check after deploy (Ark and loopkit sessions run the released mod; the L2 retires its session cron). | all |

Not this goal's (kit-agent-levels keeps them, the parent 2026-12-16): the stale-page hook, the status line's page
items, the core close gate for a merge with no go-live or signal reading.

## Use cases

| UC | Who does what, and what they end up with | Surface |
| --- | --- | --- |
| UC-M1 | A session runs `/loopkit level L2 --session <name> --parent <name>` (or starts with `LOOPKIT_LEVEL`, `LOOPKIT_SESSION`, `LOOPKIT_PARENT` set); the mod keeps it across restarts and logs it at each start. A name outside the LOOPKIT_NAME rule is refused. `/loopkit level` shows it. | mod |
| UC-M2 | An L2 session, idle, gets `/loopkit:orchestrate sweep` submitted at minutes 3, 13, 23, 33, 43, 53; an L1 gets `/loopkit:supervise roll call` at 7, 17, ..., 57. One slot fires once. An L3 has no loop. | mod |
| UC-M3 | The session restarts: the loop fires again at its next slot with no cron. A busy session is not stacked: a fire waits while the last has not run, unless it waited over 60 minutes; a skip is logged. | mod |
| UC-M4 | An L1 or L2's status line shows `N decisions wait on the owner` and `N finished not cleaned`, each only when not zero. | mod |
| UC-M5 | A new L1 session reads `skills/supervise` and knows its job: no private paths, ticket ids or person's names. | doc |
| UC-M6 | `/plugin install loopkit@loopkit` installs the skills and the mod; an old `loopkit-mod` install loads no second copy and the CHANGELOG says how to remove it. | install |
| UC-M7 | An L2 or L3 main thread's Edit of `src/x.ts` is refused, quoting the owner; its Edit of its progress file passes. | mod |
| UC-M8 | A sonnet subagent's Edit of `src/x.ts` in that session passes. | mod |
| UC-M9 | An Agent call with `model: "opus"` (or no model on an opus session) and a build prompt is refused, quoting the owner; a review or design dispatch on opus passes; a sonnet build passes. | mod |
| UC-M10 | An L1-L3 session's call to a Linear write tool is refused, quoting the rule and naming the hand-off command; a Linear read passes; an L0 session's write passes. | mod |
| UC-M11 | Each fire, skip and refusal is a JSON line (time, session, level, kind, what; never prompt text, emails or secrets); each subagent's model at its turn end is logged and noted on the focused item's usage. | mod |
| UC-M12 | In a session with a level, main thread or subagent, `Bash` running `sed -i s/a/b/ f`, `cat > f <<EOF`, `echo x >> f`, `tee f`, or `python3 -c "open('f','w')"` is refused, naming Read/Edit/Write and quoting the owner; `bun test --reporter=junit --reporter-outfile=r.xml`, `bun build ... --outfile x`, `cmd 2>/dev/null`, `cmd 2>&1` and `git commit -F- <<EOF` pass. | mod |
| UC-M13 | Two sessions run `loopkit heavy a <cmd>` and `loopkit heavy b <cmd>` with 2 slots: both run; a third `loopkit heavy c <cmd>` waits until one ends, then runs. A slot whose owner pid is dead is taken over. Killing a holder releases its slot. `loopkit heavy` exits with its command's code. `loopkit heavy status` lists each slot and its owner (`<who>:<worktree> <pid> <start> <command>`). | cli |
| UC-M15 | In a repo with `.claude/skills/write-goal/`, a session's Skill call for `loopkit:write-goal` is refused, naming `write-goal`; in a repo without it the call passes; with `repoSkillsWin` off it passes everywhere. | mod |
| UC-M14 | In a repo whose settings name `make pre-queue` a heavy check, a session's Bash `make pre-queue` is refused, naming `loopkit heavy <who> make pre-queue` and `heavy <who> make pre-queue`; both of those pass, as does `~/.local/bin/heavy <who> make pre-queue`. The same holds in a repo with no `.loopkit` when the machine file `<HEAVY_LOCK>.checks` names `make pre-queue`. With neither list naming a check, the session is untouched. | mod |

## Design (opus, before the build)

The plan 3 design file is the base. Where this plan differs, this plan rules (each with its reason):

1. **Fold.** Try first without moving files: the root plugin's `hooks/hooks.json` names `../mod/hooks/loopkit.ts`, and
   `mod/hooks/hooks.json` goes away, so an old `loopkit-mod` install loads nothing and nothing runs twice. Reason: PR #48
   rebuilds `mod/hooks/core.js`; moving `mod/` would conflict with it. If `claude plugin validate .` refuses a module
   outside `hooks/`, move `mod/hooks` to `hooks/` as the design file says, and tell kit-agent-levels before merging.
   The root manifest takes the mod's `types` and `userConfig`; the `$.state` contract's plugin name becomes `loopkit`.
   `marketplace.json` keeps `loopkit-mod` (a manifest only, its description: moved into `loopkit`).
2. **Level and parent.** `LOOPKIT_LEVEL`, `LOOPKIT_SESSION`, `LOOPKIT_PARENT` in the environment win; else
   `/loopkit level L0|L1|L2|L3 --session <name> [--parent <name>]` stores them in `$.store` keyed by the session's
   working folder. Names follow loopkit's `NAME` rule. No level: none of the levels hooks act (a plain loopkit user is
   untouched).
3. **Loop.** As the design file (§2), slots in `$.store` per working folder so a restart does not fire a slot twice.
4. **Status line.** Read from plan 2's page JSON once PR #48 merges (the design file §3, minus the page items); built
   last. Asked of kit-agent-levels: the field names.
5. **Code-edit hook.** Refused: main loop (no `agentId`), level L2 or L3, `Edit`, `Write`, `MultiEdit`,
   `NotebookEdit`, a path inside a git working tree that is not under a `plans/` folder, `.claude/loopkit/`, or the
   pages folder. Paths outside any git tree pass (scratch, memory). Gap: a shell write (`sed -i`, `cat >`) is not
   caught; the rule's tools are the ones named.
6. **Dispatch hook.** Any declared level. `Agent` with `model` opus or fable, or no `model` while `$.session.model()`
   is opus or fable; build step unless the `subagent_type` is `Explore` or `Plan` or the prompt's first 400 characters
   name review, design, diagnose, investigate, research, explore, audit or plan.
7. **Tracker hook.** Levels L1-L3. A tool whose name matches the `trackerTools` option (default `linear`, case
   ignored) and a write verb (create, update, delete, save, set, add, assign, comment, archive, move) is refused unless
   the level is L0, quoting the rule and the hand-off: `ade send <l0> "linear: <what, which issue, why, source link>"`
   (`l0` option, default `chief-of-staff`).
8. **Log.** One JSON line per fire, skip, refusal and subagent model in `<git common dir>/loopkit/levels.log`, else
   `$HOME/.loopkit/levels.log` (an L1 runs outside a repo). Fields: `at`, `session`, `level`, `kind`, `tool`, `path`
   (files only), `model`, `why`. Never prompt text.
9. **Shell-write hook.** Any declared level, main thread and subagents. `Bash` commands with quoted strings blanked
   first (so `--body "a > b"` passes): refused on `sed -i`/`sed --in-place`, `perl -i`, a redirection `>`, `>>`, `&>`
   or `n>` whose target is not `/dev/null` or an fd (`>&1`, `2>&1`), `tee` with a file argument, and `python -c`/
   `python3 -c`/`node -e` whose code opens a file for writing (`open(` with `w`/`a`, `writeFile`, `write_text`). A
   heredoc into a program's stdin passes (`git commit -F- <<EOF`); into a file it is a redirection and refused. A
   program's own output flag (`-o`, `--output`, `--outfile`, `--reporter-outfile`) passes. Gap: a script file that
   writes files when run is not read (a program is a program).
10. **`loopkit heavy`.** A CLI command (`src/cli.ts` with a small adapter, no core change), the reference script's
   behaviour in TypeScript. Slots are machine-wide folders made with an atomic `mkdir`, at the script's own paths
   (`~/.local/state/ark-heavy.lock`, then `.2`, `.3`...; `HEAVY_LOCK` moves the base), so the script and `loopkit
   heavy` share slots while Ark moves over. Owner file: `<who>:<worktree> <pid> <start UTC> <command>` (the worktree:
   the git top folder's name). Stale: the pid is dead, or no pid and over 60 minutes. Released by a `finally` and on
   SIGINT, SIGTERM and SIGHUP (the child is killed first). Waits 60 s between tries, printing the holders. The slot
   count: `LOOPKIT_HEAVY_SLOTS` (the machine) wins, else the repo setting, else 2. The repo setting: main has no
   settings file beyond the blueprint (the 0.14 `.claude/loopkit.json` is not read by 0.15; adopt says the settings
   path is decided in iteration 2), so it is a top-level `heavy` key in `.loopkit/blueprint.json`:
   `{ "heavy": { "slots": 2, "checks": [ { "name": "pre-queue", "run": "make pre-queue" }, ... ] } }`, where `run` is
   a command prefix matched against each part of a Bash command. It is read from the blueprint in use (the accepted
   one, so a change cannot drop a heavy check to dodge the lock; else the base's, as core `used` gives it); with
   neither, the working file. Waiting is first come, first served, as the script does since 2026-12-16 19:23 local:
   each waiter writes a ticket `<epoch>-<pid>` in `<base>.queue`, shared with the script; only the oldest live tickets,
   as many as there are free slots, may take one; a dead ticket is cleared; it polls every 10 s; `status` lists the
   slots, then the queue. The slot count is read at every poll, as the script does since 2026-12-17: `HEAVY_SLOTS`
   (the script's own override), else the shared file `<base>.slots` (3 on the owner's laptop), else
   `LOOPKIT_HEAVY_SLOTS`, else the repo setting, else 2; a missing or invalid source (not a whole number 1..999) falls
   through. Ships in its own small PR as 0.15.6, after kit-agent-levels' 0.15.5 (#58).
   Release of the whole mod (the owner, 2026-12-17: loopkit installed once on her laptop the next morning, one restart
   of all sessions): 0.15.7, cut after step 6 from main holding #53, #49, step 3 and step 7's guard (kit-agent-levels'
   F6 rides in it if merged first, else 0.15.8); its PR body lists each merge's go-live and signal; tagged by
   2026-12-17 06:00 UTC. Step 6 runs the never-installed laptop path and sends the verified commands.
   Follow-up F-heavy-1 (not in this goal; the reference script shares it, the parent tells main): a ticket left by a
   waiter killed with SIGKILL counts as live when its pid is reused, as after a reboot, and each such ticket holds one
   place in the queue. Fix in both tools: a ticket whose epoch is older than the boot time (`sysctl kern.boottime`,
   `/proc/stat` btime) is dead.
   Release: `loopkit heavy` ships in 0.15.4 (plugin.json bump, own PR, tag v0.15.4 and the GitHub release). The mod's guard
   (beside design 9): any session, `Bash` whose command runs a named check under neither `loopkit heavy` nor the
   reference script is refused, naming both forms; a repo naming none is untouched. Under the script means the part
   starts with a program named `heavy` (bare `heavy`, or any path ending in `/heavy`, such as `~/.local/bin/heavy`)
   followed by `<who>` and the check. Both share the same slots and queue, so either keeps the machine fair. The
   named checks: the machine list first, the file `<base>.checks` beside the lock (default
   `~/.local/state/ark-heavy.lock.checks`), read at each Bash call like the slot count, then the repo blueprint's
   `heavy.checks`; a command matching either list is a heavy check. The machine file is scoped by repo, because heavy
   is for Ark only and a machine-wide list would push other repos' light checks into Ark's queue: `[repo <path>]`
   headers (the repo's main folder, the one whose `.git` is the git common dir, `~` expanded; worktrees count as their
   repo), each followed by its command prefixes, one per line; blank and `#` lines skipped; a line outside any section
   or a bad header is ignored, never blocks, is reported by `loopkit heavy status` and logged once per session; missing
   or unreadable means no machine list. Matching is word by word (`make lint` does not catch `make lint-changed`). The
   command is read with a small shell-word reader: quotes and `$(...)` kept whole; split at `&&`, `||`, `;`, `|`, `&`
   and newlines outside quotes; leading assignments (quoted too), `env` with its options, `time`, `nice [-n N]`,
   `timeout N`, `command`, `exec` stripped; `bash|sh|zsh -c '<cmd>'` read recursively; redirections dropped. So Ark, which has no `.loopkit/blueprint.json`, is
   guarded once the machine file names its checks (the owner, via the parent, 2026-12-17 01:20 UTC: "a guard silent in
   Ark protects nothing"). The guard writes no machine file; who fills it is the parent's call (proposed Ark list sent
   2026-12-17 01:25 UTC).
11. **Repo skills win.** (the owner's side via the parent, 2026-12-17; she may switch it off.) A repo on the 0.14 kit
   carries its own `.claude/skills/<name>/` (ark, bd, ade). In such a repo the mod refuses the plugin's
   `loopkit:<name>` skill, naming the repo's `<name>` to use instead: `classic.PreToolUse` on `Skill`, plus the
   slash-command path where the mod API exposes it. One switch: userConfig `repoSkillsWin`, default on. Any session,
   no level needed. Built with step 7's guard (one PR, after step 3). loopkit is
   not yet installed on the owner's laptop (her install-once decision), so Ark keeps the script: no session is told to
   switch (chief-of-agents, 2026-12-17 00:54 UTC).

## Models

Rule from the owner, 2026-12-16: a step that writes or changes code runs on sonnet, or haiku when mechanical; opus
orchestrates, designs before a build, diagnoses a failed gate and reviews. This session (Opus 5.5) writes no code.

## Steps

Each step is its own PR to main, with its evidence file as the PR body.

1. Fold the mod into the loopkit plugin (design 1), README install, CHANGELOG move note. Model: sonnet.
2. Levels and loops: declaration, schedule, busy handling, the log (design 2, 3, 8). Model: sonnet.
3. Hooks: code edit, dispatch, tracker, shell file writes, each subagent's model (design 5, 6, 7, 8, 9). Model: sonnet.
4. The L1 skill `skills/supervise` and the sweep section of `skills/orchestrate` (B4); sessions start through the host's
   launcher (`ade new`, whose agent command runs `--dangerously-skip-permissions`), never another way. Model: sonnet.
5. Status line counts (design 4), after #48 merges. Model: sonnet.
7. `loopkit heavy` and its guard (B10, design 10): the CLI command and its tests now (src only, beside steps 2 and 3);
   the guard added once step 3's `guards.ts` is on main; its own PR. Model: sonnet. Order: #53 (step 2), #49, step 3,
   step 7, step 5, step 6 (the sandbox covers the heavy guard too).
6. Sandbox: L1, L2, L3 sessions with the plugin, a restart, each loop firing, each hook refusing, a sonnet subagent's
   edit allowed; evidence written. Model: sonnet. Review of each PR: opus, fresh context.

## Gates

- **G1 tests.** `bun run check` exits 0 on each PR head. Source: the command.
- **G2 plugin.** `claude plugin validate .` clean, `claude plugin test` green where the PR adds plugin tests.
- **G3 review.** A fresh-context review leaves no open finding.
- **G4 merged and live.** `gh pr view <n> --json state,mergeCommit` MERGED; go-live is that commit on `main`.
- **G5 sandbox.** UC-M1 to UC-M3 and UC-M7 to UC-M10 seen live after a restart. Source: `levels.log` lines and screens.

**Signals** (read over each merge's window, 30 min after go-live): CI on `main` green at the merge commit; the
parent's and this session's mod loads from the new main without a hook failure line. **Rollback**: revert the merge
commit. **Human steps**: a folder-trust prompt in the sandbox; a merge with insufficient evidence.
