"""Tests for hooks/heavy_guard.py, driven as Claude Code drives it: a subprocess with the hook JSON on stdin.
Everything is synthetic: temp repos `app` (the one the list names, with a worktree) and `kit` (not named), and the list in
tests/fixtures/heavy-checks.txt.

    python3 -W error::DeprecationWarning -m unittest tests/test_heavy_guard.py
"""

# A failed match or lookup raises in a test, which fails it: the Optional rules would only add asserts.
# pyright: reportOptionalSubscript=false
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

GUARD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hooks", "heavy_guard.py")
FIXTURE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "heavy-checks.txt")
HOME = tempfile.mkdtemp()  # git reads no real config: a temp HOME, no global or system config
GITENV = {**{k: v for k, v in os.environ.items() if not k.startswith("GIT_")}, "HOME": HOME,
          "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}


def tearDownModule():
    if os.path.dirname(HOME) == tempfile.gettempdir():  # the folder this file made, never anything else
        shutil.rmtree(HOME, ignore_errors=True)


def git(*args, cwd):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=cwd, check=True,
                   capture_output=True, env=GITENV)


class Guard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        t = os.path.realpath(cls.tmp.name)
        cls.app, cls.kit = os.path.join(t, "app"), os.path.join(t, "kit")
        cls.wt = os.path.join(t, "app.worktrees", "feat-x")
        for d in (cls.app, cls.kit):
            os.makedirs(d)
            git("init", "-q", "-b", "main", cwd=d)
            git("commit", "-q", "--allow-empty", "-m", "i", cwd=d)
        git("worktree", "add", "-q", "-b", "feat-x", cls.wt, cwd=cls.app)
        cls.alt = os.path.join(t, "elsewhere", "feat-y")  # a worktree in another layout: only git can tell its repo
        git("worktree", "add", "-q", "-b", "feat-y", cls.alt, cwd=cls.app)
        cls.x = os.path.join(t, "app.worktrees", "x")  # plain folders: the path alone decides
        cls.sub, cls.app2 = os.path.join(cls.app, "sub"), os.path.join(t, "app2")
        for d in (cls.x, cls.sub, cls.app2):
            os.makedirs(d)
        os.symlink(cls.app, os.path.join(t, "link"))
        cls.link = os.path.join(t, "link", "sub")
        cls.ab = os.path.join(t, "app.worktrees", "a", "b")  # two levels deep, with a .git file: the worktree is `b`
        os.makedirs(os.path.join(cls.ab, "deep"))
        with open(os.path.join(cls.ab, ".git"), "w", encoding="utf-8") as f:
            f.write("gitdir: nowhere\n")
        os.makedirs(os.path.join(t, "app.worktrees", "c", "d"))  # two levels, no .git anywhere
        for name, script in (("down", "exit 1"), ("slow", "exec sleep 30")):  # a `git` that cannot answer / that hangs
            os.makedirs(os.path.join(t, name))
            with open(os.path.join(t, name, "git"), "w", encoding="utf-8") as f:
                f.write(f"#!/bin/sh\n{script}\n")
            os.chmod(os.path.join(t, name, "git"), 0o755)
        cls.down, cls.slow = os.path.join(t, "down"), os.path.join(t, "slow")
        cls.lock = os.path.join(t, "lock")
        cls.checks = cls.lock + ".checks"
        cls.write_checks(cls.app_checks())

    @classmethod
    def app_checks(cls):
        with open(FIXTURE, encoding="utf-8") as f:
            return f.read().replace("[repo <tmp>]", f"[repo {cls.app}]")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    @classmethod
    def write_checks(cls, text):
        with open(cls.checks, "w", encoding="utf-8") as f:
            f.write(text)

    def run_hook(self, command, cwd=None, raw=None, env=None, extra=None):
        data = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": cwd or self.wt, **(extra or {})}
        e = {**GITENV, "HEAVY_LOCK": self.lock, **(env or {})}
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
    def test_pre_queue_refused_in_worktree(self):
        why = self.refused("make pre-queue")
        self.assertIn("make pre-queue", why)
        self.assertIn("heavy feat-x make pre-queue", why)

    def test_messages_name_no_repo(self):
        for why in (self.refused("make pre-queue"), self.refused("gitleaks detect", cwd=self.kit)):
            self.assertNotIn(self.tmp.name, why)
            self.assertNotIn(" ark", why)

    def test_heavy_forms_allowed(self):
        self.allowed("heavy w make pre-queue")
        self.allowed("/home/x/.local/bin/heavy w make pre-queue")
        self.allowed("loopkit heavy w make pre-queue")

    def test_tsc_refused_in_listed_repo_allowed_elsewhere(self):
        self.refused("bunx tsc --noEmit")
        self.allowed("bunx tsc --noEmit", cwd=self.kit)

    def test_word_match_not_substring(self):
        self.refused("make test")
        self.allowed("make test-unit")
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
        self.refused("bun run lint:x")
        self.allowed("bun run dev")
        self.allowed("bun test x.test.ts")

    def test_dollar_line_means_no_further_arguments(self):
        self.refused("bun test")
        self.refused("bun test --bail")
        self.refused("bun test --timeout=5000")
        self.allowed("bun test packages/x.test.ts")
        self.allowed("bun test --bail packages/x.test.ts")
        self.allowed("heavy w bun test")

    def test_redirections_do_not_hide_the_command(self):
        self.refused("bun test 2>&1 | tail -40")
        self.refused("bun test --bail 2>/dev/null")
        self.refused("make lint > out.txt 2>&1")
        self.allowed("bun test packages/x.test.ts 2>&1 | tail")

    def test_bun_script_without_run(self):
        self.refused("bun lint:x")
        self.allowed("bun install")
        self.allowed("bun dev")

    def test_quoted_text_and_heredoc_bodies_are_data(self):
        self.allowed('echo "make lint"')
        self.allowed('git commit -m "make lint passes"')
        self.allowed('gh pr create --body "run make pre-queue"')
        self.allowed("echo 'bun test'")
        self.allowed('grep -r "tsc" .')
        self.allowed("git commit -F - <<'EOF'\nfix: make lint is quick\nEOF")
        self.allowed("git commit -F - <<'EOF'\nthe gitleaks detect run\nmake lint\nEOF")
        self.allowed("cat > x.md <<'EOF'\n```\nmake pre-queue\n```\nEOF")
        self.allowed('git commit -m "$(cat <<\'EOF\'\nnote: make lint\nEOF\n)"')

    def test_heredoc_terminators_of_any_shape(self):
        for term in ("'MSG-END'", "MSG-END", "EOF.md", '"E.OF"', "\\EOF"):
            bare = term.strip("'\"\\")
            self.allowed(f"git commit -F - <<{term}\nfix: note that\ngitleaks detect is slow\nmake lint\n{bare}", cwd=self.kit)
            self.allowed(f"git commit -F - <<{term}\nmake lint\n{bare}")
            self.refused(f"cat <<{term}\nhi\n{bare}\nmake lint")

    def test_two_heredocs_on_one_line(self):
        self.allowed("cat <<A <<B\nmake lint\nA\nmake pre-queue\nB")
        self.refused("cat <<A <<B\nmake lint\nA\nmake pre-queue\nB\nmake test")

    def test_command_after_a_heredoc_is_still_checked(self):
        self.refused("cat <<'EOF' | cat\nhi\nEOF\nmake lint")
        self.refused("cat > x.md <<'EOF' && make lint\nhi\nEOF")

    def test_quoted_backticks_and_substitutions_are_data(self):
        BT = "`"
        for c in ("git commit -m 'fix: refuse " + BT + "gitleaks detect" + BT + " without --log-opts'",
                  'git commit -m "fix: refuse \\' + BT + "gitleaks detect\\" + BT + ' without a branch range"',
                  "gh pr create --body 'Do not run " + BT + "gitleaks detect" + BT + " on the full history'",
                  "git commit -m 'run " + BT + "make lint" + BT + " first'",
                  "gh pr comment 66 --body 'Ran " + BT + "make lint" + BT + " and " + BT + "bun test" + BT + ", green'",
                  "echo '$(make lint)'",
                  "echo \\" + BT + "make lint\\" + BT):
            self.allowed(c)
            self.allowed(c, cwd=self.kit)

    def test_unescaped_substitutions_are_commands(self):
        self.refused('out="$(make typecheck)"')
        self.refused('echo "$(make lint)"')
        self.refused('echo "' + "`make lint`" + '"')
        self.refused("echo `make lint`")

    def test_a_parse_error_hides_nothing(self):
        self.refused('git commit -m "fix \\`x\\`" && make lint')
        self.refused("echo $'it\\'s' && make lint")
        self.refused("echo $(make pre-queue")
        self.refused('x=$(make pre-queue "')
        self.refused('make lint "unclosed')
        self.refused("gitleaks detect --no-banner; echo \"unclosed", cwd=self.kit)
        self.allowed('git commit -m "fix\ngitleaks detect --no-banner is slow"', cwd=self.kit)
        self.allowed("echo don't\ngitleaks detect --no-banner", cwd=self.kit)
        self.allowed('echo "unclosed gitleaks detect', cwd=self.kit)

    def test_unparseable_fallback_reads_one_line(self):
        self.allowed("git commit -m \"it's here\"\ngit log; echo don't\nthe gitleaks scans git history")
        self.allowed("echo don't\ngitleaks\ndetect", cwd=self.kit)
        self.allowed("echo don't\ngitleaks detect --staged", cwd=self.kit)

    def test_hash_inside_a_word_is_not_a_comment(self):
        self.refused("echo a#b; make lint")
        self.allowed("echo issue#1 make lint")

    def test_options_with_values(self):
        self.refused("timeout --signal KILL 60 make lint")
        self.refused("timeout --kill-after 5 60 make lint")
        self.refused("exec -a x make lint")

    def test_gitleaks_help_and_version(self):
        self.allowed("gitleaks detect --help", cwd=self.kit)
        self.allowed("gitleaks help detect", cwd=self.kit)
        self.allowed("gitleaks version", cwd=self.kit)
        self.allowed("gitleaks dir git", cwd=self.kit)
        self.refused("gitleaks --verbose detect", cwd=self.kit)

    def test_empty_heavy_lock_means_the_default(self):
        state = os.path.join(HOME, ".local", "state")
        os.makedirs(state, exist_ok=True)
        with open(os.path.join(state, "ark-heavy.lock.checks"), "w", encoding="utf-8") as f:
            f.write(self.app_checks())
        self.refused("make lint", env={"HEAVY_LOCK": ""})
        self.refused("gitleaks detect", cwd=self.kit, env={"HEAVY_LOCK": ""})
        self.allowed("make lint", cwd=self.kit, env={"HEAVY_LOCK": ""})

    def test_command_v_is_a_lookup(self):
        self.allowed("command -v tsc")
        self.allowed("command -V make lint")
        self.refused("command make lint")

    def test_more_wrappers(self):
        self.refused("nohup make lint")
        self.refused("gtimeout 60 make lint")
        self.refused("mise exec node@22 -- make lint")
        self.refused("mise x -- bunx tsc")

    def test_command_substitution(self):
        self.refused('out="$(make typecheck 2>&1)"')
        self.refused('echo "`make lint`"')
        self.refused("echo `make lint`")
        self.refused("echo $(make lint)")
        self.allowed('echo "$(date)"')

    def test_scripts_by_program_name(self):
        for c in ("bash scripts/pre-queue.sh", "./scripts/pre-queue.sh", "bash ./scripts/pre-queue.sh",
                  "sh -x scripts/pre-queue.sh"):
            self.refused(c)
        self.allowed("bash scripts/other.sh")

    def test_subshell_cd_is_restored(self):
        self.refused(f"(cd {self.kit} && true); bunx tsc")
        self.allowed(f"(cd {self.kit} && bunx tsc)")

    def test_line_continuation_and_comments(self):
        self.refused("make \\\nlint")
        self.refused("echo hi # don't\nmake lint")
        self.allowed("echo hi # make lint")

    def test_bash_c_with_cd(self):
        self.refused("bash -lc 'cd sub && make typecheck'")

    def test_a_check_hidden_in_eval_xargs_or_a_fed_shell_is_read(self):
        for c in ("eval 'make lint'", "eval make lint", "echo x | xargs make lint", "xargs -n1 -I{} make lint",
                  "dash -c 'make lint'", "ksh -c 'cd sub && make typecheck'", "bash <<EOF\nmake lint\nEOF",
                  "bash -s <<'EOF'\nmake lint\nEOF", "sh <<EOF\ncd sub\nmake typecheck\nEOF", "echo 'make lint' | sh",
                  "printf 'make lint\\n' | bash", "uv run --with x make lint", "uv run --python 3.12 -p 3 make lint",
                  "xargs -0 -- sh -c 'make lint'"):
            self.refused(c)

    def test_a_check_hidden_in_more_wrappers_is_read(self):
        for c in ("sudo make lint", "sudo -u x -E make lint", "sudo -- make lint", "setsid make lint", "trap 'make lint' EXIT",
                  "find . -exec make lint \\;", "find . -execdir make lint {} +", "parallel make lint ::: a",
                  "parallel ::: 'make lint'", "watch -n 5 make lint", "watch 'make lint'", "su -c 'make lint'"):
            self.refused(c)
        self.allowed("ssh host 'make lint'")  # it runs on another machine
        for c in ('trap "$X" EXIT', 'ssh host "$CMD"', "parallel ::: \"$@\"", "sudo ls", "trap cleanup EXIT"):
            self.allowed(c)

    def test_deep_nesting_neither_crashes_nor_is_refused(self):
        for c in ("eval " * 3000 + "make lint", "xargs " * 80 + "echo x", "echo $(" * 80 + "echo x" + ")" * 80):
            self.allowed(c)  # past the depth limit the heavy guard stops reading; it does not refuse or fail
        self.refused("eval " * 40 + "make lint")  # within the limit it still reads

    def test_ark_must_pass_shapes_are_allowed(self):  # Ark L2's three shapes (synthetic paths)
        commit = ("git commit -m \"$(cat <<'EOF'\nfeat: add x\n\nBody with $HOME and `ticks`.\n\n"
                  "Co-Authored-By: Claude <noreply@anthropic.com>\nEOF\n)\"")
        pr = ("gh pr create --title \"feat: x\" --body \"$(cat <<'EOF'\n## Summary\n- a > b and c >> d in prose\n\n"
              "Risk: R1 because tests\nEOF\n)\"")
        heavy = "heavy ark-l3 timeout 20m make test-file F=packages/core/src/x.test.ts"
        for c in (commit, "cd /x && git add -A && " + commit, pr, "gh pr edit 104 --body-file /private/tmp/pr-body.md", heavy,
                  heavy + " 2>&1"):
            self.allowed(c)

    def test_a_command_named_like_a_mask_letter_is_still_a_command(self):
        self.refused("eval make lint")
        self.allowed("Xvfb :1")
        self.allowed("eval Xvfb :1")

    def test_builtin_doas_and_here_strings_hide_nothing(self):
        for c in ("builtin make lint", "doas make lint", "doas -u x make lint", "bash <<< 'make lint'", "sh <<<'make lint'"):
            self.refused(c)
        self.allowed("bash script.sh <<< 'make lint'")

    @staticmethod
    def module():
        sys.dont_write_bytecode = True
        sys.path.insert(0, os.path.dirname(GUARD))
        import heavy_guard
        return heavy_guard

    def judged(self, cmd, lv):
        """heavy_guard.judge(cmd) with the level reader answering lv (a level name, or None for no level)."""
        heavy_guard = self.module()
        old, real = os.environ.get("HEAVY_LOCK"), heavy_guard.level
        os.environ["HEAVY_LOCK"] = self.lock
        heavy_guard.level = lambda cwd: {"level": lv, "session": "x", "parent": ""} if lv else None
        try:
            return heavy_guard.judge(cmd, self.wt)
        finally:
            heavy_guard.level = real
            os.environ.pop("HEAVY_LOCK") if old is None else os.environ.update(HEAVY_LOCK=old)

    def test_a_command_over_the_cap_is_refused_at_every_level(self):
        heavy_guard = self.module()
        long = "echo a; " * (heavy_guard.MAX_BYTES // 8 + 1)
        for lv in ("L0", "L1", "L2", "L3"):
            self.assertEqual(self.judged(long, lv), heavy_guard.TOO_LONG, lv)
        self.assertEqual(heavy_guard.TOO_LONG, "command too long for the guard to read: split it")
        at = long[:heavy_guard.MAX_BYTES]
        self.assertIsNone(self.judged(at, "L3"))  # at the cap: read
        self.assertEqual(self.judged(at + "a", "L3"), heavy_guard.TOO_LONG)  # one byte over
        self.assertEqual(self.judged("\u00e9" * 33000, "L3"), heavy_guard.TOO_LONG)  # 66,000 bytes, 33,000 characters

    def test_101_heredoc_openers_are_refused_at_once_and_100_are_read(self):
        heavy_guard = self.module()
        for cmd in ("bash<<<b " * 101, "while " * 11000, "echo a; " * 9000):
            t = time.process_time()  # CPU time: a loaded machine must not fail it
            self.assertEqual(self.judged(cmd, "L3"), heavy_guard.TOO_LONG)
            took = time.process_time() - t
            self.assertLess(took, 0.05, f"refusal took {took:.3f}s")
        self.assertIsNone(self.judged("cat <<<x; " * 100, "L3"))  # 100 are read
        self.assertEqual(self.judged("bash<<<b " * 101, None), None)  # no level: not judged (and quickly)

    def test_here_strings_times_size_over_4_caps_are_refused_at_a_level_and_not_read_with_none(self):
        heavy_guard = self.module()
        cmd = "if " * 15000 + "bash<<<b " * 100 + "; make lint"  # 45.9 KB: under the byte cap
        t = time.process_time()
        self.assertEqual(self.judged(cmd, "L3"), heavy_guard.TOO_LONG)
        self.assertLess(time.process_time() - t, 0.05)
        t = time.process_time()
        self.assertIsNone(self.judged(cmd, None))  # no level: the first N bytes are not read either (and it is quick)
        self.assertLess(time.process_time() - t, 0.05)
        self.assertNotEqual(self.judged("echo a; " * 100 + "cat <<<x; " * 100, "L3"), heavy_guard.TOO_LONG)  # 100 at 1.8 KB

    def test_over_the_cap_with_no_level_a_cut_heredoc_body_is_not_read_as_commands(self):
        heavy_guard = self.module()
        cmd = "cat <<'EOF'\nmake lint\n" + "a" * 70000 + "\nEOF\n"
        self.assertGreater(len(cmd), heavy_guard.MAX_BYTES)
        self.assertIsNone(self.judged(cmd, None))  # the cut leaves the heredoc open: allowed
        self.assertEqual(self.judged(cmd, "L1"), heavy_guard.TOO_LONG)

    def test_over_the_cap_with_no_level_only_the_first_cap_bytes_are_judged(self):
        heavy_guard = self.module()
        pad = "echo a; " * (heavy_guard.MAX_BYTES // 8 - 8)
        self.assertIn("make lint", self.judged(pad + "make lint; " + "echo a; " * 100, None) or "")  # inside the first N
        self.assertIsNone(self.judged(pad + "echo a; " * 100 + "make lint", None))  # beyond N: let through
        self.assertIsNone(self.judged("echo a; " * 35000, None))  # an ordinary long command stays allowed

    def test_unreadable_forms_are_not_refused_by_the_heavy_guard(self):
        for c in ('eval "$CMD"', "cat f | bash", "curl x | sh", "some | bash -s", "xargs sh -c \"$1\"",
                  "bash <<EOF\necho hi\nEOF", "echo make lint | cat", "eval 'echo make lint'", "xargs echo make lint"):
            self.allowed(c)

    def test_cd_to_other_repo_allowed(self):
        self.allowed(f"cd {self.kit} && bunx tsc")

    def test_cd_to_listed_repo_refused_from_other(self):
        self.refused(f"cd {self.app} && bunx tsc", cwd=self.kit)

    def test_chained_and_piped(self):
        self.refused("echo hi; make lint | tee out")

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

    def test_git_env_does_not_redirect_the_repo_lookup(self):
        env = {"GIT_DIR": os.path.join(self.kit, ".git"), "GIT_WORK_TREE": self.kit}
        self.refused("make pre-queue", env=env)

    # files and input
    def test_missing_checks_file(self):
        env = {"HEAVY_LOCK": os.path.join(self.tmp.name, "nope")}
        self.allowed("make pre-queue", env=env)
        self.refused("gitleaks detect", cwd=self.kit, env=env)

    def test_checks_file_not_utf8_keeps_gitleaks_rule(self):
        with open(self.checks, "wb") as f:
            f.write(b"[repo x]\n\xff\xfe make lint\n")
        try:
            self.refused("gitleaks detect", cwd=self.kit)
            self.allowed("make lint")
        finally:
            self.write_checks(self.app_checks())

    def test_bad_header_section_ignored(self):
        good = f"[repo {self.app}]\nmake test\n"
        for bad in (f"[repo {self.app}\n", "[repo ]\n", f"[repos {self.app}]\n", "[repo relative/path]\n"):
            self.write_checks("make lint\n" + good + bad + "make lint\n")
            try:
                self.refused("make test")
                self.allowed("make lint")
            finally:
                self.write_checks(self.app_checks())
        self.write_checks("make lint\n")
        try:
            self.allowed("make lint")
        finally:
            self.write_checks(self.app_checks())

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

    # the repo is decided from the folder's path first; git only otherwise (a loaded machine must not fail open)
    def hang(self, bin=None, **env):  # git cannot answer: it exits 1 at once
        return {"PATH": (bin or self.down) + os.pathsep + os.environ["PATH"], **env}

    def test_slow_git_times_out_and_fails_open(self):  # outside every listed path git is asked; the real 10 s timeout, once
        self.allowed("make pre-queue", cwd=self.alt, env=self.hang(self.slow))

    def test_path_decides_with_git_hanging(self):
        for d in (self.x, self.app, self.sub, os.path.join(self.x, "no", "such"), self.link):
            self.refused("make pre-queue", cwd=d, env=self.hang())

    def test_sibling_prefix_is_not_the_repo(self):
        self.allowed("make pre-queue", cwd=self.app2, env=self.hang())
        self.allowed("make pre-queue", cwd=os.path.dirname(self.x), env=self.hang())

    def test_cd_into_worktree_path_with_git_hanging(self):
        self.refused(f"cd {self.x} && make lint", cwd=self.app2, env=self.hang())

    def test_other_worktree_layout_falls_back_to_git(self):
        self.refused("make pre-queue", cwd=self.alt)
        self.allowed("make pre-queue", cwd=self.alt, env=self.hang())  # git too slow: fails open, as before

    def test_home_in_list_path_expanded(self):
        home = os.path.join(os.path.dirname(self.app), "home")
        os.makedirs(os.path.join(home, "proj", "sub"), exist_ok=True)
        self.write_checks("[repo ~/proj]\nmake lint\n")
        try:
            self.refused("make lint", cwd=os.path.join(home, "proj", "sub"), env=self.hang(HOME=home))
        finally:
            self.write_checks(self.app_checks())

    def test_cap_tokens_on_header_and_lines_are_ignored(self):  # heavy reads cap=<seconds>; the guard must not match it as a word
        self.write_checks(f"[repo {self.app}] cap=600\nmake pre-queue  cap=3600\nnpm run lint\n")
        try:
            why = self.refused("make pre-queue")
            self.assertIn("`make pre-queue` is on the heavy-check list", why)  # the text names the command, not the cap
            self.refused("make pre-queue --bail")
            self.refused("npm run lint")  # a line without a cap, under a header with one
        finally:
            self.write_checks(self.app_checks())

    def test_lock_token_on_a_header_is_ignored_like_cap(self):  # bin/heavy reads lock=<name>; the guard must still match the section
        for tail in ("lock=kit-heavy.lock", "lock=kit-heavy.lock cap=600", "cap=600 lock=kit-heavy.lock"):
            self.write_checks(f"[repo {self.app}] {tail}\nmake pre-queue\n")
            try:
                self.refused("make pre-queue")
            finally:
                self.write_checks(self.app_checks())

    # a lone version or help flag asks a question; it runs nothing heavy
    def test_lone_version_or_help_flag_allowed(self):
        for c in ("tsc --version", "tsc -v", "tsc --help", "tsc -h", "node /x/node_modules/.bin/tsc -v",
                  "bunx tsc --version", "env A=1 nice tsc --help", "make --help", "make -v"):
            self.allowed(c)

    def test_anything_more_still_matches(self):
        for c in ("tsc -v -p x", "tsc -p x -v", "make pre-queue --help", "bun test --help", "make lint --version",
                  "node /x/node_modules/.bin/tsc -v -p x", "tsc --noEmit"):
            self.refused(c)

    def test_flag_never_excuses_a_script_a_shell_or_a_program_whose_v_is_not_version(self):
        for c in ("bash scripts/pre-queue.sh -h", "./scripts/pre-queue.sh --help", "sh scripts/pre-queue.sh --version",
                  "pytest -v", "tox -v"):
            self.refused(c)

    def test_flags_for_other_programs_and_known_v_programs(self):
        for c in ("pytest --version", "tox --help", "depcruise -h", "npx tsc -h", "bun x tsc --version"):
            self.allowed(c)

    def test_a_script_beside_the_folder_with_a_lone_flag_is_not_excused(self):  # run from the script's own folder
        for c in ("bash pre-queue -h", "bash pre-queue --help", "node q.mjs --help", "node q.mjs -h",
                  "bun q.mjs --help", "bun q.mjs -h"):
            self.refused(c, cwd=self.sub)

    def test_a_program_by_path_is_not_excused(self):
        self.write_checks(f"[repo {self.app}]\nmake $\n./scripts/check\nbash\nzsh\n")
        try:
            self.refused("bash -h")  # a shell is no program that only answers
            self.refused("zsh --version")
            self.refused("/usr/bin/make -v")
            self.refused("./scripts/check --help")
        finally:
            self.write_checks(self.app_checks())

    def test_python_go_deno_have_no_v_exception(self):  # `-v` is verbose for them, so a listed one runs
        self.write_checks(f"[repo {self.app}]\npython $\npython3 $\ngo $\ndeno $\ngitleaks $\n")
        try:
            for p in ("python", "python3", "go", "deno", "gitleaks"):
                self.refused(f"{p} -v")
                self.allowed(f"{p} --version")
        finally:
            self.write_checks(self.app_checks())

    # the worktree's name in the deny text, without git
    def test_worktree_name_is_the_folder_with_a_git_entry(self):
        for d in (self.ab, os.path.join(self.ab, "deep")):
            self.assertIn("heavy b make", self.refused("make pre-queue", cwd=d, env=self.hang()))
        self.assertIn("heavy c-d make", self.refused("make pre-queue", cwd=os.path.join(self.x, "..", "c", "d"), env=self.hang()))
        self.assertIn("heavy x make", self.refused("make pre-queue", cwd=self.x, env=self.hang()))

    @unittest.skipUnless(sys.platform == "darwin", "a case-insensitive file system")
    def test_path_match_ignores_case_on_darwin(self):
        self.refused("make pre-queue", cwd=self.sub.upper(), env=self.hang())
        self.refused("make pre-queue", cwd=self.x.upper(), env=self.hang())


if __name__ == "__main__":
    unittest.main()
