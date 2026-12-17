Ready PRs merge back to back and release as one version: a PR no longer edits `CHANGELOG.md`, it adds one fragment file, and `release.py <pr>` no longer needs the head to contain `main`.

| Change | Where |
| --- | --- |
| A PR's change note is one file under `changelog.d/` (any unique name). `release.py --post-merge version` collects the fragments with a pinned `scriv` (`uvx scriv==1.8.2 collect`, config in `changelog.d/scriv.ini`) into the new `## 0.14.N` section and deletes them; a `## Unreleased` section still works, and with both everything lands in one section. "Nothing to release" now means no fragment and no `## Unreleased`. The version commit's diff check accepts only the collected section (and the removed fragment files) next to the version lines and gate markers. | `scripts/release.py`, `changelog.d/scriv.ini`, `CHANGELOG.md` (one `<!-- scriv-insert-here -->` marker) |
| `release.py <pr>` drops the "head must contain origin/main" refusal. It requires GitHub to call the PR `MERGEABLE` (`UNKNOWN` is asked again a few times, bounded) and its checks green on the unchanged head, then squashes pinned to that head. Main's CI on the combined tree, in the release workflow, is the batch check; a red main means reverting the PR at fault. | `scripts/release.py` |
| The release workflow installs `uv` (`astral-sh/setup-uv`, pinned by sha) for the version step. Its `publish` job, with `statuses: write` for that job only, posts a `release/checks` commit status on the version commit linking the run (the called `ci.yml`'s check runs attach to the squash commit); a failed post fails the job. | `.github/workflows/release.yml` |
| `changelog.d/*.md` counts as not-code, like `CHANGELOG.md`, so a docs-only PR with a fragment can still claim R0. | `.claude/loopkit.json` |
| The Releasing section says all of this; the tests run the real `scriv` for fragments, a mix with `## Unreleased`, two PRs squashed back to back, a head behind main, a conflicting PR and the diff self-check. | `README.md`, `tests/test_release.py` |

### Upgrading from <prev>

Write your change note as `changelog.d/<branch>.md` (`uvx scriv==1.8.2 create`, or by hand) instead of under `## Unreleased`. The `release` workflow runs `uvx`; the runner gets it from `setup-uv`. Keep the `<!-- scriv-insert-here -->` line under the title of `CHANGELOG.md`.
