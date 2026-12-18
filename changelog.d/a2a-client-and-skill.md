New stdlib A2A client CLI, routing skill, and fake-server tests for the localhost A2A daemon.

| Change | Where |
| --- | --- |
| Add stdlib `scripts/a2a.py` (`serve`, `send`, `send --async`, `wait`, `steer`, `cancel`, `status`, `smoke`) with local 8000-character brief cap, `X-Loopkit-Session` and `caller_has_api_key` forwarding, and token redaction; add `skills/a2a/SKILL.md` routing guide and `tests/test_a2a_client.py` stdlib fake-server test suite. | `scripts/a2a.py`, `skills/a2a/SKILL.md`, `tests/test_a2a_client.py` |

Upgrading: nothing to change.
