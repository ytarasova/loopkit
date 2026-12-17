"""Tests for hooks/linear_guard.py, driven as Claude Code drives it: a subprocess with the hook JSON on stdin.
Everything is synthetic: temp dirs, git reading no real config. The guard refuses an issue-tracker write in a level
session (L1-L3; LOOPKIT_LEVEL with LOOPKIT_SESSION, or a master plan); L0 and no level are untouched.

    python3 -W error::DeprecationWarning -m unittest tests/test_linear_guard.py
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

GUARD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hooks", "linear_guard.py")
HOME = tempfile.mkdtemp()
GITENV = {**{k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "LOOPKIT_"))}, "HOME": HOME,
          "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}
DENY = ("loopkit: issue-tracker writes go to the L0 first. The owner: \"tell chief-of-agents to coordinate with you on "
        "linear changes!\" Send it: ade send chief-of-staff \"linear: <what, which issue, why, source link>\". "
        "Nothing was written.")
WRITES = ("mcp__claude_ai_Linear__save_issue", "mcp__linear__create_comment")


def tearDownModule():
    if os.path.dirname(HOME) == tempfile.gettempdir():  # the folder this file made, never anything else
        shutil.rmtree(HOME, ignore_errors=True)


class Guard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.repo = os.path.realpath(cls.tmp.name)
        subprocess.run(["git", "init", "-q", "-b", "main", cls.repo], check=True, capture_output=True, env=GITENV)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def run_hook(self, tool, env=None, raw=None, cwd=None, extra=None):
        data = {"tool_name": tool, "tool_input": {"title": "x"}, "cwd": cwd or self.repo, **(extra or {})}
        p = subprocess.run([sys.executable, GUARD], input=raw if raw is not None else json.dumps(data),
                           capture_output=True, text=True, env={**GITENV, **(env or {})}, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout) if p.stdout else None, p.stderr

    def refused(self, tool, env, **kw):
        out, _ = self.run_hook(tool, env, **kw)
        self.assertIsNotNone(out, f"allowed: {tool}")
        h = out["hookSpecificOutput"]
        self.assertEqual((h["hookEventName"], h["permissionDecision"]), ("PreToolUse", "deny"))
        self.assertEqual(h["permissionDecisionReason"], DENY)

    def allowed(self, tool, env=None, **kw):
        out, err = self.run_hook(tool, env, **kw)
        self.assertIsNone(out, f"refused: {tool}")
        return err

    def test_levels_1_to_3_are_refused(self):
        for lv in ("L1", "L2", "L3"):
            for tool in WRITES:
                self.refused(tool, {"LOOPKIT_LEVEL": lv, "LOOPKIT_SESSION": "x"})

    def test_a_subagent_is_refused_too(self):
        self.refused(WRITES[0], {"LOOPKIT_LEVEL": "L3", "LOOPKIT_SESSION": "x"}, extra={"agent_id": "a1", "agent_type": "general-purpose"})

    def test_l0_and_no_level_are_untouched(self):
        for tool in WRITES:
            self.allowed(tool, {"LOOPKIT_LEVEL": "L0", "LOOPKIT_SESSION": "x"})
            self.allowed(tool)
            self.allowed(tool, {"LOOPKIT_LEVEL": "L3"})  # a level with no session is no level

    def test_reads_pass(self):
        for tool in ("mcp__claude_ai_Linear__list_issues", "mcp__claude_ai_Linear__get_issue", "mcp__linear__search_issues"):
            self.allowed(tool, {"LOOPKIT_LEVEL": "L3", "LOOPKIT_SESSION": "x"})

    def test_a_non_linear_tool_with_a_verb_passes(self):
        for tool in ("mcp__plugin_slack_slack__slack_create_todo", "mcp__jira__create_issue", "Edit", "Bash"):
            self.allowed(tool, {"LOOPKIT_LEVEL": "L3", "LOOPKIT_SESSION": "x"})

    def test_camel_case_words_and_verb_substrings(self):
        env = {"LOOPKIT_LEVEL": "L2", "LOOPKIT_SESSION": "x"}
        self.refused("mcp__linear__issueCreate", env)
        self.refused("mcp__LINEAR__Add-Label", env)
        self.allowed("mcp__linear__getSettings", env)  # "settings" is not the word "set"
        self.allowed("mcp__linear__list_comments", env)  # "comments" is not the word "comment"

    def test_a_master_plan_gives_the_level(self):
        with tempfile.TemporaryDirectory() as d:
            d = os.path.realpath(d)
            subprocess.run(["git", "init", "-q", "-b", "state/foo", d], check=True, capture_output=True, env=GITENV)
            os.makedirs(os.path.join(d, "docs", "plans"))
            plan = os.path.join(d, "docs", "plans", "2026-12-01-foo-master.md")
            with open(plan, "w", encoding="utf-8") as f:
                f.write("# T\n\nLevel: L2. Parent: lead.\n\n## Asks\n")
            self.refused(WRITES[0], {}, cwd=d)
            with open(plan, "w", encoding="utf-8") as f:
                f.write("# T\n\nLevel: L0. Parent: none.\n\n## Asks\n")
            self.allowed(WRITES[0], {}, cwd=d)

    def test_bad_json_fails_open(self):
        for raw in ("not json", "", "[]", json.dumps({"tool_name": 7})):
            err = self.allowed("", {"LOOPKIT_LEVEL": "L3", "LOOPKIT_SESSION": "x"}, raw=raw)
            self.assertEqual(len(err.strip().splitlines()), 1, err)
            self.assertIn("allowing", err)


if __name__ == "__main__":
    unittest.main()
