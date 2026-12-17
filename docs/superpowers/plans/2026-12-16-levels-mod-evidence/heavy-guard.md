# Evidence: the heavy guard (hooks/heavy_guard.py)

The PR body names the commit these ran on. Everything below is synthetic or described in words: the tests use temp repos
and a made-up list; the live runs on the owner's real list are described, not pasted.

## Plugin loading: no `hooks` key needed

`hooks/hooks.json` at the plugin root is loaded by Claude Code on its own. Sources, both in the plugin store of the machine
this was built on:

- the official `learning-output-style` plugin: its `.claude-plugin/plugin.json` has only name, version, description and
  author; `hooks/hooks.json` carries a `SessionStart` hook with
  `"command": "bash \"${CLAUDE_PLUGIN_ROOT}/hooks-handlers/session-start.sh\""`.
- the `warp` plugin: same shape, no `hooks` key in `plugin.json`.
- the official plugin-dev skill (`hook-development/SKILL.md`, "Plugin Hook Configuration"): "In plugins, define hooks in
  `hooks/hooks.json`". The file uses the wrapper form `{"hooks": {"PreToolUse": [...]}}`.

`claude --help` documents nothing on this. Not run: an install of this plugin into a live session.

## Live runs, on the owner's machine, with the real list

The hook script was fed hook JSON on stdin (`echo '<json>' | python3 hooks/heavy_guard.py`) with `cwd` set to a worktree
of a repo the real list names, and the real list read from its default place (nothing the list names was run):

- `make pre-queue`: refused, naming the list line and `heavy <worktree> make pre-queue`.
- `heavy <worktree> make pre-queue`: allowed (no output).
- `bun test 2>&1 | tail -40`: refused (the redirection no longer hides `bun test`).
- `node /x/node_modules/.bin/tsc -p tsconfig.json`: refused (the program is found behind `node`).
- `git commit -m "make lint passes"`: allowed (quoted text is data).
- In this repo's worktree (not named by the list): `gitleaks detect --no-banner` refused with the branch-only advice;
  `/opt/homebrew/bin/gitleaks detect --no-banner --redact --log-opts origin/main..HEAD` allowed; `bunx tsc --noEmit` allowed.

Shape of a refusal (the repo's list line and worktree name shown as placeholders):

```
$ echo '{"tool_name":"Bash","tool_input":{"command":"make pre-queue"},"cwd":"<repo-worktree>"}' | python3 hooks/heavy_guard.py
{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "heavy guard: `<list line>` is on the heavy-check list for this repo: run it as `heavy <worktree> make pre-queue` (or `loopkit heavy <worktree> ...`), so one runs at a time."}}
$ echo '{"tool_name":"Bash","tool_input":{"command":"gitleaks detect --no-banner"},"cwd":"<this-repo>"}' | python3 hooks/heavy_guard.py
{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "heavy guard: a full-history gitleaks scan burns every core; scan the branch only: `/opt/homebrew/bin/gitleaks detect --no-banner --redact --log-opts origin/main..HEAD`, and under `heavy <who> ...` where the list names the repo."}}
```

## Tests (Python 3.14, macOS)

```
python3 -W error::DeprecationWarning -m unittest tests/test_heavy_guard.py        -> Ran 45 tests, OK
TZ=UTC python3 -W error::DeprecationWarning -m unittest tests/test_heavy_guard.py -> Ran 45 tests, OK
python3 skills/write-goal/scripts/test_goal_kit.py                                -> goal kit ok
```

The tests need nothing from the machine: a synthetic list in `tests/fixtures/heavy-checks.txt`, temp repos `app` (with a
worktree) and `kit`, a temp HOME, `GIT_CONFIG_GLOBAL=/dev/null`, `GIT_CONFIG_NOSYSTEM=1`. CI runs them on Python 3.10 and
3.14; 3.10 was not run locally.

## Mutation (hand mutations of hooks/heavy_guard.py, one at a time, each reverted with `git checkout`)

Round 4, on the heredoc terminator and the gitleaks subcommand: 5 of 5 killed.

1. terminator read as `\w+` only (so `MSG-END` and `EOF.md` bodies stay): killed
2. a backslash before the terminator (`<<\EOF`) not skipped: killed
3. only the first heredoc of a line cut: killed
4. no heredoc body cut at all: killed
5. gitleaks subcommand read from any word (so `gitleaks dir git` is refused): killed

Round 3, on the quote, escape, comment, parse-error and option code: 11 of 11 killed (two more lived against the first
tests and are fixed: an empty `HEAVY_LOCK` now has a test with a default file; the redundant word `version` was removed
from the gitleaks exemptions, since `gitleaks version` has no `detect` or `git` in it).

1. single quotes not tracked, so `'$(make lint)'` is a command: killed
2. backslash not honoured, so an escaped backtick is a command: killed
3. `#` starts a comment anywhere in a word: killed
4. `$'..'` not masked, so `echo $'it\'s' && make lint` fails to parse and hides the check: killed
5. an unparseable part is dropped instead of read word by word: killed
6. the word-by-word reading does not drop quoted text: killed
7. `timeout --signal` / `--kill-after` take no value: killed
8. `exec -a NAME` takes no value: killed
9. an empty `HEAVY_LOCK` is not the default: killed
10. the hook's own `git` call keeps `GIT_DIR` and the like: killed
11. the bodies of `$( )` not walked: killed

Round 2, on the redirection, heredoc, substitution and wrapper code: 13 of 13 killed.

1. file-descriptor digit before a redirection not dropped: killed
2. a redirection's target not skipped: killed
3. `bun <script>` not read as `bun run <script>`: killed
4. heredoc bodies not cut: killed
5. `command -v` not a lookup: killed
6. `nohup` not stripped: killed
7. `gtimeout` not read as `timeout`: killed
8. `mise exec ... --` not stripped: killed
9. `$( )` inside a word not walked: killed
10. subshell `cd` not restored at `)`: killed
11. `bash`/`sh`/`zsh` not an interpreter for script paths: killed
12. unparseable-text gitleaks fallback ignores `--staged` on its line: killed
13. a non-UTF-8 checks file not caught (the gitleaks rule goes off with it): killed

Round 1, on the list, wrapper and gitleaks code: 17 of 19 killed. Two equivalent mutants live: breaking the
`loopkit heavy` allow clause (a command starting with `loopkit` never matches a list line or gitleaks), and letting
`bun run` fall into the interpreter branch (it adds only a form no list line starts with).

## Found by the third fresh review, fixed here

A heredoc terminator that is not a plain word (`'MSG-END'`, `EOF.md`, `\EOF`) left its body uncut, so a commit message
naming `gitleaks detect` was refused; two heredocs on one line; the gitleaks rule read any word as the subcommand
(`gitleaks dir git`); the README's exemption list did not match the code; the changelog said `hooks/hooks.json` was new
(a Bash entry was added to the file the duplicate-skill guard created). Main (0.14.9, the privacy gate) was merged in; the
privacy checker and its own tests pass on this branch. Each fix has a test; the README lists the remaining forms under
"Not caught" and "Refused although light" (a bash array assignment `arr=(make lint)`).

## Found by the second fresh review, fixed earlier

Single-quoted text and escaped backticks were read as commands (`git commit -m 'run `make lint` first'` was refused); a parse
error inside one substitution switched the whole check off; the tests' git env kept `GIT_DIR` and the like; the README
pointed at a section this README lacks; `#` inside a word was a comment; `timeout --signal KILL`, `exec -a`, an empty
`HEAVY_LOCK`, `gitleaks detect --help`. Each has a test. The reviewer's probe scripts now give no wrong answer except the
listed "Not caught" forms and two light commands that start with a listed line (`sh -n`, `tsc --version`).

## Found by the first fresh review, fixed earlier

Redirections hid the command from a ` $` line; `bun <script>`; heredoc and commit-message text read as commands; a
fallback regex that spanned lines; `command -v`; `nohup`, `gtimeout`, `mise exec`; `$( )` inside double quotes;
`./script.sh`; the subshell `cd`; backslash-newline; a non-UTF-8 checks file; comments; and tests that read the
machine's own list (red on CI).

## Live in a real session (Claude Code 2.1.351, `--plugin-dir`, no install)

One headless session, the plugin loaded from this branch's checkout with `--plugin-dir`, in an empty scratch git repo,
asked to run one harmless command. The hook refused it before it ran; the model saw the reason and the session
recorded a permission denial:

```
$ cd <scratch repo> && claude -p --model sonnet --plugin-dir <this checkout> --allowedTools Bash --output-format json \
    "Run exactly this one Bash command, once, and nothing else: gitleaks detect --source /nonexistent --no-banner . ..."
result: PreToolUse:Bash hook error: heavy guard: a full-history gitleaks scan burns every core; scan the branch only: `/opt/homebrew/bin/gitleaks detect --no-banner --redact --log-opts origin/main..HEAD`, and under `heavy <who> ...` where the list names the repo.
permission_denials: [{"tool_name": "Bash", "tool_input": {"command": "gitleaks detect --source /nonexistent --no-banner ."}}]
```

So a plugin's classic `hooks/hooks.json` loads with no `hooks` key in plugin.json, the deny reaches the model, and
`--allowedTools Bash` does not get past it.
