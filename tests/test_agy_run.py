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
        self.assertEqual(argv[-1], "check this repo")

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

    def test_repo_settings_pick_the_build_model_and_can_refuse(self):
        table = {"R0": "gemini-4-hydrogen-high", "R1": "gemini-4-neon-high", "R2": "gemini-pro-orchestrator-neon"}
        with tempfile.TemporaryDirectory() as repo:
            os.makedirs(os.path.join(repo, ".claude"))

            def run(cfg, *args):
                with open(os.path.join(repo, ".claude", "loopkit.json"), "w", encoding="utf-8") as f:
                    json.dump(cfg, f)
                return self.run_wrapper([*args, "--cwd", repo, "hi"])

            def model(res):
                self.assertEqual(res.returncode, 0, res.stderr)
                argv = self.parse_fake_output(res.stdout)[1]["argv"]
                return argv[argv.index("--model") + 1]

            tabled = {"subagent_models": {"build": table}}
            self.assertEqual(model(run(tabled, "--risk", "R0")), "gemini-4-hydrogen-high")
            self.assertEqual(model(run(tabled)), "gemini-pro-orchestrator-neon")
            self.assertEqual(model(run(tabled, "--level", "review", "--risk", "R0")), "gemini-4-neon-xhigh")
            self.assertEqual(model(run({"subagent_models": {"build": "gemini-4-neon-high"}})), "gemini-4-neon-high")
            refused = run({"subagents": "claude"})
            self.assertEqual((refused.returncode, refused.stdout), (2, ""), refused.stderr)
            self.assertIn("Sonnet", refused.stderr)
            for bad in ({"subagents": "gemini"}, {"subagent_models": {"build": "other"}},
                        {"subagent_models": {"build": {"R0": "gemini-4-neon-high"}}}, {"subagent_models": {"review": "x"}}):
                res = run(bad)
                self.assertEqual((res.returncode, res.stdout), (1, ""), f"{bad}: {res.stderr}")
                self.assertIn("subagent", res.stderr)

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
        self.assertEqual(payload["argv"][-1], "rel-bin")

    def test_brief_file_is_read(self):
        brief = os.path.join(self.root, "brief.txt")
        content = "---\nGoal: inspect `mod` $(rm -rf /).\nChecks: run 'tests' & \"lint\".\n"
        with open(brief, "w", encoding="utf-8") as f:
            f.write(content)
        res = self.run_wrapper(["--level", "build", "--cwd", self.workdir, "--brief-file", brief])
        self.assertEqual(res.returncode, 0, res.stderr)
        _, payload = self.parse_fake_output(res.stdout)
        self.assertEqual(payload["argv"][-2:], ["-p", content])

    def test_brief_file_dash_reads_stdin_and_closes_child_stdin(self):
        res = self.run_wrapper(
            ["--cwd", self.workdir, "--brief-file", "-"],
            stdin_text="Brief from stdin\n",
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        _, payload = self.parse_fake_output(res.stdout)
        self.assertEqual(payload["argv"][-2:], ["-p", "Brief from stdin\n"])
        self.assertEqual(payload["stdin"], "")

    def test_positional_prompt_does_not_leak_caller_stdin(self):
        res = self.run_wrapper(
            ["--cwd", self.workdir, "--", "- leading dash `cmd`"],
            stdin_text="should not reach agy",
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        _, payload = self.parse_fake_output(res.stdout)
        self.assertEqual(payload["argv"][-2:], ["-p", "- leading dash `cmd`"])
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
        self.assertEqual(payload["argv"][-2:], ["-p", "audit"])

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
        self.assertEqual(payload["argv"][-2:], ["-p", "via-path"])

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


if __name__ == "__main__":
    unittest.main()
