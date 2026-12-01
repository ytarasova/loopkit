# Iteration 1 spike: build-time unknowns

Date: 2026-12-01. Git 2.54.0 (Apple Git-157), Claude Code 2.1.333, Git AI 1.7.7, macOS arm64.
Scratch work lived outside the repo; nothing here is product code.

## Method limit for Steps 1, 2, 8 (read first)

A headless `claude -p --plugin-dir <mod>` session on this machine refuses to load a mod's hooks module:

```
$ claude -p --plugin-dir mod "hi"
spike: hooks module not loaded: only managed plugins and built-in plugins run (allowManagedHooksOnly / disableAllHooks / --safe-mode)
```

A clean config dir and unsetting the child-session variables changed nothing, so the setting comes from policy outside the repo that the spike may not edit. Mod questions were therefore tested with `claude plugin test`, whose kit runs the mod's real module and hooks against the engine's chain, with the engine's `$` ops (`process.run`) standing as stubs the test supplies. This proves the module loads, imports its own `.js` and awaits through the chain. It does not prove the live engine's process runner or turn behaviour. Those rows say so.

## Questions

| # | Question | Result | Evidence |
|---|---|---|---|
| 1 | A mod hook imports a bundled `.js` from its own folder and awaits `$.process.run(["git","--version"])` | confirmed in the test kit; live session not determined | See Step 1 below |
| 2 | `turn.complete` hook can await a 60 s `$.process.run` | confirmed in the kit for chain waiting and in the types for budget; live session not determined | See Step 2 below |
| 3 | Plumbing writes a ref without touching the working folder; a second worktree reads it | confirmed | See Step 3 below |
| 4 | `refs/worktree/loopkit/focus` is per worktree | confirmed | See Step 4 below |
| 5 | Whole-folder hash through a private index | confirmed | See Step 5 below |
| 6 | Git AI installs; agent and hand commits are told apart by their note | confirmed | See Step 6 below |
| 7 | Agent CLI answers non-interactively as JSON | confirmed | See Step 7 below |
| 8a | Agent shell carries `CLAUDECODE=1` | confirmed | See Step 8 below |
| 8b | `command.run` tells the owner's typed input from anything else | confirmed in the types; not observed live | See Step 8 below |

### Step 1: mod runs library

Scratch mod: `.claude-plugin/plugin.json`, `hooks/hooks.json` = `{"modules":["./register.ts"]}` (the path is relative to `hooks/`; at the plugin root the validator says `hooks/register.ts: no such file`), `hooks/lib.js` exporting `gitVersion($)` which does `(await $.process.run(["git","--version"])).stdout.trim()`, and `hooks/register.ts` importing `./lib.js`. `claude plugin validate mod` passes. In `claude plugin test`, the hook ran `gitVersion`; the stub saw `{"argv":["git","--version"]}` and the hook returned `lib=git version stub`. The module also loads with no `process` global (a first draft used `process.env` and failed with `ReferenceError: process is not defined`), so engine code must not touch Node globals inside the mod.

### Step 2: hook can wait

Same hook then awaited `$.process.run(["sleep","60"],{timeoutMs:120000})`. With the stub taking 6 s the chain returned after 6019 ms with the hook's text, so the chain waits for the hook. The types (`HookBudget`) say a hook's 10 s budget stops while a `$` call is in flight, and that `$.process.run` takes a `timeoutMs` up to ten minutes (30 s by default, so the 60 s call must pass `timeoutMs`). Not seen live: whether `claude -p` or the interactive session holds the turn open for it.

### Step 3: refs plumbing

```
$ blob=$(echo '{"k":1}' | git hash-object -w --stdin)
$ tree=$(printf "100644 blob $blob\tstate.json\n" | git mktree)
$ c=$(git commit-tree $tree -m state)
$ git update-ref refs/loopkit/state $c ""          # create (old = empty)
$ git update-ref refs/loopkit/state $c2 $c         # compare-and-swap: ok
$ git update-ref refs/loopkit/state $c $c
fatal: update_ref failed for ref 'refs/loopkit/state': cannot lock ref 'refs/loopkit/state': is at 241a009... but expected 8f41a9e...
$ git status --porcelain      # empty; ls shows only a.txt
$ (cd ../wt2 && git show refs/loopkit/state:state.json)
{"k":2}
```

### Step 4: focus per worktree

```
$ git worktree add -q ../wt2 -b other
$ r=refs/worktree/loopkit/focus
$ b1=$(echo main-focus | git hash-object -w --stdin); git update-ref $r $b1       # in the main worktree
$ (cd ../wt2; b2=$(echo other-focus | git hash-object -w --stdin); git update-ref $r $b2)
$ git cat-file -p $r                                                              # in each worktree
main: main-focus
wt2:  other-focus
$ git for-each-ref refs/worktree      # in main: 30fad90... blob refs/worktree/loopkit/focus
.git/refs/worktree/loopkit/focus
.git/worktrees/wt2/refs/worktree/loopkit/focus
```

### Step 5: whole hash

`G=$(git rev-parse --absolute-git-dir)` (per worktree), then `env GIT_INDEX_FILE=$G/loopkit-index git add -A && env GIT_INDEX_FILE=$G/loopkit-index git write-tree`.

```
untracked b.txt (uncommitted)  2300d2e8acd3cfb75e9f8eb4ccb41906d81b49e3
after committing b.txt         2300d2e8acd3cfb75e9f8eb4ccb41906d81b49e3   SAME
after an edit                  e508af6efdd4680ba341cc94d47f619d72a79a7d   CHANGED
after a new untracked c.txt    9bd3eeb0adfce9c553999a7c2000048fc9e6d8c3   COUNTED
git status --short: " M b.txt" "?? c.txt"; git diff --cached empty (real index untouched)
```

### Step 6: Git AI

The agent commit below came from synthetic checkpoint JSON piped to `git-ai checkpoint`, not from a live agent session. The official source is the `git-ai-project/git-ai` repository (docs at usegitai.com). The installer `install.sh` (302 lines, sha256 `affa8f229ef4dbad7b216e0f8ed878cd4930f35cce9ee48377f21d4a05dfaae4`) was downloaded and read before running: it downloads `git-ai-macos-arm64` from the GitHub release, puts it in `~/.git-ai/bin`, symlinks `~/.local/bin/git-ai`, and runs `git-ai install-hooks --env`, which edits agent settings and shell rc files. To keep that off this machine's real agents, it ran with `HOME` pointed at a scratch folder:

```
$ HOME=<scratch>/home GIT_AI_RELEASE_TAG=v1.7.7 bash install.sh
$ git-ai --version
1.7.7
```

It wrote a Claude `PreToolUse`/`PostToolUse` hook (`git-ai checkpoint claude --hook-input stdin`) and a `[trace2]` socket into the scratch `.gitconfig`, so plain `git` is observed by a background daemon (`git-ai bg status`). Production use installs for real (no `HOME` override) and self-updates.

Agent commit: send `PreToolUse` then `PostToolUse` JSON (`session_id`, `transcript_path`, `cwd`, `tool_name`, `tool_input.file_path`) to `git-ai checkpoint claude --hook-input stdin` around the file write, then `git commit`. Hand commit: plain edit and commit.

```
$ git notes --ref=ai list <agent sha>   -> 6d4b2d789adee28427e994142ff073cd95793d2e   (a note blob id)
$ git notes --ref=ai list <hand sha>    -> 675f03a823b15d17b4d4d7b024da6abd2b7b82e1
$ git notes --ref=ai show <agent sha>
agent.txt
  s_e25e1af58555c8::t_5fd92b79575001 1-3
---
{"schema_version":"authorship/3.0.0","git_ai_version":"1.7.7","base_commit_sha":"<agent sha>","prompts":{},
 "sessions":{"s_e25e1af58555c8":{"agent_id":{"tool":"claude","id":"s1","model":"unknown"},"human_author":"<redacted>"}}}
$ git notes --ref=ai show <hand sha>
hand.txt
  h_a9f42b0aca4fad 1
---
{... "humans":{"h_a9f42b0aca4fad":{"author":"<redacted>"}}}
$ git-ai stats <agent sha> --json -> ai_additions 3, human_additions 0;  <hand sha> -> human_additions 1
```

Every commit gets a note, so "has a note" does not separate them. Agent-written lines show as `<session>::<turn> <line ranges>` before the `---` and a `sessions` key; hand-written ones show `h_...` and a `humans` key. Notes can take a few seconds to appear after the commit (daemon); the test slept 4 s.

### Step 7: model argv

```
$ claude -p --output-format json --no-session-persistence "Reply with exactly: {\"ok\":true}"
{"type":"result","subtype":"success","is_error":false,"result":"{\"ok\":true}","total_cost_usd":0.1727382,"duration_ms":728,"usage":{...},"session_id":"...", ...}
```

Text is `.result` (a string); cost is `.total_cost_usd`; failure is `.is_error` true or `.subtype` other than `success`. `--json-schema <schema>` exists for structured output.

### Step 8: markers

```
$ env | grep CLAUDECODE
CLAUDECODE=1
```

Also present in the agent's shell: `CLAUDE_CODE_ENTRYPOINT=cli`, `CLAUDE_CODE_SESSION_ID`. For `command.run`, the types give `e.origin` (`PromptOrigin`): `{ kind: "composer" }` is "the user's own gesture at the terminal, as the engine stamped it (never presumed from an unstamped command)"; other kinds are `bridge`, `sdk`, `task-notification`, `scheduled-trigger`, `peer`, `plugin` (a mod's own `$.command.run`), and a channel the engine cannot attest arrives as `unclassified`. In the test kit `origin` is undefined (the kit does not stamp it), so the live value was not observed; a mod must treat anything but `kind === "composer"` as not the owner.

## Decisions

- mod-runs-library: yes (test kit, stubbed process.run; recheck live in Task 11)
- hook-can-wait: yes (test kit; recheck live)
- refs-plumbing: works
- focus-per-worktree: works
- whole-hash: works
- git-ai-install: `curl -fsSL https://raw.githubusercontent.com/git-ai-project/git-ai/v1.7.7/install.sh -o install.sh` (pinned to the v1.7.7 tag; byte-identical to the main-branch copy read in the spike, sha256 above; read it), then `GIT_AI_RELEASE_TAG=v1.7.7 bash install.sh` (spike ran it with `HOME` set to a scratch folder)
- git-ai-version: 1.7.7
- git-ai-note: every commit has a note under `refs/notes/ai`; an agent commit's note has a `sessions` key and `<session>::<turn> <ranges>` lines, a hand commit's has only `humans`
- model-argv: `claude -p --output-format json --no-session-persistence "<prompt>"` (text in `.result`, cost in `.total_cost_usd`)
- agent-marker: `CLAUDECODE` (value `1`)
- owner-origin: `origin.kind = "composer"` (typings only; not observed; until observed live, Task 11 treats /loopkit as the agent unless origin.kind === "composer")

Open items for Task 11: re-check `mod-runs-library` and `hook-can-wait` in a live session where mod hooks load (the policy block above), and re-check `owner-origin` with a typed `/loopkit`. If a live check fails, the fallbacks in the brief apply (`loopkit` through `$.process.run`; `turn-end` detached; `/loopkit` recorded as the agent).
