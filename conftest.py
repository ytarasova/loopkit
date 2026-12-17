"""pytest's side of test_goal_kit.py's main(): the quarantine, read first in the machine's zone, then the owner's zone
for every test (each xdist worker runs this too). The unittest files under tests/ need neither."""
import os
import sys

import pytest

SCRIPTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "skills", "write-goal", "scripts")


SERIAL = {"test_worst_case_lines_are_fast"}  # a CPU-time bound (5 s): run alone, after the parallel run (scripts/run-kit-tests)


@pytest.fixture(autouse=True)
def one_test_at_a_time(request):
    """Each test file used to run in a process of its own, from the repo top; a worker now runs many in a row. So a test
    starts in the repo top (a test that chdir'd into a temp folder it then removed leaves a cwd that no longer exists), and
    the environment it changed (PATH, TZ, GIT_*, FAKE_*) is put back after it."""
    env = dict(os.environ)
    os.chdir(request.config.rootpath)
    yield
    os.chdir(request.config.rootpath)
    os.environ.clear()
    os.environ.update(env)


def pytest_collection_modifyitems(items):
    sys.path.insert(0, SCRIPTS)
    import test_goal_kit

    held = test_goal_kit.quarantine_gate([i.name for i in items])
    test_goal_kit.set_zone()
    for item in items:
        if item.name in SERIAL:
            item.add_marker(pytest.mark.serial)
        if item.name in held:
            item.add_marker(pytest.mark.skip(reason=f"quarantined ({held[item.name][0]}, until {held[item.name][1]})"))
