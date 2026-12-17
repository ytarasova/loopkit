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
DENY = ("loopkit: a build step must name its model: add model: \"sonnet\" (or \"haiku\" when mechanical) to this Agent call "
        "(or pin it in the agent's definition). Opus and fable are for design, diagnosis and review. The owner: \"can we "
        "make sure we don't use opus models for actual buildin\" and \"that should be part of loopkit\".")
FORK = ("loopkit: a fork runs on the session's model, which is opus or fable here, whatever model it names: use a sonnet "
        "subagent, not a fork (an Agent call with model: \"sonnet\", or \"haiku\" when mechanical). Opus is for design, "
        "diagnosis and review.")
BUILDS = ["Do not review; build X and its tests.", "Implement a diagnosed fix in bin/heavy.",
          "Implement step 3 of docs/plans/x-master.md.", "Build the cache per the design doc.",
          "Build P2. A reviewer checks it after.", "Build X; explore the code first.", "Reviewer notes: build X.",
          "Planning is done; build it.", "Designed by Y: build it."]
NON_BUILDS = ["Fresh-context review of PR 88.", "Diagnose why CI hangs.", "Short fresh-context delta review of PR 78.",
              "Debug why CI fails on 3.10.", "Root-cause the hang in bin/heavy.", "Verify PR 88 meets its goal.",
              "Find out, and verify in a clean sandbox, how to install the plugin.", "Analyze the failure in run 123.",
              "Triage the alarms from last night.", "Fresh-context re-review of PR 59.", "  \"Review the diff.\"",
              "Design the cache.", "Investigate the leak.", "Research X.", "Explore the repo.", "Audit the hooks.", "Plan P4."]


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

    def transcript(self, *models, pad=0, after=0):
        """A JSONL transcript with one assistant line per model (the last is the session's); `pad` bytes of user text
        before them, `after` bytes of user text after."""
        path = os.path.join(self.repo, f"t{len(os.listdir(self.repo))}.jsonl")
        user = lambda n: json.dumps({"type": "user", "message": {"content": "x" * n}}) + "\n"  # noqa: E731
        with open(path, "w") as f:
            f.write(user(pad))
            for m in models:
                f.write(json.dumps({"type": "assistant", "message": {"model": m}}) + "\n")
            if after:
                f.write(user(after))
        return path

    def run_hook(self, env=LEVEL, raw=None, tool="Agent", path=None, **tool_input):
        tool_input = {"prompt": BUILD, "subagent_type": "general-purpose", **tool_input}
        data = {"tool_name": tool, "tool_input": tool_input, "cwd": self.repo, "transcript_path": path or "/nonexistent"}
        p = subprocess.run([sys.executable, GUARD], input=raw if raw is not None else json.dumps(data),
                           capture_output=True, text=True, env={**GITENV, **env}, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout) if p.stdout else None, p.stderr

    def refused(self, why=DENY, **kw):
        out, _ = self.run_hook(**kw)
        self.assertIsNotNone(out, f"allowed: {kw}")
        h = out["hookSpecificOutput"]
        self.assertEqual((h["hookEventName"], h["permissionDecision"], h["permissionDecisionReason"]), ("PreToolUse", "deny", why))

    def allowed(self, **kw):
        out, _ = self.run_hook(**kw)
        self.assertIsNone(out, f"refused: {kw}")

    def test_build_must_name_sonnet_or_haiku(self):
        for m in ("sonnet", "haiku", "claude-sonnet-5-5", "Haiku", "SONNET"):
            self.allowed(model=m)
        for m in ("opus", "fable", "claude-fable-5-2", "Opus", "opus[1m]", "inherit", ""):
            self.refused(model=m)
        self.refused(tool="Task", model="opus")  # an older build's tool name
        self.allowed(tool="Task", model="sonnet")

    def test_omitted_model_refused_whatever_the_session_runs(self):
        self.refused()
        self.refused(path=self.transcript("claude-opus-5-5"))
        self.refused(path=self.transcript("claude-sonnet-5-5"))  # the agent's own definition may name opus

    def agent_file(self, path, front):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(f"---\nname: a\n{front}\n---\nmodel: sonnet\nbody\n")

    def test_agent_definition_pin_counts_as_named(self):
        home_agents = os.path.join(HOME, ".claude", "agents")
        self.agent_file(os.path.join(home_agents, "pin-sonnet.md"), "model: sonnet")
        self.agent_file(os.path.join(home_agents, "pin-haiku.md"), "model: 'haiku'")
        self.agent_file(os.path.join(home_agents, "pin-opus.md"), "model: opus")
        self.agent_file(os.path.join(home_agents, "pin-inherit.md"), "model: inherit")
        self.agent_file(os.path.join(home_agents, "no-pin.md"), "tools: Read")
        self.allowed(subagent_type="pin-sonnet")
        self.allowed(subagent_type="pin-haiku")
        for t in ("pin-opus", "pin-inherit", "no-pin", "no-file", "general-purpose", "../pin-sonnet"):
            self.refused(subagent_type=t)
        self.refused(subagent_type="pin-sonnet", model="opus")  # the call's own model wins over the definition
        self.allowed(subagent_type="pin-sonnet", model="")  # empty: the definition counts

    def test_agent_definition_search_order(self):
        home_agents = os.path.join(HOME, ".claude", "agents")
        repo_agents = os.path.join(self.repo, ".claude", "agents")
        self.agent_file(os.path.join(repo_agents, "both.md"), "model: sonnet")  # the repo's file is the first hit
        self.agent_file(os.path.join(home_agents, "both.md"), "model: opus")
        self.allowed(subagent_type="both")
        self.agent_file(os.path.join(repo_agents, "both2.md"), "model: opus")
        self.agent_file(os.path.join(home_agents, "both2.md"), "model: sonnet")
        self.refused(subagent_type="both2")

    def test_plugin_agent_definition_newest_version(self):
        cache = os.path.join(HOME, ".claude", "plugins", "cache", "mkt", "plug")
        old, new = os.path.join(cache, "1.0.0", "agents", "w.md"), os.path.join(cache, "2.0.0", "agents", "w.md")
        self.agent_file(old, "model: opus")
        self.agent_file(new, "model: sonnet")
        os.utime(os.path.dirname(os.path.dirname(old)), (1, 1))  # 1.0.0 is the older folder
        self.allowed(subagent_type="plug:w")
        self.refused(subagent_type="plug:missing")
        self.refused(subagent_type="nope:w")

    def test_builds_the_opening_does_not_name_are_refused(self):
        for p in BUILDS:
            self.refused(prompt=p, model="opus")

    def test_non_builds_allowed(self):
        for p in NON_BUILDS:
            self.allowed(prompt=p, model="opus")

    def test_opening_is_read_only(self):
        self.refused(prompt="Build X, then review", model="opus")  # the word is not the opening
        self.refused(prompt="Reviewing: build it", model="opus")  # a closing \b: `review` is not a prefix match

    def test_types_exempt_by_definition(self):
        for t in ("Explore", "Plan", "claude-code-guide", "web-fetch", "statusline-setup"):
            self.allowed(subagent_type=t, model="opus")

    def test_fork_is_judged_by_the_session_model(self):
        self.refused(FORK, subagent_type="fork", model="sonnet", path=self.transcript("claude-opus-5-5"))
        self.refused(FORK, subagent_type="fork", path=self.transcript("claude-fable-5-2"))
        self.allowed(subagent_type="fork", model="opus", path=self.transcript("claude-sonnet-5-5"))
        self.allowed(subagent_type="fork", path=self.transcript("claude-opus-5-5"), prompt="Review the diff.")
        self.allowed(subagent_type="fork")  # session model unknown: fail open

    def test_synthetic_models_are_skipped(self):
        path = self.transcript("claude-opus-5-5", "<synthetic>")
        self.refused(FORK, subagent_type="fork", path=path)
        self.allowed(subagent_type="fork", path=self.transcript("<synthetic>"))  # nothing real: fail open

    def test_transcript_window_grows(self):
        self.refused(FORK, subagent_type="fork", path=self.transcript("claude-opus-5-5", after=500_000))  # past 200 KB
        self.allowed(subagent_type="fork", path=self.transcript("claude-opus-5-5", after=5_000_000))  # past the 4 MB cap
        self.refused(FORK, subagent_type="fork", path=self.transcript("claude-opus-5-5", pad=500_000))  # first line is cut

    def test_unreadable_transcript_fork_allowed(self):
        self.allowed(subagent_type="fork", path=self.repo)  # a directory
        self.allowed(subagent_type="fork", path=self.transcript())  # no assistant line

    def test_no_level_allowed(self):
        self.allowed(env={}, model="opus")
        self.allowed(env={}, subagent_type="fork", path=self.transcript("claude-opus-5-5"))

    def test_other_tools_ignored(self):
        self.allowed(tool="Bash", model="opus")

    def test_bad_input_fails_open(self):
        out, err = self.run_hook(raw="not json")
        self.assertIsNone(out)
        self.assertEqual(len(err.strip().splitlines()), 1)


if __name__ == "__main__":
    unittest.main()
