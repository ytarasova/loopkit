New `a2a_daemon` localhost A2A server shell with caller checks, per-backend queues, and append-only audit logging.

| Change | Where |
| --- | --- |
| Add `a2a_daemon/server.py` (official `a2a-sdk==1.4.1` on `127.0.0.1:7401` with `proxy_headers=False`, outermost Origin/Host/Bearer-token/64 KiB middleware, strict task metadata and text-only/8000-char brief checks, `allow.txt` and recursive `.env` guards, `ANTHROPIC_API_KEY` and opus checks, 2-`claude`/4-`agy` queues with 10-minute timeout, `0600` output and `audit.jsonl` logging, and stub backend), pinned `a2a_daemon/requirements.txt`, live-server tests under `tests/a2a/`, and the `a2a-tests` CI job. | `a2a_daemon/server.py`, `a2a_daemon/requirements.txt`, `tests/a2a/test_server.py`, `.github/workflows/ci.yml` |

Upgrading: nothing to change.
