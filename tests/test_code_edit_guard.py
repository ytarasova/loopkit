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
GITENV = {**{k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "LOOPKIT_", "TMUX", "ADE_", "ORCA_"))}, "HOME": HOME,
          "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}
L3 = {"LOOPKIT_LEVEL": "L3", "LOOPKIT_SESSION": "x"}
L2 = {"LOOPKIT_LEVEL": "L2", "LOOPKIT_SESSION": "x"}


GO = "loopkit: an L3 session never writes the release go; ask your L2 for 'go #<n>'."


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

    # the release go: <git common dir>/loopkit-release-go is the L2's to write and no L3's
    def test_the_release_go_is_the_l2s_to_write(self):
        go = f"{self.repo}/.git/loopkit-release-go"
        self.allowed(go, L2)
        self.assertEqual(self.refused(go, L3), GO)
        self.assertEqual(self.refused(go, L3, extra={"agent_id": "agent-1"}), GO)  # a subagent of an L3 as well
        self.assertEqual(self.refused(go, L3, tool="Edit"), GO)
        self.allowed(go, L2, extra={"agent_id": "agent-1"})
        self.allowed(go, {})
        for lv in ("L1", "L0"):
            self.allowed(go, {"LOOPKIT_LEVEL": lv, "LOOPKIT_SESSION": "x"})
        self.allowed("../.git/loopkit-release-go", L2, cwd=f"{self.repo}/src")  # a relative path is resolved first

    def test_only_that_exact_path_is_the_go(self):
        for p in ("loopkit-release-go2", "loopkit-release-go/x", "xloopkit-release-go", "hooks/loopkit-release-go",
                  "worktrees/w/loopkit-release-go", "loopkit/loopkit-release-go"):
            self.assertEqual(self.refused(f"{self.repo}/.git/{p}", L2), reason("L2"), p)  # as before: under .git/, refused
            self.assertEqual(self.refused(f"{self.repo}/.git/{p}", L3), reason("L3"), p)
        self.assertEqual(self.refused(f"{self.repo}/loopkit-release-go", L2), reason("L2"))  # the work tree's own file is code
        self.assertEqual(self.refused(f"{self.repo}/src/.git/loopkit-release-go", L2), reason("L2"))
        self.allowed(f"{self.repo}/src/.git/loopkit-release-go", L3, extra={"agent_id": "a"})  # a subagent edits freely, as before

    def test_a_go_under_another_repos_common_dir_is_judged_as_that_repos(self):
        with tempfile.TemporaryDirectory() as t:
            root = os.path.realpath(t)
            main, wt, other = f"{root}/main", f"{root}/wt", f"{root}/other"
            for r in (main, other):
                subprocess.run(["git", "init", "-q", "-b", "main", r], check=True, capture_output=True, env=GITENV)
            self.git(main, "commit", "-q", "--allow-empty", "-m", "x")
            self.git(main, "worktree", "add", "-q", wt, "-b", "side")
            self.allowed(f"{other}/.git/loopkit-release-go", L2)  # cwd is self.repo: the path's own repo decides
            self.assertEqual(self.refused(f"{other}/.git/loopkit-release-go", L3), GO)
            self.allowed(f"{main}/.git/loopkit-release-go", L2, cwd=wt)  # a linked worktree shares the common dir
            self.assertEqual(self.refused(f"{main}/.git/loopkit-release-go", L3, cwd=wt), GO)
            self.assertEqual(self.refused(f"{main}/.git/worktrees/wt/loopkit-release-go", L2, cwd=wt), reason("L2"))  # not the common dir
            self.assertEqual(self.refused(f"{wt}/.git/loopkit-release-go", L2, cwd=wt), reason("L2"))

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
