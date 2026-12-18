"""Security refusal tests for hooks/linear_guard.py."""

# pyright: reportOptionalSubscript=false
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

GUARD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hooks", "linear_guard.py")
HOME = tempfile.mkdtemp()
GITENV = {**{k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "LOOPKIT_", "TMUX", "ADE_", "ORCA_"))}, "HOME": HOME,
          "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}
DENY = ("loopkit: issue-tracker writes go to the L0 (session chief-of-staff) first. "
        "Send it to chief-of-staff with SendMessage (find it with ListAgents): "
        "\"jira: <what, why, parent, owner, source>\" (\"linear: …\" is still accepted). Nothing was written.")


def tearDownModule():
    if os.path.dirname(HOME) == tempfile.gettempdir():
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

    def run_hook(self, tool, env=None, raw=None, extra=None):
        data = {"tool_name": tool, "tool_input": {"title": "x"}, "cwd": self.repo, **(extra or {})}
        p = subprocess.run([sys.executable, GUARD], input=raw if raw is not None else json.dumps(data),
                           capture_output=True, text=True, env={**GITENV, **(env or {})}, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout) if p.stdout else None

    def refused(self, tool, env, **kw):
        out = self.run_hook(tool, env, **kw)
        self.assertIsNotNone(out, f"allowed: {tool}")
        h = out["hookSpecificOutput"]
        self.assertEqual((h["hookEventName"], h["permissionDecision"]), ("PreToolUse", "deny"))
        self.assertEqual(h["permissionDecisionReason"], DENY)

    def allowed(self, tool, env=None, **kw):
        self.assertIsNone(self.run_hook(tool, env, **kw), f"refused: {tool}")

    def test_linear_and_jira_writes_refused_at_levels_1_to_3(self):
        writes = (
            "mcp__claude_ai_Linear__save_issue",
            "mcp__linear__create_comment",
            "mcp__mcp-atlassian__jira_create_issue",
            "mcp__claude_ai_Atlassian__editJiraIssue",
        )
        for tool in writes:
            for lv in ("L1", "L2", "L3"):
                self.refused(tool, {"LOOPKIT_LEVEL": lv, "LOOPKIT_SESSION": "x"})
            self.refused(tool, {"LOOPKIT_LEVEL": "L3", "LOOPKIT_SESSION": "x"}, extra={"agent_id": "a1"})
            self.allowed(tool, {"LOOPKIT_LEVEL": "L0", "LOOPKIT_SESSION": "x"})
            self.allowed(tool)
        for read_tool in (
            "mcp__claude_ai_Linear__list_issues",
            "mcp__mcp-atlassian__jira_get_issue",
            "mcp__claude_ai_Atlassian__getConfluencePage",
        ):
            self.allowed(read_tool, {"LOOPKIT_LEVEL": "L3", "LOOPKIT_SESSION": "x"})

    def test_bad_json_fails_closed_at_levels(self):
        out = self.run_hook("ignored", {"LOOPKIT_LEVEL": "L3", "LOOPKIT_SESSION": "x"}, raw="not json")
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        self.allowed("ignored", raw="not json")


if __name__ == "__main__":
    unittest.main()
