Fix quadratic regex rescanning in the privacy checker on long dash-free letter runs, and replace the load-sensitive 5 s ceiling in `test_worst_case_lines_are_fast` with a linear scaling check.

| Change | Where |
| --- | --- |
| Anchor the hyphenated-word regex (`HYPHENATED`) in `_glued()` with `(?<![a-z])` so long dash-free letter runs scan in linear time instead of quadratic time, matching the `issue-prefix` regex. | `.github/privacy/check.py` |
| Replace the 5 s `process_time()` ceiling in `test_worst_case_lines_are_fast` with a best-of-3 scaling check (`t(20000) <= 2 * 4 * t(5000)`) across all four worst-case line shapes, and add `test_hyphenated_lookbehind_matches_old_pattern` proving identical matches across 3,022 fixed and random strings. | `.github/privacy/test_check.py` |

Upgrading: nothing to do; the privacy check's matches are unchanged (a test compares the old and new patterns).

