"""Tests for hooks/heavy_guard.py, driven as Claude Code drives it: a subprocess with the hook JSON on stdin.

    python3 -W error::DeprecationWarning -m unittest tests/test_heavy_guard.py
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest

GUARD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hooks", "heavy_guard.py")
REAL = os.path.expanduser("~/.local/state/ark-heavy.lock.checks")
FALLBACK = "make pre-queue\nmake lint\nmake typecheck\nmake test\nmake test-unit\nbunx tsc\ngitleaks detect\n"


def git(*args, cwd):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=cwd, check=True,
                   capture_output=True)


def real_ark_lines():
    """The ark section of the real checks list (its lines only), or a short copy when this machine has none."""
    try:
        text = open(REAL, encoding="utf-8").read()
    except OSError:
        return FALLBACK
    out, on = [], False
    for ln in text.splitlines():
        if ln.startswith("["):
            on = ln.startswith("[repo ~/Projects/ark]")
        elif on:
            out.append(ln)
    return "\n".join(out) + "\n"


class Guard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        t = os.path.realpath(cls.tmp.name)
        cls.ark, cls.kit = os.path.join(t, "ark"), os.path.join(t, "loopkit")
        cls.wt = os.path.join(t, "ark.worktrees", "feat-x")
        for d in (cls.ark, cls.kit):
            os.makedirs(d)
            git("init", "-q", "-b", "main", cwd=d)
            git("commit", "-q", "--allow-empty", "-m", "i", cwd=d)
        git("worktree", "add", "-q", "-b", "feat-x", cls.wt, cwd=cls.ark)
        cls.lock = os.path.join(t, "lock")
        cls.checks = cls.lock + ".checks"
        cls.write_checks(cls.ark_checks())

    @classmethod
    def ark_checks(cls):
        return f"[repo {cls.ark}]\n" + real_ark_lines() + "depcruise\nbun test $\n"  # main is adding it to the real list

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    @classmethod
    def write_checks(cls, text):
        with open(cls.checks, "w", encoding="utf-8") as f:
            f.write(text)

    def run_hook(self, command, cwd=None, raw=None, env=None, extra=None):
        data = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": cwd or self.wt, **(extra or {})}
        e = {**os.environ, "HEAVY_LOCK": self.lock, **(env or {})}
        for k in [k for k, v in e.items() if v is None]:
            del e[k]
        p = subprocess.run([sys.executable, GUARD], input=raw if raw is not None else json.dumps(data),
                           capture_output=True, text=True, env=e, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout) if p.stdout else None, p.stderr

    def refused(self, command, cwd=None, **kw):
        out, _ = self.run_hook(command, cwd, **kw)
        self.assertIsNotNone(out, f"allowed: {command}")
        h = out["hookSpecificOutput"]
        self.assertEqual((h["hookEventName"], h["permissionDecision"]), ("PreToolUse", "deny"))
        return h["permissionDecisionReason"]

    def allowed(self, command, cwd=None, **kw):
        out, _ = self.run_hook(command, cwd, **kw)
        self.assertIsNone(out, f"refused: {command}")

    # rule (a), the list
    def test_pre_queue_refused_in_ark_worktree(self):
        why = self.refused("make pre-queue")
        self.assertIn("make pre-queue", why)
        self.assertIn("heavy feat-x make pre-queue", why)

    def test_heavy_forms_allowed(self):
        self.allowed("heavy w make pre-queue")
        self.allowed("/Users/x/.local/bin/heavy w make pre-queue")
        self.allowed("loopkit heavy w make pre-queue")

    def test_tsc_refused_in_ark_allowed_in_loopkit(self):
        self.refused("bunx tsc --noEmit")
        self.allowed("bunx tsc --noEmit", cwd=self.kit)

    def test_word_match_not_substring(self):
        self.refused("make test-unit")
        self.allowed("make test-file F=x")

    def test_assignments_stripped(self):
        self.refused('FOO="a b" PATH=/x:$PATH bunx tsc')

    def test_wrappers_stripped(self):
        self.refused("env -i A=1 nice -n 5 timeout 60 make lint")
        self.refused("env -u X nice -5 timeout -k 5 60 make lint")

    def test_program_found_behind_interpreter_or_path(self):
        for c in ("node /x/node_modules/.bin/tsc -p tsconfig.json", "node /x/node_modules/.bin/depcruise src",
                  "PATH=/a:$PATH bun x tsc", "env -u X make lint", "env -S 'make lint' ", "npx --yes tsc",
                  "bun /x/node_modules/.bin/tsc", "/usr/bin/make lint"):
            self.refused(c)
            self.allowed("heavy w " + c)

    def test_bun_run_matches_exactly(self):
        self.refused("bun run typecheck")
        self.refused("bun run build")
        self.allowed("bun run dev")
        self.allowed("bun test x.test.ts")

    def test_dollar_line_means_no_further_arguments(self):
        self.refused("bun test")
        self.refused("bun test --bail")
        self.refused("bun test --timeout=5000")
        self.allowed("bun test packages/x.test.ts")
        self.allowed("bun test --bail packages/x.test.ts")
        self.allowed("heavy w bun test")

    def test_bash_c_with_cd(self):
        self.refused("bash -lc 'cd sub && make typecheck'")

    def test_cd_to_loopkit_allowed_from_ark(self):
        self.allowed(f"cd {self.kit} && bunx tsc")

    def test_cd_to_ark_refused_from_loopkit(self):
        self.refused(f"cd {self.ark} && bunx tsc", cwd=self.kit)

    def test_chained_and_piped(self):
        self.refused("echo hi; make lint | tee out")

    def test_quoted_text_allowed(self):
        self.allowed('echo "make lint"')

    # rule (b), gitleaks
    def test_full_history_gitleaks_refused(self):
        self.assertIn("log-opts", self.refused("gitleaks detect", cwd=self.kit))
        self.refused("/opt/homebrew/bin/gitleaks detect --no-banner", cwd=self.kit)
        self.refused("gitleaks git", cwd=self.kit)

    def test_branch_or_staged_gitleaks_allowed(self):
        self.allowed("gitleaks detect --log-opts origin/main..HEAD", cwd=self.kit)
        self.allowed("gitleaks detect --log-opts=origin/main..HEAD", cwd=self.kit)
        self.allowed("gitleaks protect --staged", cwd=self.kit)
        self.allowed("gitleaks detect --no-git", cwd=self.kit)

    def test_unparseable_fails_open_but_gitleaks_still_refused(self):
        self.allowed('echo "unclosed make lint')
        self.refused('echo "x; gitleaks detect --no-banner', cwd=self.kit)

    # files and input
    def test_missing_checks_file(self):
        env = {"HEAVY_LOCK": os.path.join(self.tmp.name, "nope")}
        self.allowed("make pre-queue", env=env)
        self.refused("gitleaks detect", cwd=self.kit, env=env)

    def test_bad_header_section_ignored(self):
        good = f"[repo {self.ark}]\nmake audit\n"
        for bad in (f"[repo {self.ark}\n", "[repo ]\n", f"[repos {self.ark}]\n", "[repo relative/path]\n"):
            self.write_checks("make lint\n" + good + bad + "make lint\n")
            try:
                self.refused("make audit")
                self.allowed("make lint")
            finally:
                self.write_checks(self.ark_checks())
        self.write_checks("make lint\n")
        try:
            self.allowed("make lint")
        finally:
            self.write_checks(self.ark_checks())

    def test_malformed_json_fails_open(self):
        out, err = self.run_hook("", raw="{not json")
        self.assertIsNone(out)
        self.assertEqual(len(err.strip().splitlines()), 1)

    def test_other_tools_ignored(self):
        out, _ = self.run_hook("", raw=json.dumps({"tool_name": "Read", "tool_input": {"command": "make lint"},
                                                   "cwd": self.wt}))
        self.assertIsNone(out)

    # every session and subagent alike
    def test_no_loopkit_vars_still_refused(self):
        env = {k: None for k in ("LOOPKIT_LEVEL", "LOOPKIT_SESSION", "LOOPKIT_PARENT")}
        self.refused("make pre-queue", env=env)

    def test_level_set_still_refused(self):
        self.refused("make pre-queue", env={"LOOPKIT_LEVEL": "L0"})

    def test_subagent_call_still_refused(self):
        self.refused("make pre-queue", extra={"agent_id": "agent-123"})


if __name__ == "__main__":
    unittest.main()
