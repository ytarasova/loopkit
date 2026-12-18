New stdlib kernel-backed Unix domain socket caller identity core and tests for the local A2A daemon.

| Change | Where |
| --- | --- |
| Add stdlib `a2a_daemon/peer.py` (`get_peer_cred`, `snapshot_processes`, `walk_ancestry`, `classify_agent`, `canonicalize_tmux_socket`, `list_tmux_panes`, `resolve_level_session`, `PeerRegistry`) authenticating callers via kernel peer credentials (`LOCAL_PEERTOKEN` / `SO_PEERCRED`), single process-table snapshots with PID-reuse checks, fail-closed intervening-agent detection, and live tmux pane/server ancestry; add integration and unit tests in `tests/a2a/test_peer.py`. | `a2a_daemon/peer.py`, `tests/a2a/test_peer.py` |

Upgrading: nothing to change.
