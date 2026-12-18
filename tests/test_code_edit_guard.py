"""Tests for hooks/code_edit_guard.py, driven as Claude Code drives it: a subprocess with the hook JSON on stdin.
Everything is synthetic: a temp git repo, git reading no real config. The guard acts only in the main thread of an L2 or L3
session (LOOPKIT_LEVEL with LOOPKIT_SESSION); a subagent's input carries `agent_id`.

    python3 -W error::DeprecationWarning -m unittest tests/test_code_edit_guard.py
"""

# A failed match or lookup raises in a test, which fails it: the Optional rules would only add asserts.
# pyright: reportOptionalSubscript=false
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


def tearDownModule():
    if os.path.dirname(HOME) == tempfile.gettempdir():  # the folder this file made, never anything else
        shutil.rmtree(HOME, ignore_errors=True)


def reason(level, who="a sonnet subagent (haiku when mechanical)"):
    return (f"loopkit: this {level} session's main thread writes no code. The owner: \"can we make sure we don't use opus "
            f"models for actual buildin\" and \"that should be part of loopkit\". Dispatch {who} "
            "for this edit; plans, progress, evidence and page files are yours.")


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

    def repo_with_settings(self, content):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        repo = os.path.realpath(t.name)
        subprocess.run(["git", "init", "-q", "-b", "main", repo], check=True, capture_output=True, env=GITENV)
        os.makedirs(f"{repo}/.claude")
        with open(f"{repo}/.claude/loopkit.json", "w") as f:
            f.write(content if isinstance(content, str) else json.dumps(content))
        return repo

    def test_subagents_agy_refusal_names_agy(self):
        repo = self.repo_with_settings({"subagents": "agy"})
        agy = "agy (agy --dangerously-skip-permissions --model <the step's model> -p)"
        for env, lv in ((L3, "L3"), (L2, "L2")):
            msg = self.refused(f"{repo}/src/x.py", env, cwd=repo)
            self.assertIn("Dispatch agy", msg)
            self.assertIn("agy --dangerously-skip-permissions --model <the step's model> -p", msg)
            self.assertNotIn("sonnet", msg)
            self.assertEqual(msg, reason(lv, agy))
        self.allowed(f"{repo}/docs/plans/p.md", cwd=repo)

    def test_subagents_agy_command_and_build_model(self):
        cases = (
            ({"subagents": "agy", "subagent_models": {"build": "gemini-4-neon-high", "review": "gemini-4-neon-xhigh"}},
             "agy (agy --dangerously-skip-permissions --model gemini-4-neon-high -p)"),
            ({"subagents": "agy", "subagent_command": "agy --auto", "subagent_models": {"build": "gemini-4-neon-high"}},
             "agy (agy --auto --model gemini-4-neon-high -p)"),
            ({"subagents": "agy", "subagent_command": "agy --auto"},
             "agy (agy --auto --model <the step's model> -p)"),
            ({"subagents": "agy", "subagent_models": {"build": {"R0": "gemini-4-flash", "R1": "gemini-4-neon-high", "R2": "gemini-4-neon-xhigh"}}},
             "agy (agy --dangerously-skip-permissions --model <the step's model> -p)"),
            ({"subagents": "agy", "subagent_command": ""},
             "agy (agy --dangerously-skip-permissions --model <the step's model> -p)"),
            ({"subagents": "agy", "subagent_command": "   "},
             "agy (agy --dangerously-skip-permissions --model <the step's model> -p)"),
            ({"subagents": "agy", "subagent_models": {"review": "gemini-4-neon-xhigh"}},
             "agy (agy --dangerously-skip-permissions --model <the step's model> -p)"),
            ({"subagents": "agy", "subagent_models": "bad"},
             "agy (agy --dangerously-skip-permissions --model <the step's model> -p)"),
            ({"subagents": "agy", "subagent_models": {"build": 123}},
             "agy (agy --dangerously-skip-permissions --model <the step's model> -p)"),
            ({"subagents": "agy", "subagent_models": {"build": "  "}},
             "agy (agy --dangerously-skip-permissions --model <the step's model> -p)"),
        )
        for cfg, who in cases:
            repo = self.repo_with_settings(cfg)
            msg = self.refused(f"{repo}/src/x.py", cwd=repo)
            self.assertNotIn("sonnet", msg)
            self.assertEqual(msg, reason("L3", who))

    def test_subagents_agy_strips_trailing_dash_p(self):
        cases = (
            ({"subagents": "agy", "subagent_command": "agy --auto -p", "subagent_models": {"build": "gemini-4-neon-high"}},
             "agy (agy --auto --model gemini-4-neon-high -p)"),
            ({"subagents": "agy", "subagent_command": "agy --dangerously-skip-permissions -p"},
             "agy (agy --dangerously-skip-permissions --model <the step's model> -p)"),
            ({"subagents": "agy", "subagent_command": "agy --auto -p ", "subagent_models": {"build": {"R0": "a", "R1": "b", "R2": "c"}}},
             "agy (agy --auto --model <the step's model> -p)"),
        )
        for cfg, who in cases:
            repo = self.repo_with_settings(cfg)
            msg = self.refused(f"{repo}/src/x.py", cwd=repo)
            self.assertNotIn("sonnet", msg)
            self.assertEqual(msg, reason("L3", who))

    def test_subagents_unset_claude_unknown_legacy_and_bad_command_keep_sonnet_wording(self):
        cases = (
            {},
            {"subagents": "claude"},
            {"subagents": "other"},
            {"builder": "agy"},
            {"subagents": "agy", "subagent_command": 123},
            {"subagents": "agy", "subagent_command": ["agy"]},
            {"subagents": "agy", "subagent_command": None},
            {"subagents": "agy", "subagent_command": True},
        )
        for cfg in cases:
            repo = self.repo_with_settings(cfg)
            self.assertEqual(self.refused(f"{repo}/src/x.py", cwd=repo), reason("L3"))

    def test_bad_settings_file_refuses_with_sonnet_wording(self):
        for raw in ("{not json", "[]", "123", "null"):
            repo = self.repo_with_settings(raw)
            self.assertEqual(self.refused(f"{repo}/src/x.py", cwd=repo), reason("L3"))
            self.allowed(f"{repo}/docs/plans/p.md", cwd=repo)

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
