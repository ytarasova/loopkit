"""Security refusal tests for hooks/shell_guard.py (force-push, shell writes, pattern kills, CPU burners, unreadable shell)."""

# pyright: reportOptionalSubscript=false
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

GUARD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hooks", "shell_guard.py")
HOME = tempfile.mkdtemp()
GITENV = {**{k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "LOOPKIT_", "TMUX", "ADE_", "ORCA_"))}, "HOME": HOME,
          "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}
FORCE = "never force-push without Yana: push a new branch instead, or ask"
WRITE = ("loopkit: files change through the Read, Edit and Write tools, never the shell (the owner: \"this is SOP! not a "
         "one off ask\"). `cmd > file` is a shell write: use the program's own output flag. A program's own output file "
         "(a test report, a build artifact, a tool's -o) is fine. To change a file: use the Write/Edit tool; for long "
         "output use run_in_background or pipe to tail.")
KILL = "kill your own pids only (kill <pid>); a pattern kill can stop other sessions' work"
BURNER = "no CPU burners: fake slowness in the test; to answer a prompt, use the installer's -y, or printf 'y\\n' |"
LEVEL = {"LOOPKIT_LEVEL": "L3", "LOOPKIT_SESSION": "x"}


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

    def run_hook(self, command, env=None, tool="Bash", extra=None):
        data = {"tool_name": tool, "tool_input": {"command": command}, "cwd": self.repo, **(extra or {})}
        p = subprocess.run([sys.executable, GUARD], input=json.dumps(data),
                           capture_output=True, text=True, env={**GITENV, **(env or {})}, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout) if p.stdout else None

    def refused(self, command, env=None, **kw):
        out = self.run_hook(command, env, **kw)
        self.assertIsNotNone(out, f"allowed: {command}")
        h = out["hookSpecificOutput"]
        self.assertEqual((h["hookEventName"], h["permissionDecision"]), ("PreToolUse", "deny"))
        return h["permissionDecisionReason"]

    def allowed(self, command, env=None, **kw):
        self.assertIsNone(self.run_hook(command, env, **kw), f"refused: {command}")

    def test_force_push_refused(self):
        for cmd in ("git push --force", "git push -f", "git push --force-with-lease",
                    "git push --mirror", "git push origin +main"):
            self.assertEqual(self.refused(cmd), FORCE, cmd)
            self.assertEqual(self.refused(cmd, LEVEL), FORCE, cmd)
        self.assertEqual(self.refused("git push -f", extra={"agent_id": "a1"}), FORCE)
        self.allowed("git push origin feat", LEVEL)

    def test_shell_writes_refused_at_level(self):
        for cmd in ("echo x > a.py", "echo x | tee a.py", "sed -i '' 's/a/b/' a.py",
                    'python3 -c \'open("a.py","w").write("x")\'', "cat <<EOF > a.py\nhi\nEOF"):
            for lv in ("L0", "L1", "L2", "L3"):
                self.assertEqual(self.refused(cmd, {"LOOPKIT_LEVEL": lv, "LOOPKIT_SESSION": "x"}), WRITE, f"{lv}: {cmd}")
            self.allowed(cmd)
        for ok in ("echo ok > /dev/null", "git status", "pytest"):
            self.allowed(ok, LEVEL)

    def test_pkill_and_killall_refused(self):
        for cmd in ("pkill foo", "killall bar"):
            self.assertEqual(self.refused(cmd), KILL, cmd)
            self.assertEqual(self.refused(cmd, LEVEL), KILL, cmd)
        self.allowed("grep pkill f.txt", LEVEL)

    def test_cpu_burner_refused_at_level(self):
        for cmd in ("yes", "while true; do :; done"):
            self.assertEqual(self.refused(cmd, LEVEL), BURNER, cmd)
            self.allowed(cmd)

    def test_long_foreground_sleep_refused_at_level(self):
        for cmd in ("sleep 420; gh pr checks 6436", "sleep 61", "sleep 2m && tail -c 1500 out.txt", "x; sleep 1h"):
            self.assertIn("no foreground sleep over 60 s", self.refused(cmd, LEVEL), cmd)
            self.allowed(cmd)
            self.allowed(cmd, LEVEL, extra={"tool_input": {"command": cmd, "run_in_background": True}})
        for ok in ("sleep 60", "sleep 0.2; ps -p 1", "until test -f x; do sleep 5; done", "grep sleeping log"):
            self.allowed(ok, LEVEL)

    def test_unreadable_command_refused_at_l2_l3(self):
        for cmd in ('eval "$CMD"', "curl -s x | bash"):
            for lv in ("L2", "L3"):
                self.assertIn("write it as a plain command",
                              self.refused(cmd, {"LOOPKIT_LEVEL": lv, "LOOPKIT_SESSION": "x"}), cmd)
            self.allowed(cmd, {"LOOPKIT_LEVEL": "L1", "LOOPKIT_SESSION": "x"})
            self.allowed(cmd)


if __name__ == "__main__":
    unittest.main()
