"""Tests for hooks/level.py, the session's level (L0-L3), from the env or from the goal's master plan.
Everything is synthetic: temp repos with a master plan, git reading no real config.

    python3 -W error::DeprecationWarning -m unittest tests/test_level.py
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HOOKS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hooks")
HOME = tempfile.mkdtemp()
GITENV = {**{k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "LOOPKIT_"))}, "HOME": HOME,
          "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}


def tearDownModule():
    if os.path.dirname(HOME) == tempfile.gettempdir():  # the folder this file made, never anything else
        shutil.rmtree(HOME, ignore_errors=True)
READ = "import json, sys; sys.path.insert(0, sys.argv[1]); import level; print(json.dumps(level.level(sys.argv[2])))"


def git(*args, cwd):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=cwd, check=True,
                   capture_output=True, env=GITENV)


def master(repo, slug, header, date="2026-12-01", plans="docs/plans"):
    os.makedirs(os.path.join(repo, plans), exist_ok=True)
    with open(os.path.join(repo, plans, f"{date}-{slug}-master.md"), "w", encoding="utf-8") as f:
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
        e = {**GITENV, **env}
        p = subprocess.run([sys.executable, "-c", READ, HOOKS, self.repo], capture_output=True, text=True, env=e,
                           cwd=self.repo, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def test_env_full(self):
        self.assertEqual(self.read(LOOPKIT_LEVEL="L3", LOOPKIT_SESSION="w", LOOPKIT_PARENT="lead"),
                         {"level": "L3", "session": "w", "parent": "lead"})

    def test_every_level(self):
        for lv in ("L0", "L1", "L2", "L3"):
            self.assertEqual(self.read(LOOPKIT_LEVEL=lv, LOOPKIT_SESSION="w")["level"], lv)

    def test_level_without_session_is_none(self):
        self.assertIsNone(self.read(LOOPKIT_LEVEL="L3"))
        self.assertIsNone(self.read(LOOPKIT_LEVEL="L3", LOOPKIT_SESSION=""))

    def test_invalid_level_is_none(self):
        for v in ("L4", "3", "l3", "", "L3 ", "L33"):
            self.assertIsNone(self.read(LOOPKIT_LEVEL=v, LOOPKIT_SESSION="w"), v)

    def test_invalid_env_level_does_not_fall_back_to_the_plan(self):
        git("checkout", "-q", "-b", "state/foo", cwd=self.repo)
        master(self.repo, "foo", "Level: L2. Parent: lead.")
        self.assertIsNone(self.read(LOOPKIT_LEVEL="L9", LOOPKIT_SESSION="w"))

    def test_empty_and_unset_parent_both_mean_none(self):
        self.assertEqual(self.read(LOOPKIT_LEVEL="L0", LOOPKIT_SESSION="w", LOOPKIT_PARENT="")["parent"], "")
        self.assertEqual(self.read(LOOPKIT_LEVEL="L0", LOOPKIT_SESSION="w")["parent"], "")

    def test_plan_through_state_branch(self):
        git("checkout", "-q", "-b", "state/foo", cwd=self.repo)
        master(self.repo, "foo", "Level: L3. Parent: lead.")
        self.assertEqual(self.read(), {"level": "L3", "session": "", "parent": "lead"})

    def test_state_branch_slug_is_the_last_segment(self):
        git("checkout", "-q", "-b", "state/deep/foo", cwd=self.repo)
        master(self.repo, "foo", "Level: L2. Parent: lead.")
        self.assertEqual(self.read()["level"], "L2")

    def test_plan_through_session_name(self):
        master(self.repo, "foo", "Level: L2. Parent: boss.")
        self.assertEqual(self.read(LOOPKIT_SESSION="foo"), {"level": "L2", "session": "foo", "parent": "boss"})

    def test_session_is_not_the_slug_on_a_state_branch(self):
        git("checkout", "-q", "-b", "state/foo", cwd=self.repo)
        master(self.repo, "foo", "Level: L2. Parent: boss.")
        master(self.repo, "bar", "Level: L1. Parent: boss.")
        self.assertEqual(self.read(LOOPKIT_SESSION="bar")["level"], "L2")

    def test_branch_that_is_not_state_uses_the_session_not_the_branch(self):
        git("checkout", "-q", "-b", "feat/foo", cwd=self.repo)
        master(self.repo, "foo", "Level: L2. Parent: boss.")
        self.assertIsNone(self.read())
        self.assertIsNone(self.read(LOOPKIT_SESSION="other"))
        self.assertEqual(self.read(LOOPKIT_SESSION="foo")["level"], "L2")

    def test_l0_header_means_no_parent(self):
        git("checkout", "-q", "-b", "state/foo", cwd=self.repo)
        master(self.repo, "foo", "Level: L0. Parent: none (L0 reports to the owner).")
        got = self.read()
        self.assertEqual((got["level"], got["parent"]), ("L0", ""))

    def test_only_none_means_no_parent(self):
        git("checkout", "-q", "-b", "state/foo", cwd=self.repo)
        for header, parent in (("Level: L3. Parent: none.", ""), ("Level: L3. Parent: none (reports to the owner).", ""),
                               ("Level: L3. Parent: nonesuch.", "nonesuch"), ("Level: L3. Parent: none-left.", "none-left"),
                               ("Level: L3. Parent: lead.", "lead")):
            master(self.repo, "foo", header)
            self.assertEqual(self.read()["parent"], parent, header)

    def test_a_plan_with_no_session_still_counts_as_a_level(self):
        git("checkout", "-q", "-b", "state/foo", cwd=self.repo)
        master(self.repo, "foo", "Level: L3. Parent: lead.")
        self.assertEqual(self.read(), {"level": "L3", "session": "", "parent": "lead"})

    def test_a_hung_git_is_no_level_not_a_hang(self):
        fake = tempfile.mkdtemp()
        try:
            git_path = os.path.join(fake, "git")
            with open(git_path, "w", encoding="utf-8") as f:
                f.write("#!/bin/sh\nsleep 60\n")
            os.chmod(git_path, 0o755)
            code = READ.replace("import level;", "import level; level.GIT_SECONDS = 1;")
            p = subprocess.run([sys.executable, "-c", code, HOOKS, self.repo], capture_output=True, text=True, cwd=self.repo,
                               env={**GITENV, "PATH": fake + os.pathsep + os.environ["PATH"], "LOOPKIT_SESSION": "foo"},
                               timeout=30)
            self.assertEqual((p.returncode, p.stdout.strip()), (0, "null"), p.stderr)
        finally:
            shutil.rmtree(fake, ignore_errors=True)

    def test_header_only_before_the_first_section(self):
        git("checkout", "-q", "-b", "state/foo", cwd=self.repo)
        master(self.repo, "foo", "no level here")  # the body's own "Level: L0." line is below `## Asks`
        self.assertIsNone(self.read())

    def test_header_without_a_match_is_none(self):
        git("checkout", "-q", "-b", "state/foo", cwd=self.repo)
        for header in ("Level: L4. Parent: lead.", "Level: 3. Parent: lead.", "Level: L3.", "Parent: lead."):
            master(self.repo, "foo", header)
            self.assertIsNone(self.read(), header)

    def test_two_dated_masters_give_the_strictest_level(self):
        git("checkout", "-q", "-b", "state/foo", cwd=self.repo)
        for first, second in (("L3", "L0"), ("L0", "L3")):  # whichever date holds the strict one
            master(self.repo, "foo", f"Level: {first}. Parent: lead.", date="2026-12-01")
            master(self.repo, "foo", f"Level: {second}. Parent: other.", date="2026-12-02")
            self.assertEqual(self.read()["level"], "L3")
        self.assertEqual(self.read()["parent"], "other")  # the parent of the file that gives the level (L3 is the 2nd here)
        master(self.repo, "foo", "Level: L1. Parent: low.", date="2026-12-03")
        master(self.repo, "foo", "Level: L2. Parent: mid.", date="2026-12-01")
        master(self.repo, "foo", "Level: L0. Parent: none.", date="2026-12-02")
        self.assertEqual(self.read(), {"level": "L2", "session": "", "parent": "mid"})

    def test_a_tie_at_the_strictest_level_takes_the_newest_files_parent(self):
        git("checkout", "-q", "-b", "state/foo", cwd=self.repo)
        master(self.repo, "foo", "Level: L3. Parent: old.", date="2026-12-01")
        master(self.repo, "foo", "Level: L3. Parent: new.", date="2026-12-03")
        master(self.repo, "foo", "Level: L3. Parent: mid.", date="2026-12-02")
        self.assertEqual(self.read()["parent"], "new")

    def test_a_second_dated_file_that_is_not_a_master_keeps_the_level(self):
        git("checkout", "-q", "-b", "state/foo", cwd=self.repo)
        master(self.repo, "foo", "Level: L3. Parent: lead.", date="2026-12-01")
        for kind in ("progress", "goal"):
            with open(os.path.join(self.repo, "docs/plans", f"2099-01-01-foo-{kind}.md"), "w", encoding="utf-8") as f:
                f.write("# not a master\n")
        self.assertEqual(self.read()["level"], "L3")

    def test_two_dated_masters_where_only_one_has_a_level_line(self):
        git("checkout", "-q", "-b", "state/foo", cwd=self.repo)
        master(self.repo, "foo", "Level: L1. Parent: lead.", date="2026-12-01")
        master(self.repo, "foo", "no header", date="2026-12-02")  # a new master with no Level line
        self.assertEqual(self.read()["level"], "L1")
        master(self.repo, "foo", "no header", date="2026-12-01")
        self.assertIsNone(self.read())  # none has one

    def test_masters_of_another_slug_do_not_count(self):
        git("checkout", "-q", "-b", "state/foo", cwd=self.repo)
        master(self.repo, "foo", "Level: L1. Parent: lead.")
        master(self.repo, "foobar", "Level: L3. Parent: lead.")
        master(self.repo, "bar-foo", "Level: L3. Parent: lead.")
        self.assertEqual(self.read()["level"], "L1")

    def test_no_plan_is_none(self):
        git("checkout", "-q", "-b", "state/foo", cwd=self.repo)
        self.assertIsNone(self.read())
        self.assertIsNone(self.read(LOOPKIT_SESSION="foo"))

    def test_plans_dir_from_the_repo_config(self):
        git("checkout", "-q", "-b", "state/foo", cwd=self.repo)
        os.makedirs(os.path.join(self.repo, ".claude"))
        with open(os.path.join(self.repo, ".claude", "loopkit.json"), "w", encoding="utf-8") as f:
            json.dump({"plans_dir": "plans"}, f)
        master(self.repo, "foo", "Level: L1. Parent: lead.", plans="plans")
        self.assertEqual(self.read()["level"], "L1")

    def test_bad_config_is_none_not_a_crash(self):
        git("checkout", "-q", "-b", "state/foo", cwd=self.repo)
        os.makedirs(os.path.join(self.repo, ".claude"))
        with open(os.path.join(self.repo, ".claude", "loopkit.json"), "w", encoding="utf-8") as f:
            f.write("{nope")
        self.assertIsNone(self.read())

    def test_not_a_repo_is_none(self):
        with tempfile.TemporaryDirectory() as d:
            p = subprocess.run([sys.executable, "-c", READ, HOOKS, d], capture_output=True, text=True, env=GITENV,
                               cwd=d, timeout=30)
            self.assertEqual((p.returncode, json.loads(p.stdout)), (0, None), p.stderr)

    def test_env_wins_over_the_plan(self):
        git("checkout", "-q", "-b", "state/foo", cwd=self.repo)
        master(self.repo, "foo", "Level: L1. Parent: lead.")
        self.assertEqual(self.read(LOOPKIT_LEVEL="L3", LOOPKIT_SESSION="w")["level"], "L3")


if __name__ == "__main__":
    unittest.main()
