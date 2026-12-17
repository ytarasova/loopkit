# bin/heavy: queue order and cleanup window (evidence)

Branch `kit/0.14-heavy-cleanup`, on main `7f2217d` (0.14.18). Main's CI was red at `tests/test_heavy.py:354`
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
the slot, and the holder's late `rm` then deleted the new claim. Fix: once the check runs, owner line 2 is heavy's own pid
(`$$`, alive until its EXIT trap ends). A slot is stale only when both the check's pid (line 1, field 2) and line 2 are dead.
A one-line owner (an older copy) keeps the two-poll rule.

## Red first (new tests on the old code)

Run on `7f2217d`'s `bin/heavy` with the new tests: 5 failed.

```
FAIL: test_status_lists_slots_then_queue_in_order            (7-10 before 7-9)
FAIL: test_slot_is_not_cleared_while_its_holder_is_still_cleaning_up   (h2 started while h1's cleanup was gated)
FAIL: test_owner_with_dead_check_but_live_heavy_pid_is_not_taken_over  (waiter took the slot)
FAIL: test_status_shows_only_the_first_owner_line            (status printed the pid line)
FAIL: test_owner_is_one_trimmed_line_without_control_characters        (one line, no line 2)
```

`test_owner_with_both_pids_dead_is_taken_over` and the reference-waiter test pass on both (they guard the other direction
and the interop).

## Live run, temp lock, gated cleanup holds the slot

`HEAVY_LOCK` in a temp dir, 1 slot, poll 1 s, `tests/fixtures/gated-rm.sh` as `rm` on h1's PATH (it stalls on `*/owner` until
`go` exists). h1 runs `true`; h2 queues behind it.

```
$ cat owner   # h1 check has ended, its cleanup is stuck in rm
h1 45802 2026-12-17T11:21:22Z true
45764
$ heavy status  # 4 s (4 polls) later
slot 1: h1 45802 2026-12-17T11:21:22Z true
queue: h2 45830 2026-12-17T11:21:22Z touch <tmp>/started2
started2 exists: no
h2 stderr so far:
heavy: waiting, place 1 in the queue; heavy status shows who holds the slots
-- touch go --
h1 exit 0
h2 exit 0
started2 exists: yes
taking-over lines: 0
```

Line 1's pid (45802) is the dead `true`; line 2 (45764) is h1's heavy, still inside `rm`. h2 waited four polls, did not take
the slot, and ran only after the cleanup finished, with no "taking it over".

## Results (head: see the PR body; all on Python 3.14.5, macOS)

- `bash -n bin/heavy`: ok. `shellcheck bin/heavy`: clean.
- `python3 tests/test_heavy.py`, 34 tests: OK on six runs in a row (3 with `TZ=` empty, which is UTC, 3 with `TZ=UTC`). Before
  that, three runs failed on my own wrong expectation in the status test (fixed above), not on `bin/heavy`.
- Interop: the reference waiter (`tests/fixtures/heavy-reference.sh`, `awk '{print $2}'`) waits on a two-line owner whose
  field 2 is alive (new test); both cross-order tests still pass. The fixture is unchanged.

## Mutation: 6 of 6 killed

Each mutant is a copy of `bin/heavy` run with `HEAVY_BIN=<mutant> python3 tests/test_heavy.py`.

| # | Mutant | Killed by |
| --- | --- | --- |
| 1 | `sort -t- -k1,1n -k2,2n` back to `sort -n` | test_status_lists_slots_then_queue_in_order |
| 2 | drop the heavy-pid (`hp`) check from stale() | test_owner_with_dead_check_but_live_heavy_pid_is_not_taken_over, test_slot_is_not_cleared_while_its_holder_is_still_cleaning_up |
| 3 | `NR==2` to `NR==3` in the `hp` read | the same two |
| 4 | status `head -n1` back to `cat` | test_status_shows_holder, test_status_shows_only_the_first_owner_line |
| 5 | delete the two-poll rule line | test_slot_changed_between_check_and_clear_is_not_cleared |
| 6 | line 2 (`$'\n'"$$"`) not written | test_owner_is_one_trimmed_line_without_control_characters, test_slot_is_not_cleared_while_its_holder_is_still_cleaning_up |
