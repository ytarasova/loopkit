"""Security refusal tests for hooks/code_edit_guard.py."""

# pyright: reportOptionalSubscript=false
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

GUARD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hooks", "code_edit_guard.py")
HOME = tempfile.mkdtemp()
GITENV = {**{k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "LOOPKIT_", "TMUX", "ADE_", "ORCA_"))}, "HOME": HOME,
          "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}
L2 = {"LOOPKIT_LEVEL": "L2", "LOOPKIT_SESSION": "x"}
L3 = {"LOOPKIT_LEVEL": "L3", "LOOPKIT_SESSION": "x"}


def tearDownModule():
    if os.path.dirname(HOME) == tempfile.gettempdir():
        shutil.rmtree(HOME, ignore_errors=True)


def reason(level):
    return (f"loopkit: this {level} session's main thread writes no code. The owner: \"can we make sure we don't use opus "
            "models for actual buildin\" and \"that should be part of loopkit\". Hand this to a product engineer: a Neon (agy), "
            "Sonnet or Opus goal session in its own worktree, started by the project lead for this edit; plans, progress, "
            "evidence and page files are yours.")


class Guard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.repo = os.path.realpath(cls.tmp.name)
        subprocess.run(["git", "init", "-q", "-b", "main", cls.repo], check=True, capture_output=True, env=GITENV)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def run_hook(self, path, env=L3, tool="Write", key="file_path", extra=None, cwd=None):
        data = {"tool_name": tool, "tool_input": {key: path}, "cwd": cwd or self.repo, **(extra or {})}
        p = subprocess.run([sys.executable, GUARD], input=json.dumps(data), capture_output=True, text=True,
                           env={**GITENV, **(env or {})}, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout) if p.stdout else None

    def refused(self, path, env=L3, **kw):
        out = self.run_hook(path, env, **kw)
        self.assertIsNotNone(out, f"allowed: {path}")
        h = out["hookSpecificOutput"]
        self.assertEqual((h["hookEventName"], h["permissionDecision"]), ("PreToolUse", "deny"))
        return h["permissionDecisionReason"]

    def allowed(self, path, env=L3, **kw):
        self.assertIsNone(self.run_hook(path, env, **kw), f"refused: {path}")

    def git(self, cwd, *args):
        subprocess.run(["git", "-C", cwd, "-c", "user.name=t", "-c", "user.email=t@t", *args], check=True,
                       capture_output=True, env=GITENV)

    def test_l0_l1_l2_and_main_checkout_l3_refused(self):
        for token, canon in (("L0", "L0"), ("chief", "L0"), ("L1", "L1"), ("L2", "L2"), ("lead", "L2"), ("L3", "L3"), ("product-engineer", "L3")):
            self.assertEqual(self.refused(f"{self.repo}/src/x.py", {"LOOPKIT_LEVEL": token, "LOOPKIT_SESSION": "x"}), reason(canon))
        self.allowed(f"{self.repo}/src/x.py", env={})

    def test_epic_linked_worktree_allowed_and_lead_refused(self):
        with tempfile.TemporaryDirectory() as t:
            main = os.path.realpath(t) + "/main"
            wt = os.path.realpath(t) + "/wt"
            subprocess.run(["git", "init", "-q", "-b", "main", main], check=True, capture_output=True, env=GITENV)
            self.git(main, "commit", "-q", "--allow-empty", "-m", "x")
            self.git(main, "worktree", "add", "-q", wt, "-b", "side")
            for lv in ("L3", "product-engineer", "epic"):
                self.allowed(f"{wt}/src/x.py", env={"LOOPKIT_LEVEL": lv, "LOOPKIT_SESSION": "x"}, cwd=wt)
            for lv in ("L2", "lead"):
                self.refused(f"{wt}/src/x.py", env={"LOOPKIT_LEVEL": lv, "LOOPKIT_SESSION": "x"}, cwd=wt)
            self.refused(f"{wt}/.git", env=L3, cwd=wt)
            self.refused(f"{main}/.git/hooks/pre-commit", env=L3, cwd=wt)
            self.refused(f"{main}/.git/worktrees/wt/config", env=L3, cwd=wt)

    def test_session_and_pages_files_allowed(self):
        self.allowed(f"{self.repo}/docs/plans/p.md", env=L2)
        self.allowed(f"{self.repo}/.claude/loopkit/x", env=L2)
        self.allowed(f"{self.repo}/.git/loopkit/pages/p.html", env=L2)
        self.refused(f"{self.repo}/.git/config", env=L3)
        self.refused(f"{self.repo}/.git/hooks/pre-commit", env=L3)

    def test_hooks_json_registers_the_guard(self):
        with open(os.path.join(os.path.dirname(GUARD), "hooks.json")) as f:
            entries = json.load(f)["hooks"]["PreToolUse"]
        mine = [e for e in entries if any("code_edit_guard.py" in h["command"] for h in e["hooks"])]
        self.assertEqual(len(mine), 1)
        self.assertEqual(set(mine[0]["matcher"].split("|")), {"Edit", "Write", "MultiEdit", "NotebookEdit"})

    def test_code_edit_exempt_allows_listed_chief_and_refuses_unlisted(self):
        def make_repo(raw):
            t = tempfile.TemporaryDirectory()
            self.addCleanup(t.cleanup)
            repo = os.path.realpath(t.name)
            subprocess.run(["git", "init", "-q", "-b", "main", repo], check=True, capture_output=True, env=GITENV)
            os.makedirs(f"{repo}/.claude")
            with open(f"{repo}/.claude/loopkit.json", "w", encoding="utf-8") as f:
                f.write(raw)
            return repo

        chief = {"LOOPKIT_LEVEL": "chief", "LOOPKIT_SESSION": "x"}
        l0 = {"LOOPKIT_LEVEL": "L0", "LOOPKIT_SESSION": "x"}
        repo_ok = make_repo(json.dumps({"code_edit_exempt": ["chief"]}))
        self.allowed(f"{repo_ok}/src/x.py", env=chief, cwd=repo_ok)
        self.allowed(f"{repo_ok}/src/x.py", env=l0, cwd=repo_ok)
        self.refused(f"{repo_ok}/src/x.py", env=L2, cwd=repo_ok)
        self.refused(f"{repo_ok}/.git/config", env=chief, cwd=repo_ok)
        repo_no = make_repo(json.dumps({"code_edit_exempt": []}))
        self.refused(f"{repo_no}/src/x.py", env=chief, cwd=repo_no)
        repo_bad = make_repo(json.dumps({"code_edit_exempt": ["unknown"]}))
        self.refused(f"{repo_bad}/src/x.py", env=chief, cwd=repo_bad)

    def test_nested_repo_inherits_outer_code_edit_exempt(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        outer = os.path.realpath(t.name)
        subprocess.run(["git", "init", "-q", "-b", "main", outer], check=True, capture_output=True, env=GITENV)
        os.makedirs(f"{outer}/.claude")
        with open(f"{outer}/.claude/loopkit.json", "w", encoding="utf-8") as f:
            json.dump({"code_edit_exempt": ["chief"]}, f)

        def init_nested(rel, settings=None):
            sub = f"{outer}/{rel}"
            os.makedirs(sub, exist_ok=True)
            subprocess.run(["git", "init", "-q", "-b", "main", sub], check=True, capture_output=True, env=GITENV)
            if settings is not None:
                os.makedirs(f"{sub}/.claude", exist_ok=True)
                with open(f"{sub}/.claude/loopkit.json", "w", encoding="utf-8") as f:
                    f.write(settings)
            return sub

        chief = {"LOOPKIT_LEVEL": "chief", "LOOPKIT_SESSION": "x"}
        l0 = {"LOOPKIT_LEVEL": "L0", "LOOPKIT_SESSION": "x"}

        nested = init_nested("wiki/work/ptm")
        self.allowed(f"{nested}/note.md", env=chief, cwd=nested)
        self.allowed(f"{nested}/note.md", env=l0, cwd=nested)
        self.refused(f"{nested}/note.md", env=L2, cwd=nested)
        self.refused(f"{nested}/.git/config", env=chief, cwd=nested)

        sub_other = init_nested("sub_other", json.dumps({"plans_dir": "notes"}))
        self.allowed(f"{sub_other}/note.md", env=chief, cwd=sub_other)

        sub_override = init_nested("sub_override", json.dumps({"code_edit_exempt": []}))
        self.refused(f"{sub_override}/note.md", env=chief, cwd=sub_override)

        sub_bad = init_nested("sub_bad", json.dumps({"code_edit_exempt": ["unknown"]}))
        self.refused(f"{sub_bad}/note.md", env=chief, cwd=sub_bad)

    def test_epic_sibling_worktree_allowed_and_other_parent_or_main_refused(self):
        with tempfile.TemporaryDirectory() as t:
            base = os.path.realpath(t)
            main = f"{base}/main"
            goal_a_state = f"{base}/goal-a/state-x"
            goal_a_pr = f"{base}/goal-a/pr-work"
            goal_b_pr = f"{base}/goal-b/other-work"
            other_main = f"{base}/other-main"
            other_wt = f"{base}/goal-a/other-repo-wt"

            subprocess.run(["git", "init", "-q", "-b", "main", main], check=True, capture_output=True, env=GITENV)
            self.git(main, "commit", "-q", "--allow-empty", "-m", "x")
            self.git(main, "worktree", "add", "-q", goal_a_state, "-b", "state/goal-a")
            self.git(main, "worktree", "add", "-q", goal_a_pr, "-b", "feat/pr-work")
            self.git(main, "worktree", "add", "-q", goal_b_pr, "-b", "feat/other-work")

            subprocess.run(["git", "init", "-q", "-b", "main", other_main], check=True, capture_output=True, env=GITENV)
            self.git(other_main, "commit", "-q", "--allow-empty", "-m", "y")
            self.git(other_main, "worktree", "add", "-q", other_wt, "-b", "feat/x")

            for lv in ("L3", "product-engineer", "epic"):
                self.allowed(f"{goal_a_pr}/src/x.py", env={"LOOPKIT_LEVEL": lv, "LOOPKIT_SESSION": "x"}, cwd=goal_a_state)
            for lv in ("L2", "lead"):
                self.refused(f"{goal_a_pr}/src/x.py", env={"LOOPKIT_LEVEL": lv, "LOOPKIT_SESSION": "x"}, cwd=goal_a_state)
            self.refused(f"{goal_a_pr}/.git", env=L3, cwd=goal_a_state)
            self.refused(f"{main}/.git/worktrees/pr-work/config", env=L3, cwd=goal_a_state)
            self.refused(f"{goal_b_pr}/src/x.py", env=L3, cwd=goal_a_state)
            self.refused(f"{main}/src/x.py", env=L3, cwd=goal_a_state)
            self.refused(f"{other_wt}/src/x.py", env=L3, cwd=goal_a_state)


if __name__ == "__main__":
    unittest.main()
