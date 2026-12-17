"""scripts/release.py against a scratch repo with a bare origin; `gh` is faked through the runner, nothing touches GitHub."""
import importlib.util
import io
import json
import os
import re
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("release", os.path.join(ROOT, "scripts", "release.py"))
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)
REAL_RUN = release.run
EMAIL = "fixture@example.invalid"
SCRIPTS = "skills/write-goal/scripts"
MOVED = "main moved: merge origin/main, rerun the suite, restate Assurance, rerun release.py"


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def put(cwd, path, text):
    full = os.path.join(cwd, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w") as f:
        f.write(text)


def clone(origin, dest):
    git(".", "clone", "-q", origin, dest)
    git(dest, "config", "user.name", "fixture")
    git(dest, "config", "user.email", EMAIL)
    return dest


class Env:
    """origin.git with main (tags v0.14.1..3, release/0.14) and a PR branch `feat`; `work` is the clone the script runs in."""

    def __init__(self, root, unreleased=True, extra_tags=()):
        self.root = root
        self.origin = os.path.join(root, "origin.git")
        git(root, "init", "-q", "--bare", "-b", "main", self.origin)
        self.seed = os.path.join(root, "seed")
        git(root, "init", "-q", "-b", "main", self.seed)
        git(self.seed, "config", "user.name", "fixture")
        git(self.seed, "config", "user.email", EMAIL)
        git(self.seed, "remote", "add", "origin", self.origin)
        put(self.seed, ".claude-plugin/plugin.json", '{\n  "name": "loopkit",\n  "version": "0.14.3",\n  "x": 1\n}\n')
        put(self.seed, f"{SCRIPTS}/config.py", 'KIT = "0.14.3"  # this kit\n')
        put(self.seed, f"{SCRIPTS}/check-pr.py", "OLD = (0, 14, 2)  # since 0.14.2\n")
        put(self.seed, "CHANGELOG.md", "# Changelog\n\n## 0.14.3\n\nOld.\n")
        for i in (1, 2, 3):
            put(self.seed, f"f{i}.txt", "x\n")
            git(self.seed, "add", "-A")
            git(self.seed, "commit", "-q", "-m", f"c{i}")
            git(self.seed, "tag", f"v0.14.{i}")
        for t in extra_tags:
            put(self.seed, f"{t}.txt", "x\n")
            git(self.seed, "add", "-A")
            git(self.seed, "commit", "-q", "-m", t)
            git(self.seed, "tag", t)
        git(self.seed, "push", "-q", "origin", "main", "--tags", "main:refs/heads/release/0.14")
        git(self.seed, "checkout", "-q", "-b", "feat")
        if unreleased:
            put(self.seed, "CHANGELOG.md", "# Changelog\n\n## Unreleased\n\nA change.\n\n### Upgrading from <prev>\n\nNothing.\n\n## 0.14.3\n\nOld.\n")
        with open(os.path.join(self.seed, SCRIPTS, "check-pr.py"), "a") as f:
            f.write("GATE = (0, 14, 99)  # set at merge\n")
        git(self.seed, "add", "-A")
        git(self.seed, "commit", "-q", "-m", "feat")
        git(self.seed, "push", "-q", "origin", "feat")
        git(self.seed, "checkout", "-q", "main")
        self.work = clone(self.origin, os.path.join(root, "work"))
        self.moved = 0

    def move_main(self):
        self.moved += 1
        put(self.seed, f"m{self.moved}.txt", "y\n")
        git(self.seed, "add", "-A")
        git(self.seed, "commit", "-q", "-m", f"m{self.moved}")
        git(self.seed, "push", "-q", "origin", "main")

    def release_lands(self):
        """Another PR's release merges to main: same version lines, its own CHANGELOG section on top, tag v0.14.4."""
        put(self.seed, ".claude-plugin/plugin.json", '{\n  "name": "loopkit",\n  "version": "0.14.4",\n  "x": 1\n}\n')
        put(self.seed, f"{SCRIPTS}/config.py", 'KIT = "0.14.4"  # this kit\n')
        put(self.seed, "CHANGELOG.md", "# Changelog\n\n## 0.14.4\n\nOther.\n\n## 0.14.3\n\nOld.\n")
        git(self.seed, "add", "-A")
        git(self.seed, "commit", "-q", "-m", "release: loopkit 0.14.4")
        git(self.seed, "tag", "v0.14.4")
        git(self.seed, "push", "-q", "origin", "main", "--tags")

    def squash(self):
        m = clone(self.origin, os.path.join(self.root, "merger"))
        git(m, "merge", "-q", "--squash", "origin/feat")
        git(m, "commit", "-q", "-m", "squash")
        git(m, "push", "-q", "origin", "main")
        return git(m, "rev-parse", "HEAD")

    def show(self, path):
        return git(self.origin, "show", f"feat:{path}")


class Fake:
    """The runner: real git, canned gh."""

    def __init__(self, env, checks_rc=0, moves=0, lands=0, stale=0, no_checks=False, **pr):
        self.env, self.checks_rc, self.moves, self.lands, self.calls, self.squash = env, checks_rc, moves, lands, [], None
        self.stale, self.no_checks = stale, no_checks
        self.pr = {"baseRefName": "main", "isCrossRepository": False, "isDraft": False, "state": "OPEN", **pr}

    def __call__(self, cmd, cwd=None, timeout=None):
        self.calls.append(cmd)
        if cmd[0] == "git":
            return REAL_RUN(cmd, cwd, timeout)
        what = cmd[1:3]
        if what == ["pr", "view"]:
            fields = cmd[cmd.index("--json") + 1]
            if fields.startswith("headRefName"):
                return 0, json.dumps({"headRefName": "feat", "headRefOid": git(self.env.origin, "rev-parse", "feat"), **self.pr})
            if fields == "headRefOid":  # GitHub lags behind a push: `stale` views still show the old head
                if self.stale:
                    self.stale -= 1
                    return 0, json.dumps({"headRefOid": "0" * 40})
                return 0, json.dumps({"headRefOid": git(self.env.origin, "rev-parse", "feat")})
            if fields == "mergeCommit":
                return 0, json.dumps({"mergeCommit": {"oid": self.squash}})
            return 0, json.dumps({"body": "x\n\n## Signal\n\nSuccess: the gate fires on a real repo\n\n## Other\n"})
        if what == ["pr", "checks"] and "--json" in cmd:
            return 0, "[]" if self.no_checks else '[{"name": "ci"}]'
        if what == ["pr", "checks"]:
            if self.lands:
                self.lands -= 1
                self.env.release_lands()
            elif self.moves:
                self.moves -= 1
                self.env.move_main()
            return self.checks_rc, ""
        if what == ["pr", "merge"]:
            self.squash = self.env.squash()
            return 0, ""
        if what == ["release", "create"]:
            return 0, ""
        raise AssertionError(f"unexpected {cmd}")

    def gh(self, *words):
        return [c for c in self.calls if c[0] == "gh" and c[1:1 + len(words)] == list(words)]

    def watches(self):
        return [c for c in self.calls if c[:3] == ["gh", "pr", "checks"] and "--watch" in c]


class ReleaseTest(unittest.TestCase):
    def go(self, dry=False, setup=None, wait=5, **kw):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = Env(tmp.name, unreleased=kw.pop("unreleased", True), extra_tags=kw.pop("extra_tags", ()))
        if setup:
            setup(env)
        fake = Fake(env, **kw)
        out = io.StringIO()
        with mock.patch.object(release, "run", fake), mock.patch.multiple(release, POLL=0, HEAD_WAIT=wait), redirect_stdout(out):
            try:
                release.release(7, env.work, dry)
            except release.Refuse as e:
                self.err = str(e)
                return env, fake, out.getvalue(), False
        return env, fake, out.getvalue(), True

    def test_writes_n_everywhere_and_releases(self):
        env, fake, out, ok = self.go()
        self.assertTrue(ok)
        self.assertIn('"version": "0.14.4"', env.show(".claude-plugin/plugin.json"))
        self.assertIn('KIT = "0.14.4"', env.show(f"{SCRIPTS}/config.py"))
        log = env.show("CHANGELOG.md")
        self.assertIn("## 0.14.4\n", log)
        self.assertNotIn("Unreleased", log)
        self.assertIn("### Upgrading from 0.14.3\n", log)
        self.assertIn("GATE = (0, 14, 4)  # since 0.14.4", env.show(f"{SCRIPTS}/check-pr.py"))
        self.assertEqual(git(env.origin, "log", "-1", "--format=%s|%ae", "feat"), f"release: loopkit 0.14.4|{EMAIL}")
        (merge,) = fake.gh("pr", "merge")
        self.assertEqual(merge[-1], git(env.origin, "rev-parse", "feat"))
        (create,) = fake.gh("release", "create")
        self.assertEqual(create[3], "v0.14.4")
        self.assertIn("A change.", create[create.index("--notes") + 1])
        self.assertEqual(git(env.origin, "rev-parse", "release/0.14"), fake.squash)
        self.assertIn("gh release edit v0.14.4 --notes-file", out)
        self.assertIn("Success: the gate fires", out)
        self.assertIn(["git", "push", "origin", "HEAD:refs/heads/feat"], fake.calls)
        self.assertNotIn(["git", "push"], fake.calls)
        self.assertEqual(git(env.work, "branch", "--show-current"), "main")

    def test_a_local_branch_of_the_same_name_is_untouched(self):
        def setup(env):
            git(env.work, "checkout", "-q", "-b", "feat", "origin/feat")
            put(env.work, "mine.txt", "m\n")
            git(env.work, "add", "-A")
            git(env.work, "commit", "-q", "-m", "mine")
            git(env.work, "checkout", "-q", "main")
            self.mine = git(env.work, "rev-parse", "feat")

        env, fake, _, ok = self.go(setup=setup)
        self.assertTrue(ok)
        self.assertEqual(git(env.work, "rev-parse", "feat"), self.mine)

    def test_a_refusal_leaves_the_starting_branch_checked_out(self):
        env, fake, _, ok = self.go(checks_rc=1)
        self.assertFalse(ok)
        self.assertEqual(git(env.work, "branch", "--show-current"), "main")
        self.assertEqual(git(env.work, "status", "--porcelain"), "")

    def test_waits_for_github_to_show_the_pushed_head(self):
        env, fake, _, ok = self.go(stale=2)
        self.assertTrue(ok)
        views = [i for i, c in enumerate(fake.calls) if c[-1] == "headRefOid"]
        self.assertEqual(len(views), 3)
        self.assertLess(views[-1], fake.calls.index(fake.watches()[0]))

    def test_never_trusts_checks_of_an_old_head(self):
        env, fake, _, ok = self.go(stale=10 ** 9, wait=0)
        self.assertFalse(ok)
        self.assertIn("head", self.err)
        self.assertEqual(fake.watches(), [])

    def test_refuses_zero_checks(self):
        env, fake, _, ok = self.go(no_checks=True, wait=0)
        self.assertFalse(ok)
        self.assertIn("no checks", self.err)
        self.assertEqual(fake.gh("pr", "merge"), [])

    def test_refuses_the_wrong_kind_of_pr(self):
        for kw, word in (({"baseRefName": "dev"}, "base"), ({"isCrossRepository": True}, "fork"), ({"isDraft": True}, "draft"),
                         ({"state": "MERGED"}, "MERGED"), ({"state": "CLOSED"}, "CLOSED")):
            with self.subTest(kw=kw):
                env, fake, _, ok = self.go(**kw)
                self.assertFalse(ok)
                self.assertIn(word, self.err)
                self.assertEqual(git(env.work, "branch", "--show-current"), "main")

    def test_n_comes_from_the_numeric_max_of_the_remote_v0_14_tags(self):
        env, fake, _, ok = self.go(extra_tags=("v0.14.9", "v0.14.10", "v0.15.20"), setup=lambda e: git(e.work, "tag", "v0.14.50"))
        self.assertTrue(ok)
        self.assertIn('"version": "0.14.11"', env.show(".claude-plugin/plugin.json"))

    def test_a_head_without_origin_main_refuses_and_never_merges_main(self):
        env, fake, _, ok = self.go(setup=lambda e: e.move_main())
        self.assertFalse(ok)
        self.assertEqual(self.err, MOVED)
        self.assertEqual(fake.watches(), [])
        self.assertEqual([c for c in fake.calls if c[:3] == ["git", "merge", "--no-edit"]], [])
        self.assertEqual(git(env.work, "branch", "--show-current"), "main")

    def test_main_moving_during_ci_refuses(self):
        env, fake, _, ok = self.go(moves=1)
        self.assertFalse(ok)
        self.assertEqual(self.err, MOVED)
        self.assertEqual(fake.gh("pr", "merge"), [])

    def test_a_stray_version_heading_refuses(self):
        def setup(env):
            git(env.seed, "checkout", "-q", "feat")
            put(env.seed, "CHANGELOG.md", "# Changelog\n\n## Unreleased\n\nA change.\n\n## 0.14.4\n\nStray.\n\n## 0.14.3\n\nOld.\n")
            git(env.seed, "commit", "-q", "-am", "stray")
            git(env.seed, "push", "-q", "origin", "feat")
            git(env.seed, "checkout", "-q", "main")

        env, fake, _, ok = self.go(setup=setup)
        self.assertFalse(ok)
        self.assertIn("## 0.14.4", self.err)
        self.assertEqual(fake.watches(), [])

    def test_a_rerun_over_its_own_release_commit_reverts_it_and_goes_on(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = Env(tmp.name)
        with mock.patch.object(release, "run", Fake(env, checks_rc=1)), mock.patch.multiple(release, POLL=0), redirect_stdout(io.StringIO()):
            with self.assertRaises(release.Refuse):
                release.release(7, env.work, False)
        red = git(env.origin, "rev-parse", "feat")
        self.assertEqual(git(env.origin, "log", "-1", "--format=%s", "feat"), "release: loopkit 0.14.4")
        fake = Fake(env)
        with mock.patch.object(release, "run", fake), mock.patch.multiple(release, POLL=0), redirect_stdout(io.StringIO()):
            release.release(7, env.work, False)
        self.assertTrue([c for c in fake.calls if c[:3] == ["git", "revert", "--no-edit"]])
        self.assertEqual(git(env.origin, "merge-base", "--is-ancestor", red, "feat") or "", "")  # history kept, nothing rewritten
        self.assertIn('"version": "0.14.4"', env.show(".claude-plugin/plugin.json"))
        self.assertEqual(env.show("CHANGELOG.md").count("## 0.14.4\n"), 1)
        self.assertIn("GATE = (0, 14, 4)  # since 0.14.4", env.show(f"{SCRIPTS}/check-pr.py"))
        self.assertEqual(len(fake.gh("release", "create")), 1)
        for c in fake.calls:
            self.assertFalse({"--force", "-f", "--force-with-lease", "reset"} & set(c), c)

    def test_a_rerun_over_its_own_commit_still_refuses_when_main_moved(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = Env(tmp.name)
        with mock.patch.object(release, "run", Fake(env, checks_rc=1)), mock.patch.multiple(release, POLL=0), redirect_stdout(io.StringIO()):
            with self.assertRaises(release.Refuse):
                release.release(7, env.work, False)
        env.move_main()
        fake = Fake(env)
        with mock.patch.object(release, "run", fake), mock.patch.multiple(release, POLL=0), redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(release.Refuse, "main moved"):
                release.release(7, env.work, False)
        self.assertEqual(fake.gh("pr", "merge"), [])

    def test_a_head_that_is_not_version_only_is_not_reverted(self):
        env, fake, _, ok = self.go(checks_rc=1)  # the author's own head: the feat commit changes a gate line AND adds one
        self.assertEqual([c for c in fake.calls if c[:3] == ["git", "revert", "--no-edit"]], [])

    def test_dry_run_pushes_and_writes_nothing(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = Env(tmp.name)
        before = git(env.origin, "rev-parse", "feat", "release/0.14")
        fake, out = Fake(env), io.StringIO()
        with mock.patch.object(release, "run", fake), redirect_stdout(out):
            release.release(7, env.work, True)
        self.assertEqual(git(env.origin, "rev-parse", "feat", "release/0.14"), before)
        sha = re.search(r"local release commit ([0-9a-f]{40})", out.getvalue()).group(1)
        self.assertEqual(git(env.work, "log", "-1", "--format=%s", sha), "release: loopkit 0.14.4")
        self.assertEqual(git(env.work, "branch", "--show-current"), "main")
        self.assertIn("gh pr merge 7 --squash --match-head-commit", out.getvalue())
        self.assertIn("gh release create v0.14.4", out.getvalue())
        said = [l for l in out.getvalue().strip().splitlines() if not l.startswith("left on")]
        self.assertEqual(said[-1], "dry run: would release loopkit 0.14.4")
        self.assertNotIn("released loopkit", out.getvalue())
        for words in (("pr", "checks"), ("pr", "merge"), ("release", "create")):
            self.assertEqual(fake.gh(*words), [])

    def test_refuses_a_dirty_tree(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = Env(tmp.name)
        put(env.work, "stray.txt", "z\n")
        with mock.patch.object(release, "run", Fake(env)), self.assertRaisesRegex(release.Refuse, "dirty"):
            release.release(7, env.work, False)

    def test_refuses_without_unreleased(self):
        env, fake, _, ok = self.go(unreleased=False)
        self.assertFalse(ok)
        self.assertIn("Unreleased", self.err)
        self.assertEqual(fake.gh("pr", "merge"), [])

    def test_refuses_a_failing_check(self):
        env, fake, _, ok = self.go(checks_rc=1)
        self.assertFalse(ok)
        self.assertIn("check failed", self.err)
        self.assertEqual(fake.gh("pr", "merge"), [])

    def test_another_release_landing_during_ci_refuses(self):
        env, fake, _, ok = self.go(lands=1)
        self.assertFalse(ok)
        self.assertEqual(self.err, MOVED)
        self.assertEqual(fake.gh("release", "create"), [])


if __name__ == "__main__":
    unittest.main()
