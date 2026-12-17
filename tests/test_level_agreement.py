"""Agreement between hooks/level.py (LENIENT: the guards' view of a master plan's header) and check-goal (STRICT).

For each header variant: where check-goal accepts the header, level.py returns the same level and parent; where it rejects
it, level.py still returns a level (the guards fail closed), unless the header has no Level line at all. With two Level
lines the stricter (higher) level wins. Plan source only. Everything is synthetic: a temp repo and a scratch master plan.

check-goal's header check is not the PARENT pattern alone (it also reads the level, refuses two Level lines, the L0 and
"none" rules and the session-name rule), so this calls its check() in-process and reads only the header's own failures.

    python3 -W error::DeprecationWarning -m unittest tests/test_level_agreement.py
"""

import importlib
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "hooks"))
sys.path.insert(0, os.path.join(ROOT, "skills", "write-goal", "scripts"))
import level  # noqa: E402
import config  # noqa: E402

cg = importlib.import_module("check-goal")
cpr = importlib.import_module("check-pr")
KIT = ".".join(map(str, cpr.LEVELS))  # the first kit whose master plans are held to the header
HOME = tempfile.mkdtemp()
GITENV = {**{k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "LOOPKIT_"))}, "HOME": HOME,
          "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}
HEADER_FAILS = ("names no level", "names no parent", "an L0 reports", "has two Level lines", "is not one session name")

# (name, header, check-goal accepts it, the level level.py must return or None, the parent when accepted)
TABLE = [
    ("canonical", "Level: L3. Parent: lead.", True, "L3", "lead"),
    ("L1", "Level: L1. Parent: loopkit-orchestrator.", True, "L1", "loopkit-orchestrator"),
    ("L2", "Level: L2. Parent: L1.", True, "L2", "L1"),
    ("L0", "Level: L0. Parent: none (L0 reports to the owner).", True, "L0", ""),
    ("dashes, digits, dots", "Level: L3. Parent: l2-api.v2_x.", True, "L3", "l2-api.v2_x"),
    ("missing trailing dot", "Level: L3. Parent: lead", True, "L3", "lead"),
    ("extra spaces", "Level:  L3.  Parent:  lead.", False, "L3", None),
    ("space before the closing dot", "Level: L3. Parent: lead .", False, "L3", None),
    ("lower-case level", "level: L3. Parent: lead.", False, "L3", None),
    ("Level with no parent", "Level: L3.", False, "L3", None),
    ("two Level lines, L2 first", "Level: L2. Parent: lead.\nLevel: L3. Parent: lead.", False, "L3", None),
    ("two Level lines, L3 first", "Level: L3. Parent: lead.\nLevel: L2. Parent: lead.", False, "L3", None),
    ("a Level line in the body only", "no level here", False, None, None),
    ("bold", "**Level:** L3. Parent: lead.", False, "L3", None),
    ("CRLF", "Level: L3. Parent: lead.", True, "L3", "lead"),
    ("none", "", False, None, None),
    # today's behaviour, pinned: a level token that runs on (L23, L3_x) is no level; the value's case is free; a quoted or
    # fenced example line in the header still counts (it fails closed); a plan with no "## " heading is all header
    ("L23 is no level", "Level: L23. Parent: lead.", False, None, None),
    ("L3_x is no level", "Level: L3_x. Parent: lead.", False, None, None),
    ("lower-case value l3 is L3", "level: l3. Parent: lead.", False, "L3", None),
    ("a quoted example line counts", "> Level: L3. Parent: lead.", False, "L3", None),
    ("a fenced example line counts", "```\nLevel: L3. Parent: lead.\n```", True, "L3", "lead"),
    ("no ## heading: all header", "Level: L2. Parent: lead.", True, "L2", "lead"),
    ("L2/L3 reads L3", "Level: L2/L3. Parent: lead.", False, "L3", None),
]


def git(*args, cwd):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=cwd, check=True,
                   capture_output=True, env=GITENV)


class Agreement(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = os.path.realpath(self.tmp.name)
        git("init", "-q", "-b", "main", cwd=self.repo)
        git("commit", "-q", "--allow-empty", "-m", "i", cwd=self.repo)
        self.old = os.getcwd()

    def tearDown(self):
        os.chdir(self.old)
        self.tmp.cleanup()

    def plan(self, header, crlf, headings=True):
        text = f"# T: master plan\n\nWritten now. Kit: {KIT}.\n{header}\n"
        if headings:
            text += "\n## Asks\n\nLevel: L0. Parent: nobody.\n"  # the body's line is below the header: it is no level
        path = os.path.join(self.repo, "docs", "plans", "2026-12-01-foo-master.md")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as f:  # newline="": the bytes asked for, CRLF included
            f.write(text.replace("\n", "\r\n") if crlf else text)
        return path

    def test_the_two_agree(self):
        for name, header, accepted, want_level, want_parent in TABLE:
            with self.subTest(name):
                path = self.plan(header, crlf=name == "CRLF", headings=not name.startswith("no ## heading"))
                os.chdir(self.repo)
                with open(path, encoding="utf-8") as f:  # as check-goal's main reads it: text mode
                    master = f.read()
                fails, _ = cg.check("", master, "", config.load())
                header_fails = [x for x in fails if any(k in x for k in HEADER_FAILS)]
                self.assertEqual(not header_fails, accepted, header_fails)
                with mock.patch.dict(os.environ, {**GITENV, "LOOPKIT_SESSION": "foo"}, clear=True):
                    got = level.level(self.repo)
                if want_level is None:
                    self.assertIsNone(got)
                    continue
                self.assertIsNotNone(got, "a header with a Level line must give the guards a level")
                self.assertEqual(got["level"], want_level)
                if accepted:
                    self.assertEqual(got["parent"], want_parent)


def tearDownModule():
    import shutil
    if os.path.dirname(HOME) == tempfile.gettempdir():  # the folder this file made, never anything else
        shutil.rmtree(HOME, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
