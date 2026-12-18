"""Security refusal tests for hooks/level.py."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HOOKS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hooks")
HOME = tempfile.mkdtemp()
GITENV = {**{k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "LOOPKIT_", "TMUX", "ADE_", "ORCA_"))}, "HOME": HOME,
          "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}
READ = "import json, sys; sys.path.insert(0, sys.argv[1]); import level; print(json.dumps(level.level(sys.argv[2])))"


def tearDownModule():
    if os.path.dirname(HOME) == tempfile.gettempdir():
        shutil.rmtree(HOME, ignore_errors=True)


def git(*args, cwd):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=cwd, check=True,
                   capture_output=True, env=GITENV)


def master(repo, slug, header, date="2026-12-01"):
    os.makedirs(os.path.join(repo, "docs", "plans"), exist_ok=True)
    with open(os.path.join(repo, "docs", "plans", f"{date}-{slug}-master.md"), "w", encoding="utf-8") as f:
        f.write(f"# T: master plan\n\nWritten now. Kit: 0.14.12.\n{header}\n\n## Asks\n\nLevel: L0. Parent: nobody.\n")


class Level(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = os.path.realpath(self.tmp.name)
        git("init", "-q", "-b", "main", cwd=self.repo)
        git("commit", "-q", "--allow-empty", "-m", "i", cwd=self.repo)

    def tearDown(self):
        self.tmp.cleanup()

    def read(self, **env):
        p = subprocess.run([sys.executable, "-c", READ, HOOKS, self.repo], capture_output=True, text=True,
                           env={**GITENV, **env}, cwd=self.repo, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def test_env_levels_and_words(self):
        for token, want in (("L0", "L0"), ("L1", "L1"), ("L2", "L2"), ("L3", "L3"),
                            ("chief", "L0"), ("lead", "L2"), ("product-engineer", "L3"), ("epic", "L3"), ("worker", "L3")):
            self.assertEqual(self.read(LOOPKIT_LEVEL=token, LOOPKIT_SESSION="w")["level"], want, token)
        self.assertIsNone(self.read(LOOPKIT_LEVEL="L3"))
        git("checkout", "-q", "-b", "state/foo", cwd=self.repo)
        master(self.repo, "foo", "Level: L2. Parent: lead.")
        for bad in ("L4", "L9", ""):
            self.assertIsNone(self.read(LOOPKIT_LEVEL=bad, LOOPKIT_SESSION="w"), bad)

    def test_plan_header_resolution(self):
        git("checkout", "-q", "-b", "state/foo", cwd=self.repo)
        for token in ("product-engineer", "epic"):
            master(self.repo, "foo", f"Level: {token}. Parent: lead.")
            self.assertEqual(self.read(), {"level": "L3", "session": "", "parent": "lead"}, token)
        master(self.repo, "foo", "Level: L4. Parent: lead.")
        self.assertIsNone(self.read())

    def test_from_plan_words_and_broken_config_fallback(self):
        git("checkout", "-q", "-b", "state/foo", cwd=self.repo)
        master(self.repo, "foo", "Level: chief. Parent: none (chief reports to the owner).")
        self.assertEqual(self.read(), {"level": "L0", "session": "", "parent": ""})
        for word, want in (("lead", "L2"), ("product-engineer", "L3"), ("epic", "L3"), ("worker", "L3")):
            master(self.repo, "foo", f"Level: {word}. Parent: lead.")
            self.assertEqual(self.read(), {"level": want, "session": "", "parent": "lead"}, word)

        os.makedirs(os.path.join(self.repo, ".claude"), exist_ok=True)
        master(self.repo, "foo", "Level: product-engineer. Parent: lead.")
        for raw in ("{nope", json.dumps({"max_epics": 99}), "[" * 100_000 + "]" * 100_000):
            with open(os.path.join(self.repo, ".claude", "loopkit.json"), "w", encoding="utf-8") as f:
                f.write(raw)
            self.assertEqual(self.read(), {"level": "L3", "session": "", "parent": "lead"})


if __name__ == "__main__":
    unittest.main()
