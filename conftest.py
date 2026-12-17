"""pytest's side of test_goal_kit.py's main(): the quarantine, read first in the machine's zone, then the owner's zone
for every test (each xdist worker runs this too). The unittest files under tests/ need neither."""
import os
import sys

import pytest

SCRIPTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "skills", "write-goal", "scripts")


def pytest_collection_modifyitems(items):
    sys.path.insert(0, SCRIPTS)
    import test_goal_kit

    held = test_goal_kit.quarantine_gate([i.name for i in items])
    test_goal_kit.set_zone()
    for item in items:
        if item.name in held:
            item.add_marker(pytest.mark.skip(reason=f"quarantined ({held[item.name][0]}, until {held[item.name][1]})"))
