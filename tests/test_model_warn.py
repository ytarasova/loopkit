"""Tests for hooks/model_warn.py (SessionStart and PostModelSwitch), driven as Claude Code drives it: JSON on stdin.
Everything is synthetic: a temp transcript.

    python3 -W error::DeprecationWarning -m unittest tests/test_model_warn.py
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest

HOOKS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hooks")
WARN = os.path.join(HOOKS, "model_warn.py")


class ModelWarn(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def transcript(self, *models, pad=0, after=0):
        """One assistant line per model; `pad` bytes of user text before them, `after` bytes after."""
        path = os.path.join(self.tmp.name, f"t{len(os.listdir(self.tmp.name))}.jsonl")
        user = lambda n: json.dumps({"type": "user", "message": {"content": "x" * n}}) + "\n"  # noqa: E731
        with open(path, "w") as f:
            f.write(user(pad))
            for m in models:
                f.write(json.dumps({"type": "assistant", "message": {"model": m}}) + "\n")
            if after:
                f.write(user(after))
        return path

    def run_hook(self, raw=None, **data):
        p = subprocess.run([sys.executable, WARN], input=raw if raw is not None else json.dumps(data), capture_output=True,
                           text=True, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        return (json.loads(p.stdout) if p.stdout else None), p.stderr

    def warned(self, event, **data):
        out, err = self.run_hook(hook_event_name=event, **data)
        self.assertIsNotNone(out, data)
        self.assertEqual(err, "")
        h = out["hookSpecificOutput"]
        self.assertEqual(h["hookEventName"], event)
        self.assertEqual(h["additionalContext"], out["systemMessage"])  # the owner and Claude both see it
        self.assertIn("WARNING", out["systemMessage"])
        self.assertIn("opus, sonnet and haiku only", out["systemMessage"])
        return out["systemMessage"]

    def quiet(self, event, **data):
        self.assertEqual(self.run_hook(hook_event_name=event, **data), (None, ""))

    def test_session_start_model_field(self):
        self.assertIn("claude-fable-5-2", self.warned("SessionStart", source="startup", model="claude-fable-5-2"))
        self.warned("SessionStart", source="startup", model="gpt-5")
        for m in ("opus", "claude-opus-5-5", "claude-sonnet-4-5-20250929", "claude-haiku-5-5", "Sonnet"):
            self.quiet("SessionStart", source="startup", model=m)

    def test_session_start_falls_back_to_the_transcript(self):
        self.warned("SessionStart", source="clear", transcript_path=self.transcript("claude-opus-5-5", "claude-fable-5-2"))
        self.warned("SessionStart", source="resume", transcript_path=self.transcript("claude-fable-5-2", "<synthetic>"))
        self.quiet("SessionStart", source="clear", transcript_path=self.transcript("claude-fable-5-2", "claude-sonnet-5-5"))
        self.warned("SessionStart", source="clear", model="", transcript_path=self.transcript("claude-fable-5-2"))  # empty: omitted
        self.quiet("SessionStart", source="clear", model="sonnet", transcript_path=self.transcript("claude-fable-5-2"))  # field first

    def test_transcript_window_grows(self):
        self.warned("SessionStart", source="clear", transcript_path=self.transcript("claude-fable-5-2", after=500_000))  # past 200 KB
        self.quiet("SessionStart", source="clear", transcript_path=self.transcript("claude-fable-5-2", after=5_000_000))  # past 4 MB
        self.warned("SessionStart", source="clear", transcript_path=self.transcript("claude-fable-5-2", pad=500_000))  # first line cut
        self.quiet("SessionStart", source="clear", transcript_path=self.tmp.name)  # a directory

    def test_a_model_that_is_not_a_string_is_skipped(self):
        fable = self.transcript("claude-fable-5-2", 42, ["x"], {"a": 1}, "")  # the last real, string model is the session's
        self.assertIn("claude-fable-5-2", self.warned("SessionStart", source="clear", transcript_path=fable))
        for bad in ({"a": 1}, ["x"], 42, True):  # a bad `model` field falls back to the transcript instead of ending the check
            self.assertIn("claude-fable-5-2", self.warned("SessionStart", source="resume", model=bad, transcript_path=fable))
        self.quiet("SessionStart", source="resume", model={"a": 1})

    def test_unknown_model_is_quiet(self):
        self.quiet("SessionStart", source="startup")
        self.quiet("SessionStart", source="clear", transcript_path="/nonexistent")
        self.quiet("SessionStart", source="clear", transcript_path=self.transcript())
        self.quiet("SessionStart", source="clear", transcript_path=self.transcript("<synthetic>"))
        self.quiet("SessionStart", source="startup", model=7)

    def test_post_model_switch_to_model(self):
        self.assertIn("claude-fable-5-2", self.warned("PostModelSwitch", from_model="claude-sonnet-5-5", to_model="claude-fable-5-2"))
        self.warned("PostModelSwitch", to_model="x", source="auto", transcript_path=self.transcript("claude-sonnet-5-5"))
        self.quiet("PostModelSwitch", from_model="claude-fable-5-2", to_model="claude-sonnet-5-5")
        self.quiet("PostModelSwitch", from_model="claude-fable-5-2", to_model="opus", model="fable")  # to_model only
        self.quiet("PostModelSwitch", from_model="claude-sonnet-5-5")  # no to_model: nothing to judge

    def test_it_never_blocks(self):
        out, _ = self.run_hook(hook_event_name="SessionStart", model="fable")
        self.assertEqual(sorted(out), ["hookSpecificOutput", "systemMessage"])  # no decision, no continue:false

    def test_bad_input_fails_open(self):
        out, err = self.run_hook(raw="not json")
        self.assertIsNone(out)
        self.assertEqual(len(err.strip().splitlines()), 1)

    def test_hooks_json_registers_it_and_not_pre_model_switch(self):
        with open(os.path.join(HOOKS, "hooks.json"), encoding="utf-8") as f:
            hooks = json.load(f)["hooks"]
        for event in ("SessionStart", "PostModelSwitch"):
            cmds = [h["command"] for g in hooks[event] for h in g["hooks"]]
            self.assertEqual(len(cmds), 1)
            self.assertIn("hooks/model_warn.py", cmds[0])
        self.assertNotIn("PreModelSwitch", hooks)


if __name__ == "__main__":
    unittest.main()
