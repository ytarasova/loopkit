`claude` tasks in `a2a_daemon` now run through the Claude Agent SDK on the owner's subscription login only: the backend refuses to start while an API key, a paid-provider variable or unsafe user settings are present, runs the child with a strict allowlisted environment so the daemon token is kept out of its reach, and loads only user settings (never project or local ones).

| Change | Where |
| --- | --- |
| Add the login-only Claude backend (`claude-agent-sdk`), its preflight checks, sandbox and permission settings, and fake-client tests; wire it as the default `claude` backend in `a2a_daemon/server.py`. | `a2a_daemon/claude_backend.py`, `a2a_daemon/server.py`, `a2a_daemon/types.py`, `a2a_daemon/requirements.txt`, `tests/a2a/` |

Upgrading: nothing to change.
