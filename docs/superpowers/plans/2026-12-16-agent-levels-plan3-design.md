# Plan 3: the levels mod, design

Written on opus before the build (the owner's model rule); every build step below runs on sonnet. Inputs: asks A18,
A19 (plan 3 part), A20 (c) of the master plan; the mods API (`plugin-authoring` skill, its `reference.md` and types);
the existing mod in `mod/`; a working example of a scheduled mod (scheduled prompts, a status-line warning, a busy
session held off).

## 1. One install: the mod moves into the loopkit plugin

The marketplace's `loopkit` plugin is the repo root (`source: "./"`); `loopkit-mod` is `./mod`. A plugin's function
hooks are the module its `hooks/hooks.json` names, so the root becomes the mod:

- Move `mod/hooks/` to `hooks/`, `mod/serve/` to `serve/`, `mod/types/` to `types/`, `mod/tsconfig.json` to the root
  (merged with the root one if they clash: the build's `tsconfig` stays for `src/`, the mod's becomes
  `hooks/tsconfig.json` if that is simpler). `package.json`'s `build:mod` writes `hooks/core.js` and `hooks/types/`.
- The root `.claude-plugin/plugin.json` takes the mod's `types` and `userConfig`; its description says it carries the
  mod. `marketplace.json` keeps a `loopkit-mod` entry pointing at `./mod`, which keeps only a manifest with no hooks
  and a description saying it moved into `loopkit`: an existing install loads nothing twice and breaks nothing.
  CHANGELOG: `/plugin uninstall loopkit-mod@loopkit`; `/plugin install loopkit@loopkit` now carries the mod.
- Every test and doc path that names `mod/` follows (`test/mod/serve.test.ts`, README, hexagon test, `.gitignore`).
  `claude plugin validate .` and `claude plugin test .` run at the root.

## 2. Levels and the loops

- A session's level is `LOOPKIT_LEVEL` (`L0`..`L3`), its name `LOOPKIT_SESSION`, read with `$.env.get` at
  `session.start`. Its parent is its standing work item's (plan 2: `item new --session <s> --parent <p>`). Where the
  environment has no level, `/loopkit level L1|L2|L3` stores it in `$.store` under the working folder's path, so a
  restart keeps it. The level and session are logged at each start.
- The loop: at `session.start` the mod starts `$.clock.every(60_000)`. At each tick it reads the clock; an L2 fires
  its sweep at minutes 3, 13, 23, 33, 43, 53 and an L1 its roll call at 7, 17, 27, 37, 47, 57 (every 10 minutes, off
  :00 and :30, and never at the same minute). A fire submits a prompt with `$.prompt.submit`: L2 `/loopkit:orchestrate
  sweep`, L1 `/loopkit:supervise roll call`. The slot (`<date> <hh>:<mm>`) is kept in `$.state`, so one slot fires
  once, and a reload or a restart starts the timer again from `session.start`: no session cron.
- A busy session: a fire is skipped while the previous one has not run (its submit time is after the last main-loop
  `turn.complete`), unless it has waited over 60 minutes; a skipped fire is logged.
- Every fire, skip and refusal is one line in the mod's log (`<git common dir>/loopkit/mod.log`, as today).

## 3. The status line

Beside today's status, three counts, each shown only when not zero, computed at each main-loop `turn.complete` and
each tick, from plan 2's pages and the folder only:

- `N pages out of date`: `pageCheck` for this session's page and each child page.
- `N decisions wait on the owner`: reports of kind `decision` received by this session or its children's pages with no
  ack.
- `N finished not cleaned`: reports of kind `finish` received by this session with no ack (the L2 acks a finish once it
  has removed the worktree).

## 4. Hooks (`tool.call`)

The input carries `agentId` inside a subagent or teammate loop and none on the main loop (`AgentLoop` in the types):
the main thread is told from a subagent exactly.

- Pages and the chain: a `Bash` call running `loopkit send finish` or `loopkit iter close` is refused while the page
  check fails, naming the failures (the core refuses too; the hook refuses before the shell runs and logs it). The core
  close gate also refuses a step's close while a merge its item reported (`finish`) has no `live` or `signal` report
  for the same change (A19): build it in `src/core`, tested in `test/core/page.test.ts`.
- Issue-tracker writes: a call to a tool whose name matches the `trackerTools` option (default `linear`, case
  ignored) with a write verb (create, update, delete, save, set, add, assign, comment, archive, move) is refused unless
  the session's level is `L0`, quoting the owner's words: "tell chief-of-agents to coordinate with you on linear
  changes!" and the rule: send it to L0 first with what, which issue, why and its source. Reads pass.
- Code edits: on the main loop of an `L2` or `L3` session, `Edit`, `Write` and `NotebookEdit` are refused unless the
  path is a `.md` or `.txt` file or in the pages folder (plans, progress, evidence and pages), quoting the owner's
  words "can we make sure we don't use opus models for actual buildin" and "that should be part of loopkit". A
  subagent's edit passes.
- Build dispatches: an `Agent` call whose `model` is opus or fable (or none, while the session runs on opus or fable)
  and whose prompt is a build step (its first 400 characters say none of review, design, diagnose, investigate,
  research, explore, audit) is refused, quoting the same words.
- Each subagent's model: at a subagent's `turn.complete`, its usage is noted with `by.model` set to the model it ran on
  (the `Actor` record already has `model`), so the model of every step is a record in git; the page shows the models
  each item used.

## 5. The L1 role

`skills/supervise/SKILL.md`: the chief of agents (L1): supervise every L2 (roll call every 10 minutes, each L2's page
current, nudge one that lags); route the owner's rulings verbatim to every L2 they touch; clean up where a project has
no L2; keep its own page, the parent of every L2 page; never take the owner's decisions; issue-tracker writes through
L0. Generalized: "the owner", no private paths, no person's name. `skills/orchestrate` gains the `sweep` it is
submitted with (what one sweep does, in order).

## 6. Proof

- `claude plugin test .`: with the mocked clock, an L1, an L2 and an L3 registered fresh (a restart), each loop fires
  at its minute and not twice per slot, and not while busy; the status line shows a page made out of date; the hooks
  refuse a finish on an out-of-date page, a tracker write, a main-thread code edit and an opus build dispatch, and
  allow a sonnet subagent's edit. Each refusal and fire is logged.
- A live sandbox (scratch repo, three sessions started with the root as `--plugin-dir`, levels L1, L2, L3): after a
  restart each loop fires (mod.log), the status line flags a page made out of date, and the hooks refuse. A
  folder-trust prompt for a new folder is the owner's to answer; if it blocks, that step is a human step named in
  Waiting on, and the plugin tests stand as the proof meanwhile.

## Build steps (each Model: sonnet)

1. Fold the mod into the root plugin (section 1). 2. Levels, loops, busy handling, logging (section 2). 3. Status line
(section 3). 4. Hooks and the core's chain gate (section 4). 5. The L1 skill and the sweep text (section 5). 6. Plugin
tests and the live sandbox (section 6). Then the fresh-context review (opus), the PR, the chain.
