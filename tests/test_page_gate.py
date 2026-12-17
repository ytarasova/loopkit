"""Tests for hooks/page_gate.py, driven as Claude Code drives it: a subprocess with the hook JSON on stdin.
Synthetic: a temp git repo holding a stub check-page.py (tests/fixtures/stub-check-page.py) whose exit code and output
the test sets through STUB_EXIT, STUB_OUT and STUB_SLEEP.

    python3 -W error::DeprecationWarning -m unittest tests/test_page_gate.py
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
GATE = os.path.join(HERE, "..", "hooks", "page_gate.py")
STUB = os.path.join(HERE, "fixtures", "stub-check-page.py")
HOME = tempfile.mkdtemp()
GITENV = {**{k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "LOOPKIT_", "CLAUDE_PLUGIN_ROOT", "STUB_"))},
          "HOME": HOME, "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}
LEVEL = {"LOOPKIT_LEVEL": "L3", "LOOPKIT_SESSION": "x"}
STALE = 'page "g" is out of date: as of 2026-12-16 10:00, the progress file at 2026-12-16 11:00; rebuild it with page.py g.'
MERGED = "python3 skills/write-goal/scripts/progress.py g report merged 5 \"done\""


def tearDownModule():
    if os.path.dirname(HOME) == tempfile.gettempdir():
        shutil.rmtree(HOME, ignore_errors=True)


class Gate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = os.path.realpath(self.tmp.name)
        subprocess.run(["git", "init", "-q", "-b", "main", self.repo], check=True, capture_output=True, env=GITENV)
        self.install(".claude/skills/write-goal/scripts")

    def tearDown(self):
        self.tmp.cleanup()

    def install(self, where):
        d = os.path.join(self.repo, where)
        os.makedirs(d, exist_ok=True)
        shutil.copy(STUB, os.path.join(d, "check-page.py"))

    def run_hook(self, command, env=None):
        data = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": self.repo}
        p = subprocess.run([sys.executable, GATE], input=json.dumps(data), capture_output=True, text=True,
                           env={**GITENV, **(env or {})}, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        return (json.loads(p.stdout)["hookSpecificOutput"]["permissionDecisionReason"] if p.stdout else None), p.stderr

    def refused(self, command, env=None):
        reason, _ = self.run_hook(command, {**LEVEL, "STUB_EXIT": "1", "STUB_OUT": STALE, **(env or {})})
        self.assertIsNotNone(reason, f"allowed: {command}")
        return reason

    def allowed(self, command, env=None):
        reason, err = self.run_hook(command, {**LEVEL, "STUB_EXIT": "1", "STUB_OUT": STALE, **(env or {})})
        self.assertIsNone(reason, f"refused: {command}")
        return err

    def test_failing_page_refuses_with_the_lines_and_the_fix(self):
        r = self.refused(MERGED)
        self.assertTrue(r.startswith("loopkit: the goal's page is stale or broken, so this report is not recorded yet:\n"))
        self.assertIn(STALE, r)
        self.assertTrue(r.endswith("rebuild it with page.py g (local only; pages stay local), then report again."))

    def test_each_gated_kind_and_at_most_ten_lines(self):
        for kind in ("finish", "merged", "live", "signal"):
            self.refused(f"python3 progress.py g report {kind} 5 x")
        r = self.refused(MERGED, {"STUB_OUT": "\n".join(f"line{i}" for i in range(15))})
        self.assertIn("line9", r)
        self.assertNotIn("line10", r)

    def test_passing_page_allowed(self):
        self.allowed(MERGED, {"STUB_EXIT": "0", "STUB_OUT": "ok"})

    def test_other_kinds_and_other_commands_allowed(self):
        self.allowed('python3 progress.py g report blocker "stuck"')
        self.allowed('python3 progress.py g now "x"')
        self.allowed('ade send parent "report merged 5"')

    def test_no_level_and_low_levels_allowed(self):
        self.allowed(MERGED, {"LOOPKIT_LEVEL": "L1"})
        self.allowed(MERGED, {"LOOPKIT_LEVEL": "L0"})
        reason, _ = self.run_hook(MERGED, {"STUB_EXIT": "1", "STUB_OUT": STALE})
        self.assertIsNone(reason)

    def test_l2_is_gated(self):
        self.refused(MERGED, {"LOOPKIT_LEVEL": "L2"})

    def test_missing_page_fails_open(self):
        self.allowed(MERGED, {"STUB_OUT": 'page "g" has no HTML at docs/plans/2026-12-16-g-page.html.'})

    def test_no_check_page_fails_open(self):
        shutil.rmtree(os.path.join(self.repo, ".claude"))
        self.assertIn("no check-page.py", self.allowed(MERGED))

    def test_check_page_found_in_plugin_root(self):
        shutil.rmtree(os.path.join(self.repo, ".claude"))
        with tempfile.TemporaryDirectory() as root:
            d =os.path.join(root, "skills", "write-goal", "scripts")
            os.makedirs(d)
            shutil.copy(STUB, os.path.join(d, "check-page.py"))
            self.refused(MERGED, {"CLAUDE_PLUGIN_ROOT": root})

    def test_timeout_fails_open(self):
        self.allowed(MERGED, {"STUB_SLEEP": "60", "STUB_EXIT": "0"})

    def test_odd_exit_fails_open(self):
        self.allowed(MERGED, {"STUB_EXIT": "2"})

    def test_wrapped_forms_refused(self):
        self.refused(f"bash -c '{MERGED}'")
        self.refused(f"cd {self.repo} && {MERGED}")
        self.refused(f"env X=1 {MERGED}")
        self.refused("python3 /a/b/progress.py g 2026-12-16 report finish 5 x")

    def test_quoted_mention_is_data(self):
        self.allowed('git commit -m "run progress.py g report merged 5 later"')

    def test_not_a_hook_call_and_bad_input_allowed(self):
        p = subprocess.run([sys.executable, GATE], input="not json", capture_output=True, text=True, env=GITENV)
        self.assertEqual((p.returncode, p.stdout), (0, ""))


if __name__ == "__main__":
    unittest.main()
