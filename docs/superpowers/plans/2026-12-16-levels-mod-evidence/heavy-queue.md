# bin/heavy: queue order and cleanup window (evidence)

Branch `kit/0.14-heavy-cleanup`. Main's CI was red at `tests/test_heavy.py:354`
(`assertFalse(started3.exists())  # no double hold`), on Python 3.14 only.

## Cause 1: the queue sorted tickets as text on an epoch tie

Tickets are `<epoch>-<pid>`. `sort -n` reads only the leading number (the epoch); on a tie it compares the whole name as
text, so `E-10010` sorts before `E-9990`. When h2's pid is just below a power of ten and h3's is at or above it, h3 queues first.

```
$ printf '7-10\n7-9\n' | sort -t- -k1,1n -k2,2n
7-9
7-10
$ printf '7-10\n7-9\n' | sort -n
7-10
7-9
```

(macOS `sort 2.3-Apple`; the fix is the first line.) The old `test_status_lists_slots_then_queue_in_order` encoded the bug:
it expected `5-12` before `5-2`. It now expects `5-2` first, and adds `7-9` before `7-10`.

## Cause 2: a one-poll window while the holder cleans up

The check's pid dies before its heavy has removed the owner file. A waiter that saw the dead pid on two polls in a row cleared
the slot, and the holder's late `rm` then deleted the new claim. Fix: once the check runs, owner line 2 names heavy itself,
`<pid>@<ps -o lstart= without whitespace>`: one field, so the hand-made script's `awk '{print $2}'` still reads the check's pid
from line 1. While the check pid is dead, that heavy keeps the slot only while its pid is alive **with the recorded start
time** (a reused pid has another start, so it counts as dead; our own pid never counts). Backstop for a pid that cannot be
checked (no `ps`, a bare pid from an older copy's line 2) or a stopped heavy: at most `HEAVY_HOLD_POLLS` (default 30) polls.
A dead slot is then cleared on the second poll that sees the same line. The review's finding (pid reuse after a SIGKILLed
heavy, or a stopped one, holding the slot for as long as that pid lives) is fixed at its cause by the start time, with the bound
behind it.

## Red first

Round 1 (new tests on main's `bin/heavy`): 5 failed (queue order 7-10 before 7-9; h2 took the slot while h1's cleanup was
gated; a waiter took a slot whose heavy pid is alive; `status` printed the pid line; the owner had one line).

Round 2 (new tests on the round-1 `bin/heavy`): `test_live_heavy_pid_with_the_recorded_start_keeps_the_slot`,
`test_heavy_pid_equal_to_the_waiters_own_pid_is_ignored` and the bare-pid case of
`test_backstop_clears_a_slot_whose_heavy_pid_cannot_be_checked` failed. The mismatched-start and `@` reference-waiter tests
pass on both (they guard the new rule and the interop).

Round 3 (new tests on the round-2 `bin/heavy`, the code of `9743e5b`): `test_start_time_is_compared_in_one_timezone_and_locale`
(holder in New York time and a German LANG, waiter in UTC and `LC_ALL=C`, both using the real `ps`, the holder past its check
and held in cleanup by the gated `rm`) failed with the waiter taking the slot; `test_status_says_cleanup_pending_...` and
`test_status_shows_only_the_first_owner_line` failed (no status suffix yet). Why: `ps -o lstart=` prints in the caller's
time zone and locale (`Thu 17 Dec 07:15:37 2026` in New York, `Thu 17 Dec 12:15:37 2026` in UTC, `Do. 17 Dez. 12:15:37 2026`
with `LC_ALL=de_DE.UTF-8`), so a holder and a waiter read different strings. Fix: both ends run `LC_ALL=C TZ=UTC ps -o lstart=`.

`heavy status` shows ` [cleanup pending]` when the slot's check pid is dead and line 2's heavy is alive. It cannot say
"overdue": status is a separate process and does not know how many polls a waiter has counted, so the stateless condition is
the true one.

## Live run, temp lock, gated cleanup holds the slot

`HEAVY_LOCK` in a temp dir, 1 slot, poll 1 s, `tests/fixtures/gated-rm.sh` as `rm` on h1's PATH (it stalls on `*/owner` until
`go` exists). h1 runs `true`; h2 queues behind it. (Round 1; line 2 then held the bare pid, now `<pid>@<start>`.)

```
$ cat owner   # h1 check has ended, its cleanup is stuck in rm
h1 45802 2026-12-17T11:21:22Z true
45764
$ heavy status  # 4 s (4 polls) later
slot 1: h1 45802 2026-12-17T11:21:22Z true
queue: h2 45830 2026-12-17T11:21:22Z touch <tmp>/started2
started2 exists: no
-- touch go --
h1 exit 0
h2 exit 0
started2 exists: yes
taking-over lines: 0
```

## Fixture and installed script

`tests/fixtures/heavy-reference.sh` changed on two lines only: its two `sort -n` became `sort -t- -k1,1n -k2,2n`, as the
hand-made installed script now has. Remaining differences from the installed script (`diff`): the fixture's extra header
comment line, a public example name in its header (`my-feature-lint` against a private worktree name), and one comment on
the queue-order line that the installed copy words as "(epoch, then pid, each as a number)". No code differs.

## Results

- `bash -n bin/heavy` ok, `shellcheck bin/heavy` clean.
- `python3 tests/test_heavy.py`, 39 tests: OK twice in a row on the round-2 code (round 1: six runs in a row OK, three with
  `TZ=` empty, three with `TZ=UTC`). Python 3.14.5, macOS.
- Interop: the reference waiter waits on a two-line owner with a bare line 2 and with an `<pid>@<start>` line 2.
- Status of older copies: they print the whole owner file, so under a slot the new kit holds they show a `<pid>@<start>` line;
  noted in the CHANGELOG.

Round 4 (a review's last findings): `test_the_hold_count_starts_again_when_the_owner_line_changes` steps a waiter through its
polls with a gated `sleep` (`tests/fixtures/gated-sleep.sh`: the n-th call touches `tick.n`, then waits for `go.n`), with
`HEAVY_HOLD_POLLS=3`: owner A is counted on polls 1 and 2, the owner file then becomes B, and the waiter must still be holding B
after poll 5. Without the per-owner restart it clears B on poll 5. A subtest adds a live line-2 pid with another recorded
start (a reused pid): no status suffix. The "taking it over" message prints owner line 1 only. The hold bound reads "about
5 minutes at the default 10 s poll" (30 polls), not 150 s.

## Mutation: 16 of 16 killed (9 in round 2, 5 in round 3, 2 in round 4)

Round 4 mutants: the per-owner restart line deleted (`AssertionError: 0 is not None`: the waiter had cleared B), and the
restart without recording the owner (the count restarts every poll, so the bound is never reached and the final wait fails);
both killed by `test_the_hold_count_starts_again_when_the_owner_line_changes`.

Round 3 mutants: (a) the writer's `ps` without `LC_ALL=C TZ=UTC`, killed by the New-York-holder test; (b) the reader's `ps`
without it, killed by the Tokyo-waiter test; (c) both, killed by both; (d) `status` suffix without the heavy-alive condition,
(e) without the check-dead condition, both killed by `test_status_says_cleanup_pending_only_when_...`.

### Round 2 table

Each mutant is a copy of `bin/heavy` run with `HEAVY_BIN=<mutant> python3 tests/test_heavy.py`.

| # | Mutant | Killed by |
| --- | --- | --- |
| 1 | `sort -n` instead of the keys | test_status_lists_slots_then_queue_in_order |
| 2 | the heavy-pid check off (`false`) | test_live_heavy_pid_with_the_recorded_start_keeps_the_slot, test_owner_with_dead_check_but_live_heavy_pid_is_not_taken_over, test_slot_is_not_cleared_while_its_holder_is_still_cleaning_up |
| 3 | `NR==3` in the line-2 read | the same three |
| 4 | status `cat` instead of `head -n1` | test_status_shows_holder, test_status_shows_only_the_first_owner_line |
| 5 | the two-poll rule line deleted | test_slot_changed_between_check_and_clear_is_not_cleared |
| 6 | line 2 not written | 10 tests, among them test_owner_is_one_trimmed_line_without_control_characters |
| 7 | the start-time compare dropped | test_live_pid_with_another_start_time_is_a_reused_pid_and_the_slot_is_cleared |
| 8 | the backstop bound dropped | test_backstop_clears_a_slot_whose_heavy_pid_cannot_be_checked |
| 9 | the own-pid (`$$`) ignore dropped | test_heavy_pid_equal_to_the_waiters_own_pid_is_ignored |
