#!/usr/bin/env python3
"""loopkit rotate warning: a UserPromptSubmit hook. In an L2 or L3 session (level.py), when the session's first transcript
timestamp is more than `rotate_hours` (.claude/loopkit.json, default 4; a non-number, a bool or a value <= 0 is the default)
hours ago, prints one line that Claude Code adds as context: write the hand-over at the next merge and ask the parent to
rotate. Warning only: it never blocks and always exits 0. Silent with no level (L0, L1 included), no transcript_path, a
missing, empty or unreadable transcript, a first line that is not JSON or has no timestamp. It reads only the first line of
the transcript, at most 1 MiB (transcripts reach hundreds of MB). Writes nothing, not even a .pyc.
"""

import sys

sys.dont_write_bytecode = True  # before the imports below: a hook writes no file, not even a .pyc

import json  # noqa: E402
import os  # noqa: E402
import subprocess  # noqa: E402
from datetime import datetime, timezone  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from level import level  # noqa: E402

DEFAULT_HOURS = 4
HEAD_BYTES = 1 << 20  # the first line, no more
GIT_SECONDS = 10


def rotate_hours(cwd):
    try:
        top = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, cwd=cwd,
                             timeout=GIT_SECONDS).stdout.strip()
        with open(os.path.join(top or cwd, ".claude", "loopkit.json"), encoding="utf-8") as f:
            v = json.load(f)["rotate_hours"]
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        return DEFAULT_HOURS
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) and 0 < v < 1e6 else DEFAULT_HOURS


def started(path):
    """The transcript's first timestamp as an aware datetime, or None."""
    with open(path, "rb") as f:
        head = f.readline(HEAD_BYTES)
    ts = json.loads(head)["timestamp"]
    t = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def decide(data, now=None):
    cwd = data.get("cwd") or os.getcwd()
    lv = level(cwd)
    if not lv or lv["level"] not in ("L2", "L3") or not data.get("transcript_path"):
        return None
    hours = rotate_hours(cwd)
    t = started(data["transcript_path"])
    age = ((now or datetime.now(timezone.utc)) - t).total_seconds() / 3600
    if age > hours:
        n = int(hours) if float(hours).is_integer() else hours
        return f"this session is past {n} h: at the next merge, write the hand-over and ask your parent to rotate you"
    return None


def main():
    try:
        out = decide(json.load(sys.stdin))
    except Exception:  # silent: a warning hook must never get in the way
        return 0
    if out:
        print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
