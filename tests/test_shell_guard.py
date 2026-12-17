"""Tests for hooks/shell_guard.py, driven as Claude Code drives it: a subprocess with the hook JSON on stdin.
Everything is synthetic: temp dirs, git reading no real config. The force-push rule needs no level; the shell-write rule
needs one (LOOPKIT_LEVEL with LOOPKIT_SESSION, or a master plan).

    python3 -W error::DeprecationWarning -m unittest tests/test_shell_guard.py
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest

GUARD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hooks", "shell_guard.py")
HOME = tempfile.mkdtemp()
GITENV = {**{k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "LOOPKIT_"))}, "HOME": HOME,
          "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}
FORCE = "never force-push without Yana: push a new branch instead, or ask"
WRITE = ("loopkit: files change through the Read, Edit and Write tools, never the shell (the owner: \"this is SOP! not a "
         "one off ask\"). A program's own output file (a test report, a build artifact, a tool's -o) is fine.")
LEVEL = {"LOOPKIT_LEVEL": "L3", "LOOPKIT_SESSION": "x"}


class Guard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.repo = os.path.realpath(cls.tmp.name)
        subprocess.run(["git", "init", "-q", "-b", "main", cls.repo], check=True, capture_output=True, env=GITENV)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def run_hook(self, command, env=None, raw=None, tool="Bash", extra=None):
        data = {"tool_name": tool, "tool_input": {"command": command}, "cwd": self.repo, **(extra or {})}
        p = subprocess.run([sys.executable, GUARD], input=raw if raw is not None else json.dumps(data),
                           capture_output=True, text=True, env={**GITENV, **(env or {})}, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout) if p.stdout else None, p.stderr

    def refused(self, command, env=None, **kw):
        out, _ = self.run_hook(command, env, **kw)
        self.assertIsNotNone(out, f"allowed: {command}")
        h = out["hookSpecificOutput"]
        self.assertEqual((h["hookEventName"], h["permissionDecision"]), ("PreToolUse", "deny"))
        return h["permissionDecisionReason"]

    def allowed(self, command, env=None, **kw):
        out, _ = self.run_hook(command, env, **kw)
        self.assertIsNone(out, f"refused: {command}")

    # force-push, in every session
    def test_force_forms_refused_with_no_level(self):
        for c in ("git push --force", "git push -f", "git push -fu origin x", "git push -uf origin x",
                  "git push origin x --force", "git push --force-with-lease", "git push --force-with-lease=main",
                  "git push --force-with-lease=main:abc123", "git push --force-if-includes",
                  "git push origin +main", "git push origin +HEAD:x", "git push +refs/heads/a:refs/heads/a",
                  "git push origin +refs/heads/a:refs/heads/a", "git push -u origin +x", "git push --no-verify -f"):
            self.assertEqual(self.refused(c), FORCE, c)

    def test_force_refused_at_every_level_and_subagent(self):
        for env in ({}, LEVEL, {"LOOPKIT_LEVEL": "L0", "LOOPKIT_SESSION": "x"}):
            self.assertEqual(self.refused("git push -f", env), FORCE)
        self.assertEqual(self.refused("git push -f", extra={"agent_id": "agent-1"}), FORCE)

    def test_allowed_pushes(self):
        for c in ("git push", "git push -u origin new-branch", "git push origin v1.2.3", "git push --tags",
                  "git push origin HEAD:refs/heads/x", "git push --dry-run", "git push origin :old",
                  "git push origin feat-f", "git push --set-upstream origin f", "git push origin a+b"):
            self.allowed(c)

    def test_how_git_is_run(self):
        for c in ("FOO=1 git push -f", "env -i A=1 git push -f", "bash -c 'git push --force'", "cd /tmp && git push -f",
                  "git -C /tmp push -f", "git -c push.default=simple push -f", "/usr/bin/git push -f",
                  "git --git-dir=/x/.git push -f", "git --no-pager push -f", "echo a | git push -f", "nice git push -f",
                  "timeout 5 git push -f", "x=$(git push -f)", "git status; git push --force", "git push -f origin x &"):
            self.assertEqual(self.refused(c), FORCE, c)

    def test_data_is_not_a_command(self):
        for c in ('git commit -m "use --force"', "echo 'git push --force'", 'gh pr create --body "git push -f"',
                  "git commit -F - <<'EOF'\nnever git push --force\nEOF", "git log --grep='push -f'",
                  "echo git push -f", "# git push -f", "git commit -m 'git push -f' && git push",
                  "git -C x commit -m '+x' && git push origin x"):
            self.allowed(c)

    def test_command_after_a_heredoc_is_still_checked(self):
        self.assertEqual(self.refused("cat <<EOF\nhello\nEOF\ngit push -f"), FORCE)

    def test_force_beats_shell_write(self):
        self.assertEqual(self.refused("sed -i s/a/b/ f && git push -f", LEVEL), FORCE)

    # shell-write, level sessions only
    def test_writes_refused_at_a_level(self):
        for c in ("sed -i s/a/b/ f", "sed -i.bak s/a/b/ f", "sed -ni 3p f", "sed -E -i s/a/b/ f", "sed --in-place s/a/b/ f",
                  "sed --in-place=.b s/a/b/ f", "perl -i -pe s/a/b/ f", "perl -pi -e s/a/b/ f", "perl -i.bak -pe 1 f",
                  "echo x > f", "echo x >> f", "echo x>f", "echo x 2> err.log", "echo x &> f", "echo x >| f",
                  "cat > f <<EOF\nhi\nEOF", "cat >> f <<'EOF'\nhi\nEOF", "cat <<EOF > f\nhi\nEOF",
                  "echo x | tee f", "echo x | tee -a f", "echo x | tee /dev/null f", "ls | tee out.txt | wc",
                  "python3 -c \"open('f','w').write('x')\"", "python -c \"open('f', 'a').write('x')\"",
                  "python3 -c \"open('f','x')\"", "python3 -c \"import pathlib; pathlib.Path('f').write_text('x')\"",
                  "python3 -c \"import pathlib; pathlib.Path('f').write_bytes(b'x')\"", "python3.12 -c \"open('f','wb')\"",
                  "node -e \"require('fs').writeFileSync('f','x')\"", "node -e \"fs.appendFile('f','x',cb)\"",
                  "node -e \"fs.createWriteStream('f')\"", "bash -c 'echo x > f'", "cd /tmp && echo x > f",
                  "echo $(echo x > f)", "FOO=1 sed -i s/a/b/ f", "env A=1 tee f", "echo a; echo b > f", "true && echo b >f"):
            self.assertEqual(self.refused(c, LEVEL), WRITE, c)

    def test_every_level_refuses_writes(self):
        for lv in ("L0", "L1", "L2", "L3"):
            self.assertEqual(self.refused("echo x > f", {"LOOPKIT_LEVEL": lv, "LOOPKIT_SESSION": "x"}), WRITE)

    def test_no_level_allows_writes(self):
        for c in ("sed -i s/a/b/ f", "echo x > f", "echo x | tee f", "perl -i -pe 1 f", "python3 -c \"open('f','w')\""):
            self.allowed(c)
        self.allowed("echo x > f", {"LOOPKIT_LEVEL": "L3"})  # a level with no session is no level
        self.allowed("echo x > f", {"LOOPKIT_LEVEL": "L7", "LOOPKIT_SESSION": "x"})

    def test_a_master_plan_gives_the_level(self):
        with tempfile.TemporaryDirectory() as d:
            d = os.path.realpath(d)
            subprocess.run(["git", "init", "-q", "-b", "state/foo", d], check=True, capture_output=True, env=GITENV)
            os.makedirs(os.path.join(d, "docs", "plans"))
            with open(os.path.join(d, "docs", "plans", "2026-12-01-foo-master.md"), "w", encoding="utf-8") as f:
                f.write("# T\n\nLevel: L2. Parent: lead.\n\n## Asks\n")
            data = {"tool_name": "Bash", "tool_input": {"command": "echo x > f"}, "cwd": d}
            p = subprocess.run([sys.executable, GUARD], input=json.dumps(data), capture_output=True, text=True,
                               env=GITENV, timeout=30)
            self.assertEqual(json.loads(p.stdout)["hookSpecificOutput"]["permissionDecisionReason"], WRITE, p.stderr)

    def test_allowed_at_a_level(self):
        for c in ("echo x > /dev/null", "echo x >/dev/null 2>&1", "ls 2>/dev/null", "echo x 1>&2", "echo x >&2",
                  "echo x > /dev/stderr", "echo x >> /dev/stdout", "echo x > '/dev/null'", 'echo x > "/dev/null"',
                  "echo x | tee /dev/null", "echo x | tee", "pytest --junitxml=r.xml", "make build -o out",
                  "git commit -F - <<'EOF'\nuse > and sed -i here\nEOF", "git commit -m 'sed -i > f'",
                  'gh pr create --body "a > b; tee f"', "echo 'x > f'", "echo \"x > f\"", "echo x # > f",
                  "sed s/a/b/ f", "sed -n 3p f", "sed -E s/a/b/ f", "sed 's/-i/x/' f", "perl -e 'print 1'",
                  "perl -Mstrict -e 1", "python3 -c \"print(open('f').read())\"", "python3 -c \"open('f','r')\"",
                  "python3 script.py", "python3 -c 'print(1)'", "node -e \"console.log(1)\"",
                  "node -e \"fs.readFileSync('f')\"", "cat f | grep x", "[ 2 -gt 1 ] && echo ok", "echo a=>b",
                  "cat <<EOF\nx > f\nEOF", "diff <(ls) <(ls)", "echo x > >(cat)", "grep -r 'a > b' .", "echo x |& cat",
                  "cmd 2>&1 | head", "cmd >&-", "echo done"):
            self.allowed(c, LEVEL)

    def test_a_parse_error_hides_nothing(self):
        self.assertEqual(self.refused("git push -f; echo don't"), FORCE)
        self.assertEqual(self.refused("sed -i s/a/b/ f\necho don't", LEVEL), WRITE)
        self.assertEqual(self.refused("echo x > f; echo \"$(echo don't)", LEVEL), WRITE)

    # the hook itself
    def test_malformed_json_fails_open(self):
        out, err = self.run_hook("", raw="{not json")
        self.assertIsNone(out)
        self.assertIn("shell_guard", err)
        self.assertEqual(len(err.strip().splitlines()), 1)

    def test_missing_command_fails_open(self):
        out, err = self.run_hook("", raw=json.dumps({"tool_name": "Bash", "tool_input": {}}))
        self.assertIsNone(out)
        self.assertEqual(len(err.strip().splitlines()), 1)

    def test_other_tools_ignored(self):
        self.allowed("git push -f", tool="Read")
        self.allowed("echo x > f", LEVEL, tool="Write")

    def test_no_cwd_still_works(self):
        out, _ = self.run_hook("", raw=json.dumps({"tool_name": "Bash", "tool_input": {"command": "git push -f"}}))
        self.assertIsNotNone(out)

    def test_writes_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            before = os.listdir(d)
            data = {"tool_name": "Bash", "tool_input": {"command": "git push -f"}, "cwd": d}
            subprocess.run([sys.executable, GUARD], input=json.dumps(data), capture_output=True, text=True,
                           env=GITENV, cwd=d, timeout=30)
            self.assertEqual(os.listdir(d), before)

    def test_hooks_json_runs_it_on_bash(self):
        with open(os.path.join(os.path.dirname(GUARD), "hooks.json"), encoding="utf-8") as f:
            pre = json.load(f)["hooks"]["PreToolUse"]
        cmds = [h["command"] for e in pre if e["matcher"] == "Bash" for h in e["hooks"]]
        self.assertIn('python3 "${CLAUDE_PLUGIN_ROOT}/hooks/shell_guard.py"', cmds)
        self.assertIn('python3 "${CLAUDE_PLUGIN_ROOT}/hooks/heavy_guard.py"', cmds)


if __name__ == "__main__":
    unittest.main()
