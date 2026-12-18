#!/usr/bin/env python3
"""Copy a loopkit directory into an adopting repo without any kit tests.

    python3 scripts/copy_kit.py <src> <dst>

Excludes `test_*` files and directories (such as `test_goal_kit.py` and any `test_*`
under `skills/*/scripts`), any `tests` directory (loopkit's `tests/`), and `__pycache__`.
"""

import argparse
import os
import shutil
import sys


def is_kit_test(name: str) -> bool:
    """True when `name` is a kit test file/directory or cache directory that adopters never copy."""
    return name.startswith("test_") or name in ("tests", "__pycache__")


def _ignore(_dirpath: str, names: list[str]) -> set[str]:
    return {name for name in names if is_kit_test(name)}


def copy_kit(src: str, dst: str) -> None:
    """Copy `src` to `dst`, excluding all loopkit test files and test directories."""
    if not os.path.isdir(src):
        sys.exit(f"copy_kit: source directory not found: {src}")
    shutil.copytree(src, dst, ignore=_ignore, dirs_exist_ok=True)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src", help="source loopkit directory (e.g. skills/write-goal or skills)")
    ap.add_argument("dst", help="destination directory in the adopting repo")
    args = ap.parse_args(argv)
    copy_kit(args.src, args.dst)


if __name__ == "__main__":
    main()
