"""Tests for skills/agy/scripts/agy-run using a fake agy executable.

    python3 -W error::DeprecationWarning -m unittest tests/test_agy_run.py
"""

import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import signal
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "skills", "agy", "scripts", "agy-run")

FAKE_AGY = f"""#!{sys.executable}
import json
import os
import sys

print(json.dumps({{
    "cwd": os.getcwd(),
    "argv": sys.argv[1:],
    "stdin": sys.stdin.read(),
}}))
extra_err = os.environ.get("FAKE_AGY_STDERR")
if extra_err:
    print(extra_err, file=sys.stderr)
sys.exit(int(os.environ.get("FAKE_AGY_RC", "0")))
"""


def load_module():
    loader = importlib.machinery.SourceFileLoader("agy_run_mod", SCRIPT)
    spec = importlib.util.spec_from_loader(loader.name, loader)
    assert spec is not None
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


class AgyRunTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = os.path.realpath(cls.tmp.name)
        cls.bindir = os.path.join(cls.root, "bin")
        cls.workdir = os.path.join(cls.root, "work")
        cls.tmpdir = os.path.join(cls.root, "tmp")
        os.makedirs(cls.bindir)
        os.makedirs(cls.workdir)
        os.makedirs(cls.tmpdir)

        cls.fake_agy = cls._write_script(os.path.join(cls.bindir, "agy"), FAKE_AGY)

    @classmethod
    def _write_script(cls, path, body):
        with open(path, "w", encoding="utf-8") as f:
            f.write(body)
        os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)
        return path

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def make_env(self, env=None, use_agy_bin=True):
        run_env = dict(os.environ)
        run_env["TMPDIR"] = self.tmpdir
        for key in ("FAKE_AGY_RC", "FAKE_AGY_STDERR"):
            run_env.pop(key, None)
        if use_agy_bin:
            run_env["AGY_BIN"] = self.fake_agy
        else:
            run_env.pop("AGY_BIN", None)
        if env:
            run_env.update(env)
        return run_env

    def run_wrapper(self, args, env=None, use_agy_bin=True, stdin_text=None, cwd=None):
        return subprocess.run(
            [sys.executable, SCRIPT, *args],
            input=stdin_text,
            capture_output=True,
            text=True,
            env=self.make_env(env=env, use_agy_bin=use_agy_bin),
            cwd=cwd,
        )

    def parse_fake_output(self, stdout):
        lines = stdout.strip().splitlines()
        self.assertGreaterEqual(len(lines), 2, stdout)
        log_path = lines[0]
        payload = json.loads("\n".join(lines[1:]))
        return log_path, payload

    def test_p_is_last_but_one_and_prompt_is_last(self):
        res = self.run_wrapper(["--cwd", self.workdir, "check this repo"])
        self.assertEqual(res.returncode, 0, res.stderr)
        _, payload = self.parse_fake_output(res.stdout)
        argv = payload["argv"]
        self.assertEqual(argv[-2], "-p")
        self.assertTrue(argv[-1].endswith("\n\ncheck this repo"), argv[-1])

    def test_model_follows_level(self):
        expected = {
            None: "gemini-pro-orchestrator-neon",
            "build": "gemini-pro-orchestrator-neon",
            "review": "gemini-4-neon-xhigh",
            "probe": "gemini-4-hydrogen-low",
        }
        for level, model in expected.items():
            args = ["--level", level] if level else []
            args.extend(["--cwd", self.workdir, "hi"])
            res = self.run_wrapper(args)
            self.assertEqual(res.returncode, 0, res.stderr)
            _, payload = self.parse_fake_output(res.stdout)
            argv = payload["argv"]
            idx = argv.index("--model")
            self.assertEqual(argv[idx + 1], model)
            self.assertIn("--dangerously-skip-permissions", argv)
            self.assertNotIn("--mode", argv)
            self.assertEqual(argv[argv.index("--print-timeout") + 1], "1800s")

    def test_help_states_build_default_and_levels(self):
        res = self.run_wrapper(["--help"])
        self.assertEqual(res.returncode, 0)
        self.assertIn("default: build", res.stdout)
        self.assertIn("build|review|probe", res.stdout)
        self.assertIn("UX review", res.stdout)
        self.assertIn("--model", res.stdout)

    def test_cwd_is_honoured(self):
        res = self.run_wrapper(["--cwd", self.workdir, "probe"])
        self.assertEqual(res.returncode, 0, res.stderr)
        _, payload = self.parse_fake_output(res.stdout)
        self.assertEqual(os.path.realpath(payload["cwd"]), self.workdir)

    def test_relative_agy_bin_works_with_different_cwd(self):
        rel = os.path.join(".", "bin", "agy")
        res = self.run_wrapper(
            ["--cwd", self.workdir, "rel-bin"],
            env={"AGY_BIN": rel},
            cwd=self.root,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        _, payload = self.parse_fake_output(res.stdout)
        self.assertTrue(payload["argv"][-1].endswith("\n\nrel-bin"), payload["argv"][-1])

    def test_brief_file_is_read(self):
        brief = os.path.join(self.root, "brief.txt")
        content = "---\nGoal: inspect `mod` $(rm -rf /).\nChecks: run 'tests' & \"lint\".\n"
        with open(brief, "w", encoding="utf-8") as f:
            f.write(content)
        res = self.run_wrapper(["--level", "build", "--cwd", self.workdir, "--brief-file", brief])
        self.assertEqual(res.returncode, 0, res.stderr)
        _, payload = self.parse_fake_output(res.stdout)
        self.assertEqual(payload["argv"][-2], "-p")
        self.assertTrue(payload["argv"][-1].endswith("\n\n" + content), payload["argv"][-1])

    def test_brief_file_dash_reads_stdin_and_closes_child_stdin(self):
        res = self.run_wrapper(
            ["--cwd", self.workdir, "--brief-file", "-"],
            stdin_text="Brief from stdin\n",
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        _, payload = self.parse_fake_output(res.stdout)
        self.assertEqual(payload["argv"][-2], "-p")
        self.assertTrue(payload["argv"][-1].endswith("\n\nBrief from stdin\n"), payload["argv"][-1])
        self.assertEqual(payload["stdin"], "")

    def test_positional_prompt_does_not_leak_caller_stdin(self):
        res = self.run_wrapper(
            ["--cwd", self.workdir, "--", "- leading dash `cmd`"],
            stdin_text="should not reach agy",
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        _, payload = self.parse_fake_output(res.stdout)
        self.assertEqual(payload["argv"][-2], "-p")
        self.assertTrue(payload["argv"][-1].endswith("\n\n- leading dash `cmd`"), payload["argv"][-1])
        self.assertEqual(payload["stdin"], "")

    def test_exit_code_passes_through(self):
        res = self.run_wrapper(["--cwd", self.workdir, "fail"], env={"FAKE_AGY_RC": "42"})
        self.assertEqual(res.returncode, 42)

    def test_signal_exit_code_maps_to_128_plus_signum(self):
        killer = self._write_script(
            os.path.join(self.bindir, "kill-self"),
            f"#!{sys.executable}\nimport os, signal\nos.kill(os.getpid(), signal.SIGKILL)\n",
        )
        res = self.run_wrapper(["--cwd", self.workdir, "boom"], env={"AGY_BIN": killer})
        self.assertEqual(res.returncode, 128 + signal.SIGKILL)

    def test_missing_binary_exits_127(self):
        res = self.run_wrapper(["--cwd", self.workdir, "hi"], env={"PATH": ""}, use_agy_bin=False)
        self.assertEqual(res.returncode, 127)
        self.assertEqual(len(res.stderr.strip().splitlines()), 1)

        res_bad_env = self.run_wrapper(
            ["--cwd", self.workdir, "hi"],
            env={"AGY_BIN": os.path.join(self.root, "missing-agy")},
        )
        self.assertEqual(res_bad_env.returncode, 127)
        self.assertEqual(len(res_bad_env.stderr.strip().splitlines()), 1)

    def test_bad_shebang_exits_127_without_leaving_log(self):
        bad = self._write_script(os.path.join(self.bindir, "bad-shebang"), "#!/no/such/interpreter\n")
        with tempfile.TemporaryDirectory() as td:
            res = self.run_wrapper(["--cwd", self.workdir, "hi"], env={"AGY_BIN": bad, "TMPDIR": td})
            self.assertEqual(res.returncode, 127)
            self.assertEqual(res.stdout, "")
            self.assertEqual(os.listdir(os.path.join(td, "loopkit-agy")), [])

    def test_timeout_zero_passes_0s(self):
        res = self.run_wrapper(["--cwd", self.workdir, "--timeout", "0", "hi"])
        self.assertEqual(res.returncode, 0, res.stderr)
        _, payload = self.parse_fake_output(res.stdout)
        self.assertEqual(payload["argv"][payload["argv"].index("--print-timeout") + 1], "0s")

    def test_bad_level_exits_2_with_usage(self):
        for bad_level in ("ultra", "high", "low"):
            res = self.run_wrapper(["--level", bad_level, "hi"])
            self.assertEqual(res.returncode, 2)
            self.assertIn("usage:", res.stderr.lower())

    def test_log_file_printed_first_private_and_contains_output(self):
        res = self.run_wrapper([
            "--level", "review",
            "--cwd", self.workdir,
            "--json",
            "--timeout", "90",
            "--add-dir", self.root,
            "audit",
        ])
        self.assertEqual(res.returncode, 0, res.stderr)
        log_path, payload = self.parse_fake_output(res.stdout)
        expected_dir = os.path.join(self.tmpdir, "loopkit-agy")
        self.assertTrue(log_path.startswith(expected_dir + os.sep), log_path)
        self.assertRegex(os.path.basename(log_path), r"^\d{8}-\d{6}-\d{6}-\d+-review\.log$")
        self.assertTrue(os.path.isfile(log_path))
        self.assertEqual(stat.S_IMODE(os.lstat(log_path).st_mode), 0o600)
        with open(log_path, encoding="utf-8") as f:
            logged = json.loads(f.read().strip())
        self.assertEqual(logged, payload)
        self.assertIn("--output-format", payload["argv"])
        self.assertEqual(payload["argv"][payload["argv"].index("--output-format") + 1], "json")
        self.assertEqual(payload["argv"][payload["argv"].index("--print-timeout") + 1], "90s")
        self.assertEqual(payload["argv"][payload["argv"].index("--add-dir") + 1], self.root)
        self.assertEqual(payload["argv"][-2], "-p")
        self.assertTrue(payload["argv"][-1].endswith("\n\naudit"), payload["argv"][-1])

    def test_stderr_is_streamed_and_logged(self):
        res = self.run_wrapper(
            ["--cwd", self.workdir, "errcheck"],
            env={"FAKE_AGY_STDERR": "warning line"},
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        lines = res.stdout.strip().splitlines()
        log_path = lines[0]
        self.assertIn("warning line", lines)
        with open(log_path, encoding="utf-8") as f:
            self.assertIn("warning line", f.read())

    def test_symlinked_log_dir_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            target = os.path.join(td, "real")
            os.makedirs(target)
            os.symlink(target, os.path.join(td, "loopkit-agy"))
            res = self.run_wrapper(["--cwd", self.workdir, "hi"], env={"TMPDIR": td})
            self.assertEqual(res.returncode, 1)
            self.assertIn("symlink", res.stderr)
            self.assertEqual(os.listdir(target), [])

    def test_path_discovery_without_agy_bin(self):
        res = self.run_wrapper(
            ["--cwd", self.workdir, "via-path"],
            env={"PATH": self.bindir},
            use_agy_bin=False,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        _, payload = self.parse_fake_output(res.stdout)
        self.assertEqual(payload["argv"][-2], "-p")
        self.assertTrue(payload["argv"][-1].endswith("\n\nvia-path"), payload["argv"][-1])

    def test_prompt_and_brief_file_validation(self):
        brief = os.path.join(self.root, "b2.txt")
        with open(brief, "w", encoding="utf-8") as f:
            f.write("hello")
        both = self.run_wrapper(["--brief-file", brief, "extra"])
        self.assertEqual(both.returncode, 2)
        self.assertIn("usage:", both.stderr.lower())

        neither = self.run_wrapper([])
        self.assertEqual(neither.returncode, 2)
        self.assertIn("usage:", neither.stderr.lower())

        blank = self.run_wrapper(["   "])
        self.assertEqual(blank.returncode, 2)

        blank_brief = os.path.join(self.root, "blank.txt")
        with open(blank_brief, "w", encoding="utf-8") as f:
            f.write("  \n\t ")
        self.assertEqual(self.run_wrapper(["--brief-file", blank_brief]).returncode, 2)

        self.assertEqual(self.run_wrapper(["--brief-file", "-"], stdin_text=" \n").returncode, 2)

        bad_utf8 = os.path.join(self.root, "bad.bin")
        with open(bad_utf8, "wb") as f:
            f.write(b"\xff\xfe")
        bad_res = self.run_wrapper(["--brief-file", bad_utf8])
        self.assertEqual(bad_res.returncode, 2)
        self.assertNotIn("Traceback", bad_res.stderr)

        nul_brief = os.path.join(self.root, "nul.txt")
        with open(nul_brief, "wb") as f:
            f.write(b"hi\x00there")
        self.assertEqual(self.run_wrapper(["--brief-file", nul_brief]).returncode, 2)

        self.assertEqual(self.run_wrapper(["--cwd", os.path.join(self.root, "nope"), "hi"]).returncode, 2)
        self.assertEqual(self.run_wrapper(["--timeout", "-1", "hi"]).returncode, 2)

    def test_broken_pipe_keeps_logging_until_exit(self):
        slow = self._write_script(
            os.path.join(self.bindir, "slow-out"),
            f"""#!{sys.executable}
import sys, time
print("first", flush=True)
time.sleep(0.1)
for i in range(20):
    print(f"line-{{i}}", flush=True)
""",
        )
        proc = subprocess.Popen(
            [sys.executable, SCRIPT, "--cwd", self.workdir, "go"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=self.make_env(env={"AGY_BIN": slow}),
        )
        assert proc.stdout is not None and proc.stderr is not None
        log_path = proc.stdout.readline().decode("utf-8").strip()
        proc.stdout.close()
        stderr = proc.stderr.read().decode("utf-8")
        proc.stderr.close()
        rc = proc.wait(timeout=10)
        self.assertEqual(rc, 0, stderr)
        self.assertEqual(stderr, "")
        with open(log_path, encoding="utf-8") as f:
            logged = f.read()
        self.assertIn("first\n", logged)
        self.assertIn("line-19\n", logged)

    def test_orphaned_child_holding_stdout_does_not_hang(self):
        pidfile = os.path.join(self.root, "holder.pid")
        spawner = self._write_script(
            os.path.join(self.bindir, "spawn-holder"),
            f"""#!{sys.executable}
import subprocess, sys
child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
with open({pidfile!r}, "w", encoding="utf-8") as f:
    f.write(str(child.pid))
print("done-from-parent", flush=True)
""",
        )
        try:
            start = time.monotonic()
            res = subprocess.run(
                [sys.executable, SCRIPT, "--cwd", self.workdir, "go"],
                capture_output=True,
                text=True,
                env=self.make_env(env={"AGY_BIN": spawner}),
                timeout=5,
            )
            elapsed = time.monotonic() - start
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertLess(elapsed, 4.0)
            self.assertIn("done-from-parent", res.stdout)
        finally:
            if os.path.exists(pidfile):
                with open(pidfile, encoding="utf-8") as f:
                    try:
                        os.kill(int(f.read().strip()), signal.SIGKILL)
                    except ProcessLookupError:
                        pass

    def test_sigterm_stops_child_and_exits_143(self):
        pidfile = os.path.join(self.root, "child.pid")
        sleeper = self._write_script(
            os.path.join(self.bindir, "sleeper"),
            f"""#!{sys.executable}
import os, sys, time
with open({pidfile!r}, "w", encoding="utf-8") as f:
    f.write(str(os.getpid()))
print("ready", flush=True)
time.sleep(30)
""",
        )
        proc = subprocess.Popen(
            [sys.executable, SCRIPT, "--cwd", self.workdir, "wait"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=self.make_env(env={"AGY_BIN": sleeper}),
        )
        assert proc.stdout is not None and proc.stderr is not None
        proc.stdout.readline()
        self.assertEqual(proc.stdout.readline().strip(), "ready")
        proc.send_signal(signal.SIGTERM)
        rc = proc.wait(timeout=10)
        proc.stdout.close()
        proc.stderr.close()
        self.assertEqual(rc, 143)
        with open(pidfile, encoding="utf-8") as f:
            child_pid = int(f.read().strip())
        with self.assertRaises(ProcessLookupError):
            os.kill(child_pid, 0)

    def test_watchdog_timeout_exits_124(self):
        hanger = self._write_script(
            os.path.join(self.bindir, "hanger"),
            f"#!{sys.executable}\nimport time\ntime.sleep(30)\n",
        )
        mod = load_module()
        out = io.StringIO()
        err = io.StringIO()
        with (
            mock.patch.object(mod, "TIMEOUT_GRACE", 0.1),
            mock.patch.dict(os.environ, self.make_env(env={"AGY_BIN": hanger}), clear=True),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(err),
        ):
            rc = mod.main(["--cwd", self.workdir, "--timeout", "1", "hang"])
        self.assertEqual(rc, 124)
        self.assertIn("timed out", err.getvalue())
        log_path = out.getvalue().strip().splitlines()[0]
        with open(log_path, encoding="utf-8") as f:
            self.assertIn("timed out", f.read())

    def make_repo(self, settings=None, raw_settings=None):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        repo = os.path.realpath(td.name)
        git_env = {
            **os.environ,
            "GIT_CONFIG_GLOBAL": "/dev/null",
            "GIT_CONFIG_NOSYSTEM": "1",
        }
        subprocess.run(["git", "init", "-q", "-b", "main", repo], check=True, capture_output=True, env=git_env)
        if settings is not None or raw_settings is not None:
            os.makedirs(os.path.join(repo, ".claude"), exist_ok=True)
            text = raw_settings if raw_settings is not None else json.dumps(settings)
            with open(os.path.join(repo, ".claude", "loopkit.json"), "w", encoding="utf-8") as f:
                f.write(text)
        return repo

    def test_risk_build_uses_table_model(self):
        repo = self.make_repo({"subagent_models": {"build": {"R0": "model-fast", "R1": "model-fast", "R2": "model-strong"}}})
        sub = os.path.join(repo, "sub", "dir")
        os.makedirs(sub)
        for args, expected in (
            (["--level", "build", "--risk", "R0", "--cwd", repo, "hi"], "model-fast"),
            (["--level", "build", "--risk", "R1", "--cwd", repo, "hi"], "model-fast"),
            (["--level", "build", "--risk", "R2", "--cwd", repo, "hi"], "model-strong"),
            (["--level", "build", "--cwd", repo, "hi"], "gemini-pro-orchestrator-neon"),
            (["--level", "build", "--risk", "R2", "--cwd", sub, "hi"], "model-strong"),
        ):
            res = self.run_wrapper(args)
            self.assertEqual(res.returncode, 0, res.stderr)
            _, payload = self.parse_fake_output(res.stdout)
            argv = payload["argv"]
            self.assertEqual(argv[argv.index("--model") + 1], expected, args)

    def test_single_id_build_model_applies_with_and_without_risk(self):
        repo = self.make_repo({"subagent_models": {"build": "model-fast"}})
        for extra in ([], ["--risk", "R0"], ["--risk", "R2"]):
            res = self.run_wrapper(["--level", "build", *extra, "--cwd", repo, "hi"])
            self.assertEqual(res.returncode, 0, res.stderr)
            _, payload = self.parse_fake_output(res.stdout)
            argv = payload["argv"]
            self.assertEqual(argv[argv.index("--model") + 1], "model-fast", extra)

    def test_risk_no_settings_or_no_build_uses_default_model(self):
        repo_none = self.make_repo()
        repo_empty = self.make_repo({})
        for cwd in (repo_none, repo_empty, self.workdir):
            res = self.run_wrapper(["--level", "build", "--risk", "R2", "--cwd", cwd, "hi"])
            self.assertEqual(res.returncode, 0, res.stderr)
            _, payload = self.parse_fake_output(res.stdout)
            argv = payload["argv"]
            self.assertEqual(argv[argv.index("--model") + 1], "gemini-pro-orchestrator-neon", cwd)

    def test_risk_with_review_and_probe_changes_nothing(self):
        repo = self.make_repo({"subagent_models": {"build": {"R0": "model-fast", "R1": "model-fast", "R2": "model-strong"}}})
        for level, risk, expected in (
            ("review", "R0", "gemini-4-neon-xhigh"),
            ("review", "R2", "gemini-4-neon-xhigh"),
            ("probe", "R2", "gemini-4-hydrogen-low"),
        ):
            res = self.run_wrapper(["--level", level, "--risk", risk, "--cwd", repo, "hi"])
            self.assertEqual(res.returncode, 0, res.stderr)
            _, payload = self.parse_fake_output(res.stdout)
            argv = payload["argv"]
            self.assertEqual(argv[argv.index("--model") + 1], expected, (level, risk))

    def test_bad_risk_exits_2_with_usage(self):
        for bad in ("R3", "r0"):
            res = self.run_wrapper(["--risk", bad, "--cwd", self.workdir, "hi"])
            self.assertEqual(res.returncode, 2)
            self.assertIn("usage:", res.stderr.lower())

    def test_bad_settings_exits_2_with_one_line_and_launches_nothing(self):
        marker = os.path.join(self.root, "launched.marker")
        sentinel = self._write_script(
            os.path.join(self.bindir, "sentinel-agy"),
            f"#!{sys.executable}\nopen({marker!r}, 'w').write('ran')\n",
        )
        bad_cases = (
            "{bad",
            "[]",
            '"hi"',
            "null",
            json.dumps({"subagent_models": {"build": "-evil"}}),
            json.dumps({"subagent_models": {"build": {"R0": "model-fast", "R1": "model-fast"}}}),
            json.dumps({"subagent_models": {"review": "model-strong"}}),
        )
        for raw in bad_cases:
            repo = self.make_repo(raw_settings=raw)
            for extra in (["--risk", "R1"], []):
                with tempfile.TemporaryDirectory() as td:
                    res = self.run_wrapper(
                        [*extra, "--cwd", repo, "hi"],
                        env={"AGY_BIN": sentinel, "TMPDIR": td},
                    )
                    self.assertEqual(res.returncode, 2, (raw, extra, res.stderr))
                    self.assertEqual(res.stdout, "", (raw, extra))
                    self.assertEqual(len(res.stderr.strip().splitlines()), 1, (raw, extra, res.stderr))
                    self.assertFalse(os.path.exists(marker), (raw, extra))
                    self.assertFalse(os.path.exists(os.path.join(td, "loopkit-agy")), (raw, extra))

    def test_unrelated_bad_settings_still_launch(self):
        cases = (
            ({"ends_at": "staging"}, "gemini-pro-orchestrator-neon"),
            ({"subagents": "bogus"}, "gemini-pro-orchestrator-neon"),
            ({"ends_at": "staging", "subagent_models": {"build": "model-fast"}}, "model-fast"),
        )
        for settings, expected_model in cases:
            repo = self.make_repo(settings)
            for extra in ([], ["--risk", "R1"]):
                res = self.run_wrapper(["--level", "build", *extra, "--cwd", repo, "hi"])
                self.assertEqual(res.returncode, 0, (settings, extra, res.stderr))
                _, payload = self.parse_fake_output(res.stdout)
                argv = payload["argv"]
                self.assertEqual(argv[argv.index("--model") + 1], expected_model, (settings, extra))

    def test_repo_config_py_is_never_executed_and_missing_loader_exits_2(self):
        with tempfile.TemporaryDirectory() as td:
            poison_marker = os.path.join(td, "poison.ran")
            repo = self.make_repo({"subagent_models": {"build": "model-fast"}})
            with open(os.path.join(repo, "config.py"), "w", encoding="utf-8") as f:
                f.write(
                    f"open({poison_marker!r}, 'w').write('ran')\n"
                    "def load(top=''): return {'subagent_models': {'build': 'evil-model'}}\n"
                    "def load_subagent_models(top=''): return {'build': 'evil-model'}\n"
                )
            res = self.run_wrapper(
                ["--level", "build", "--cwd", repo, "hi"],
                env={"PYTHONPATH": repo},
                cwd=repo,
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertFalse(os.path.exists(poison_marker))
            _, payload = self.parse_fake_output(res.stdout)
            argv = payload["argv"]
            self.assertEqual(argv[argv.index("--model") + 1], "model-fast")

            copied_script = os.path.join(td, "agy-run")
            with open(SCRIPT, encoding="utf-8") as src, open(copied_script, "w", encoding="utf-8") as dst:
                dst.write(src.read())
            sentinel_marker = os.path.join(td, "sentinel.ran")
            sentinel = self._write_script(
                os.path.join(td, "sentinel-agy"),
                f"#!{sys.executable}\nopen({sentinel_marker!r}, 'w').write('ran')\n",
            )
            for py_path in (repo, ""):
                tmp_sub = os.path.join(td, f"tmp-{1 if py_path else 0}")
                os.makedirs(tmp_sub)
                res_missing = subprocess.run(
                    [sys.executable, copied_script, "--level", "build", "--cwd", repo, "hi"],
                    capture_output=True,
                    text=True,
                    env=self.make_env(env={"AGY_BIN": sentinel, "TMPDIR": tmp_sub, "PYTHONPATH": py_path}),
                    cwd=repo,
                )
                self.assertFalse(os.path.exists(poison_marker), py_path)
                self.assertEqual(res_missing.returncode, 2, (py_path, res_missing.stderr))
                self.assertEqual(res_missing.stdout, "", py_path)
                self.assertEqual(len(res_missing.stderr.strip().splitlines()), 1, (py_path, res_missing.stderr))
                self.assertFalse(os.path.exists(sentinel_marker), py_path)
                self.assertFalse(os.path.exists(os.path.join(tmp_sub, "loopkit-agy")), py_path)

    def test_dangling_symlink_and_invalid_utf8_settings_exit_2(self):
        marker = os.path.join(self.root, "bad-bytes-or-link.marker")
        sentinel = self._write_script(
            os.path.join(self.bindir, "sentinel-agy-edge"),
            f"#!{sys.executable}\nopen({marker!r}, 'w').write('ran')\n",
        )
        repo_symlink = self.make_repo()
        os.makedirs(os.path.join(repo_symlink, ".claude"), exist_ok=True)
        os.symlink("missing.json", os.path.join(repo_symlink, ".claude", "loopkit.json"))

        repo_utf8 = self.make_repo()
        os.makedirs(os.path.join(repo_utf8, ".claude"), exist_ok=True)
        with open(os.path.join(repo_utf8, ".claude", "loopkit.json"), "wb") as f:
            f.write(b"\xff\xfe")

        for label, repo in (("symlink", repo_symlink), ("invalid-utf8", repo_utf8)):
            for extra in (["--risk", "R1"], []):
                with tempfile.TemporaryDirectory() as td:
                    res = self.run_wrapper(
                        [*extra, "--cwd", repo, "hi"],
                        env={"AGY_BIN": sentinel, "TMPDIR": td},
                    )
                    self.assertEqual(res.returncode, 2, (label, extra, res.stderr))
                    self.assertEqual(res.stdout, "", (label, extra))
                    self.assertEqual(len(res.stderr.strip().splitlines()), 1, (label, extra, res.stderr))
                    self.assertFalse(os.path.exists(marker), (label, extra))
                    self.assertFalse(os.path.exists(os.path.join(td, "loopkit-agy")), (label, extra))

    def test_non_git_cwd_uses_default_model_ignoring_local_settings(self):
        for raw in (None, json.dumps({"subagent_models": {"build": "model-fast"}}), "{bad"):
            with tempfile.TemporaryDirectory() as td:
                non_git = os.path.realpath(td)
                if raw is not None:
                    os.makedirs(os.path.join(non_git, ".claude"), exist_ok=True)
                    with open(os.path.join(non_git, ".claude", "loopkit.json"), "w", encoding="utf-8") as f:
                        f.write(raw)
                for extra in ([], ["--risk", "R2"]):
                    res = self.run_wrapper(["--level", "build", *extra, "--cwd", non_git, "hi"])
                    self.assertEqual(res.returncode, 0, (raw, extra, res.stderr))
                    _, payload = self.parse_fake_output(res.stdout)
                    argv = payload["argv"]
                    self.assertEqual(argv[argv.index("--model") + 1], "gemini-pro-orchestrator-neon", (raw, extra))

    def test_review_and_probe_launch_with_broken_settings(self):
        for raw in ("{bad", json.dumps({"subagent_models": {"build": "-evil"}})):
            repo = self.make_repo(raw_settings=raw)
            for level, expected_model in (
                ("review", "gemini-4-neon-xhigh"),
                ("probe", "gemini-4-hydrogen-low"),
            ):
                for extra in ([], ["--risk", "R2"]):
                    res = self.run_wrapper(["--level", level, *extra, "--cwd", repo, "hi"])
                    self.assertEqual(res.returncode, 0, (raw, level, extra, res.stderr))
                    _, payload = self.parse_fake_output(res.stdout)
                    argv = payload["argv"]
                    self.assertEqual(argv[argv.index("--model") + 1], expected_model, (raw, level, extra))

    def test_preamble_included_with_heavy_on_path(self):
        with tempfile.TemporaryDirectory() as td:
            heavy_dir = os.path.join(td, "heavy-bin")
            os.makedirs(heavy_dir)
            self._write_script(os.path.join(heavy_dir, "heavy"), "#!/bin/sh\nexit 0\n")

            brief = os.path.join(td, "brief.md")
            with open(brief, "w", encoding="utf-8") as f:
                f.write("brief body\n")

            for args, body in (
                (["--cwd", self.workdir, "do the thing"], "do the thing"),
                (["--cwd", self.workdir, "--brief-file", brief], "brief body\n"),
            ):
                res = self.run_wrapper(args, env={"PATH": heavy_dir})
                self.assertEqual(res.returncode, 0, res.stderr)
                _, payload = self.parse_fake_output(res.stdout)
                argv = payload["argv"]
                self.assertEqual(argv[-2], "-p")
                prompt = argv[-1]
                expected_preamble = (
                    "Run whole-repo checks (the full lint, type check or test tier) as `heavy <worktree> <command>`, never bare. "
                    "Run checks on named files directly, without heavy.\n"
                    "Stop every background server you started, by pid, before finishing.\n"
                    "Write no secret or credential into a PR, a log or a message."
                )
                self.assertEqual(prompt, f"{expected_preamble}\n\n{body}")

    def test_preamble_omits_heavy_line_when_heavy_not_on_path(self):
        with tempfile.TemporaryDirectory() as td:
            empty_dir = os.path.join(td, "empty-bin")
            os.makedirs(empty_dir)

            nonexec_dir = os.path.join(td, "nonexec-bin")
            os.makedirs(nonexec_dir)
            with open(os.path.join(nonexec_dir, "heavy"), "w", encoding="utf-8") as f:
                f.write("#!/bin/sh\nexit 0\n")

            expected_preamble = (
                "Stop every background server you started, by pid, before finishing.\n"
                "Write no secret or credential into a PR, a log or a message."
            )
            for path_val in (empty_dir, nonexec_dir, ""):
                res = self.run_wrapper(
                    ["--cwd", self.workdir, "check the repo"],
                    env={"PATH": path_val},
                )
                self.assertEqual(res.returncode, 0, (path_val, res.stderr))
                _, payload = self.parse_fake_output(res.stdout)
                argv = payload["argv"]
                self.assertEqual(argv[-2], "-p")
                prompt = argv[-1]
                self.assertNotIn("heavy", prompt)
                self.assertEqual(prompt, f"{expected_preamble}\n\ncheck the repo")


if __name__ == "__main__":
    unittest.main()
