`heavy` picks its lock per repo, so no session has to remember `HEAVY_LOCK`.

| Change | Where |
| --- | --- |
| `lock=<name>` on a `[repo <path>]` header of the default base's checks file (beside `cap=`, either order) gives that repo its own lock: slots, queue, log and checks (so caps) are `<dir of the default base>/<name>.*`. `HEAVY_LOCK` still wins; a name that is not a plain file name is ignored with one stderr line. | `bin/heavy`, `README.md`, `tests/test_heavy.py` |
| The heavy guard ignores a trailing `lock=<name>` like `cap=<n>`. | `hooks/heavy_guard.py`, `tests/test_heavy_guard.py` |

