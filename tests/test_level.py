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
import time
import unittest

HOOKS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hooks")
HOME = tempfile.mkdtemp()
GITENV = {**{k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "LOOPKIT_", "TMUX", "ADE_", "ORCA_"))}, "HOME": HOME,
          "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}
FAKE_TMUX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "fake-tmux.sh")
SOCK = "/synthetic/sock"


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

    def test_two_dated_plans_for_one_slug_is_none(self):
        git("checkout", "-q", "-b", "state/foo", cwd=self.repo)
        master(self.repo, "foo", "Level: L3. Parent: lead.", date="2026-12-01")
        master(self.repo, "foo", "Level: L3. Parent: lead.", date="2026-12-02")
        self.assertIsNone(self.read())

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


class FromAde(unittest.TestCase):
    """No LOOPKIT_LEVEL: the level file ade wrote for the tmux session, found through a fake `tmux` on PATH."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = os.path.realpath(self.tmp.name)
        self.repo, self.state, self.bin = (os.path.join(d, x) for x in ("repo", "state", "bin"))
        for x in (self.repo, os.path.join(self.state, "ade-levels"), self.bin):
            os.makedirs(x)
        shutil.copy(FAKE_TMUX, os.path.join(self.bin, "tmux"))
        os.chmod(os.path.join(self.bin, "tmux"), 0o755)
        git("init", "-q", "-b", "main", cwd=self.repo)
        git("commit", "-q", "--allow-empty", "-m", "i", cwd=self.repo)

    def tearDown(self):
        self.tmp.cleanup()

    def levelfile(self, name, text):
        with open(os.path.join(self.state, "ade-levels", name), "w", encoding="utf-8") as f:
            f.write(text)

    def read(self, out=f"{SOCK}|s1", seconds=None, **extra):
        env = {**GITENV, "PATH": self.bin + os.pathsep + os.environ["PATH"], "ADE_STATE": self.state,
               "TMUX": f"{SOCK},123,0", "TMUX_PANE": "%1", "FAKE_TMUX_OUT": out, **extra}
        env = {k: v for k, v in env.items() if v is not None}
        code = READ if seconds is None else READ.replace("import level;", f"import level; level.GIT_SECONDS = {seconds};")
        p = subprocess.run([sys.executable, "-c", code, HOOKS, self.repo], capture_output=True, text=True, env=env,
                           cwd=self.repo, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def test_level_file_gives_level_and_parent(self):
        self.levelfile("s1", "LOOPKIT_LEVEL=L3\nLOOPKIT_PARENT=lead\n")
        self.assertEqual(self.read(), {"level": "L3", "session": "s1", "parent": "lead"})

    def test_empty_parent_means_none(self):
        self.levelfile("s1", "LOOPKIT_LEVEL=L1\nLOOPKIT_PARENT=\n")
        self.assertEqual(self.read(), {"level": "L1", "session": "s1", "parent": ""})

    def test_no_file_is_none_then_the_plan(self):
        self.assertIsNone(self.read())
        git("checkout", "-q", "-b", "state/foo", cwd=self.repo)
        master(self.repo, "foo", "Level: L2. Parent: boss.")
        self.assertEqual(self.read(), {"level": "L2", "session": "", "parent": "boss"})

    def test_damaged_file_is_none(self):
        for text in ("LOOPKIT_LEVEL=L9\n", "LOOPKIT_LEVEL=\n", "LOOPKIT_LEVEL=L3 \n", "junk\n", ""):
            self.levelfile("s1", text)
            self.assertIsNone(self.read(), text)

    def test_the_first_level_line_counts(self):
        self.levelfile("s1", "LOOPKIT_LEVEL=L9\nLOOPKIT_LEVEL=L3\n")
        self.assertIsNone(self.read())

    def test_binary_file_is_none(self):
        with open(os.path.join(self.state, "ade-levels", "s1"), "wb") as f:
            f.write(b"\xff\xfe\x00LOOPKIT_LEVEL=L3")
        self.assertIsNone(self.read())

    def test_tmux_timeout_is_none_and_fast(self):
        self.levelfile("s1", "LOOPKIT_LEVEL=L3\n")
        t = time.monotonic()
        self.assertIsNone(self.read(seconds=1, FAKE_TMUX_SLEEP="20"))
        self.assertLess(time.monotonic() - t, 10)

    def test_tmux_failure_is_none(self):
        self.levelfile("s1", "LOOPKIT_LEVEL=L3\n")
        self.assertIsNone(self.read(FAKE_TMUX_FAIL="1"))

    def test_socket_mismatch_is_none(self):
        self.levelfile("s1", "LOOPKIT_LEVEL=L3\n")
        self.assertIsNone(self.read(out="/other/sock|s1"))

    def test_term_suffix_is_stripped(self):
        self.levelfile("s1", "LOOPKIT_LEVEL=L3\nLOOPKIT_PARENT=lead\n")
        self.assertEqual(self.read(out=f"{SOCK}|s1~term")["session"], "s1")

    def test_session_name_must_fit_the_pattern(self):
        for name in (".", "..", "../s1", "a/b", "", "x" * 65, "s1\x01"):
            self.levelfile("s1", "LOOPKIT_LEVEL=L3\n")
            if name not in ("", ".", "..") and "/" not in name:
                self.levelfile(name, "LOOPKIT_LEVEL=L3\n")  # the file exists: only the name check refuses
            self.assertIsNone(self.read(out=f"{SOCK}|{name}"), name)

    def test_a_name_cannot_walk_out_of_the_levels_dir(self):
        with open(os.path.join(self.state, "s1"), "w", encoding="utf-8") as f:  # <state>/ade-levels/../s1
            f.write("LOOPKIT_LEVEL=L3\n")
        self.assertIsNone(self.read(out=f"{SOCK}|../s1"))

    def test_the_longest_name_and_a_name_with_a_space_fit(self):
        for name in ("x" * 64, "my goal-1_a'b.c"):
            self.levelfile(name, "LOOPKIT_LEVEL=L2\n")
            self.assertEqual(self.read(out=f"{SOCK}|{name}")["level"], "L2", name)

    def test_no_pane_is_no_level(self):  # `#S` would answer for the most recent client, not this pane
        self.levelfile("s1", "LOOPKIT_LEVEL=L3\n")
        self.assertIsNone(self.read(out="s1", TMUX_PANE=None))
        self.assertIsNone(self.read(out="s1", TMUX_PANE=""))

    def test_env_level_wins_over_the_file(self):
        self.levelfile("s1", "LOOPKIT_LEVEL=L3\n")
        self.assertEqual(self.read(LOOPKIT_LEVEL="L1", LOOPKIT_SESSION="w")["level"], "L1")
        self.assertIsNone(self.read(LOOPKIT_LEVEL="L9", LOOPKIT_SESSION="w"))  # an invalid env level is no level

    def other_dirs(self):
        home, xdg = (os.path.join(os.path.dirname(self.state), x) for x in ("home", "xdg"))
        return home, xdg, {"ADE_STATE": None, "HOME": home, "XDG_STATE_HOME": xdg}

    def put(self, base, text):
        os.makedirs(os.path.join(base, "ade-levels"), exist_ok=True)
        with open(os.path.join(base, "ade-levels", "s1"), "w", encoding="utf-8") as f:
            f.write(text)

    def test_ade_state_is_the_only_dir_when_set(self):
        home, xdg, env = self.other_dirs()
        self.put(xdg, "LOOPKIT_LEVEL=L1\n")
        self.put(os.path.join(home, ".local", "state"), "LOOPKIT_LEVEL=L2\n")
        self.levelfile("s1", "LOOPKIT_LEVEL=L3\n")
        self.assertEqual(self.read(**{**env, "ADE_STATE": self.state})["level"], "L3")
        os.remove(os.path.join(self.state, "ade-levels", "s1"))
        self.assertIsNone(self.read(**{**env, "ADE_STATE": self.state}))

    def test_the_home_default_comes_before_xdg_state_home(self):  # ade writes under ~/.local/state: a stray XDG file never wins
        home, xdg, env = self.other_dirs()
        self.put(xdg, "LOOPKIT_LEVEL=L1\n")
        self.assertEqual(self.read(**env)["level"], "L1")  # no file in the home default: XDG
        self.put(os.path.join(home, ".local", "state"), "LOOPKIT_LEVEL=L2\n")
        self.assertEqual(self.read(**env)["level"], "L2")

    def test_home_default_when_xdg_is_unset(self):
        home, _, env = self.other_dirs()
        self.put(os.path.join(home, ".local", "state"), "LOOPKIT_LEVEL=L2\nLOOPKIT_PARENT=p\n")
        self.assertEqual(self.read(**{**env, "XDG_STATE_HOME": None}), {"level": "L2", "session": "s1", "parent": "p"})

    def test_other_lines_are_ignored(self):
        self.levelfile("s1", "# note\nFOO=1\nLOOPKIT_SESSION=zzz\nLOOPKIT_PARENT=lead\nLOOPKIT_LEVEL=L2\n")
        self.assertEqual(self.read(), {"level": "L2", "session": "s1", "parent": "lead"})

    def test_tmux_unset_does_not_read_the_file(self):
        self.levelfile("s1", "LOOPKIT_LEVEL=L3\n")
        self.assertIsNone(self.read(TMUX=None))
        self.assertIsNone(self.read(TMUX=""))


class FromOrca(FromAde):
    """No LOOPKIT_LEVEL and no TMUX: the level file that names the session's Orca terminal, else its Orca workspace."""

    def read(self, term: str | None = "term_1", space: str | None = "ws_1", **extra):  # None: the variable is left unset
        return super().read(**{"TMUX": None, "TMUX_PANE": None, "ORCA_TERMINAL_HANDLE": term, "ORCA_WORKSPACE_ID": space, **extra})

    def test_level_file_gives_level_and_parent(self):
        self.levelfile("other", "LOOPKIT_LEVEL=L1\nORCA_TERMINAL=term_2\nORCA_WORKSPACE=ws_1\n")
        self.levelfile("s1", "LOOPKIT_LEVEL=L3\nLOOPKIT_PARENT=lead\nORCA_TERMINAL=term_1\nORCA_WORKSPACE=ws_1\n")
        self.assertEqual(self.read(), {"level": "L3", "session": "s1", "parent": "lead"})
        self.assertEqual(self.read(space=None)["session"], "s1")  # the terminal alone is enough

    def test_the_workspace_says_when_no_file_names_the_terminal(self):
        self.levelfile("s1", "LOOPKIT_LEVEL=L2\nLOOPKIT_PARENT=boss\nORCA_TERMINAL=term_old\nORCA_WORKSPACE=ws_1\n")
        self.levelfile("far", "LOOPKIT_LEVEL=L1\nORCA_WORKSPACE=ws_2\n")
        self.assertEqual(self.read(), {"level": "L2", "session": "s1", "parent": "boss"})
        self.assertEqual(self.read(term=None)["session"], "s1")  # the workspace alone is enough

    def test_two_files_naming_one_workspace_is_none(self):
        self.levelfile("s1", "LOOPKIT_LEVEL=L2\nORCA_WORKSPACE=ws_1\n")
        self.levelfile("s2", "LOOPKIT_LEVEL=L3\nORCA_WORKSPACE=ws_1\n")
        self.assertIsNone(self.read())
        self.levelfile("s2", "LOOPKIT_LEVEL=L3\nORCA_WORKSPACE=ws_1\nORCA_TERMINAL=term_1\n")  # the terminal still says
        self.assertEqual(self.read()["session"], "s2")

    def test_damaged_file_is_none(self):
        for text in ("LOOPKIT_LEVEL=L9\n", "LOOPKIT_LEVEL=\n", "LOOPKIT_LEVEL=L3 \n", "junk\n", ""):
            self.levelfile("s1", text + "ORCA_TERMINAL=term_1\n")
            self.assertIsNone(self.read(), text)

    def test_empty_parent_means_none(self):
        self.levelfile("s1", "LOOPKIT_LEVEL=L1\nLOOPKIT_PARENT=\nORCA_TERMINAL=term_1\n")
        self.assertEqual(self.read(), {"level": "L1", "session": "s1", "parent": ""})

    def test_two_files_naming_one_terminal_is_none(self):
        self.levelfile("0", "LOOPKIT_LEVEL=L0\nORCA_TERMINAL=term_1\n")
        self.levelfile("s1", "LOOPKIT_LEVEL=L3\nORCA_TERMINAL=term_1\nORCA_WORKSPACE=ws_1\n")
        self.assertIsNone(self.read())  # not the first by name, and not the workspace's one file either

    def test_a_misnamed_or_odd_neighbour_is_skipped(self):
        self.levelfile("A:x", "LOOPKIT_LEVEL=L0\nORCA_TERMINAL=term_1\nORCA_WORKSPACE=ws_1\n")
        os.makedirs(os.path.join(self.state, "ade-levels", "adir"))
        self.levelfile("s1", "LOOPKIT_LEVEL=L3\nORCA_TERMINAL=term_1\nORCA_WORKSPACE=ws_1\n")
        self.assertEqual(self.read()["session"], "s1")
        self.assertEqual(self.read(term=None)["session"], "s1")

    def test_a_huge_file_is_not_read_whole(self):
        self.levelfile("s1", "x" * 70000 + "\nLOOPKIT_LEVEL=L3\nORCA_TERMINAL=term_1\n")
        self.assertIsNone(self.read())

    def test_the_first_level_line_counts(self):  # of each key
        self.levelfile("s1", "ORCA_TERMINAL=term_9\nORCA_TERMINAL=term_1\nORCA_WORKSPACE=ws_9\nORCA_WORKSPACE=ws_1\nLOOPKIT_LEVEL=L3\n")
        self.assertIsNone(self.read())
        self.levelfile("s1", "ORCA_TERMINAL=term_1\nLOOPKIT_LEVEL=L9\nLOOPKIT_LEVEL=L3\n")
        self.assertIsNone(self.read())

    def test_binary_file_is_none(self):
        with open(os.path.join(self.state, "ade-levels", "s1"), "wb") as f:
            f.write(b"\xff\xfe\x00\nLOOPKIT_LEVEL=L3\nORCA_TERMINAL=term_1\n")
        self.assertIsNone(self.read())
        self.levelfile("s2", "LOOPKIT_LEVEL=L2\nORCA_TERMINAL=term_1\n")  # a damaged neighbour does not hide a good file
        self.assertEqual(self.read()["session"], "s2")

    def test_no_file_is_none_then_the_plan(self):
        self.levelfile("s1", "LOOPKIT_LEVEL=L3\nORCA_TERMINAL=term_2\nORCA_WORKSPACE=ws_2\n")
        self.assertIsNone(self.read())
        shutil.rmtree(os.path.join(self.state, "ade-levels"))  # no folder at all
        self.assertIsNone(self.read())
        git("checkout", "-q", "-b", "state/foo", cwd=self.repo)
        master(self.repo, "foo", "Level: L2. Parent: boss.")
        self.assertEqual(self.read(), {"level": "L2", "session": "", "parent": "boss"})

    def test_session_name_must_fit_the_pattern(self):
        for name in ("a:b", "x" * 65, "s1\x01"):
            self.levelfile(name, "LOOPKIT_LEVEL=L3\nORCA_TERMINAL=term_1\nORCA_WORKSPACE=ws_1\n")
            self.assertIsNone(self.read(), name)
            os.remove(os.path.join(self.state, "ade-levels", name))

    def test_the_longest_name_and_a_name_with_a_space_fit(self):
        for name in ("x" * 64, "my goal-1_a'b.c"):
            self.levelfile(name, "LOOPKIT_LEVEL=L2\nORCA_TERMINAL=term_1\n")
            self.assertEqual(self.read(), {"level": "L2", "session": name, "parent": ""}, name)
            os.remove(os.path.join(self.state, "ade-levels", name))

    def test_an_empty_or_unset_orca_env_matches_nothing(self):
        self.levelfile("s1", "LOOPKIT_LEVEL=L3\nORCA_TERMINAL=\nORCA_WORKSPACE=\n")
        self.levelfile("s2", "LOOPKIT_LEVEL=L3\n")
        for term, space in ((None, None), ("", ""), ("term_1", ""), ("", "ws_1")):
            self.assertIsNone(self.read(term=term, space=space), (term, space))

    def test_env_level_wins_over_the_file(self):
        self.levelfile("s1", "LOOPKIT_LEVEL=L3\nORCA_TERMINAL=term_1\n")
        self.assertEqual(self.read(LOOPKIT_LEVEL="L1", LOOPKIT_SESSION="w"), {"level": "L1", "session": "w", "parent": ""})
        self.assertIsNone(self.read(LOOPKIT_LEVEL="L9", LOOPKIT_SESSION="w"))  # an invalid env level is no level

    def test_the_tmux_file_wins_over_the_orca_file(self):
        self.levelfile("s1", "LOOPKIT_LEVEL=L3\n")
        self.levelfile("o1", "LOOPKIT_LEVEL=L1\nORCA_TERMINAL=term_1\nORCA_WORKSPACE=ws_1\n")
        self.assertEqual(self.read(TMUX=f"{SOCK},123,0", TMUX_PANE="%1")["session"], "s1")
        os.remove(os.path.join(self.state, "ade-levels", "s1"))  # tmux gives no level: Orca says
        self.assertEqual(self.read(TMUX=f"{SOCK},123,0", TMUX_PANE="%1")["session"], "o1")

    def test_no_subprocess_is_run(self):
        self.levelfile("s1", "LOOPKIT_LEVEL=L3\nORCA_TERMINAL=term_1\n")
        empty = os.path.join(os.path.dirname(self.state), "empty")
        os.makedirs(empty)
        self.assertEqual(self.read(PATH=empty)["level"], "L3")  # no tmux, no git on PATH

    def put(self, base, text):
        super().put(base, text + "ORCA_TERMINAL=term_1\n")

    def levelfile_plain(self, text):
        self.levelfile("s1", text + "ORCA_TERMINAL=term_1\n")

    def test_ade_state_is_the_only_dir_when_set(self):
        home, xdg, env = self.other_dirs()
        self.put(xdg, "LOOPKIT_LEVEL=L1\n")
        self.put(os.path.join(home, ".local", "state"), "LOOPKIT_LEVEL=L2\n")
        self.levelfile_plain("LOOPKIT_LEVEL=L3\n")
        self.assertEqual(self.read(**{**env, "ADE_STATE": self.state})["level"], "L3")
        os.remove(os.path.join(self.state, "ade-levels", "s1"))
        self.assertIsNone(self.read(**{**env, "ADE_STATE": self.state}))

    def test_home_default_when_xdg_is_unset(self):
        home, _, env = self.other_dirs()
        self.put(os.path.join(home, ".local", "state"), "LOOPKIT_LEVEL=L2\nLOOPKIT_PARENT=p\n")
        self.assertEqual(self.read(**{**env, "XDG_STATE_HOME": None}), {"level": "L2", "session": "s1", "parent": "p"})

    def test_other_lines_are_ignored(self):
        self.levelfile("s1", "# note\nFOO=1\nLOOPKIT_SESSION=zzz\nORCA_TERMINAL=term_1\nLOOPKIT_PARENT=lead\nLOOPKIT_LEVEL=L2\n")
        self.assertEqual(self.read(), {"level": "L2", "session": "s1", "parent": "lead"})

    def test_nothing_set_is_unchanged(self):  # no TMUX, no Orca env: a file that names a terminal is not read
        self.levelfile("s1", "LOOPKIT_LEVEL=L3\nORCA_TERMINAL=term_1\nORCA_WORKSPACE=ws_1\n")
        self.assertIsNone(self.read(term=None, space=None))

    # the tmux-only cases of FromAde do not apply to this source
    test_tmux_timeout_is_none_and_fast = test_tmux_failure_is_none = None  # pyright: ignore[reportAssignmentType]  # None hides the inherited test
    test_socket_mismatch_is_none = test_term_suffix_is_stripped = test_a_name_cannot_walk_out_of_the_levels_dir = None  # pyright: ignore[reportAssignmentType]
    test_no_pane_is_no_level = test_tmux_unset_does_not_read_the_file = None  # pyright: ignore[reportAssignmentType]


if __name__ == "__main__":
    unittest.main()
