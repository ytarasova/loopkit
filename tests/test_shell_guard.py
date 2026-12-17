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
GITENV = {**{k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "LOOPKIT_", "TMUX", "ADE_", "ORCA_"))}, "HOME": HOME,
          "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}
FORCE = "never force-push without Yana: push a new branch instead, or ask"
WRITE = ("loopkit: files change through the Read, Edit and Write tools, never the shell (the owner: \"this is SOP! not a "
         "one off ask\"). `cmd > file` is a shell write: use the program's own output flag. A program's own output file "
         "(a test report, a build artifact, a tool's -o) is fine. To change a file: use the Write/Edit tool; for long "
         "output use run_in_background or pipe to tail.")
LINEAR = ("loopkit: issue-tracker writes go to the L0 (session chief-of-staff) first. "
          "Send it to chief-of-staff with SendMessage (find it with ListAgents): "
          "\"jira: <what, why, parent, owner, source>\" (\"linear: …\" is still accepted). Nothing was written.")
KILL = "kill your own pids only (kill <pid>); a pattern kill can stop other sessions' work"
LEVEL = {"LOOPKIT_LEVEL": "L3", "LOOPKIT_SESSION": "x"}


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

    # a GraphQL mutation sent to api.linear.app, at L1-L3
    def test_linear_mutation_refused_at_levels_1_to_3(self):
        for c in ("curl -s https://api.linear.app/graphql -H 'Authorization: k' -d '{\"query\":\"mutation { issueCreate(input:{}) { success } }\"}'",
                  "curl https://api.linear.app/graphql --data-binary '{\"query\":\"MUTATION { x }\"}'",
                  "wget -qO- --post-data='{\"query\":\"mutation{x}\"}' https://api.linear.app/graphql",
                  "http POST https://api.linear.app/graphql query='mutation { x }'",
                  "xh post api.linear.app/graphql query='mutation { x }'",
                  "python3 -c \"import requests; requests.post('https://api.linear.app/graphql', json={'query': 'mutation { x }'})\"",
                  "node -e \"fetch('https://api.linear.app/graphql',{method:'POST',body:'mutation { x }'})\"",
                  "cd /tmp && heavy w curl https://api.linear.app/graphql -d 'mutation { x }'",
                  "bash -c \"curl https://api.linear.app/graphql -d 'mutation { x }'\""):
            for lv in ("L1", "L2", "L3"):
                self.assertEqual(self.refused(c, {"LOOPKIT_LEVEL": lv, "LOOPKIT_SESSION": "x"}), LINEAR, c)

    def test_linear_mutation_heredoc_body_counts(self):
        env = LEVEL
        self.assertEqual(self.refused("curl https://api.linear.app/graphql -d @- <<'EOF'\n{\"query\":\"mutation { x }\"}\nEOF", env), LINEAR)
        self.assertEqual(self.refused("python3 - <<'EOF'\nimport requests\nrequests.post('https://api.linear.app/graphql', json={'query': 'mutation { x }'})\nEOF", env), LINEAR)

    def test_linear_queries_and_other_hosts_pass(self):
        for c in ("curl -s https://api.linear.app/graphql -d '{\"query\":\"{ viewer { id } }\"}'",
                  "curl https://api.linear.app/graphql -d 'query { issues { nodes { id } } }'",
                  "curl https://example.com/graphql -d 'mutation { x }'",
                  "curl https://example.com/mutation",
                  "echo api.linear.app mutation",
                  "grep mutation api.linear.app.txt",
                  "python3 -c \"print('api.linear.app mutation')\"",
                  "curl https://api.linear.app/graphql; echo mutation"):
            self.allowed(c, LEVEL)

    def test_linear_mutation_in_a_data_file(self):
        with tempfile.TemporaryDirectory() as d:
            d = os.path.realpath(d)
            with open(os.path.join(d, "m.json"), "w", encoding="utf-8") as f:
                f.write('{"query":"mutation { x }"}')
            with open(os.path.join(d, "q.json"), "w", encoding="utf-8") as f:
                f.write('{"query":"{ viewer { id } }"}')
            with open(os.path.join(d, "big.json"), "w", encoding="utf-8") as f:
                f.write("mutation " + "x" * 70000)
            u = "https://api.linear.app/graphql"
            for flag in ("-d @{}", "--data-binary @{}", "-d@{}", "--data-raw @{}", "--data-binary=@{}", "--data @{}"):
                c = f"curl {u} {flag.format(os.path.join(d, 'm.json'))}"
                self.assertEqual(self.refused(c, LEVEL), LINEAR, c)
            self.assertEqual(self.refused(f"cd {d} && curl {u} --data-binary @m.json", LEVEL), LINEAR)  # relative to the folder
            self.allowed(f"curl {u} -d @{os.path.join(d, 'q.json')}", LEVEL)
            self.allowed(f"curl {u} -d @{os.path.join(d, 'missing.json')}", LEVEL)  # missing: not refused
            self.allowed(f"curl {u} -d @{os.path.join(d, 'big.json')}", LEVEL)  # over 64 KB: not read
            self.allowed(f"curl {u} -d @{d}", LEVEL)  # a folder is unreadable
            os.chmod(os.path.join(d, "m.json"), 0)
            try:
                self.allowed(f"curl {u} -d @{os.path.join(d, 'm.json')}", LEVEL)  # unreadable: not refused
            finally:
                os.chmod(os.path.join(d, "m.json"), 0o600)

    # the Jira CLIs, at L1-L3
    def test_jira_cli_writes_refused_at_levels_1_to_3(self):
        for c in ("acli jira workitem create --project X --summary s", "acli jira workitem edit --key X-1",
                  "acli jira workitem transition --key X-1 --status Done", "acli jira workitem comment --key X-1 --body b",
                  "acli jira workitem assign --key X-1", "acli jira workitem link --out X-1", "acli jira workitem delete --key X-1",
                  "acli jira workitem clone --key X-1", "acli jira workitem update --key X-1", "acli --debug jira workitem move --key X-1",
                  "jira issue create -tTask -s s", "jira issue edit X-1", "jira issue move X-1 Done", "jira issue assign X-1 me",
                  "jira issue comment add X-1 body", "jira issue link X-1 X-2 Blocks", "jira issue delete X-1", "jira issue clone X-1",
                  "jira epic create -n e", "jira epic add E-1 X-1", "jira sprint add 5 X-1", "jira issue worklog add X-1 1h",
                  "cd /tmp && heavy w jira issue create -s s", "bash -c \"jira issue create -s s\"", "/usr/local/bin/jira issue edit X-1"):
            for lv in ("L1", "L2", "L3"):
                self.assertEqual(self.refused(c, {"LOOPKIT_LEVEL": lv, "LOOPKIT_SESSION": "x"}), LINEAR, c)

    def test_jira_cli_reads_and_look_alikes_pass(self):
        for c in ("acli jira workitem view X-1", "acli jira workitem search --jql 'project = X'", "acli jira project list",
                  "jira issue view X-1", "jira issue list -q 'x'", "jira sprint list", "jira epic list", "jira me", "jira open X-1",
                  "echo jira issue create", "grep 'jira issue create' notes.txt", "git commit -m 'acli jira workitem create'",
                  "ls jira", "jira --help", "acli --help", "python3 jira.py issue create", "jirafoo issue create"):
            self.allowed(c, LEVEL)

    def test_jira_cli_is_untouched_at_l0_and_no_level(self):
        for c in ("acli jira workitem create --project X", "jira issue create -s s"):
            self.allowed(c)
            self.allowed(c, {"LOOPKIT_LEVEL": "L0", "LOOPKIT_SESSION": "x"})

    # Jira REST through curl, wget, httpie or xh: a write to <host>.atlassian.net/rest/..., at L1-L3
    JIRA = "https://acme.atlassian.net/rest/api/3/issue"

    def test_jira_rest_writes_refused_at_levels_1_to_3(self):
        j = self.JIRA
        for c in (f"curl -X POST {j} -d '{{}}'", f"curl -XPUT {j}/K-1", f"curl --request DELETE {j}/K-1", f"curl -X PATCH {j}/K-1",
                  f"curl -X post {j}", f"curl --request=POST {j}", f"curl -u me:tok -d '{{\"a\":1}}' {j}",
                  f"curl --data-binary @body.json {j}", f"curl --data-raw x {j}", f"curl --json '{{}}' {j}",
                  f"curl -F file=@a.txt {j}/K-1/attachments", f"curl --form file=@a.txt {j}/K-1/attachments", f"curl -T a.txt {j}",
                  f"wget --method=POST {j}", f"wget --post-data='x' {j}",
                  f"wget --post-file=b.json {j}", f"wget --method=PUT --body-data=x {j}",
                  f"http POST {j}", f"http PUT {j}/K-1", f"http DELETE {j}/K-1", f"http {j} summary=x", f"http -f {j} a=b",
                  f"xh POST {j}", f"xh {j} summary:='1'", f"xh --json {j} a=b",
                  f"curl -X POST acme.atlassian.net/rest/api/3/issue", f"curl -X POST --url={j}", f"curl -X POST 'https://me@acme.atlassian.net:443/rest/api/2/issue'",
                  f"cd /tmp && heavy w curl -X POST {j}", f"bash -c \"curl -X POST {j}\""):
            for lv in ("L1", "L2", "L3"):
                self.assertEqual(self.refused(c, {"LOOPKIT_LEVEL": lv, "LOOPKIT_SESSION": "x"}), LINEAR, c)

    def test_jira_rest_reads_and_look_alikes_pass(self):
        j = self.JIRA
        for c in (f"curl {j}/K-1", f"curl -s -u me:tok {j}/K-1", f"curl -X GET {j}/K-1", f"curl --request GET -d x {j}", f"curl -X GET -d x {j}",
                  f"curl -G -d 'jql=x' https://acme.atlassian.net/rest/api/3/search", f"curl -I {j}", f"wget {j}", f"wget --method=GET {j}",
                  f"http GET {j}", f"http {j} q==x", f"http {j}", f"xh {j}", f"xh GET {j}",
                  "curl -X POST https://acme.atlassian.net/wiki/api/v2/pages -d x", "curl -X POST https://acme.atlassian.net/ -d x",
                  "curl -X POST https://example.com/rest/api/3/issue -d x", "curl -X POST https://atlassian.net/rest/api -d x",
                  "curl -X POST https://acme.atlassian.net.evil.example/rest/api -d x",
                  "curl -X POST 'https://evil.example/?u=https://acme.atlassian.net/rest/api' -d x",
                  f"echo curl -X POST {j}", f"grep -X POST {j} notes.txt", f"git commit -m 'curl -X POST {j}'"):
            self.allowed(c, LEVEL)

    def test_unreadable_calls_to_a_tracker_api_fail_closed(self):
        j = self.JIRA
        for c in (f"curl {j}/$KEY", f"curl \"{j}/${{KEY}}\"", f"curl -X $M {j}", f"curl -d \"$BODY\" {j}", f"curl -d$BODY {j}",
                  f"curl {j}/`date`", f"curl --weird-flag {j}/K-1", f"curl --request=$M {j}", f"http {j} \"$ITEM\"",
                  "curl -d \"$(cat q.json)\" https://api.linear.app/graphql", "curl https://api.linear.app/graphql --unknown-flag -d x",
                  "curl -X \"$M\" https://api.linear.app/graphql", "wget --post-data=\"$B\" https://api.linear.app/graphql",
                  "curl https://api.linear.app/graphql/$P"):
            self.assertEqual(self.refused(c, LEVEL), LINEAR, c)
            self.allowed(c)  # no level: untouched
        for c in (f"curl -u \"$U:$T\" {j}/K-1", "curl -H \"Authorization: $T\" https://api.linear.app/graphql -d '{ viewer { id } }'",
                  "curl --weird-flag https://example.com/x", "curl -d \"$B\" https://example.com/x"):
            self.allowed(c, LEVEL)

    def test_jira_rest_is_untouched_at_l0_and_no_level(self):
        c = f"curl -X POST {self.JIRA} -d '{{}}'"
        self.allowed(c)
        self.allowed(c, {"LOOPKIT_LEVEL": "L0", "LOOPKIT_SESSION": "x"})

    def test_linear_mutation_is_untouched_at_l0_and_no_level(self):
        c = "curl https://api.linear.app/graphql -d 'mutation { x }'"
        self.allowed(c)
        self.allowed(c, {"LOOPKIT_LEVEL": "L0", "LOOPKIT_SESSION": "x"})

    def test_hooks_json_runs_it_on_bash(self):
        with open(os.path.join(os.path.dirname(GUARD), "hooks.json"), encoding="utf-8") as f:
            pre = json.load(f)["hooks"]["PreToolUse"]
        cmds = [h["command"] for e in pre if e["matcher"] == "Bash" for h in e["hooks"]]
        self.assertIn('python3 "${CLAUDE_PLUGIN_ROOT}/hooks/shell_guard.py"', cmds)
        self.assertIn('python3 "${CLAUDE_PLUGIN_ROOT}/hooks/heavy_guard.py"', cmds)


if __name__ == "__main__":
    unittest.main()
