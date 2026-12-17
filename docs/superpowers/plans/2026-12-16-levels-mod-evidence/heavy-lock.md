# Heavy-check lock evidence: the heavy-check lock with slots, in the kit

The release number is set at merge time. The checks' results and the commit they ran on are in the PR body.

## What changed

- `bin/heavy` (new, executable): `heavy <who> <command...>` and `heavy status`; same slots, queue, owner format and stale
  rules as the hand-made `~/.local/bin/heavy`; default 2 slots; `HEAVY_LOCK`, `HEAVY_SLOTS`, `<lock>.slots`, `HEAVY_POLL`.
  `<who>` is refused (exit 2) when empty or with whitespace or control characters; the owner line is one trimmed line;
  release and stale-clearing remove a slot only while its owner file still holds the expected line.
- The slot is claimed by its owner file, created by bash with noclobber (O_EXCL). `mkdir` from uutils coreutils (Ubuntu
  26.04, the CI runner) succeeds on an existing folder, so two heavies could both take slot 1; that was the red `kit-tests`.
  The hand-made script has that race against itself (its mkdir claim).
- The check runs in its own process group with heavy's stdin, or `/dev/null` when stdin is a terminal (a background group
  reading the tty would get SIGTTIN and hang with the slot held). INT, HUP, TERM go to the whole group; heavy exits 130,
  129 or 143 after it ends. A waiting heavy sends TERM to its poll sleep, so INT ends the wait at once.
- Once the check runs, the owner line's pid is the check's: a SIGKILL to heavy alone leaves the slot held while the check lives.
- `tests/test_heavy.py` (30 tests) and `tests/fixtures/heavy-reference.sh` (copy of the hand-made script); CI runs it in
  `kit-tests`. Waits are event-driven with a ceiling (`HEAVY_TEST_CEILING`, default 120 s); the "still waiting" assertions
  dwell three 1 s polls, since there is no event to wait for. The cross-tool tests wait until the epoch second has moved on.
- README "Heavy checks"; CHANGELOG "Unreleased". plugin.json and `config.py` KIT are main's values: no version bump here.

## Live runs (temp HEAVY_LOCK under mktemp, HEAVY_POLL=1; the real lock was never touched)

```
$ bin/heavy w1 true; echo rc=$?
rc=0
$ bin/heavy w1 sh -c 'exit 7'; echo rc=$?
rc=7
$ echo hi | bin/heavy w cat
hi
```

First come first served across both tools, one slot held by `h1`, waiters started in the order ref (hand-made copy), kit:

```
$ bin/heavy status
slot 1: h1 59663 2026-12-17T05:45:53Z sleep 6
queue: ref 59702 2026-12-17T05:45:54Z sh -c echo ref-ran
queue: kit 59794 2026-12-17T05:45:55Z sh -c echo kit-ran
ref-ran
kit-ran
```

## Mutation check (bin/heavy, one hand mutation at a time, `tests/test_heavy.py` run on each, then reverted)

9 of 11 killed in this round.

| # | Mutation | Result |
| --- | --- | --- |
| A | claim without noclobber (`set -C` removed) | killed (mkdir_that_is_not_exclusive) |
| B | `[ -t 0 ] && exec </dev/null` removed | killed (check_reading_a_terminal) |
| C | owner-line pid rewrite removed | killed (pid_in_owner_line, owner, status, takeover) |
| D | cleanup no longer accepts the rewritten line | killed (8 tests) |
| E | waiting sleep gets the INT instead of TERM | killed (int_to_a_waiter), after the test got a stand-in sleep that ignores INT; bash 3.2 does not ignore it |
| F | the `$!` fallback for a signal between launch and `bg=$!` removed | survived |
| G | `rmdir` after a lost claim or failed write removed | survived |
| 2 | `-lt` to `-le` on free slots | killed |
| 3 | `set -m` removed | killed |
| 6 | default slots 2 to 3 | killed |
| 8 | release ignores the owner-line check | killed |

Survivor F: the window is one instruction wide; a test would need load or a stand-in to land a signal there.
Survivor G: a failed write leaves an empty folder that `stale()` clears after 60 minutes; no test makes the write fail.
Not rerun this round, results from the previous round on the earlier code (unchanged lines): dead ticket not removed,
INT exit code, 60-minute rule, `<who>` check, `sort -n` killed; `<&0` removed (equivalent under `set -m`) and
HEAVY_POLL validation removed survived.

## Second fresh review (NOT CLEAN at 5b9176b): fixes and their mutants

- A: the pid rewrite opened a gap: between the check's death and its heavy's cleanup a waiter saw the slot stale, took it,
  and the holder's late `rm` deleted the new claim (a third run joined; reproduced on ubuntu 26.04 with a delayed `rm`).
  `stale()` now clears a slot only when the same dead owner line was seen on the previous poll (a per-slot array, bash 3.2
  safe). A crashed holder's slot is freed one poll later; the current hand-made script has the same rule, older copies lack it. Third review (delta, at bda0a13): CLEAN; its nits
  are fixed (the cleanup comment and a `ponytail:` note on the one-poll ceiling; the re-check test reaches the re-check
  through a stand-in `find` that takes over on its second call, and deleting the re-check fails it; the delayed-`rm` test
  uses a 2 s delay and a 5 s poll; the fixture is refreshed from the current hand-made script).
- B: cleanup with an empty owner only runs `rmdir`, so a rival's fresh owner file stops it. C: `sig()` takes `$!` only
  when it differs from the value stored before the launch. D: the remaining fixed waits in the tests use the ceiling.
- Mutants on these (ran with `HEAVY_TEST_CEILING=20`): confirmation on the previous poll removed killed (the new
  `slot_is_not_cleared_while_its_holder_is_still_cleaning_up` test: a stand-in `rm` delays the owner file's removal);
  B's `rm -f owner` restored survived (a rival writing between the read and the `rmdir` cannot be landed without load);
  C's `$! != $pre` check removed survived (the same one-instruction window). 1 of 3 killed.

## Gaps

- Not run on Linux or Python 3.10 here; CI runs both. The uutils `mkdir` race is simulated with a stand-in `mkdir`.
- The first CI red was this race; the suite is also bounded now (timeouts on every wait, holders `sleep 30`).
