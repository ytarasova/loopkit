A released section now holds the whole change note: it lost its first lines when a note quoted scriv's own marker, and ran into the next heading.

| Change | Where |
| --- | --- |
| `release.py` hides scriv's marker text in a fragment while scriv collects (scriv cut the fragment at it), and leaves one blank line before the next `## ` heading. The `## 0.14.68` and later sections lost lines this way; they are restored from the squashed fragments. | `scripts/release.py`, `CHANGELOG.md`, `tests/test_release.py` |

### Upgrading from <prev>

Nothing to change.
