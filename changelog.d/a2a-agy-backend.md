`agy` tasks in `a2a_daemon` now run through `agy acp` with a daemon-owned settings directory and a permission guard that allows only listed read commands and file-tool writes inside the working folder; every other tool request is refused.

| Change | Where |
| --- | --- |
| Add `AgyBackend` over ACP (`agent-client-protocol==1.1.0`) with an isolated daemon-owned settings dir, deny-by-default permission guard, live steering, process-group cancellation, audit logging, fake-ACP tests, and live smoke script; wire it as the default `agy` backend in `a2a_daemon/server.py`. | `a2a_daemon/agy_backend.py`, `a2a_daemon/server.py`, `a2a_daemon/requirements.txt`, `scripts/agy_smoke.py`, `tests/a2a/` |

Upgrading: nothing to change.
