| Change | Where |
| --- | --- |
| `scripts/run-kit-tests [pytest arguments]` (one command) runs the kit's suite in parallel: `pytest -n auto -m "not serial"`, then the tests marked `serial` alone. It uses the python3's own pytest when that has pytest and pytest-xdist (CI installs them, pinned), else `uvx` with the same pins. `pytest.ini` collects `tests/test_*.py`, `.github/privacy/test_check.py` and test_goal_kit.py's `*_test` functions, with DeprecationWarning an error as before. pytest and pytest-xdist are dev-only: the kit stays stdlib. | `scripts/run-kit-tests`, `pytest.ini`, `.github/workflows/ci.yml` |
| `conftest.py`: each test starts in the repo top with its environment put back after it; test_goal_kit.py's tests run in the owner's zone and honour its quarantine; the privacy worst-case-line timing test (5 s of CPU) is marked `serial`. The long walk through the templates and scripts is its own test, `kit_flow_test`; `python3 test_goal_kit.py` is unchanged (it prints `goal kit ok` last). | `conftest.py`, `skills/write-goal/scripts/test_goal_kit.py` |
| Three test fixes the parallel run showed: `ps -ww` in test_heavy.py (no cut at 80 columns), and the dispatch guard test reading `VmHWM` on Linux (`ru_maxrss` is inherited across exec). | `tests/test_heavy.py`, `tests/test_dispatch_guard.py` |
| ci.yml: kit-tests installs pytest and pytest-xdist and runs `scripts/run-kit-tests` instead of the 12 steps; its concurrency group is the PR number, or the version commit release.yml calls it with, or the commit for a push to main, so pushes to main never queue behind each other. | `.github/workflows/ci.yml` |

Upgrading: nothing to change. A new `tests/test_*.py` file is collected without a step to add.

