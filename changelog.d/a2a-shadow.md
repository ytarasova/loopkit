The A2A daemon can record whether the old hive and its own registry agree on who sent a message, so the two can be compared before the hive is switched off.

| Change | Where |
| --- | --- |
| `verify` accepts an optional `hive` claim (`mark`, `sender`); a valid one is written to the audit line as `hive_mark`, `hive_sender`, `daemon_mark` (the mark a client prints) and `agree`, an invalid one is ignored and noted as `hive: invalid`, and it never changes the answer. The client gains `verify --hive-mark/--hive-sender` and a `shadow-report` command that counts agreement from the last 4 MiB of the audit log. | `a2a_daemon/registry.py`, `scripts/a2a.py`, `skills/a2a/SKILL.md`, `tests/a2a/test_registry.py`, `tests/test_a2a_client.py` |
