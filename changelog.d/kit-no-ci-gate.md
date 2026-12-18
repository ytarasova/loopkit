Remove CI check waits and gates from merging and releasing (CI workflows run as information only).

| Change | Where |
| --- | --- |
| Drop 15-minute PR and main check waits in release.py | `scripts/release.py` |
| Publish releases directly after version commit without awaiting checks job | `.github/workflows/release.yml` |
| Replace CI merge gates with local verification (CI informational only) | `skills/adopt/CONSTITUTION.md` |

Upgrading: no manual action needed. Merging and releasing no longer wait on CI checks; workflows continue to run for information only.

