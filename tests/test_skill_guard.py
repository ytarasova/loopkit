"""Tests for hooks/skill_guard.py, driven as Claude Code drives it: a subprocess with the hook JSON on stdin.

    python3 -W error::DeprecationWarning -m unittest tests/test_skill_guard.py
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest

GUARD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hooks", "skill_guard.py")
LEVELS = ("LOOPKIT_LEVEL", "LOOPKIT_SESSION", "LOOPKIT_PARENT", "LOOPKIT_REPO_SKILLS_WIN", "CLAUDE_PLUGIN_OPTION_REPOSKILLSWIN")


ROOT = None  # the realpath of the temp dir, set by setUpClass


def isolated(root):
    """The environment with every GIT_* variable and the user's git config out: a repo here is only what the test made."""
    e = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    e.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", HOME=root, GIT_CEILING_DIRECTORIES=root)
    return e


def git(*args, cwd):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=cwd, check=True,
                   capture_output=True, env=isolated(ROOT))


def run(payload, env=None, raw=None):
    """(exit code, stdout, stderr) of the guard fed payload (a dict) or raw text."""
    e = {k: v for k, v in isolated(ROOT).items() if k not in LEVELS}
    e["GIT_CEILING_DIRECTORIES"] = ROOT  # pyright: ignore[reportArgumentType]  # setUpClass has set it by then
    e.update(env or {})
    p = subprocess.run([sys.executable, GUARD], input=raw if raw is not None else json.dumps(payload), env=e,
                       capture_output=True, text=True)
    return p.returncode, p.stdout, p.stderr


class Guard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        global ROOT
        t = ROOT = os.path.realpath(cls.tmp.name)
        cls.repo, cls.bare, cls.plain = os.path.join(t, "repo"), os.path.join(t, "bare"), os.path.join(t, "plain")
        cls.wt = os.path.join(t, "repo.worktrees", "feat")
        os.makedirs(os.path.join(cls.repo, ".claude", "skills", "write-goal"))
        with open(os.path.join(cls.repo, ".claude", "skills", "write-goal", "SKILL.md"), "w", encoding="utf-8") as f:
            f.write("---\nname: write-goal\n---\n")
        os.makedirs(os.path.join(cls.repo, ".claude", "skills", "rite-goal"))  # what "loopkit:write-goal" minus 9 chars names
        with open(os.path.join(cls.repo, ".claude", "skills", "rite-goal", "SKILL.md"), "w", encoding="utf-8") as f:
            f.write("---\nname: rite-goal\n---\n")
        os.makedirs(os.path.join(cls.repo, ".claude", "skills", "nofile"))  # a folder with no SKILL.md is no skill
        os.makedirs(cls.bare)
        os.makedirs(cls.plain)
        for d in (cls.repo, cls.bare):
            git("init", "-q", "-b", "main", cwd=d)
        git("add", "-A", cwd=cls.repo)
        git("commit", "-q", "-m", "i", cwd=cls.repo)
        git("worktree", "add", "-q", "-b", "feat", cls.wt, cwd=cls.repo)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def skill(self, name, cwd=None, key="skill", **extra):
        return {"hook_event_name": "PreToolUse", "tool_name": "Skill", "tool_input": {key: name},
                "cwd": cwd or self.repo, **extra}

    def prompt(self, text, cwd=None):
        return {"hook_event_name": "UserPromptSubmit", "prompt": text, "cwd": cwd or self.repo}

    def assertDenied(self, got, name="write-goal"):
        code, out, _ = got
        self.assertEqual(code, 0)
        j = json.loads(out)["hookSpecificOutput"]
        self.assertEqual((j["hookEventName"], j["permissionDecision"]), ("PreToolUse", "deny"))
        self.assertEqual(j["permissionDecisionReason"], f'this repo has its own {name} skill (.claude/skills/{name}); '
                                                        f'use "{name}", not "loopkit:{name}"')

    def assertAllowed(self, got):
        self.assertEqual((got[0], got[1]), (0, ""))

    def test_refused_naming_repo_skill(self):
        self.assertDenied(run(self.skill("loopkit:write-goal")))

    def test_name_field_also_read(self):
        self.assertDenied(run(self.skill("loopkit:write-goal", key="name")))

    def test_leading_slash_and_space_refused(self):
        self.assertDenied(run(self.skill("/loopkit:write-goal")))
        self.assertDenied(run(self.skill(" loopkit:write-goal ")))

    def test_git_dir_env_ignored(self):
        self.assertDenied(run(self.skill("loopkit:write-goal"), env={"GIT_DIR": os.path.join(self.bare, ".git"),
                                                                      "GIT_WORK_TREE": self.bare}))

    def test_no_repo_copy_allowed(self):
        self.assertAllowed(run(self.skill("loopkit:intent")))

    def test_folder_without_skill_md_allowed(self):
        self.assertAllowed(run(self.skill("loopkit:nofile")))

    def test_path_name_allowed(self):
        self.assertAllowed(run(self.skill("loopkit:../skills/write-goal")))

    def test_repo_without_it_allowed(self):
        self.assertAllowed(run(self.skill("loopkit:write-goal", cwd=self.bare)))

    def test_worktree_refused(self):
        self.assertDenied(run(self.skill("loopkit:write-goal", cwd=self.wt)))

    def test_subfolder_of_repo_refused(self):
        self.assertDenied(run(self.skill("loopkit:write-goal", cwd=os.path.join(self.repo, ".claude"))))

    def test_unprefixed_allowed(self):
        self.assertAllowed(run(self.skill("write-goal")))

    def test_other_prefix_allowed(self):
        self.assertAllowed(run(self.skill("other:write-goal")))

    def test_other_tool_allowed(self):
        p = self.skill("loopkit:write-goal")
        p["tool_name"] = "Bash"
        self.assertAllowed(run(p))

    def test_switch_off_by_env(self):
        for v in ("0", "false", "off", "no", "FALSE"):
            self.assertAllowed(run(self.skill("loopkit:write-goal"), env={"LOOPKIT_REPO_SKILLS_WIN": v}))
            self.assertAllowed(run(self.prompt("/loopkit:write-goal"), env={"LOOPKIT_REPO_SKILLS_WIN": v}))

    def test_switch_off_by_plugin_option(self):
        self.assertAllowed(run(self.skill("loopkit:write-goal"), env={"CLAUDE_PLUGIN_OPTION_REPOSKILLSWIN": "false"}))

    def test_switch_off_by_false_option(self):
        self.assertAllowed(run(self.skill("loopkit:write-goal"), env={"CLAUDE_PLUGIN_OPTION_REPOSKILLSWIN": "false"}))
        self.assertAllowed(run(self.skill("loopkit:write-goal"), env={"LOOPKIT_REPO_SKILLS_WIN": "false"}))

    def test_empty_value_does_not_switch_off(self):
        for var in ("CLAUDE_PLUGIN_OPTION_REPOSKILLSWIN", "LOOPKIT_REPO_SKILLS_WIN"):
            self.assertDenied(run(self.skill("loopkit:write-goal"), env={var: ""}))

    def test_skill_with_arguments_refused(self):
        self.assertDenied(run(self.skill("loopkit:write-goal foo bar")))
        self.assertDenied(run(self.skill("/loopkit:write-goal\tfoo")))

    def test_switch_on_values_still_refused(self):
        self.assertDenied(run(self.skill("loopkit:write-goal"), env={"LOOPKIT_REPO_SKILLS_WIN": "1",
                                                                      "CLAUDE_PLUGIN_OPTION_REPOSKILLSWIN": "true"}))

    def test_prompt_blocked(self):
        code, out, _ = run(self.prompt("/loopkit:write-goal do x"))
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out), {"decision": "block", "reason":
                         'this repo has its own write-goal skill (.claude/skills/write-goal); type "/write-goal", '
                         'not "loopkit:write-goal"'})

    def test_prompt_with_leading_space_blocked(self):
        self.assertIn("block", run(self.prompt("  /loopkit:write-goal"))[1])

    def test_prompt_allowed(self):
        for text in ("/write-goal", "write /loopkit:write-goal later", "hello", "", "/loopkit:intent",
                     "/loopkit:write-goal/x", "loopkit:write-goal"):
            self.assertAllowed(run(self.prompt(text)))

    def test_prompt_outside_repo_with_skill_allowed(self):
        self.assertAllowed(run(self.prompt("/loopkit:write-goal", cwd=self.bare)))

    def test_session_level_changes_nothing(self):
        self.assertDenied(run(self.skill("loopkit:write-goal"), env={"LOOPKIT_LEVEL": "L0"}))
        self.assertDenied(run(self.skill("loopkit:write-goal"),
                              env={"LOOPKIT_LEVEL": "L3", "LOOPKIT_SESSION": "s", "LOOPKIT_PARENT": "p"}))

    def test_subagent_refused(self):
        self.assertDenied(run(self.skill("loopkit:write-goal", agent_id="a1", agent_type="Explore")))

    def test_cwd_outside_git_allowed(self):
        self.assertAllowed(run(self.skill("loopkit:write-goal", cwd=self.plain)))

    def test_missing_cwd_dir_allowed(self):
        self.assertAllowed(run(self.skill("loopkit:write-goal", cwd=os.path.join(self.plain, "nope"))))

    def test_malformed_json_fails_open(self):
        for raw in ("{nope", "", "[1]", "null"):
            code, out, err = run(None, raw=raw)
            self.assertEqual((code, out), (0, ""))
            self.assertEqual(len(err.strip().splitlines()), 1)

    def test_writes_nothing(self):
        before = sorted(os.listdir(self.repo))
        run(self.skill("loopkit:write-goal"))
        self.assertEqual(sorted(os.listdir(self.repo)), before)


if __name__ == "__main__":
    unittest.main()
