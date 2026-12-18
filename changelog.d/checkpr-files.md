Paginate PR changed files through `gh api` in `check-pr.py` instead of truncating at 100 files, failing when the API call fails or reaches GitHub's 3000-file limit.

| Change | Where |
| --- | --- |
| Paginate `repos/<owner>/<repo>/pulls/<n>/files` via `gh api --paginate` using the PR's `url`, drop the 100-file warning, and fail on API errors or at 3000 files | `skills/write-goal/scripts/check-pr.py` |
| Test user guide and surface checks past 100 files, `gh api` failure, and the 3000-file cap | `skills/write-goal/scripts/test_goal_kit.py` |

Upgrading: no manual action needed.
