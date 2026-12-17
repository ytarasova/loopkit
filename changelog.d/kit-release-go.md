`release.py <n>` refuses a PR the project orchestrator (L2) has labelled `hold`.

| Change | Where |
| --- | --- |
| Before anything else (before its first `git fetch`, the checks wait and the merge), `release.py <n>` reads the PR's labels, and reads them again right before `gh pr merge`: `hold` (any case) refuses with `PR #<n> is on hold: ask the L2`; labels it cannot read refuse with `PR #<n>: cannot read its labels, so it may be on hold: ask the L2`. `--dry-run` prints `hold: yes|no|unknown` and goes on; `--post-merge` and the resume of a merged PR never read labels. The L2 sets and clears `hold`; an L3 never removes it. | `scripts/release.py`, `README.md` ("Releasing"), `tests/test_release.py` |

