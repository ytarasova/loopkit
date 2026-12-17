"""Tests for hooks/shell_guard.py, driven as Claude Code drives it: a subprocess with the hook JSON on stdin.
Everything is synthetic: temp dirs, git reading no real config. The force-push rule needs no level; the shell-write rule
needs one (LOOPKIT_LEVEL with LOOPKIT_SESSION, or a master plan).

    python3 -W error::DeprecationWarning -m unittest tests/test_shell_guard.py
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

GUARD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hooks", "shell_guard.py")
HOME = tempfile.mkdtemp()
FAKE_TMUX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "fake-tmux.sh")
GITENV = {**{k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "LOOPKIT_", "TMUX", "ADE_"))}, "HOME": HOME,
          "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}
FORCE = "never force-push without Yana: push a new branch instead, or ask"
WRITE = ("loopkit: files change through the Read, Edit and Write tools, never the shell (the owner: \"this is SOP! not a "
         "one off ask\"). `cmd > file` is a shell write: use the program's own output flag. A program's own output file "
         "(a test report, a build artifact, a tool's -o) is fine. To change a file: use the Write/Edit tool; for long "
         "output use run_in_background or pipe to tail.")
KILL = "kill your own pids only (kill <pid>); a pattern kill can stop other sessions' work"
CLAUDE = ("starting a claude session is the owner's alone (an interactive one can raise a folder-trust prompt; -p runs "
          "skip the dispatch and model guards). Instead: a headless review becomes an Agent-tool subagent with a named "
          "model; a -p --plugin-dir live check becomes piping hook JSON into the hook script; read Linear with your "
          "Linear tool if you have one, otherwise ask chief-of-staff.")
CLAUDE_VIA = CLAUDE + (" to see a mod live, prove it with the mod's own test suite; a live render is the owner's, "
                       "ask your parent")  # the tmux and launcher cases
ADE_NEW ="an L3 goal never starts sessions; ask your parent (SendMessage) to start one"
LEVELS = {lv: {"LOOPKIT_LEVEL": lv, "LOOPKIT_SESSION": "x"} for lv in ("L0", "L1", "L2", "L3")}
LEVEL ={"LOOPKIT_LEVEL": "L3", "LOOPKIT_SESSION": "x"}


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

    def test_the_write_reason_names_the_alternatives(self):
        self.assertIn("use the Write/Edit tool; for long output use run_in_background or pipe to tail",
                      self.refused("echo x > f", LEVEL))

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

    def tmux_level_env(self, d):
        """The level comes only from ade's level file, found through a fake tmux (no LOOPKIT_* in the env)."""
        os.makedirs(os.path.join(d, "state", "ade-levels"))
        os.makedirs(os.path.join(d, "bin"))
        shutil.copy(FAKE_TMUX, os.path.join(d, "bin", "tmux"))
        os.chmod(os.path.join(d, "bin", "tmux"), 0o755)
        with open(os.path.join(d, "state", "ade-levels", "s1"), "w", encoding="utf-8") as f:
            f.write("LOOPKIT_LEVEL=L3\nLOOPKIT_PARENT=lead\n")
        return {"PATH": os.path.join(d, "bin") + os.pathsep + os.environ["PATH"], "ADE_STATE": os.path.join(d, "state"),
                "TMUX": "/synthetic/sock,1,0", "TMUX_PANE": "%1", "FAKE_TMUX_OUT": "/synthetic/sock|s1"}

    def test_level_from_ades_file_refuses_a_shell_write(self):
        with tempfile.TemporaryDirectory() as d:
            env = self.tmux_level_env(os.path.realpath(d))
            self.assertEqual(self.refused("sed -i 's/a/b/' x.txt", env), WRITE)
            self.allowed("git status", env)

    def test_ordinary_builder_commands_are_allowed_at_a_level_from_ade(self):
        with tempfile.TemporaryDirectory() as d:
            env = self.tmux_level_env(os.path.realpath(d))
            for c in ("git commit -m \"$(cat <<'EOF'\nfix: x\n\nbody with > and git push -f text\n\n"
                      "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>\nEOF\n)\"",
                      'gh pr create --base main --title "t" --body-file /tmp/x.md',
                      "python3 skills/write-goal/scripts/test_goal_kit.py > /dev/null",
                      "python3 tests/test_heavy.py 2>&1 | tail -5",
                      "HEAVY_LOCK=~/.local/state/kit-heavy.lock heavy w timeout 1200 python3 skills/write-goal/scripts/test_goal_kit.py",
                      "git log --oneline > /dev/null",
                      "gh pr view 1 --json body --jq .body | grep -c x",
                      "cd /tmp && git status",
                      "TZ=America/New_York date +%H:%M",
                      'ade send x "msg with > and | in it"'):
                self.allowed(c, env)

    def test_a_device_redirect_glued_to_a_pipe_or_separator_is_allowed(self):
        for c in ("cat f 2>/dev/null|head -3", "ls >/dev/null|wc -l", "cat f 2>/dev/null|grep a; date",
                  "echo x >/dev/null;echo y", "(echo x >/dev/null)", "cmd 2>/dev/null&"):
            self.allowed(c, LEVEL)
        for c in ("echo x >/dev/null|tee>out.txt", "echo x >/dev/null&>out.txt", "echo x >/dev/null|cat>>out.txt",
                  "echo x >/dev/null;echo y>out.txt", "echo x >/dev/null)>out.txt"):
            self.assertEqual(self.refused(c, LEVEL), WRITE, c)  # a second redirect glued to the first is still seen
        self.assertEqual(self.refused("cat f >out.txt|head", LEVEL), WRITE)
        self.assertEqual(self.refused("cat f >/dev/nullx|head", LEVEL), WRITE)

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

    def test_pkill_and_killall_refused_in_every_session(self):
        for c in ("pkill x", "pkill -f test_goal_kit.py", "pkill -9 -f x", "killall node", "killall -9 node",
                  "/usr/bin/pkill x", "env A=1 pkill x", "nice pkill x", "timeout 5 killall x", "bash -c 'pkill x'",
                  "heavy w pkill x", "loopkit heavy w killall x", "echo a && pkill x", "echo $(pkill x)", "x=$(killall y)",
                  "cd /tmp; pkill x", "ls | pkill x", "bash <<EOF\npkill x\nEOF", "FOO=1 killall x &"):
            for env in (None, LEVEL):
                self.assertEqual(self.refused(c, env), KILL, c)
        self.assertEqual(self.refused("git push -f && pkill x"), FORCE)  # the force-push reason comes first

    def test_kill_itself_is_not_checked_yet(self):
        for c in ("kill 123", "kill -9 123", "kill -9 -1", "kill 0", "kill -- -1234", "kill $(pgrep -f x)", "kill -9 $pid"):
            self.allowed(c)
            self.allowed(c, LEVEL)

    def test_the_words_pkill_and_killall_as_data_stay_allowed(self):
        for c in ("kill 123", "kill -TERM 123", "kill -9 123 456", "kill $!", "kill $pid", "kill %1", "kill -0 123",
                  "echo $(pgrep x)", "pgrep -f x", "pidof y", "echo \"pkill x\"", "echo 'killall x'",
                  "git commit -m 'never pkill -f x'", "ps aux | grep pkill", "# pkill x", "cat <<EOF\npkill x\nEOF",
                  "echo pkill", "git log --grep=killall", "kill 123 && echo $(pgrep x) > /dev/null"):
            self.allowed(c)
            self.allowed(c, LEVEL)

    def test_mirror_push_refused_like_force(self):
        for c in ("git push --mirror", "git push --mirror origin", "git push --mir", "git push --mi origin",
                  "git push --m", "git push origin --mirror", "git push --forc", "git -C x push --mirror"):
            self.assertEqual(self.refused(c), FORCE, c)
        for c in ("git push --mirrors-are-bad-but-this-is-no-option-of-git x", "git commit -m 'git push --mirror'",
                  "git push origin -- --mirror", "git push --dry-run origin main"):
            self.allowed(c)

    def test_commands_wrapped_in_heavy_are_read(self):
        for c in ("heavy w git push -f", "heavy w bash -c 'git push -f'", "loopkit heavy w git push -f",
                  "/usr/local/bin/heavy w git push --mirror", "heavy w env A=1 git push -f", "heavy w nice git push -f",
                  "echo a && heavy w git push origin +main", "echo $(heavy w git push -f)"):
            self.assertEqual(self.refused(c), FORCE, c)
        self.assertEqual(self.refused("heavy w sed -i s/a/b/ f", LEVEL), WRITE)
        self.assertEqual(self.refused("loopkit heavy w tee out.txt", LEVEL), WRITE)
        self.assertEqual(self.refused("heavy w bash -c 'echo x > f'", LEVEL), WRITE)
        self.allowed("heavy w sed -i s/a/b/ f")  # no level
        for c in ("heavy status", "loopkit heavy status", "heavy w git push", "heavy w pytest --junitxml=r.xml",
                  "heavy status git push -f", "heavy", "heavy w"):
            self.allowed(c, LEVEL)

    def test_the_readers_flag_leaves_heavy_guard_as_it_was(self):
        sys.dont_write_bytecode = True
        sys.path.insert(0, os.path.dirname(GUARD))
        import heavy_guard
        for c, inside in (("heavy w git push -f", [["git", "push", "-f"]]),
                          ("loopkit heavy w git push -f", [["git", "push", "-f"]]),
                          ("heavy w bash -c 'git push -f'", [["git", "push", "-f"]]),
                          ("heavy status", []), ("loopkit heavy status", []), ("heavy w", [])):
            self.assertEqual([w for w, _ in heavy_guard.walk(c, "/")], [], c)  # the default: the lock's own, never read
            self.assertEqual([w for w, _ in heavy_guard.walk(c, "/", into_heavy=True)], inside, c)

    def test_a_heredoc_fed_to_an_interpreter_is_its_program(self):
        py = "python3 - <<'EOF'\nopen('f','w').write('x')\nEOF"
        self.assertEqual(self.refused(py, LEVEL), WRITE)
        self.assertEqual(self.refused("python <<EOF\nimport pathlib\npathlib.Path('f').write_text('x')\nEOF", LEVEL), WRITE)
        self.assertEqual(self.refused("env A=1 python3.12 - <<'EOF'\nopen('f','a')\nEOF", LEVEL), WRITE)
        self.assertEqual(self.refused("node <<'EOF'\nrequire('fs').writeFileSync('f','x')\nEOF", LEVEL), WRITE)
        self.assertEqual(self.refused("node - <<'EOF'\nfs.appendFile('f','x',cb)\nEOF", LEVEL), WRITE)
        self.assertEqual(self.refused("bash <<EOF\necho x > f\nEOF", LEVEL), WRITE)
        self.assertEqual(self.refused("sh -s <<EOF\nsed -i s/a/b/ f\nEOF", LEVEL), WRITE)
        self.allowed(py)  # no level
        self.allowed("node <<'EOF'\nrequire('fs').writeFileSync('f','x')\nEOF")

    def test_a_heredoc_fed_to_a_shell_is_commands(self):
        for c in ("bash <<EOF\ngit push -f\nEOF", "sh <<'EOF'\ngit push --force origin x\nEOF", "zsh - <<EOF\ngit push -f\nEOF",
                  "bash <<EOF\ncd /tmp\ngit push origin +main\nEOF", "bash <<EOF\nbash -c 'git push -f'\nEOF",
                  "bash <<EOF\nheavy w git push -f\nEOF", "bash <<EOF\ngit push --mirror\nEOF"):
            self.assertEqual(self.refused(c), FORCE, c)  # no level

    def test_a_heredoc_that_is_data_stays_allowed(self):
        for c in ("git commit -F - <<'EOF'\nopen('f','w') and git push -f and echo x > f\nEOF",
                  "python3 - <<'EOF'\nprint(1)\nEOF", "node <<'EOF'\nconsole.log(1)\nEOF",
                  "bash <<EOF\necho hi\nEOF", "python3 - <<'EOF'\nopen('f','r').read()\nEOF",
                  "python3 script.py <<'EOF'\nopen('f','w')\nEOF",  # the body is its stdin data, not its program
                  "python3 -c 'print(1)' <<'EOF'\nopen('f','w')\nEOF", "node app.js <<'EOF'\nfs.writeFileSync('f')\nEOF",
                  "bash script.sh <<EOF\ngit push -f\nEOF", "bash -c 'cat' <<EOF\ngit push -f\nEOF",
                  "cat <<'EOF'\nopen('f','w')\nEOF", "tee /dev/null <<'EOF'\nopen('f','w')\nEOF"):
            self.allowed(c, LEVEL)

    def test_arithmetic_is_not_a_redirect(self):
        for c in ("(( n > 0 )) && echo y", "echo $(( 3 > 2 ))", "if (( a >= b )); then echo y; fi", "x=$((a>b))",
                  "echo $(( (1+2) > 2 ))", "echo \"$(( 3 > 2 ))\"", "((n>0)) || echo no", "(( i++ < 5 ))",
                  "for ((i=10;i>0;i--)); do echo $i; done", "for (( i=n; i>=0; i-- )); do echo $i; done",
                  "if (( $(git status --short | wc -l) > 0 )); then echo dirty; fi", "echo $(( $(echo 1) > 3 ))"):
            self.allowed(c, LEVEL)
        self.assertEqual(self.refused("for ((i=1;i>0;i--)); do echo x > f; done", LEVEL), WRITE)
        for c in ("((" * 6000, "(( a > b )) " * 3000, "$((" * 6000):
            self.run_hook(c, LEVEL)  # many spans: bounded work, an answer (the hook's own 30 s limit in run_hook), never a hang
        for c in ("(( n > 0 )) && echo y > f", "echo $(( 3 > 2 )) > f", "((echo x > f))", "echo $((echo x > f))",
                  "(( a > b; echo x > f ))", "((true;>f))", "((true\n>f))","echo $(( 3 > 2 )); echo x > f"):
            self.assertEqual(self.refused(c, LEVEL), WRITE, c)

    def test_devices_that_are_not_files(self):
        for c in ("echo x > /dev/tty", "echo x >/dev/fd/3", "echo x 2> /dev/fd/2", "echo x | tee /dev/tty",
                  "echo x > '/dev/tty'", "echo x >> /dev/fd/9"):
            self.allowed(c, LEVEL)
        for c in ("echo x > /dev/ttyS0", "echo x > /dev/fd/a", "echo x > /dev/fdx", "echo x | tee /dev/tty f"):
            self.assertEqual(self.refused(c, LEVEL), WRITE, c)

    def test_python_c_inside_a_flag_cluster(self):
        for c in ("python3 -Bc \"open('f','w')\"", "python -Ec \"open('f','a')\"", "python3 -uBc \"open('f','x')\"",
                  "python3 -c \"open('f','w')\""):
            self.assertEqual(self.refused(c, LEVEL), WRITE, c)
        for c in ("python3 -Bc \"open('f','r')\"", "python3 -B script.py", "python3 -c \"print(open('a').read())\"",
                  "python3 -c \"open('x').read()\""):
            self.allowed(c, LEVEL)
        for c in ("python3 -c \"open(f,'wt')\"", "python3 -c \"open('f', mode='w')\"", "python3 -c \"open(f, 'at')\""):
            self.assertEqual(self.refused(c, LEVEL), WRITE, c)

    def test_a_dup_with_a_space_is_not_a_file(self):
        for c in ("cmd >& /dev/null", "echo a >& 2", "echo a >& -"):
            self.allowed(c, LEVEL)
        self.assertEqual(self.refused("echo a >& f", LEVEL), WRITE)

    def test_the_reason_names_the_redirect_and_the_output_flag(self):
        self.assertIn("`cmd > file` is a shell write: use the program's own output flag", self.refused("echo x > f", LEVEL))

    def test_no_pyc_is_written(self):
        root = os.path.join(os.path.dirname(GUARD), "..")
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as r:
            d, r = os.path.realpath(d), os.path.realpath(r)  # d: a copy of the plugin; r: a repo whose master plan gives the level
            ignore = shutil.ignore_patterns("__pycache__")
            shutil.copytree(os.path.join(root, "hooks"), os.path.join(d, "hooks"), ignore=ignore)
            shutil.copytree(os.path.join(root, "skills", "write-goal", "scripts"),
                            os.path.join(d, "skills", "write-goal", "scripts"), ignore=ignore)
            subprocess.run(["git", "init", "-q", "-b", "state/foo", r], check=True, capture_output=True, env=GITENV)
            os.makedirs(os.path.join(r, "docs", "plans"))
            with open(os.path.join(r, "docs", "plans", "2026-12-01-foo-master.md"), "w", encoding="utf-8") as f:
                f.write("# T\n\nLevel: L2. Parent: lead.\n\n## Asks\n")
            for cmd in ("git push -f", "echo x > f"):  # the second reads the master plan, which imports config
                data = {"tool_name": "Bash", "tool_input": {"command": cmd}, "cwd": r}
                p = subprocess.run([sys.executable, os.path.join(d, "hooks", "shell_guard.py")], input=json.dumps(data),
                                   capture_output=True, text=True, env=GITENV, timeout=30)
                self.assertTrue(p.stdout, p.stderr)
            found = [os.path.join(a, n) for a, ns, _ in os.walk(d) for n in ns if n == "__pycache__"]
            self.assertEqual(found, [])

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

    # starting a claude session, every level session (L0 to L3)
    def test_the_claude_reason_names_the_alternatives(self):
        why = self.refused("claude -p x", LEVEL)
        for s in ("is the owner's alone", "an interactive one can raise a folder-trust prompt",
                  "-p runs skip the dispatch and model guards", "an Agent-tool subagent with a named model",
                  "piping hook JSON into the hook script", "read Linear with your Linear tool if you have one, otherwise ask chief-of-staff"):
            self.assertIn(s, why)

    def test_starting_a_claude_session_refused_at_a_level(self):
        for c in ("claude", 'claude "fix x"', 'claude -p "x"', "claude -c", "claude --resume abc", "cd /tmp/x && claude",
                  "env FOO=1 claude -p x", "timeout 60 claude -p x", "nohup claude -p x &", "bash -c 'claude -p x'",
                  "heavy w claude -p x", "/usr/local/bin/claude", "~/.local/bin/claude -p x",
                  "claude --dangerously-skip-permissions", "claude mcp list", "claude config set a b", "claude update",
                  "claude agents", "claude agents --list", "claude --continue", "claude -r", "echo a | claude -p x",
                  "x=$(claude -p y)", "claude -p --version", "claude --model opus --version", "claude -p --help",
                  "claude agents --help", "claude mcp --help", "claude logs -h", "command claude", "exec claude",
                  "command claude -p x"):
            self.assertEqual(self.refused(c, LEVEL), CLAUDE, c)
        self.assertEqual(self.refused("claude", LEVEL, extra={"agent_id": "agent-1"}), CLAUDE)  # a subagent too

    def test_every_level_refuses_a_claude_session(self):
        for lv, env in LEVELS.items():
            self.assertEqual(self.refused("claude", env), CLAUDE, lv)
            self.assertEqual(self.refused("claude -p x", env), CLAUDE, lv)
            self.assertEqual(self.refused("tmux new-session -d claude", env), CLAUDE_VIA, lv)

    def test_the_tmux_and_launcher_reason_adds_the_ruled_text(self):
        for c in ("tmux new -d claude", "script -q /dev/null claude", "npx @anthropic-ai/claude-code", "$(which claude) -p x"):
            why = self.refused(c, LEVEL)
            self.assertTrue(why.startswith(CLAUDE), c)
            self.assertIn("to see a mod live, prove it with the mod's own test suite; a live render is the owner's, ask your parent", why)
        self.assertNotIn("to see a mod live", self.refused("claude -p x", LEVEL))

    def test_a_tmux_command_sequence_is_read_piece_by_piece(self):
        for c in (r"tmux new -d -s x \; send-keys -t s 'claude -p x' Enter", r"tmux new -d \; send-keys claude Enter",
                  "tmux new -d ';' send-keys claude Enter", r"tmux -L x new -d \; new-window \; send-keys claude Enter",
                  r"tmux new -d -s x \; send-keys -t s claude C-m", r"tmux new -d \; split-window claude",
                  r"tmux new -d \; run-shell 'claude -p x'"):
            self.assertEqual(self.refused(c, LEVEL), CLAUDE_VIA, c)
        for c in (r"tmux new -d \; send-keys 'ls' Enter", "tmux new -d ';' send-keys ls Enter", r"tmux new -d -s claude \; new-window",
                  r"find . -name x -exec ls {} \;", "tmux new -d; echo claude", r"tmux new -d \; send-keys 'echo claude' Enter"):
            self.allowed(c, LEVEL)

    def test_send_keys_types_its_words_joined_with_no_separator(self):
        for c in ("tmux send-keys -t s 'ls' Enter 'claude' Enter", "tmux send-keys c l a u d e Enter",
                  "tmux send-keys clau de Enter", "tmux send-keys -t s 'ls' C-m claude KPEnter",
                  "tmux send-keys -t s claude C-j", "tmux send-keys 'cd /x' Space '&&' Space claude Enter"):
            self.assertEqual(self.refused(c, LEVEL), CLAUDE_VIA, c)
        for c in ("tmux send-keys -t s 'ls' Enter", "tmux send-keys 'echo claude' Enter", "tmux send-keys '/reload-plugins' Enter",
                  "tmux send-keys -t s 'echo' Space claude Enter", "tmux send-keys -l 'Enter claude'", "tmux send-keys c l Enter"):
            self.allowed(c, LEVEL)

    def test_tmux_commands_by_abbreviation(self):
        for c in ("tmux split -h claude", "tmux new-w claude", "tmux new-s -d claude", "tmux splitw claude", "tmux neww claude",
                  "tmux respawn-p -k claude", "tmux send-k -t s claude Enter", "tmux popup -E claude", "tmux run 'claude -p x'",
                  "tmux display-p -E claude"):
            self.assertEqual(self.refused(c, LEVEL), CLAUDE_VIA, c)
        for c in ("tmux split -h", "tmux ne claude", "tmux new-w", "tmux splitter claude"):
            self.allowed(c, LEVEL)

    def test_other_tmux_ways_to_run_a_command(self):
        for c in ("tmux -c claude", "tmux -c 'claude -p x' new -d", "tmux display-popup -E claude", "tmux display-popup -E -w 80 -h 20 'claude -p x'",
                  "tmux popup -d /x -E claude", "tmux run-shell 'claude -p x'", "tmux run-shell -b claude", "tmux run -t s claude",
                  "tmux -L x -c claude"):
            self.assertEqual(self.refused(c, LEVEL), CLAUDE_VIA, c)
        for c in ("tmux display-popup -E 'make test'", "tmux run-shell 'echo hi'", "tmux display-popup", "tmux -L claude list-sessions",
                  "tmux -c 'make test'", "tmux source-file x.conf", "tmux run-shell -t claude ls"):
            self.allowed(c, LEVEL)

    def test_a_substituted_claude_inside_quotes_and_strings(self):
        for c in ('"$(which claude)" -p x', "bash -c '$(which claude) -p x'", "tmux new -d '$(which claude)'",
                  "$(type -P claude) -p x", '"`which claude`" -p x', "sh -c 'cd /x && $(command -v claude)'",
                  "echo $(echo; $(which claude) -p x)", "script -q /dev/null '$(which claude)'", "tmux send-keys '$(which claude)' Enter"):
            self.assertEqual(self.refused(c, LEVEL), CLAUDE_VIA, c)
        for c in ("echo \"$(which claude)\"", "echo '$(which claude) -p x'", "bash -c 'echo $(which claude)'", "echo \"x\" '$(which claude)'",
                  "tmux send-keys 'echo $(which claude)' Enter", "x=\"$(type -P claude)\""):
            self.allowed(c, LEVEL)

    def test_more_launchers(self):
        for c in ("npx --package=@anthropic-ai/claude-code claude -p x", "npx -p @anthropic-ai/claude-code claude",
                  "npx --package @anthropic-ai/claude-code@2 claude", "bun x @anthropic-ai/claude-code", "npm exec @anthropic-ai/claude-code -p x",
                  "npm exec -- @anthropic-ai/claude-code", "npm x @anthropic-ai/claude-code", "yarn dlx @anthropic-ai/claude-code",
                  "yarn dlx -p @anthropic-ai/claude-code claude", "script -qc claude /dev/null", "script -c 'claude -p x' out.log",
                  "script --command=claude out.log", "script --command 'claude -p x' out.log", "script -q -c claude /dev/null",
                  "script -ac claude out.log"):
            self.assertEqual(self.refused(c, LEVEL), CLAUDE_VIA, c)
        for c in ("npm exec prettier x", "yarn dlx prettier", "bun x prettier", "npm exec @anthropic-ai/claude-code --version",
                  "script -qc 'make test' /dev/null", "script --command=ls out.log", "yarn add @anthropic-ai/claude-code"):
            self.allowed(c, LEVEL)

    def test_a_native_install_path_is_claude(self):
        for c in ("~/.local/share/claude/versions/2.1.0 -p x", "/home/u/.local/share/claude/versions/2.1.0", "env A=1 /x/claude/versions/2.1.0 -c"):
            self.assertEqual(self.refused(c, LEVEL), CLAUDE, c)
        for c in ("~/.local/share/claude/versions/2.1.0 --version", "ls ~/.local/share/claude/versions/", "rm -rf /x/claude/versions/old"):
            self.allowed(c, LEVEL)

    def test_interactive_launch_through_tmux_is_refused(self):
        for c in ("tmux new-session -d claude", "tmux new-session -d 'claude -p x'", "tmux new-window -t s 'cd /x && claude'",
                  "tmux -L x new-session -d claude", "tmux -S /tmp/sock new-session -s n -d claude",
                  "tmux split-window -h -t s claude", "tmux respawn-pane -k -t s:1 claude", "tmux new-session -d -s a -c /x claude --resume",
                  "tmux new-window -n w /usr/local/bin/claude", "tmux new-session -d env A=1 claude",
                  "tmux send-keys -t s 'claude' Enter", "tmux send-keys -t s claude C-m", "tmux send-keys -t s:1.0 'claude -c' Enter",
                  "tmux -L x send-keys -t s 'cd /x && claude' Enter", "tmux send-keys -l 'claude'",
                  "tmux send-keys -t s '/usr/local/bin/claude' Enter", "echo a && tmux new-session -d claude"):
            self.assertEqual(self.refused(c, LEVEL), CLAUDE_VIA, c)
            self.assertEqual(self.refused(c, LEVELS["L0"]), CLAUDE_VIA, c)

    def test_other_tmux_commands_are_allowed(self):
        for c in ("tmux send-keys -t s 'ls' Enter", "tmux new-session -d 'make test'", "tmux new-window", "tmux list-sessions",
                  "tmux new-window -t s", "tmux new-session -d -s claude", "tmux new-session -d -s claude 'make test'",
                  "tmux send-keys -t claude 'ls' Enter", "tmux send-keys -t s 'echo claude' Enter",
                  "tmux split-window -h -t s", "tmux new-window -n claude", "tmux attach -t claude", "tmux kill-session -t claude",
                  "tmux new-session -d 'claude --version'", "tmux send-keys -t s 'claude plugin list' Enter"):
            self.allowed(c, LEVEL)

    def test_launcher_forms_read_as_claude(self):
        for c in ("script -q /dev/null claude", "script -q out.log claude -p x", "script out.log claude", "script -q /dev/null /usr/bin/claude",
                  "npx @anthropic-ai/claude-code", "npx -y @anthropic-ai/claude-code -p x", "npx @anthropic-ai/claude-code@1.2.3 -p x",
                  "bunx @anthropic-ai/claude-code", "bunx @anthropic-ai/claude-code@latest -c", "pnpm dlx @anthropic-ai/claude-code",
                  "pnpm dlx @anthropic-ai/claude-code@2 'fix x'",
                  "node /usr/lib/node_modules/@anthropic-ai/claude-code/cli.js", "node ~/.npm/@anthropic-ai/claude-code/cli.js -p x",
                  "node --no-warnings /x/node_modules/@anthropic-ai/claude-code/cli.js",
                  "$(which claude) -p x", "`which claude` -p x", "$(command -v claude) -p x", "$(which claude)",
                  "cd /x && $(which claude) -c", "env A=1 $(which claude) -p x", "$(which /usr/local/bin/claude) x"):
            self.assertEqual(self.refused(c, LEVEL), CLAUDE_VIA, c)

    def test_launcher_forms_that_start_nothing_are_allowed(self):
        for c in ("npx @anthropic-ai/claude-code --version", "bunx @anthropic-ai/claude-code plugin list", "script -q out.log ls",
                  "script -q /dev/null make test", "npx prettier x", "pnpm add @anthropic-ai/claude-code", "pnpm dlx prettier x",
                  "npm view @anthropic-ai/claude-code version", "node script.js", "node /x/node_modules/@anthropic-ai/other/cli.js",
                  "ls node_modules/@anthropic-ai/claude-code/", "$CLAUDE -p x", "$CLAUDE", "echo $(which claude)", "x=$(which claude)",
                  "which claude", "command -v claude", "pgrep -f claude", "echo '$(which claude) -p x'", "$(which git) status",
                  "$(which claude) --version"):
            self.allowed(c, LEVEL)

    def test_which_pgrep_and_command_v_are_not_starting_claude(self):
        for c in ("pgrep -f claude", "which claude", "command -v claude", "type claude", "pgrep claude"):
            self.allowed(c, LEVEL)

    # `ade new`, L3 only
    def test_ade_new_is_refused_at_L3_only(self):
        for c in ("ade new", "ade new foo", "cd /x && ade new foo --level L3", "env A=1 ade new x", "/usr/local/bin/ade new x",
                  "bash -c 'ade new x'"):
            self.assertEqual(self.refused(c, LEVELS["L3"]), ADE_NEW, c)
            for lv in ("L0", "L1", "L2"):
                self.allowed(c, LEVELS[lv])
            self.allowed(c)
        for c in ("ade ls", "ade send x y", "echo ade new", "ade newer", "git commit -m 'ade new'"):
            self.allowed(c, LEVELS["L3"])

    def test_claude_commands_that_start_no_session_are_allowed(self):
        for c in ("claude plugin marketplace update loopkit", "claude plugin update loopkit@loopkit", "claude plugin",
                  "claude plugin list", "claude agents --json", "claude --version", "claude -v", "claude --help",
                  "claude -h", "claude --version -p x", "claude --help -p x", "claude -v 'fix x'",
                  "/usr/local/bin/claude --version", "ls ~/.claude", "cat CLAUDE.md", "grep claude x",
                  "git log --grep claude", "echo claude", "python3 claude_tool.py", "claude-code-guide",
                  "ls .claude/projects", "echo 'claude -p x'", "git commit -m 'claude -p x'", "# claude",
                  "cat <<EOF\nclaude\nEOF"):
            self.allowed(c, LEVEL)

    def test_a_claude_session_is_allowed_with_no_level(self):
        for c in ("claude -p x", "claude", "tmux new-session -d claude", "tmux send-keys -t s claude Enter",
                  "npx @anthropic-ai/claude-code", "$(which claude) -p x", "script -q /dev/null claude"):
            self.allowed(c)
            self.allowed(c, {"LOOPKIT_LEVEL": "L3"})  # a level with no session is no level
            self.allowed(c, {"LOOPKIT_LEVEL": "L7", "LOOPKIT_SESSION": "x"})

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
