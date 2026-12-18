The A2A client gains `sessions`, `register`, `stamp` and `verify` commands that talk to the daemon's peer socket.

| Change | Where |
| --- | --- |
| Add `sessions` (table of live registered sessions), `register`, `stamp --to NAME (--text-file F \| --sha256 HEX)` (hashes the exact UTF-8 bytes) and `verify (--text-file F \| --sha256 HEX) --sender-pid PID` (exit 0 above, 3 not_above, 4 unknown, 1 refused) to the stdlib client; the socket must be owned by the caller and not group or world accessible, replies are capped at 64 KiB with 5 s timeouts, and an odd verify answer fails closed to `unknown`. Document the four commands and the fail-closed rule in the a2a skill, and cover them with fake-socket tests. | `scripts/a2a.py`, `skills/a2a/SKILL.md`, `tests/test_a2a_client.py` |
