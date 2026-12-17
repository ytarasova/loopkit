`bin/heavy`'s job log line gains two columns before the command, so lock wait can be summed per repo.

| Change | Where |
| --- | --- |
| The log line gains the enqueue time (UTC ISO) and the wait in whole seconds before the command. Order: who, start, elapsed, rc, load, cap-kill, enqueue, wait, command; `heavy status`'s "last cap hit" reads the new command column. A job that queued also prints `heavy: acquired HH:MM:SS (waited Ns)` on stderr. | `bin/heavy`, `README.md`, `tests/test_heavy.py` |

### Upgrading from 0.14.69

The heavy log line has two new fields before the command (enqueue time, wait seconds): a reader that took the command from field 7 now reads field 9.

