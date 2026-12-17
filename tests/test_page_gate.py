"""Tests for hooks/page_gate.py, driven as Claude Code drives it: a subprocess with the hook JSON on stdin.
Synthetic: a temp git repo holding a stub check-page.py (tests/fixtures/stub-check-page.py) whose exit code and output
the test sets through STUB_EXIT, STUB_OUT and STUB_SLEEP.

    python3 -W error::DeprecationWarning -m unittest tests/test_page_gate.py
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
GATE = os.path.join(HERE, "..", "hooks", "page_gate.py")
STUB = os.path.join(HERE, "fixtures", "stub-check-page.py")
HOME = tempfile.mkdtemp()
GITENV = {**{k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "LOOPKIT_", "TMUX", "ADE_", "ORCA_", "CLAUDE_PLUGIN_ROOT", "STUB_"))},
          "HOME": HOME, "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}
LEVEL = {"LOOPKIT_LEVEL": "L3", "LOOPKIT_SESSION": "x"}
STALE = 'page "g" is out of date: as of 2026-12-16 10:00, the progress file at 2026-12-16 11:00; rebuild it with page.py g.'
MERGED = "python3 skills/write-goal/scripts/progress.py g report merged 5 \"done\""


def tearDownModule():
    if os.path.dirname(HOME) == tempfile.gettempdir():
        shutil.rmtree(HOME, ignore_errors=True)


class Gate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = os.path.realpath(self.tmp.name)
        subprocess.run(["git", "init", "-q", "-b", "main", self.repo], check=True, capture_output=True, env=GITENV)
        self.install(".claude/skills/write-goal/scripts")

    def tearDown(self):
        self.tmp.cleanup()

    def install(self, where):
        d = os.path.join(self.repo, where)
        os.makedirs(d, exist_ok=True)
        shutil.copy(STUB, os.path.join(d, "check-page.py"))

    def run_hook(self, command, env=None):
        data = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": self.repo}
        p = subprocess.run([sys.executable, GATE], input=json.dumps(data), capture_output=True, text=True,
                           env={**GITENV, **(env or {})}, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        return (json.loads(p.stdout)["hookSpecificOutput"]["permissionDecisionReason"] if p.stdout else None), p.stderr

    def refused(self, command, env=None):
        reason, _ = self.run_hook(command, {**LEVEL, "STUB_EXIT": "1", "STUB_OUT": STALE, **(env or {})})
        assert reason is not None, f"allowed: {command}"  # not assertIsNotNone: this narrows the type for the callers
        return reason

    def allowed(self, command, env=None):
        reason, err = self.run_hook(command, {**LEVEL, "STUB_EXIT": "1", "STUB_OUT": STALE, **(env or {})})
        self.assertIsNone(reason, f"refused: {command}")
        return err

    def test_interpreter_flags_and_launchers_are_read_through(self):
        for cmd in ("python3 -B progress.py g report finish 5 x", "python3 -u progress.py g report finish 5 x",
                    "python3 -W error -X utf8 progress.py g report finish 5 x", "uv run progress.py g report finish 5 x",
                    "uv run python3 progress.py g report finish 5 x", "uv run --quiet python3 -B progress.py g report live 5 x",
                    "./progress.py g report signal x", "heavy w python3 progress.py g report merged 5 x",
                    "/usr/bin/python3.12 /a/progress.py g report finish 5 x"):
            self.refused(cmd)

    def test_uv_run_value_options_are_skipped(self):
        for opt in ("--with x", "--with=x", "--python 3.12", "-p 3.12", "--project /p", "--directory /d", "--env-file e",
                    "--extra e", "--group g", "--with x --python 3.12 --quiet", "--"):
            self.refused(f"uv run {opt} python3 progress.py g report finish 5 x")
            self.refused(f"uv run {opt} progress.py g report finish 5 x")
        self.allowed("uv run --with x python3 other.py g report finish 5 x")
        self.allowed("uv run --with progress.py python3 other.py g report finish 5 x")

    def test_a_report_hidden_in_eval_xargs_or_a_fed_shell_is_read(self):
        for cmd in (f"eval '{MERGED}'", f"dash -c '{MERGED}'", f"ksh -c '{MERGED}'", f"bash <<EOF\n{MERGED}\nEOF",
                    f"bash -s <<'EOF'\n{MERGED}\nEOF", f"echo '{MERGED}' | sh", "echo g | xargs -n1 python3 progress.py g report finish 5 x",
                    "xargs python3 progress.py g report live 5 x", "xargs -I{} uv run --with x progress.py g report signal x"):
            self.refused(cmd)

    def test_a_report_hidden_in_more_wrappers_is_read(self):
        for cmd in (f"sudo {MERGED}", f"sudo -u x -E {MERGED}", f"setsid {MERGED}", f"trap '{MERGED}' EXIT",
                    "find . -exec python3 progress.py g report finish 5 x \\;", "parallel python3 progress.py g report live 5 x ::: a",
                    f"watch -n 5 '{MERGED}'", f"su -c '{MERGED}'"):
            self.refused(cmd)

    def test_ark_must_pass_shapes_are_allowed(self):  # Ark L2's three shapes (synthetic paths)
        commit = ("git commit -m \"$(cat <<'EOF'\nfeat: add x\n\nBody with $HOME and `ticks`.\n\n"
                  "Co-Authored-By: Claude <noreply@anthropic.com>\nEOF\n)\"")
        pr = ("gh pr create --title \"feat: x\" --body \"$(cat <<'EOF'\n## Summary\n- a > b and c >> d in prose\n\n"
              "Risk: R1 because tests\nEOF\n)\"")
        heavy = "heavy ark-l3 timeout 20m make test-file F=packages/core/src/x.test.ts"
        for c in (commit, "cd /x && git add -A && " + commit, pr, "gh pr edit 104 --body-file /private/tmp/pr-body.md", heavy,
                  heavy + " 2>&1"):
            self.allowed(c)

    def test_deep_nesting_neither_crashes_nor_is_refused(self):
        self.allowed("eval " * 3000 + "echo x")
        self.allowed("xargs " * 80 + "echo x")
        self.refused("eval " * 40 + MERGED)  # within the limit it is read
        self.allowed("eval " * 80 + MERGED)  # past it the gate stops reading (and does not fail)

    def test_a_command_over_64_kb_or_with_101_heredoc_openers_is_refused_unread_in_under_50_ms(self):
        sys.dont_write_bytecode = True
        sys.path.insert(0, os.path.dirname(GATE))
        import page_gate
        real = page_gate.level
        page_gate.level = lambda cwd: {"level": "L3", "session": "x", "parent": ""}
        try:
            for big in ("echo a; " * 35000 + "cat <<'EOF'\nbody\nEOF\n", "while " * 11000, "bash<<<b " * 101):
                t = time.process_time()  # CPU time: a loaded machine must not fail it
                self.assertEqual(page_gate.judge(big, self.repo), "command too long for the guard to read: split it")
                took = time.process_time() - t
                self.assertLess(took, 0.05, f"judge took {took:.3f}s")
            page_gate.level = lambda cwd: {"level": "L1", "session": "x", "parent": ""}
            self.assertIsNone(page_gate.judge("while " * 11000, self.repo))  # the gate acts at L2 and L3 only
        finally:
            page_gate.level = real

    def test_unreadable_forms_are_not_refused_by_the_gate(self):
        for cmd in ('eval "$CMD"', "cat f | bash", "curl x | sh", "some | bash -s", "xargs sh -c \"$1\""):
            self.allowed(cmd)

    def test_the_level_is_read_only_when_a_report_is_there(self):
        sys.dont_write_bytecode = True
        sys.path.insert(0, os.path.dirname(GATE))
        import page_gate
        calls = []
        real = page_gate.level
        page_gate.level = lambda cwd: calls.append(cwd)  # no level: nothing more runs
        try:
            for c in ("echo hi", "git status", "ade send x 'python3 progress.py g report finish'", "python3 progress.py g note"):
                page_gate.judge(c, self.repo)
            self.assertEqual(calls, [], "the level was read for a command with no gated report")
            page_gate.judge(MERGED, self.repo)
            self.assertEqual(len(calls), 1)
        finally:
            page_gate.level = real

    def test_a_cd_the_reader_cannot_resolve_still_gates(self):
        for cd in ('cd "$(git rev-parse --show-toplevel)"', "cd $W", 'cd "$UNSET"'):
            self.refused(f"{cd} && {MERGED}")

    def test_more_interpreter_names(self):
        for py in ("python3.14t", "pypy3", "pypy", "python"):
            self.refused(f"{py} progress.py g report finish 5 x")

    def test_the_deadline_is_clamped_to_at_least_a_second(self):
        self.refused(MERGED, {"STUB_SLEEP": "0.5", "LOOPKIT_PAGE_GATE_SECONDS": "0.01"})
        self.refused(MERGED, {"LOOPKIT_PAGE_GATE_SECONDS": "nan"})

    def test_python_m_and_c_are_not_script_runs(self):
        self.allowed("python3 -m pytest progress.py g report finish 5 x")
        self.allowed("python3 -c 'print(1)' progress.py g report finish 5 x")
        self.allowed("python3 other.py progress.py g report finish 5 x")

    def test_check_page_gets_the_slug_the_date_and_the_repo_top(self):
        log = os.path.join(self.repo, "argv.log")
        sub = os.path.join(self.repo, "sub")
        os.makedirs(sub)
        env = {"STUB_ARGV": log}
        self.refused(f"cd sub && {MERGED}", env)
        self.refused("python3 progress.py g 2026-12-16 report finish 5 x", env)
        script = os.path.realpath(os.path.join(self.repo, ".claude", "skills", "write-goal", "scripts", "check-page.py"))
        with open(log) as f:
            self.assertEqual(f.read().splitlines(), [f"{script} {self.repo} g", f"{script} {self.repo} g 2026-12-16"])

    def test_lookup_order_top_then_dot_claude_then_plugin_root(self):
        log = os.path.join(self.repo, "order.log")
        root = tempfile.mkdtemp()
        for where in ("skills/write-goal/scripts", f"{root}/skills/write-goal/scripts"):
            d = os.path.join(self.repo, where) if not where.startswith("/") else where
            os.makedirs(d, exist_ok=True)
            shutil.copy(STUB, os.path.join(d, "check-page.py"))
        seen = []
        for gone in (None, "skills", ".claude"):
            if gone:
                shutil.rmtree(os.path.join(self.repo, gone))
            self.refused(MERGED, {"STUB_ARGV": log, "CLAUDE_PLUGIN_ROOT": root})
            with open(log) as f:
                seen.append(f.read().splitlines()[-1].split()[0])
        shutil.rmtree(root)
        os.remove(log)
        self.assertEqual(seen, [os.path.join(self.repo, "skills/write-goal/scripts/check-page.py"),
                                os.path.join(self.repo, ".claude/skills/write-goal/scripts/check-page.py"),
                                os.path.join(os.path.realpath(root), "skills/write-goal/scripts/check-page.py")])

    def test_empty_html_is_refused(self):
        self.assertIn("empty HTML", self.refused(MERGED, {"STUB_OUT": 'page "g" has an empty HTML.'}))

    def test_not_a_bash_call_is_untouched(self):
        data = {"tool_name": "Read", "tool_input": {"command": MERGED}, "cwd": self.repo}
        p = subprocess.run([sys.executable, GATE], input=json.dumps(data), capture_output=True, text=True,
                           env={**GITENV, **LEVEL, "STUB_EXIT": "1", "STUB_OUT": STALE})
        self.assertEqual((p.returncode, p.stdout), (0, ""))

    def test_timeout_kills_the_children_too(self):
        pidfile = os.path.join(self.repo, "child.pid")
        self.assertIn("did not finish", self.refused(MERGED, {"STUB_SLEEP": "60", "STUB_PIDFILE": pidfile,
                                                              "LOOPKIT_PAGE_GATE_SECONDS": "2"}))
        with open(pidfile) as f:
            pid = int(f.read())
        for _ in range(40):
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                return
            time.sleep(0.1)
        self.fail("check-page's child outlived the timeout")

    def test_one_deadline_for_the_whole_command(self):
        r = self.refused(f"{MERGED} && {MERGED}", {"STUB_SLEEP": "1", "STUB_EXIT": "0", "LOOPKIT_PAGE_GATE_SECONDS": "1.5"})
        self.assertIn("did not finish", r)  # the second run had 0.5 s left, not a fresh 1.5

    def test_failing_page_refuses_with_the_lines_and_the_fix(self):
        r = self.refused(MERGED)
        self.assertTrue(r.startswith("loopkit: the goal's page is stale or broken, so this report is not recorded yet:\n"))
        self.assertIn(STALE, r)
        self.assertTrue(r.endswith(', then report again. Do not publish: pages stay local.'))
        self.assertIn("rebuild it locally with ", r)
        for word in ("artifact", "republish"):
            self.assertNotIn(word, r)

    def test_a_repo_pinned_to_an_older_kit_is_allowed(self):  # no page.py, and no page file or no check-page.py at all
        cmd = "python3 progress.py g report finish 5 x"
        self.allowed(cmd, {"STUB_OUT": 'page "g" has no HTML at docs/pages/g.html'})
        shutil.rmtree(os.path.join(self.repo, ".claude"))
        self.assertIn("no check-page.py", self.allowed(cmd))

    def test_the_rebuild_line_names_the_plugins_page_py_when_the_repo_has_none(self):
        tail = ', then report again. Do not publish: pages stay local.'
        self.assertTrue(self.refused(MERGED).endswith(
            'rebuild it locally with python3 "$CLAUDE_PLUGIN_ROOT/skills/write-goal/scripts/page.py" g' + tail))
        for where in ("skills/write-goal/scripts", ".claude/skills/write-goal/scripts"):
            d = os.path.join(self.repo, where)
            os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, "page.py"), "w", encoding="utf-8") as f:
                f.write("# stub\n")
            self.assertTrue(self.refused(MERGED).endswith("rebuild it locally with page.py g" + tail), where)
            os.remove(os.path.join(d, "page.py"))

    def test_each_gated_kind_and_at_most_ten_lines(self):
        for kind in ("finish", "merged", "live", "signal"):
            self.refused(f"python3 progress.py g report {kind} 5 x")
        r = self.refused(MERGED, {"STUB_OUT": "\n".join(f"line{i}" for i in range(15))})
        self.assertIn("line9", r)
        self.assertNotIn("line10", r)

    def test_passing_page_allowed(self):
        self.allowed(MERGED, {"STUB_EXIT": "0", "STUB_OUT": "ok"})

    def test_other_kinds_and_other_commands_allowed(self):
        self.allowed('python3 progress.py g report blocker "stuck"')
        self.allowed('python3 progress.py g now "x"')
        self.allowed('ade send parent "report merged 5"')

    def test_no_level_and_low_levels_allowed(self):
        self.allowed(MERGED, {"LOOPKIT_LEVEL": "L1"})
        self.allowed(MERGED, {"LOOPKIT_LEVEL": "L0"})
        reason, _ = self.run_hook(MERGED, {"STUB_EXIT": "1", "STUB_OUT": STALE})
        self.assertIsNone(reason)

    def test_l2_is_gated(self):
        self.refused(MERGED, {"LOOPKIT_LEVEL": "L2"})

    def test_missing_page_fails_open(self):
        self.allowed(MERGED, {"STUB_OUT": 'page "g" has no HTML at docs/plans/2026-12-16-g-page.html.'})

    def test_no_check_page_fails_open(self):
        shutil.rmtree(os.path.join(self.repo, ".claude"))
        self.assertIn("no check-page.py", self.allowed(MERGED))

    def test_check_page_found_in_plugin_root(self):
        shutil.rmtree(os.path.join(self.repo, ".claude"))
        with tempfile.TemporaryDirectory() as root:
            d =os.path.join(root, "skills", "write-goal", "scripts")
            os.makedirs(d)
            shutil.copy(STUB, os.path.join(d, "check-page.py"))
            self.refused(MERGED, {"CLAUDE_PLUGIN_ROOT": root})

    def test_timeout_is_refused(self):
        r = self.refused(MERGED, {"STUB_SLEEP": "60", "STUB_EXIT": "0", "LOOPKIT_PAGE_GATE_SECONDS": "1"})
        self.assertIn("did not finish", r)
        self.assertIn("Fix check-page.py or the page, then report again", r)

    def test_odd_exit_is_refused(self):
        r = self.refused(MERGED, {"STUB_EXIT": "2", "STUB_OUT": "ok"})
        self.assertIn("exited 2", r)
        self.assertIn("Fix check-page.py or the page, then report again", r)

    def test_a_crash_is_refused_not_read_as_a_verdict(self):  # a traceback: exit 1, nothing on stdout
        r = self.refused(MERGED, {"STUB_RAISE": "1", "STUB_OUT": ""})
        self.assertIn("exited 1 with no verdict", r)
        self.assertIn("RuntimeError: stub crash", r)
        self.assertNotIn("stale or broken", r)
        self.refused(MERGED, {"STUB_EXIT": "1", "STUB_OUT": ""})  # exit 1 with an empty stdout is no verdict either

    def test_an_internal_error_refuses_a_possible_report_at_l2_l3_and_is_open_elsewhere(self):
        sys.dont_write_bytecode = True
        sys.path.insert(0, os.path.dirname(GATE))
        import io
        import page_gate

        def boom(cmd, cwd):
            raise RuntimeError("boom")

        def main_out(command, lv):
            data = json.dumps({"tool_name": "Bash", "tool_input": {"command": command}, "cwd": self.repo})
            real = (page_gate.judge, sys.stdin, sys.stdout, sys.stderr, dict(os.environ))
            page_gate.judge, sys.stdin, sys.stdout, sys.stderr = boom, io.StringIO(data), io.StringIO(), io.StringIO()
            os.environ.clear()  # the session's own level must not leak in
            os.environ.update({**GITENV, **({"LOOPKIT_LEVEL": lv, "LOOPKIT_SESSION": "x"} if lv else {})})
            try:
                page_gate.main()
                return sys.stdout.getvalue(), sys.stderr.getvalue()
            finally:
                page_gate.judge, sys.stdin, sys.stdout, sys.stderr = real[:4]
                os.environ.clear()
                os.environ.update(real[4])

        for lv, denied in (("L3", True), ("L2", True), ("L1", False), ("", False)):
            out, err = main_out(MERGED, lv)
            self.assertEqual(bool(out), denied, (lv, out, err))
            if denied:
                self.assertIn("RuntimeError", json.loads(out)["hookSpecificOutput"]["permissionDecisionReason"])
            else:
                self.assertIn("allowing", err)
        for cmd in ("git status", "python3 progress.py g note", "echo report", "echo progress.py"):  # not a possible report
            out, err = main_out(cmd, "L3")
            self.assertEqual(out, "", cmd)
            self.assertIn("allowing", err)
        out, err = main_out(None, "L3")  # a non-string command
        self.assertEqual(out, "")

    def test_no_page_yet_says_so_on_stderr(self):
        err = self.allowed(MERGED, {"STUB_OUT": 'page "g" has no HTML at docs/pages/g.html'})
        self.assertIn("page_gate: no page yet for g; allowing", err)

    def test_wrapped_forms_refused(self):
        self.refused(f"bash -c '{MERGED}'")
        self.refused(f"cd {self.repo} && {MERGED}")
        self.refused(f"env X=1 {MERGED}")
        self.refused("python3 /a/b/progress.py g 2026-12-16 report finish 5 x")

    def test_quoted_mention_is_data(self):
        self.allowed('git commit -m "run progress.py g report merged 5 later"')

    def test_not_a_hook_call_and_bad_input_allowed(self):
        p = subprocess.run([sys.executable, GATE], input="not json", capture_output=True, text=True, env=GITENV)
        self.assertEqual((p.returncode, p.stdout), (0, ""))


if __name__ == "__main__":
    unittest.main()
