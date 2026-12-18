The local A2A daemon now serves a Unix domain socket session registry and sender-verification endpoint over `<home>/peer.sock`.

| Change | Where |
| --- | --- |
| Extend `a2a_daemon/peer.py` with `LevelRecord`, `resolve_level_record`, `PeerRegistry.list_sessions`, and card fields; add `a2a_daemon/registry.py` (`SessionRegistry`, `PeerSocketServer`) serving `register`, `list`, `stamp`, and `verify` over `<home>/peer.sock` with `0600` permissions, stale-socket `st_dev`/`st_ino` checks, single-instance locking, 10-minute bounded stamps, and audit logging; wire `PeerSocketServer` into `a2a_daemon/server.py` `serve()`, and add tests in `tests/a2a/test_registry.py`. | `a2a_daemon/peer.py`, `a2a_daemon/registry.py`, `a2a_daemon/server.py`, `tests/a2a/test_registry.py` |
