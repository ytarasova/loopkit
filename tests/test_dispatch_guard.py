"""Tests for hooks/dispatch_guard.py, driven as Claude Code drives it: a subprocess with the hook JSON on stdin.
Everything is synthetic: temp dirs, a temp transcript, git reading no real config.

    python3 -W error::DeprecationWarning -m unittest tests/test_dispatch_guard.py
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

GUARD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hooks", "dispatch_guard.py")
HOME = tempfile.mkdtemp()
GITENV = {**{k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "LOOPKIT_"))}, "HOME": HOME,
          "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}
LEVEL = {"LOOPKIT_LEVEL": "L3", "LOOPKIT_SESSION": "x"}
BUILD = "Build the X hook and its tests."
DENY = ("loopkit: a build step does not run on opus or fable. The owner: \"can we make sure we don't use opus models for "
        "actual buildin\" and \"that should be part of loopkit\". Dispatch it with model: \"sonnet\" (or \"haiku\" when "
        "mechanical); opus is for design, diagnosis and review.")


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

    def transcript(self, *models, pad=0):
        """A JSONL transcript with one assistant line per model (the last is the session's), `pad` bytes of user lines first."""
        path = os.path.join(self.repo, f"t{len(os.listdir(self.repo))}.jsonl")
        with open(path, "w") as f:
            f.write(json.dumps({"type": "user", "message": {"content": "x" * pad}}) + "\n")
            for m in models:
                f.write(json.dumps({"type": "assistant", "message": {"model": m}}) + "\n")
        return path

    def run_hook(self, env=LEVEL, raw=None, tool="Agent", path=None, **tool_input):
        tool_input = {"prompt": BUILD, "subagent_type": "general-purpose", **tool_input}
        data = {"tool_name": tool, "tool_input": tool_input, "cwd": self.repo, "transcript_path": path or "/nonexistent"}
        p = subprocess.run([sys.executable, GUARD], input=raw if raw is not None else json.dumps(data),
                           capture_output=True, text=True, env={**GITENV, **env}, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout) if p.stdout else None, p.stderr

    def refused(self, **kw):
        out, _ = self.run_hook(**kw)
        self.assertIsNotNone(out, f"allowed: {kw}")
        h = out["hookSpecificOutput"]
        self.assertEqual((h["hookEventName"], h["permissionDecision"], h["permissionDecisionReason"]), ("PreToolUse", "deny", DENY))

    def allowed(self, **kw):
        out, _ = self.run_hook(**kw)
        self.assertIsNone(out, f"refused: {kw}")

    def test_explicit_opus_and_fable_build_refused(self):
        self.refused(model="opus")
        self.refused(model="claude-fable-5-2")
        self.refused(tool="Task", model="opus")  # an older build's tool name

    def test_sonnet_and_haiku_allowed(self):
        self.allowed(model="sonnet")
        self.allowed(model="haiku")

    def test_session_model_from_transcript(self):
        self.refused(path=self.transcript("claude-sonnet-5-5", "claude-opus-5-5"))
        self.allowed(path=self.transcript("claude-opus-5-5", "claude-sonnet-5-5"))  # the last assistant line counts
        self.refused(path=self.transcript("claude-opus-5-5", pad=500_000))  # only the tail is read; its first line is cut

    def test_explicit_model_beats_transcript(self):
        self.allowed(model="sonnet", path=self.transcript("claude-opus-5-5"))

    def test_review_design_diagnose_allowed(self):
        self.allowed(model="opus", prompt="Fresh-context review of the diff.")
        self.allowed(model="opus", prompt="Diagnose why the suite hangs.")
        self.refused(model="opus", prompt=" " * 400 + "review")  # only the first 400 characters name the work

    def test_explore_and_plan_allowed(self):
        self.allowed(model="opus", subagent_type="Explore")
        self.allowed(model="opus", subagent_type="Plan")

    def test_no_level_allowed(self):
        self.allowed(env={}, model="opus")

    def test_unknown_model_fails_open(self):
        self.allowed()  # no model, transcript missing
        self.allowed(path=self.repo)  # unreadable: a directory
        self.allowed(path=self.transcript())  # no assistant line

    def test_other_tools_ignored(self):
        self.allowed(tool="Bash", model="opus")

    def test_bad_input_fails_open(self):
        out, err = self.run_hook(raw="not json")
        self.assertIsNone(out)
        self.assertEqual(len(err.strip().splitlines()), 1)


if __name__ == "__main__":
    unittest.main()
