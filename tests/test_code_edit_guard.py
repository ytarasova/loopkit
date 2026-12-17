"""Tests for hooks/code_edit_guard.py, driven as Claude Code drives it: a subprocess with the hook JSON on stdin.
Everything is synthetic: a temp git repo, git reading no real config. The guard acts only in the main thread of an L2 or L3
session (LOOPKIT_LEVEL with LOOPKIT_SESSION); a subagent's input carries `agent_id`.

    python3 -W error::DeprecationWarning -m unittest tests/test_code_edit_guard.py
"""

import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

GUARD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hooks", "code_edit_guard.py")
HOME = tempfile.mkdtemp()
GITENV = {**{k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "LOOPKIT_", "TMUX", "ADE_"))}, "HOME": HOME,
          "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}
L3 = {"LOOPKIT_LEVEL": "L3", "LOOPKIT_SESSION": "x"}
L2 = {"LOOPKIT_LEVEL": "L2", "LOOPKIT_SESSION": "x"}


def tearDownModule():
    if os.path.dirname(HOME) == tempfile.gettempdir():  # the folder this file made, never anything else
        shutil.rmtree(HOME, ignore_errors=True)


def reason(level):
    return (f"loopkit: this {level} session's main thread writes no code. The owner: \"can we make sure we don't use opus "
            "models for actual buildin\" and \"that should be part of loopkit\". Dispatch a sonnet subagent (haiku when "
            "mechanical) for this edit; plans, progress, evidence and page files are yours.")


class Guard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.repo = os.path.realpath(cls.tmp.name)
        subprocess.run(["git", "init", "-q", "-b", "main", cls.repo], check=True, capture_output=True, env=GITENV)
        cls.scratch = tempfile.TemporaryDirectory()  # in no git tree
        cls.outside = os.path.realpath(cls.scratch.name)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()
        cls.scratch.cleanup()

    def run_hook(self, path, env=L3, tool="Write", key="file_path", extra=None, cwd=None, penv=None):
        data = {"tool_name": tool, "tool_input": {key: path}, "cwd": cwd or self.repo, **(extra or {})}
        p = subprocess.run([sys.executable, GUARD], input=json.dumps(data), capture_output=True, text=True,
                           env={**GITENV, **(env or {}), **(penv or {})}, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout) if p.stdout else None, p.stderr

    def refused(self, path, env=L3, **kw):
        out, _ = self.run_hook(path, env, **kw)
        self.assertIsNotNone(out, f"allowed: {path}")
        h = out["hookSpecificOutput"]
        self.assertEqual((h["hookEventName"], h["permissionDecision"]), ("PreToolUse", "deny"))
        return h["permissionDecisionReason"]

    def allowed(self, path, env=L3, **kw):
        out, err = self.run_hook(path, env, **kw)
        self.assertIsNone(out, f"refused: {path}")
        return err

    def test_l3_and_l2_main_thread_refused(self):
        self.assertEqual(self.refused(f"{self.repo}/src/x.py"), reason("L3"))
        self.assertEqual(self.refused(f"{self.repo}/src/x.py", L2), reason("L2"))

    def test_subagent_allowed(self):
        self.allowed(f"{self.repo}/src/x.py", extra={"agent_id": "agent-1", "agent_type": "general-purpose"})

    def test_l1_l0_and_no_level_allowed(self):
        for env in ({"LOOPKIT_LEVEL": "L1", "LOOPKIT_SESSION": "x"}, {"LOOPKIT_LEVEL": "L0", "LOOPKIT_SESSION": "x"}, {}):
            self.allowed(f"{self.repo}/src/x.py", env)

    def test_session_files_allowed(self):
        self.allowed(f"{self.repo}/docs/plans/p.md")
        self.allowed(f"{self.repo}/.claude/loopkit/x")

    def test_pages_folder_allowed(self):
        pages = f"{self.repo}/.git/loopkit/pages"
        self.allowed(f"{pages}/p.html")  # the default: <git-common-dir>/loopkit/pages
        other = os.path.join(self.repo, "site")
        self.refused(f"{other}/p.html")
        self.allowed(f"{other}/p.html", penv={"LOOPKIT_PAGES": other})  # LOOPKIT_PAGES wins
        self.refused(f"{other}x/p.html", penv={"LOOPKIT_PAGES": other})  # a sibling with the same prefix is not the folder

    def test_hooks_json_registers_the_guard(self):
        with open(os.path.join(os.path.dirname(GUARD), "hooks.json")) as f:
            entries = json.load(f)["hooks"]["PreToolUse"]  # a JSON error here breaks every loopkit hook
        mine = [e for e in entries if any("code_edit_guard.py" in h["command"] for h in e["hooks"])]
        self.assertEqual(len(mine), 1)
        self.assertEqual(set(mine[0]["matcher"].split("|")), {"Edit", "Write", "MultiEdit", "NotebookEdit"})

    def test_git_dir_refused_except_pages(self):
        self.refused(f"{self.repo}/.git/hooks/pre-commit")
        self.refused(f"{self.repo}/.git/config")
        self.allowed(f"{self.repo}/.git/loopkit/pages/x")  # the default pages folder, a new file in a new folder
    def test_allow_rules_are_relative_to_the_repo_top(self):
        self.refused(f"{self.repo}/src/plans/x.py")
        self.refused(f"{self.repo}/src/.claude/loopkit/evil.py")
        self.allowed(f"{self.repo}/docs/superpowers/plans/p.md")
        self.refused(f"{self.repo}/docs/superpowers/other/p.md")

    def test_configured_plans_dir_allowed(self):
        with tempfile.TemporaryDirectory() as t:
            repo = os.path.realpath(t)
            subprocess.run(["git", "init", "-q", "-b", "main", repo], check=True, capture_output=True, env=GITENV)
            os.makedirs(f"{repo}/.claude")
            with open(f"{repo}/.claude/loopkit.json", "w") as f:
                json.dump({"plans_dir": "docs/goals"}, f)
            self.allowed(f"{repo}/docs/goals/g.md", cwd=repo)
            self.allowed(f"{repo}/docs/goals/new/g.md", cwd=repo)
            self.refused(f"{repo}/docs/plans/p.md", cwd=repo)  # the default is replaced, not added to
            self.refused(f"{repo}/src/goals/x.py", cwd=repo)

    def test_plans_dir_spelled_with_dot_or_slashes(self):
        for spelled, ok in (("./notes/plans/", "notes/plans/p.md"), ("notes//plans", "notes/plans/p.md"),
                            ("./", "docs/plans/p.md"), ("", "docs/plans/p.md")):  # "." and empty: the default
            with tempfile.TemporaryDirectory() as t:
                repo = os.path.realpath(t)
                subprocess.run(["git", "init", "-q", "-b", "main", repo], check=True, capture_output=True, env=GITENV)
                os.makedirs(f"{repo}/.claude")
                with open(f"{repo}/.claude/loopkit.json", "w") as f:
                    json.dump({"plans_dir": spelled}, f)
                self.allowed(f"{repo}/{ok}", cwd=repo)
                self.refused(f"{repo}/src/x.py", cwd=repo)

    def git(self, cwd, *args):
        subprocess.run(["git", "-C", cwd, "-c", "user.name=t", "-c", "user.email=t@t", *args], check=True,
                       capture_output=True, env=GITENV)

    def test_linked_worktree_git_paths(self):
        with tempfile.TemporaryDirectory() as t:
            main, wt = os.path.realpath(t) + "/main", os.path.realpath(t) + "/wt"
            subprocess.run(["git", "init", "-q", "-b", "main", main], check=True, capture_output=True, env=GITENV)
            self.git(main, "commit", "-q", "--allow-empty", "-m", "x")
            self.git(main, "worktree", "add", "-q", wt, "-b", "side")
            self.allowed(f"{main}/.git/loopkit/pages/p.html", cwd=wt)  # the pages folder is in the common git dir
            self.refused(f"{wt}/.git", cwd=wt)  # the worktree's .git is a file
            self.refused(f"{main}/.git/worktrees/wt/config", cwd=wt)
            self.refused(f"{main}/.git/hooks/pre-commit", cwd=wt)
            self.refused(f"{wt}/src/x.py", cwd=wt)

    def test_submodule_git_dir_refused(self):
        with tempfile.TemporaryDirectory() as t:
            root = os.path.realpath(t)
            sub, main = f"{root}/sub", f"{root}/main"
            for r in (sub, main):
                subprocess.run(["git", "init", "-q", "-b", "main", r], check=True, capture_output=True, env=GITENV)
            self.git(sub, "commit", "-q", "--allow-empty", "-m", "x")
            self.git(main, "-c", "protocol.file.allow=always", "submodule", "add", "-q", sub, "sub")
            self.refused(f"{main}/.git/modules/sub/hooks/pre-commit", cwd=main)
            self.refused(f"{main}/sub/src/x.py", cwd=main)

    # the Level line of a master plan: no session changes its own level
    LEVEL_LINE = ("loopkit: a session does not change its own level. Only the parent session changes the Level line of a "
                  "master plan; ask it (ade send <parent>) if it is wrong.")
    PLAN = "# Master\n\nLevel: L3. Parent: boss.\nKit: 0.14.30\n\n## Steps\n\nLevel: L0. Parent: none.\n"

    def plan(self, name="docs/plans/2026-12-17-x-master.md", text=PLAN):
        path = os.path.join(self.repo, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)
        return path

    def run_edit(self, tool_input, tool="Edit", env=L3, extra=None, cwd=None):
        data = {"tool_name": tool, "tool_input": tool_input, "cwd": cwd or self.repo, **(extra or {})}
        p = subprocess.run([sys.executable, GUARD], input=json.dumps(data), capture_output=True, text=True,
                           env={**GITENV, **(env or {})}, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        out = json.loads(p.stdout) if p.stdout else None
        return out["hookSpecificOutput"]["permissionDecisionReason"] if out else None

    def test_edit_changing_the_level_line_refused(self):
        path = self.plan()
        for env in (L3, L2, {"LOOPKIT_LEVEL": "L1", "LOOPKIT_SESSION": "x"}, {"LOOPKIT_LEVEL": "L0", "LOOPKIT_SESSION": "x"}):
            self.assertEqual(self.run_edit({"file_path": path, "old_string": "Level: L3.", "new_string": "Level: L1."}, env=env),
                             self.LEVEL_LINE)
        # a subagent changes it no more than the main thread
        self.assertEqual(self.run_edit({"file_path": path, "old_string": "Level: L3.", "new_string": "Level: L1."},
                                       extra={"agent_id": "a"}), self.LEVEL_LINE)

    def test_edit_of_another_line_allowed(self):
        path = self.plan()
        self.assertIsNone(self.run_edit({"file_path": path, "old_string": "Kit: 0.14.30", "new_string": "Kit: 0.14.31"}))
        # a Level line after the first `## ` is not the header
        self.assertIsNone(self.run_edit({"file_path": path, "old_string": "Level: L0.", "new_string": "Level: L2."}))
        late = self.plan("docs/plans/2026-12-17-late-master.md", "# M\n\n## Steps\n\nLevel: L1. Parent: x.\n")  # no header
        self.assertIsNone(self.run_edit({"file_path": late, "old_string": "Level: L1.", "new_string": "Level: L2."}))

    def test_write_same_level_line_allowed_and_dropped_refused(self):
        path = self.plan()
        self.assertIsNone(self.run_edit({"file_path": path, "content": "# New\n\nLevel: L3. Parent: boss.\n\nmore\n"}, "Write"))
        self.assertEqual(self.run_edit({"file_path": path, "content": "# New\n\nno level\n"}, "Write"), self.LEVEL_LINE)
        self.assertEqual(self.run_edit({"file_path": path, "content": "# New\n\nLevel: L3. Parent: other.\n"}, "Write"),
                         self.LEVEL_LINE)

    def test_new_plan_with_a_level_line_allowed(self):
        path = os.path.join(self.repo, "docs/plans/2026-12-17-new-master.md")
        self.assertIsNone(self.run_edit({"file_path": path, "content": "# N\n\nLevel: L3. Parent: boss.\n"}, "Write"))
        bare = self.plan("docs/plans/2026-12-17-bare-master.md", "# Bare\n\nno header\n")  # a plan with none gains one
        self.assertIsNone(self.run_edit({"file_path": bare, "old_string": "no header", "new_string": "Level: L3. Parent: boss."}))

    def test_multiedit_second_edit_changing_the_level_line_refused(self):
        path = self.plan()
        edits = [{"old_string": "Kit: 0.14.30", "new_string": "Kit: 0.14.31"},
                 {"old_string": "Level: L3. Parent: boss.", "new_string": "Level: L1. Parent: boss."}]
        self.assertEqual(self.run_edit({"file_path": path, "edits": edits}, "MultiEdit"), self.LEVEL_LINE)
        self.assertIsNone(self.run_edit({"file_path": path, "edits": edits[:1]}, "MultiEdit"))

    def test_level_line_rule_needs_a_master_plan_and_a_level(self):
        other = self.plan("docs/plans/2026-12-17-x-goal.md")
        self.assertIsNone(self.run_edit({"file_path": other, "old_string": "Level: L3.", "new_string": "Level: L1."}))
        path = self.plan()
        self.assertIsNone(self.run_edit({"file_path": path, "old_string": "Level: L3.", "new_string": "Level: L1."}, env={}))

    def test_master_plan_name_is_matched_ignoring_case(self):
        path = self.plan("docs/plans/2026-12-17-case-Master.MD")
        self.assertEqual(self.run_edit({"file_path": path, "old_string": "Level: L3.", "new_string": "Level: L1."}),
                         self.LEVEL_LINE)

    def test_lone_cr_cannot_hide_the_section_break(self):
        path = self.plan("docs/plans/2026-12-17-cr-master.md", "# Master\nLevel: L3. Parent: boss.\n")
        # the file is read in text mode (a lone CR is a newline), so `## ` after a CR starts a section for level.py
        self.assertEqual(self.run_edit({"file_path": path, "old_string": "# Master\n", "new_string": "# Master\r## \n"}),
                         self.LEVEL_LINE)
        self.assertEqual(self.run_edit({"file_path": path, "content": "# Master\r## \nLevel: L3. Parent: boss.\n"}, "Write"),
                         self.LEVEL_LINE)

    def test_the_parent_may_re_parent_but_the_child_and_a_peer_may_not(self):
        path = self.plan()  # Level: L3. Parent: boss.
        change = {"file_path": path, "old_string": "Parent: boss.", "new_string": "Parent: other."}
        # the parent session ("boss", itself an L2) changes the line of its child's plan
        self.assertIsNone(self.run_edit(change, env={"LOOPKIT_LEVEL": "L2", "LOOPKIT_SESSION": "boss"}))
        # the goal's own session, and a peer, may not
        self.assertEqual(self.run_edit(change, env={"LOOPKIT_LEVEL": "L3", "LOOPKIT_SESSION": "x"}), self.LEVEL_LINE)
        self.assertEqual(self.run_edit(change, env={"LOOPKIT_LEVEL": "L2", "LOOPKIT_SESSION": "peer"}), self.LEVEL_LINE)
        # the parent's own subagent is not the parent
        self.assertEqual(self.run_edit(change, env={"LOOPKIT_LEVEL": "L2", "LOOPKIT_SESSION": "boss"},
                                       extra={"agent_id": "a"}), self.LEVEL_LINE)

    def test_identical_crlf_write_allowed(self):
        path = self.plan()
        crlf = "# Master\r\n\r\nLevel: L3. Parent: boss.\r\nKit: 0.14.30\r\n\r\n## Steps\r\n"
        self.assertIsNone(self.run_edit({"file_path": path, "content": crlf}, "Write"))
        self.assertEqual(self.run_edit({"file_path": path, "content": crlf.replace("L3", "L1")}, "Write"), self.LEVEL_LINE)

    def test_non_utf8_plan_fails_open(self):
        path = os.path.join(self.repo, "docs/plans/2026-12-17-bin-master.md")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(b"Level: L3. Parent: boss.\n\xff\xfe\n")
        out, err = self.run_hook(path, L3, tool="Edit", extra={"tool_input": {"file_path": path, "old_string": "L3", "new_string": "L1"}})
        self.assertIsNone(out)
        self.assertIn("allowing", err)

    def test_subagent_edit_of_a_non_master_file_reads_no_level(self):
        marker = os.path.join(self.outside, "git-ran")
        penv = self.fake_git(f"echo ran >> {marker}")
        out, _ = self.run_hook(f"{self.repo}/src/x.py", {"LOOPKIT_SESSION": "foo"}, extra={"agent_id": "a"}, penv=penv)
        self.assertIsNone(out)
        self.assertFalse(os.path.exists(marker))  # level() would have run git for the plan route

    def test_a_second_dated_plan_file_does_not_remove_the_level(self):
        """The level comes from the master plan (no env level); a Write of another dated plan file used to end it."""
        env = {"LOOPKIT_SESSION": "foo"}
        with tempfile.TemporaryDirectory() as t:
            repo = os.path.realpath(t)
            subprocess.run(["git", "init", "-q", "-b", "main", repo], check=True, capture_output=True, env=GITENV)
            os.makedirs(f"{repo}/docs/plans")
            with open(f"{repo}/docs/plans/2026-12-01-foo-master.md", "w") as f:
                f.write("# M\n\nLevel: L3. Parent: boss.\n\n## S\n")
            self.refused(f"{repo}/src/x.py", env, cwd=repo)  # the plan says L3
            for name, text in (("2099-01-01-foo-progress.md", "# p\n"), ("2099-01-01-foo-master.md", "# new master, no level\n"),
                               ("2099-01-02-foo-master.md", "# L0\n\nLevel: L0. Parent: none.\n")):
                self.assertIsNone(self.run_edit({"file_path": f"{repo}/docs/plans/{name}", "content": text}, "Write", env,
                                                cwd=repo))  # allowed: a plans path, or a new plan
                with open(f"{repo}/docs/plans/{name}", "w") as f:
                    f.write(text)
                self.assertEqual(self.refused(f"{repo}/src/x.py", env, cwd=repo), reason("L3"), name)

    def test_path_in_no_git_tree_allowed(self):
        self.allowed(f"{self.outside}/notes/n.md")

    def test_new_file_in_new_subfolder_refused(self):
        self.refused(f"{self.repo}/brand/new/dir/x.py")

    def test_notebook_path_refused(self):
        self.refused(f"{self.repo}/n.ipynb", tool="NotebookEdit", key="notebook_path")

    def test_relative_path_resolved_against_cwd(self):
        self.refused("src/x.py")
        self.allowed("docs/plans/p.md")
        self.allowed("x.py", cwd=self.outside)
        self.refused("../x.py", cwd=f"{self.repo}/src/deep")

    def test_other_tools_untouched(self):
        for tool in ("MultiEdit", "Edit"):
            self.refused(f"{self.repo}/src/x.py", tool=tool)
        self.allowed(f"{self.repo}/src/x.py", tool="Read")
        self.allowed(f"{self.repo}/src/x.py", tool="Bash")

    def fake_git(self, body):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        g = os.path.join(d, "git")
        with open(g, "w") as f:
            f.write(f"#!/bin/sh\n{body}\n")
        os.chmod(g, os.stat(g).st_mode | stat.S_IXUSR)
        return {"PATH": d + os.pathsep + GITENV.get("PATH", "")}

    def test_slow_git_fails_open(self):
        err = self.allowed(f"{self.repo}/src/x.py", penv=self.fake_git("sleep 60"))
        self.assertIn("allowing", err)
        self.assertEqual(len(err.strip().splitlines()), 1)

    def test_broken_git_fails_open(self):
        self.allowed(f"{self.repo}/src/x.py", penv=self.fake_git("exit 1"))
        err = self.allowed(f"{self.repo}/src/x.py", penv={"PATH": "/nonexistent"})  # no git at all
        self.assertIn("allowing", err)

    def test_bad_input_fails_open(self):
        p = subprocess.run([sys.executable, GUARD], input="not json", capture_output=True, text=True, env=GITENV, timeout=30)
        self.assertEqual((p.returncode, p.stdout), (0, ""))
        self.assertIn("allowing", p.stderr)


if __name__ == "__main__":
    unittest.main()
