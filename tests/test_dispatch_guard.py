"""Tests for hooks/dispatch_guard.py, driven as Claude Code drives it: a subprocess with the hook JSON on stdin.
Everything is synthetic: temp dirs, a temp transcript, a temp HOME, git reading no real config.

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
GITENV = {**{k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "LOOPKIT_", "TMUX", "ADE_", "CLAUDE_CODE_SUBAGENT"))}, "HOME": HOME,
          "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}
L3 = {"LOOPKIT_LEVEL": "L3", "LOOPKIT_SESSION": "x"}
DENY = ("name the model: model: \"sonnet\" or \"haiku\" for a build or a read, \"opus\" only for real design or review "
        "(every dispatch names its model, whatever its type)")
NOT_ALLOWED = "the owner allows opus, sonnet and haiku only; name one of them"
FORK = {"subagent_type": "fork"}
DESC = ("start the description with review/design/diagnose/research/audit/verify, or use model: \"sonnet\" for a build "
        "(e.g. \"Review: owner read of <goal>\", \"Verify: UX walk of <flow>\")")
OPUS, SONNET = "claude-opus-5-5", "claude-sonnet-5-5"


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

    def run_hook(self, env=L3, raw=None, tool="Agent", session=OPUS, path=None, agent_id=None, **tool_input):
        """One call from a session on `session` (a transcript of that one model; None: no transcript); `agent_id`
        marks it as a subagent's call."""
        tool_input = {"prompt": "Build the X hook.", "subagent_type": "general-purpose", **tool_input}
        path = path or (self.transcript(session) if session else "/nonexistent")
        data = {"tool_name": tool, "tool_input": tool_input, "cwd": self.repo, "transcript_path": path}
        if agent_id:
            data["agent_id"] = agent_id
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

    def agent_file(self, path, front, bom=""):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(f"{bom}---\nname: a\n{front}\n---\nmodel: sonnet\nbody\n")

    def sub_transcript(self, parent, agent_id, *models):
        """The subagent's own transcript, beside the parent's: <parent without .jsonl>/subagents/agent-<id>.jsonl."""
        path = os.path.join(os.path.splitext(parent)[0], "subagents", f"agent-{agent_id}.jsonl")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            for m in models:
                f.write(json.dumps({"type": "assistant", "message": {"model": m}}) + "\n")

    def test_a_subagent_is_judged_on_its_own_model(self):
        parent = self.transcript(OPUS)
        self.sub_transcript(parent, "s1", SONNET)
        self.sub_transcript(parent, "o1", OPUS)
        # a fork runs on the session's model: the subagent's own transcript says which
        self.allowed(path=parent, agent_id="s1", **FORK)  # a sonnet subagent's own fork
        self.refused(DESC, path=parent, agent_id="o1", **FORK)
        self.refused(DESC, path=parent, agent_id="missing", **FORK)  # no file: the parent's model
        self.refused(DESC, path=parent, agent_id="a/../s1", **FORK)  # not an id: ignored
        self.refused(DESC, path=parent, **FORK)  # the main thread

    def test_subagent_model_env_names_the_model(self):
        for v in ("sonnet", "haiku", "claude-sonnet-5-5"):
            self.allowed(env={**L3, "CLAUDE_CODE_SUBAGENT_MODEL": v})
        for v in ("anything", "fable", "fable-x"):
            self.refused(NOT_ALLOWED, env={**L3, "CLAUDE_CODE_SUBAGENT_MODEL": v})
        for v in ("inherit", ""):
            self.refused(env={**L3, "CLAUDE_CODE_SUBAGENT_MODEL": v})
        for v in ("opus", "claude-opus-5-5"):
            self.refused(DESC, env={**L3, "CLAUDE_CODE_SUBAGENT_MODEL": v})
        self.refused(DESC, env={**L3, "CLAUDE_CODE_SUBAGENT_MODEL": "sonnet"}, **FORK)  # a fork ignores it
        inherit = os.path.join(HOME, ".claude", "agents", "env-inherit.md")
        self.agent_file(inherit, "model: inherit")
        self.refused(env={**L3, "CLAUDE_CODE_SUBAGENT_MODEL": "sonnet"}, subagent_type="env-inherit")  # the pin wins
        self.allowed(env={**L3, "CLAUDE_CODE_SUBAGENT_MODEL": "fable"}, model="sonnet")  # an explicit model beats the variable
        self.refused(NOT_ALLOWED, env={**L3, "CLAUDE_CODE_SUBAGENT_MODEL": "sonnet"}, model="fable")

    def test_forced_subagent_model(self):
        force = {**L3, "CLAUDE_CODE_SUBAGENT_MODEL_FORCE": "1"}
        self.agent_file(os.path.join(HOME, ".claude", "agents", "force-inherit.md"), "model: inherit")
        self.allowed(env={**force, "CLAUDE_CODE_SUBAGENT_MODEL": "sonnet"})
        self.allowed(env={**force, "CLAUDE_CODE_SUBAGENT_MODEL": "haiku"}, subagent_type="force-inherit")  # it forces all
        self.refused(DESC, env={**force, "CLAUDE_CODE_SUBAGENT_MODEL": "opus"})
        self.refused(NOT_ALLOWED, env={**force, "CLAUDE_CODE_SUBAGENT_MODEL": "fable"}, model="sonnet")
        self.refused(DESC, env={**force, "CLAUDE_CODE_SUBAGENT_MODEL": "sonnet"}, **FORK)
        self.refused(env={**L3, "CLAUDE_CODE_SUBAGENT_MODEL_FORCE": "1"})  # no model var
        self.refused(env={**force, "CLAUDE_CODE_SUBAGENT_MODEL": "sonnet", "CLAUDE_CODE_SUBAGENT_MODEL_FORCE": "0"},
                     subagent_type="force-inherit")  # not forced: the inherit pin wins

    def test_names_and_frontmatter_edge_cases(self):
        home_agents = os.path.join(HOME, ".claude", "agents")
        self.agent_file(os.path.join(home_agents, "-dash.md"), "model: sonnet")
        self.allowed(subagent_type="-dash")  # a name may start with `-`
        self.agent_file(os.path.join(home_agents, "bom.md"), "model: sonnet", bom="\ufeff")
        self.allowed(subagent_type="bom")  # a byte-order mark before the first `---`
        self.refused(subagent_type="..")
        self.refused(subagent_type=".hidden")
        self.refused(subagent_type="a:..")

    def test_no_model_refused_in_any_session(self):
        for s in (OPUS, SONNET, "claude-haiku-5-5", "claude-fable-5-2", None):
            self.refused(session=s)
        self.refused(tool="Task")  # an older build's tool name
        self.refused(model="")
        self.refused(prompt="Fresh-context review of the diff.")  # the prompt is never read

    def test_the_allow_list(self):
        for m in ("opus", "sonnet", "haiku", "Opus", "SONNET", "claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5",
                  "claude-sonnet-4-5-20250929", "claude-haiku-4-5-20251001", "claude-opus-5", "sonnet[1m]"):
            self.allowed(model=m, description="review x")  # the description keeps opus allowed
        for m in ("fable", "FABLE", "claude-fable-5-2", "anything", "gpt-5", "opusplan", "claude-3-opus", "claude-opus",
                  "sonnet-ish", "xopus", "claude-sonnet", "default"):
            self.refused(NOT_ALLOWED, model=m, description="review x")
        self.refused(NOT_ALLOWED, model="fable", description="build", session=SONNET)

    def test_explicit_sonnet_or_haiku_allowed_with_any_description(self):
        for m in ("sonnet", "haiku", "claude-sonnet-5-5", "claude-haiku-4-5-20251001"):
            self.allowed(model=m)
            self.allowed(model=m, description="build x")
        self.allowed(model="sonnet", description="build", session=SONNET)

    def test_opus_dispatch_description_starts_with_one_of_six(self):
        self.allowed(model="opus", description="Review the diff")
        self.refused(DESC, model="opus", description="build x")
        self.refused(DESC, model="opus")  # no description
        self.refused(DESC, model="opus", description="")
        self.refused(DESC, model="opus", description=7)
        self.refused(DESC, model="claude-opus-5-5", description="fix")
        self.allowed(model="claude-opus-5-5", description="Verify the fix")
        self.refused(NOT_ALLOWED, model="fable", description="research the options", session="claude-fable-5-2")
        self.allowed(model="Opus", description="DESIGN: the hook")
        self.refused(NOT_ALLOWED, model="FABLE", description="build x")  # alias or full id, any case
        self.refused(DESC, model="Opus", description="build x")
        self.refused(NOT_ALLOWED, model="claude-fable-5-2", description="build x")
        for w in ("review", "design", "diagnose", "research", "audit", "verify"):
            self.allowed(model="opus", description=f"{w} x")
        self.allowed(model="opus", description="  ** Review: x")  # leading punctuation is stripped
        self.refused(DESC, model="opus", description="Reviewer notes")  # the first word is exactly one of the six
        self.refused(DESC, model="opus", description="Fix, then review")
        self.refused(DESC, model="opus", description="build x", session=SONNET)  # any session model
        self.allowed(model="opus", description="Review the diff", session=SONNET)

    def test_the_kits_own_descriptions_pass(self):
        self.allowed(model="opus", description="Review: owner read of x")
        self.allowed(model="opus", description="Verify: UX walk of y", subagent_type="walker")
        self.allowed(model="opus", description="Diagnosis: x")  # the hook's OPUS_WORDS match check-goal's
        self.refused(DESC, model="opus", description="Read x and implement y")  # `read` is not one of the six
        self.refused(DESC, model="opus", description="Owner read of x")

    def test_type_names_match_in_any_case(self):
        self.refused(DESC, subagent_type="Fork", description="port x")
        self.allowed(subagent_type="FORK", description="Review x")
        self.allowed(subagent_type="FORK", description="port x", session=SONNET)
        self.refused(DESC, subagent_type="Fork", model="sonnet", description="port x")  # a fork ignores its model
        self.refused(DESC, subagent_type="explore", description="build", model="opus")
        self.refused(subagent_type="PLAN")

    def test_a_model_that_is_not_a_string_is_not_named(self):
        self.refused(model=7, description="Review x")  # no model named: the no-model rule
        self.refused(model=["opus"], description="Review x")
        self.refused(model=7, description="Review x", session=SONNET)

    def test_subagent_model_env_on_opus_needs_the_description(self):
        env = {**L3, "CLAUDE_CODE_SUBAGENT_MODEL": "opus"}
        self.refused(DESC, env=env, description="build x", session=SONNET)  # (a) no model, no pin: the variable is opus
        self.allowed(env=env, description="Review x", session=SONNET)
        self.allowed(env=env, description="Review x")  # the variable names it, on an opus session too
        self.allowed(env={**L3, "CLAUDE_CODE_SUBAGENT_MODEL": "sonnet"}, description="build x", session=SONNET)
        self.agent_file(os.path.join(HOME, ".claude", "agents", "env-pin-sonnet.md"), "model: sonnet")
        self.allowed(env=env, description="build x", session=SONNET, subagent_type="env-pin-sonnet")  # the pin wins
        force = {**L3, "CLAUDE_CODE_SUBAGENT_MODEL": "opus", "CLAUDE_CODE_SUBAGENT_MODEL_FORCE": "1"}  # (b)
        self.refused(DESC, env=force, description="build x", model="sonnet")  # forced onto opus, whatever it names
        self.refused(DESC, env=force, description="build x", session=SONNET)
        self.refused(DESC, env=force, description="build x", model="haiku", subagent_type="env-pin-sonnet")
        self.allowed(env=force, description="Verify x", model="sonnet")
        self.allowed(env={**force, "CLAUDE_CODE_SUBAGENT_MODEL_FORCE": "0"}, description="build x", model="sonnet")
        self.refused(DESC, env=force, description="build x", **FORK)  # a fork: the session's model
        self.allowed(env=force, description="build x", session=SONNET, **FORK)

    def test_every_level_is_judged_and_no_level_is_not(self):
        for lv in ("L3", "L2", "L1", "L0"):
            env = {"LOOPKIT_LEVEL": lv, "LOOPKIT_SESSION": "x"}
            self.refused(DESC, env=env, model="opus", description="build")
            self.refused(NOT_ALLOWED, env=env, model="fable", description="review")
            self.refused(env=env)
            self.allowed(env=env, model="sonnet")
        for kw in ({"model": "opus", "description": "build"}, {"model": "fable"}, {}, {"subagent_type": "Explore"}, FORK):
            self.allowed(env={}, **kw)  # no level: the owner's own session
            self.allowed(env={}, session="claude-fable-5-2", **kw)

    def test_a_subagent_opus_dispatch_is_judged_too(self):
        parent = self.transcript(OPUS)
        self.sub_transcript(parent, "s1", SONNET)
        self.refused(DESC, path=parent, agent_id="s1", model="opus", description="build")  # any session model


    def test_a_pinned_type_is_named(self):
        home_agents = os.path.join(HOME, ".claude", "agents")
        for name, front in (("pin-sonnet", "model: sonnet"), ("pin-haiku", "model: 'haiku'"), ("pin-opus", "model: opus")):
            self.agent_file(os.path.join(home_agents, name + ".md"), front)
        self.allowed(subagent_type="pin-sonnet", description="build")
        self.allowed(subagent_type="pin-haiku", description="build")
        self.allowed(subagent_type="pin-opus", description="Audit the hooks")  # a pin on opus: the description rule
        self.refused(DESC, subagent_type="pin-opus", description="implement it")
        self.refused(DESC, subagent_type="pin-opus")
        self.refused(DESC, subagent_type="pin-opus", description="implement it", session=SONNET)
        self.allowed(subagent_type="pin-opus", description="audit it", session=SONNET)
        self.allowed(subagent_type="pin-opus", description="audit it", env={"LOOPKIT_LEVEL": "L1", "LOOPKIT_SESSION": "x"})
        self.agent_file(os.path.join(home_agents, "pin-fable.md"), "model: fable")
        self.refused(NOT_ALLOWED, subagent_type="pin-fable", description="build")
        self.allowed(subagent_type="pin-fable", description="build", model="sonnet")  # an explicit model beats the pin
        self.allowed(subagent_type="pin-sonnet", session=SONNET)
        self.refused(subagent_type="general-purpose", description="build", session=SONNET)  # unpinned: names no model
        self.agent_file(os.path.join(home_agents, "pin-inherit.md"), "model: inherit")
        self.agent_file(os.path.join(home_agents, "no-pin.md"), "tools: Read")
        self.agent_file(os.path.join(home_agents, "body-pin.md"), "tools: Read")  # `model: sonnet` sits in the body only
        for t in ("pin-inherit", "no-pin", "body-pin", "no-file", "general-purpose", "../pin-sonnet"):
            self.refused(subagent_type=t)

    def test_agent_definition_search_order(self):
        home_agents = os.path.join(HOME, ".claude", "agents")
        repo_agents = os.path.join(self.repo, ".claude", "agents")
        self.agent_file(os.path.join(repo_agents, "both.md"), "model: sonnet")  # the repo's file is the first hit
        self.agent_file(os.path.join(home_agents, "both.md"), "tools: Read")
        self.allowed(subagent_type="both")
        self.agent_file(os.path.join(repo_agents, "both2.md"), "tools: Read")
        self.agent_file(os.path.join(home_agents, "both2.md"), "model: sonnet")
        self.refused(subagent_type="both2")

    def test_plugin_agent_definition_newest_version(self):
        cache = os.path.join(HOME, ".claude", "plugins", "cache", "mkt", "plug")
        old, new = os.path.join(cache, "1.0.0", "agents", "w.md"), os.path.join(cache, "2.0.0", "agents", "w.md")
        self.agent_file(old, "model: inherit")
        self.agent_file(new, "model: sonnet")
        os.utime(os.path.dirname(os.path.dirname(old)), (1, 1))  # 1.0.0 is the older folder
        self.allowed(subagent_type="plug:w")
        self.refused(subagent_type="plug:missing")
        self.refused(subagent_type="nope:w")

    def test_fork(self):
        self.allowed(subagent_type="fork", description="Diagnose the failing gate")
        self.refused(DESC, subagent_type="fork", description="port x")
        self.refused(DESC, subagent_type="fork")
        self.refused(DESC, subagent_type="fork", model="sonnet", description="build")  # a fork ignores its model
        self.allowed(subagent_type="fork", model="sonnet", description="review the diff")
        self.refused(DESC, subagent_type="fork", prompt="Review the diff.")  # the prompt is never read
        self.refused(NOT_ALLOWED, subagent_type="fork", description="Reviewer notes", session="claude-fable-5-2")
        self.allowed(subagent_type="fork", description="port x", session=SONNET)
        self.allowed(subagent_type="fork", session=SONNET)
        self.allowed(subagent_type="fork", session=None)  # session model unknown: fail open
        self.allowed(env={"LOOPKIT_LEVEL": "L1", "LOOPKIT_SESSION": "x"}, subagent_type="fork", session=SONNET)

    def test_an_unknown_effective_model_is_allowed_with_a_stderr_note(self):
        for kw in ({"session": None}, {"path": self.transcript()}, {"path": self.transcript("<synthetic>")}):
            out, err = self.run_hook(**FORK, **kw)
            self.assertIsNone(out)
            self.assertEqual(len(err.strip().splitlines()), 1, err)
            self.assertIn("unknown", err)
        out, err = self.run_hook(**FORK, session=SONNET)  # a known model: no note
        self.assertEqual((out, err), (None, ""))

    def test_no_type_is_exempt_from_naming_a_model(self):
        for t in ("general-purpose", "Explore", "Plan", "claude-code-guide", "web-fetch", "statusline-setup"):
            self.refused(subagent_type=t)
            self.refused(subagent_type=t, session=SONNET)
            self.allowed(subagent_type=t, model="sonnet")
            self.allowed(subagent_type=t, model="haiku", description="build")
            self.refused(DESC, subagent_type=t, model="opus", description="build")
            self.refused(NOT_ALLOWED, subagent_type=t, model="fable")

    def test_synthetic_models_are_skipped(self):
        self.refused(DESC, subagent_type="fork", path=self.transcript(OPUS, "<synthetic>"))
        self.allowed(path=self.transcript("<synthetic>"), **FORK)  # nothing real: fail open

    def test_transcript_window_grows(self):
        self.refused(DESC, path=self.transcript(OPUS, after=500_000), **FORK)  # past 200 KB
        self.allowed(path=self.transcript(OPUS, after=5_000_000), **FORK)  # past the 4 MB cap
        self.refused(DESC, path=self.transcript(OPUS, pad=500_000), **FORK)  # the first line is cut

    def test_unreadable_transcript_allowed(self):
        self.allowed(path=self.repo, **FORK)  # a directory
        self.allowed(path=self.transcript(), **FORK)  # no assistant line

    def test_other_tools_ignored(self):
        self.allowed(tool="Bash")

    def test_bad_input_fails_open(self):
        out, err = self.run_hook(raw="not json")
        self.assertIsNone(out)
        self.assertEqual(len(err.strip().splitlines()), 1)


if __name__ == "__main__":
    unittest.main()
