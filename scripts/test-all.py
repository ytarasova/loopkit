#!/usr/bin/env python3
"""Run the kit's whole suite at once: python3 scripts/test-all.py [-j N]

STEPS is the one list of what the suite is; ci.yml's kit-tests job runs this script and nothing else. Each step is its own
process, at most N at a time (default: the CPU count, at most 8; -j 1 runs them one after the other, in the order listed,
unsplit). A step's output is kept and printed whole only if it fails. Each step prints its wall time, then the total; the exit
code is 1 if any step failed. test_goal_kit.py spreads its own tests over N processes (--jobs N), and a unittest step with a
shard count above 1 is split into that many processes by test, each running its share of `python -m unittest <test ids>`.
"""
import os
import subprocess
import sys
import time
import unittest
from concurrent.futures import ThreadPoolExecutor, as_completed

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W = "-W", "error::DeprecationWarning"
STEPS = (  # (name, python arguments, shards); the longest first, so the shortest fill the gaps
    ("test_goal_kit", ("skills/write-goal/scripts/test_goal_kit.py",), 1),
    ("test_heavy", ("tests/test_heavy.py",), 4),
    ("test_release", (*W, "-m", "unittest", "tests/test_release.py"), 3),
    ("test_shell_guard", (*W, "-m", "unittest", "tests/test_shell_guard.py"), 2),
    ("test_level", (*W, "-m", "unittest", "tests/test_level.py"), 1),
    ("test_heavy_guard", (*W, "-m", "unittest", "tests/test_heavy_guard.py"), 1),
    ("test_skill_guard", (*W, "-m", "unittest", "tests/test_skill_guard.py"), 1),
    ("test_dispatch_guard", (*W, "-m", "unittest", "tests/test_dispatch_guard.py"), 1),
    ("test_page_gate", (*W, "-m", "unittest", "tests/test_page_gate.py"), 1),
    ("test_code_edit_guard", (*W, "-m", "unittest", "tests/test_code_edit_guard.py"), 1),
    ("test_linear_guard", (*W, "-m", "unittest", "tests/test_linear_guard.py"), 1),
    ("test_hive", (*W, "-m", "unittest", "tests/test_hive.py"), 1),
    ("test_test_all", (*W, "-m", "unittest", "tests/test_test_all.py"), 1),
    ("privacy_test_check", (*W, ".github/privacy/test_check.py"), 1),
)


def test_ids(path: str) -> list:
    """The ids of every test in a tests/ file, as `python -m unittest` takes them."""
    sys.path.insert(0, ROOT)
    suite = unittest.defaultTestLoader.loadTestsFromName(path[:-3].replace("/", "."))
    found, todo = [], [suite]
    while todo:
        for t in todo.pop():
            todo.append(t) if isinstance(t, unittest.TestSuite) else found.append(t.id())
    return sorted(found)


def pieces(jobs: int) -> list:
    """(label, python arguments) for each process to run: a step as it is, or its tests dealt out over its shards."""
    out = []
    for name, args, shards in STEPS:
        if name == "test_goal_kit" and jobs > 1:
            args = (*args, "--jobs", str(jobs))
        if shards > 1 and jobs > 1:
            ids = test_ids(args[-1])
            head = (*W, "-m", "unittest")  # test_heavy.py is run as a script; its tests are the same either way
            for i in range(min(shards, len(ids))):
                out.append((f"{name} {i + 1}/{shards}", (*head, *ids[i::shards])))
        else:
            out.append((name, args))
    return out


def run_piece(label: str, args: tuple) -> tuple:
    start = time.monotonic()
    p = subprocess.run([sys.executable, *args], cwd=ROOT, capture_output=True, text=True)
    return label, p.returncode == 0, time.monotonic() - start, p.stdout + p.stderr


def main(argv: list) -> int:
    jobs = min(os.cpu_count() or 1, 8)
    if "-j" in argv:
        jobs = max(1, int(argv[argv.index("-j") + 1]))
    start = time.monotonic()
    failed = []
    with ThreadPoolExecutor(jobs) as pool:
        for future in as_completed([pool.submit(run_piece, *p) for p in pieces(jobs)]):  # each as it ends
            label, ok, seconds, output = future.result()
            print(f"{'ok  ' if ok else 'FAIL'} {label:<24} {seconds:6.1f} s", flush=True)
            if not ok:
                failed.append(label)
                print(f"--- {label} output ---\n{output}--- end of {label} ---", flush=True)
    print(f"{'FAILED: ' + ', '.join(failed) if failed else 'all ok':<29} {time.monotonic() - start:6.1f} s total ({jobs} at a time)")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
