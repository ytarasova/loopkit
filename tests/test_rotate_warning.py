"""Tests for hooks/rotate_warning.py, driven as Claude Code drives it: a subprocess with the hook JSON on stdin.
Synthetic: a temp repo, a temp transcript with timestamps relative to now.

    python3 -W error::DeprecationWarning -m unittest tests/test_rotate_warning.py
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
HOOK = os.path.join(HERE, "..", "hooks", "rotate_warning.py")
HOME = tempfile.mkdtemp()
BASE = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "LOOPKIT_", "TMUX", "ADE_", "CLAUDE_PLUGIN_ROOT"))}
ENV = {**BASE, "HOME": HOME, "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}
L3 = {"LOOPKIT_LEVEL": "L3", "LOOPKIT_SESSION": "x"}


def tearDownModule():
    if os.path.dirname(HOME) == tempfile.gettempdir():
        shutil.rmtree(HOME, ignore_errors=True)


def line(n):
    return f"this session is past {n} h: at the next merge, write the hand-over and ask your parent to rotate you"


class Rotate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = os.path.realpath(self.tmp.name)
        subprocess.run(["git", "init", "-q", "-b", "main", self.repo], check=True, capture_output=True, env=ENV)

    def tearDown(self):
        self.tmp.cleanup()

    def transcript(self, first, tail=""):
        path = os.path.join(self.repo, "t.jsonl")
        with open(path, "w", encoding="utf-8") as f:
            f.write(first + "\n" + tail)
        return path

    def ago(self, hours):
        t = datetime.now(timezone.utc) - timedelta(hours=hours)
        return json.dumps({"type": "user", "timestamp": t.strftime("%Y-%m-%dT%H:%M:%S.000Z")})

    def run_hook(self, path, env=L3, rotate_hours=None):
        if rotate_hours is not None:
            os.makedirs(os.path.join(self.repo, ".claude"), exist_ok=True)
            with open(os.path.join(self.repo, ".claude", "loopkit.json"), "w", encoding="utf-8") as f:
                json.dump({"rotate_hours": rotate_hours}, f)
        data = {"hook_event_name": "UserPromptSubmit", "prompt": "hi", "cwd": self.repo, "transcript_path": path}
        p = subprocess.run([sys.executable, HOOK], input=json.dumps(data), capture_output=True, text=True,
                           env={**ENV, **env}, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout.strip()

    def test_under_default_silent(self):
        self.assertEqual(self.run_hook(self.transcript(self.ago(3.9))), "")

    def test_over_default_warns(self):
        self.assertEqual(self.run_hook(self.transcript(self.ago(4.1))), line(4))

    def test_l2_warns(self):
        self.assertEqual(self.run_hook(self.transcript(self.ago(4.1)), {"LOOPKIT_LEVEL": "L2", "LOOPKIT_SESSION": "x"}), line(4))

    def test_configured_hours(self):
        self.assertEqual(self.run_hook(self.transcript(self.ago(2.1)), rotate_hours=2), line(2))
        self.assertEqual(self.run_hook(self.transcript(self.ago(1.9)), rotate_hours=2), "")

    def test_bad_config_uses_default(self):
        for bad in ("soon", True, -1, 0, None):
            self.assertEqual(self.run_hook(self.transcript(self.ago(4.1)), rotate_hours=bad), line(4), bad)
            self.assertEqual(self.run_hook(self.transcript(self.ago(3.9)), rotate_hours=bad), "", bad)

    def test_other_levels_silent(self):
        path = self.transcript(self.ago(10))
        self.assertEqual(self.run_hook(path, {"LOOPKIT_LEVEL": "L1", "LOOPKIT_SESSION": "x"}), "")
        self.assertEqual(self.run_hook(path, {"LOOPKIT_LEVEL": "L0", "LOOPKIT_SESSION": "x"}), "")
        self.assertEqual(self.run_hook(path, {}), "")

    def test_bad_transcripts_silent(self):
        self.assertEqual(self.run_hook(os.path.join(self.repo, "none.jsonl")), "")
        self.assertEqual(self.run_hook(self.transcript("")), "")
        self.assertEqual(self.run_hook(self.transcript(json.dumps({"type": "user"}))), "")
        self.assertEqual(self.run_hook(self.transcript("not json {")), "")
        self.assertEqual(self.run_hook(self.transcript(json.dumps({"timestamp": "yesterday"}))), "")

    def test_bookkeeping_lines_first(self):
        book = "\n".join([json.dumps({"type": "last-prompt", "lastPrompt": "x"}), json.dumps({"type": "mode", "mode": "m"}),
                          json.dumps({"type": "session-owner"}), "not json"])
        self.assertEqual(self.run_hook(self.transcript(book, self.ago(4.1) + "\n")), line(4))
        self.assertEqual(self.run_hook(self.transcript(book, self.ago(3.9) + "\n")), "")

    def test_no_timestamp_in_50_lines_silent(self):
        many = "\n".join(json.dumps({"type": "mode", "n": i}) for i in range(60))
        self.assertEqual(self.run_hook(self.transcript(many, self.ago(10) + "\n")), "")

    def test_scan_limit_boundary(self):
        def with_timestamp_on(n):
            book = "\n".join(json.dumps({"type": "mode", "n": i}) for i in range(n - 1))
            return self.transcript(book, self.ago(10) + "\n")
        self.assertEqual(self.run_hook(with_timestamp_on(50)), line(4))
        self.assertEqual(self.run_hook(with_timestamp_on(51)), "")

    def test_reads_only_the_head(self):
        path = self.transcript(self.ago(5), "x" * (300 * 1024 * 1024))  # one 300 MB line after the first
        t = time.monotonic()
        self.assertEqual(self.run_hook(path), line(4))
        self.assertLess(time.monotonic() - t, 5)


if __name__ == "__main__":
    unittest.main()
