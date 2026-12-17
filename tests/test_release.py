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
PUSH_MAIN = ["git", "push", "origin", "HEAD:refs/heads/main"]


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

    def __init__(self, root, unreleased=True, extra_tags=(), stray=False, go="7\n"):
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
            log = "# Changelog\n\n## Unreleased\n\nA change.\n\n### Upgrading from <prev>\n\nNothing.\n\n"
            log += "## 0.14.4\n\nStray.\n\n" if stray else ""
            put(self.seed, "CHANGELOG.md", log + "## 0.14.3\n\nOld.\n")
        with open(os.path.join(self.seed, SCRIPTS, "check-pr.py"), "a") as f:
            f.write("GATE = (0, 14, 99)  # set at merge\n")
        git(self.seed, "add", "-A")
        git(self.seed, "commit", "-q", "-m", "feat")
        git(self.seed, "push", "-q", "origin", "feat")
        git(self.seed, "checkout", "-q", "main")
        self.work = clone(self.origin, os.path.join(root, "work"))
        self.gofile = os.path.join(self.work, ".git", "loopkit-release-go")  # the L2's go; None writes none
        if go is not None:
            put(self.work, ".git/loopkit-release-go", go)
        self.moved = 0
        self.feat = git(self.origin, "rev-parse", "feat")

    def move_main(self):
        self.moved += 1
        git(self.seed, "checkout", "-q", "main")
        git(self.seed, "fetch", "-q", "origin")
        git(self.seed, "reset", "-q", "--hard", "origin/main")  # main may have moved since (a squash, a version commit)
        put(self.seed, f"m{self.moved}.txt", "y\n")
        git(self.seed, "add", "-A")
        git(self.seed, "commit", "-q", "-m", f"m{self.moved}")
        git(self.seed, "push", "-q", "origin", "main")

    def squash(self):
        m = clone(self.origin, os.path.join(self.root, f"merger{self.moved}"))
        git(m, "merge", "-q", "--squash", "origin/feat")
        git(m, "commit", "-q", "-m", "squash")
        git(m, "push", "-q", "origin", "main")
        return git(m, "rev-parse", "HEAD")

    def show(self, path, ref="main"):
        return git(self.origin, "show", f"{ref}:{path}")

    def tip(self, ref="main"):
        return git(self.origin, "rev-parse", ref)


class Fake:
    """The runner: real git, canned gh."""

    def __init__(self, env, checks_rc=0, moves=0, ci="success", reject=0, no_checks=False, squash=None, lose_ack=0, tag_race=False, next_go=None, **pr):
        self.env, self.checks_rc, self.moves, self.calls, self.squash = env, checks_rc, moves, [], squash
        self.next_go = next_go  # the L2 writes the go for the next PR while this release runs
        self.ci, self.reject, self.no_checks, self.pending = ci, reject, no_checks, 1
        self.lose_ack, self.tag_race = lose_ack, tag_race
        self.pr = {"baseRefName": "main", "isCrossRepository": False, "isDraft": False, "state": "OPEN", **pr}

    def __call__(self, cmd, cwd=None, timeout=None):
        self.calls.append(cmd)
        if cmd[0] == "git":
            if cmd == PUSH_MAIN and self.reject:
                self.reject -= 1
                self.env.move_main()  # main moves under the script: the plain push is rejected
            if cmd == PUSH_MAIN and self.lose_ack:
                self.lose_ack -= 1
                REAL_RUN(cmd, cwd, timeout)  # the push lands, the answer is lost
                return 1, "connection reset"
            return REAL_RUN(cmd, cwd, timeout)
        what = cmd[1:3]
        if what == ["pr", "view"]:
            fields = cmd[cmd.index("--json") + 1]
            if fields.startswith("headRefName"):
                return 0, json.dumps({"headRefName": "feat", "headRefOid": self.env.feat, **self.pr})
            if fields == "headRefOid":
                return 0, json.dumps({"headRefOid": self.env.feat})
            if fields == "mergeCommit":
                return 0, json.dumps({"mergeCommit": {"oid": self.squash}})
            return 0, json.dumps({"body": "x\n\n## Signal\n\nSuccess: the gate fires on a real repo\n\n## Other\n"})
        if what == ["pr", "checks"] and "--json" in cmd:
            return 0, "[]" if self.no_checks else '[{"name": "ci"}]'
        if what == ["pr", "checks"]:
            if self.moves:
                self.moves -= 1
                self.env.move_main()
            return self.checks_rc, ""
        if what == ["pr", "merge"]:
            self.squash = self.env.squash()
            return 0, ""
        if cmd[1] == "api" and cmd[2:3] == ["--paginate"] and cmd[3].endswith("/check-runs"):  # one JSON object per line, every page
            if self.ci == "raise":
                raise RuntimeError("gh exploded")
            if self.ci == "garbage":
                return 0, "not json"
            run = lambda c: json.dumps({"name": "ci", "status": "completed", "conclusion": c})
            if self.ci == "none":
                return 0, ""
            if self.ci == "pending" and self.pending:
                self.pending -= 1
                return 0, json.dumps({"name": "ci", "status": "in_progress", "conclusion": None})
            if self.ci == "skipped":
                return 0, run("skipped") + "\n" + run("skipped")
            if self.ci == "late_red":
                return 0, run("success") + "\n" + run("failure")  # the red run is on a later page
            return 0, run("failure" if self.ci == "failure" else "success")
        if cmd[1] == "api" and cmd[2:3] == ["--paginate"] and cmd[3].endswith("/status"):
            if self.tag_race:
                git(self.env.origin, "tag", "v0.14.4", self.env.feat)  # someone else tags 0.14.4 on another commit
            if self.ci == "status_red":
                return 0, json.dumps({"name": "deploy", "status": "completed", "conclusion": "failure"})
            return 0, ""
        if what == ["release", "create"]:
            if self.next_go:
                put(self.env.work, ".git/loopkit-release-go", self.next_go)
            return 0, ""
        raise AssertionError(f"unexpected {cmd}")

    def gh(self, *words):
        return [c for c in self.calls if c[0] == "gh" and c[1:1 + len(words)] == list(words)]

    def watches(self):
        return [c for c in self.calls if c[:3] == ["gh", "pr", "checks"] and "--watch" in c]

    def pushes(self):
        return [c for c in self.calls if c[:2] == ["git", "push"]]


class ReleaseTest(unittest.TestCase):
    def go(self, dry=False, setup=None, wait=5, env=None, fake=None, **kw):
        if env is None:
            tmp = tempfile.TemporaryDirectory()
            self.addCleanup(tmp.cleanup)
            env = Env(tmp.name, unreleased=kw.pop("unreleased", True), extra_tags=kw.pop("extra_tags", ()), stray=kw.pop("stray", False),
                      go=kw.pop("go", "7\n"))
        if setup:
            setup(env)
        fake = fake or Fake(env, **kw)
        out = io.StringIO()
        with mock.patch.object(release, "run", fake), mock.patch.multiple(release, POLL=0, HEAD_WAIT=wait), redirect_stdout(out):
            try:
                release.release(7, env.work, dry)
            except release.Refuse as e:
                self.err = str(e)
                return env, fake, out.getvalue(), False
        return env, fake, out.getvalue(), True

    def test_releases_without_touching_the_pr(self):
        env, fake, out, ok = self.go()
        self.assertTrue(ok, getattr(self, "err", ""))
        self.assertEqual(env.tip("feat"), env.feat)  # the PR branch is never pushed to
        self.assertEqual([c for c in fake.pushes() if "feat" in " ".join(c)], [])
        (merge,) = fake.gh("pr", "merge")
        self.assertIn("--squash", merge)
        self.assertEqual(merge[merge.index("--match-head-commit") + 1], env.feat)
        self.assertEqual(git(env.origin, "log", "-1", "--format=%s|%ae", "main"), f"release: loopkit 0.14.4|{EMAIL}")
        self.assertEqual(git(env.origin, "log", "-2", "--format=%s", "main").splitlines()[1], "squash")
        self.assertIn('"version": "0.14.4"', env.show(".claude-plugin/plugin.json"))
        self.assertIn('KIT = "0.14.4"', env.show(f"{SCRIPTS}/config.py"))
        log = env.show("CHANGELOG.md")
        self.assertIn("## 0.14.4\n", log)
        self.assertNotIn("Unreleased", log)
        self.assertIn("### Upgrading from 0.14.3\n", log)
        self.assertIn("GATE = (0, 14, 4)  # since 0.14.4", env.show(f"{SCRIPTS}/check-pr.py"))
        self.assertEqual(env.tip("release/0.14"), env.tip("main"))
        (create,) = fake.gh("release", "create")
        self.assertEqual(create[3], "v0.14.4")
        self.assertEqual(create[create.index("--target") + 1], env.tip("main"))
        self.assertIn("A change.", create[create.index("--notes") + 1])
        self.assertIn("Success: the gate fires", out)
        self.assertIn("gh release edit v0.14.4 --notes-file", out)
        self.assertEqual(fake.calls.index(PUSH_MAIN) < [i for i, c in enumerate(fake.calls) if c[:2] == ["gh", "api"]][0], True)
        self.assertLess([i for i, c in enumerate(fake.calls) if c[:2] == ["gh", "api"]][0], fake.calls.index(create))  # main's checks first
        for c in fake.calls:
            self.assertFalse({"--force", "-f", "--force-with-lease", "--mirror", "reset"} & set(c), c)
            self.assertFalse([a for a in c if a.startswith("+")], c)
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
        env, fake, _, ok = self.go(ci="failure")
        self.assertFalse(ok)
        self.assertEqual(git(env.work, "branch", "--show-current"), "main")
        self.assertEqual(git(env.work, "status", "--porcelain"), "")

    def test_n_comes_from_the_numeric_max_of_the_remote_v0_14_tags(self):
        env, fake, _, ok = self.go(extra_tags=("v0.14.9", "v0.14.10", "v0.15.20"), setup=lambda e: git(e.work, "tag", "v0.14.50"))
        self.assertTrue(ok, getattr(self, "err", ""))
        self.assertIn('"version": "0.14.11"', env.show(".claude-plugin/plugin.json"))

    def test_refuses_the_wrong_kind_of_pr(self):
        for kw, word in (({"baseRefName": "dev"}, "base"), ({"isCrossRepository": True}, "fork"), ({"isDraft": True}, "draft"),
                         ({"state": "CLOSED"}, "CLOSED")):
            with self.subTest(kw=kw):
                env, fake, _, ok = self.go(**kw)
                self.assertFalse(ok)
                self.assertIn(word, self.err)
                self.assertEqual(fake.gh("pr", "merge"), [])
                self.assertEqual(git(env.work, "branch", "--show-current"), "main")

    def test_refuses_a_dirty_tree(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = Env(tmp.name)
        put(env.work, "stray.txt", "z\n")
        with mock.patch.object(release, "run", Fake(env)), self.assertRaisesRegex(release.Refuse, "dirty"):
            release.release(7, env.work, False)

    def test_a_head_without_origin_main_refuses_before_anything(self):
        env, fake, _, ok = self.go(setup=lambda e: e.move_main())
        self.assertFalse(ok)
        self.assertEqual(self.err, MOVED)
        self.assertEqual(fake.watches(), [])
        self.assertEqual(fake.gh("pr", "merge"), [])

    def test_main_moving_during_ci_refuses_before_the_merge(self):
        env, fake, _, ok = self.go(moves=1)
        self.assertFalse(ok)
        self.assertEqual(self.err, MOVED)
        self.assertEqual(fake.gh("pr", "merge"), [])

    def test_refuses_without_unreleased(self):
        env, fake, _, ok = self.go(unreleased=False)
        self.assertFalse(ok)
        self.assertIn("Unreleased", self.err)
        self.assertEqual(fake.gh("pr", "merge"), [])

    def test_a_stray_version_heading_refuses(self):
        env, fake, _, ok = self.go(stray=True)
        self.assertFalse(ok)
        self.assertIn("## 0.14.4", self.err)
        self.assertEqual(fake.watches(), [])

    def test_a_failing_pr_check_never_merges(self):
        env, fake, _, ok = self.go(checks_rc=1)
        self.assertFalse(ok)
        self.assertIn("check failed", self.err)
        self.assertEqual(fake.gh("pr", "merge"), [])

    def test_zero_pr_checks_refuse(self):
        env, fake, _, ok = self.go(no_checks=True, wait=0)
        self.assertFalse(ok)
        self.assertIn("no checks", self.err)
        self.assertEqual(fake.gh("pr", "merge"), [])

    def test_a_push_rejected_once_is_redone_on_the_new_main(self):
        env, fake, _, ok = self.go(reject=1)
        self.assertTrue(ok, getattr(self, "err", ""))
        self.assertEqual(fake.calls.count(PUSH_MAIN), 2)
        self.assertEqual(git(env.origin, "log", "--format=%s", "main").splitlines().count("release: loopkit 0.14.4"), 1)
        self.assertEqual(git(env.origin, "log", "-2", "--format=%s", "main").splitlines()[1], "m1")  # on top of the moved main
        self.assertEqual(len(fake.gh("release", "create")), 1)

    def test_a_push_rejected_twice_refuses_with_the_recovery_line(self):
        env, fake, _, ok = self.go(reject=2)
        self.assertFalse(ok)
        self.assertIn("release.py", self.err)
        self.assertIn("run it again", self.err)
        self.assertEqual(fake.gh("release", "create"), [])
        self.assertEqual(git(env.work, "branch", "--show-current"), "main")

    def test_red_checks_on_main_mean_no_tag(self):
        env, fake, _, ok = self.go(ci="failure")
        self.assertFalse(ok)
        self.assertIn("ci", self.err)
        self.assertEqual(fake.gh("release", "create"), [])
        self.assertEqual(env.tip("release/0.14"), git(env.origin, "rev-parse", "v0.14.3"))  # release/0.14 not moved either
        self.assertEqual([c for c in fake.pushes() if "release/0.14" in " ".join(c)], [])

    def test_no_checks_on_main_mean_no_tag(self):
        env, fake, _, ok = self.go(ci="none", wait=0)
        self.assertFalse(ok)
        self.assertIn("no checks", self.err)
        self.assertEqual(fake.gh("release", "create"), [])

    def test_pending_checks_on_main_are_waited_for(self):
        env, fake, _, ok = self.go(ci="pending")
        self.assertTrue(ok, getattr(self, "err", ""))
        self.assertEqual(len([c for c in fake.gh("api") if c[3].endswith("/check-runs")]), 2)

    def test_every_page_of_runs_and_the_statuses_are_read(self):
        env, fake, _, ok = self.go()
        self.assertTrue(ok, getattr(self, "err", ""))
        self.assertTrue(fake.gh("api"))
        for c in fake.gh("api"):
            self.assertEqual(c[2], "--paginate")
        self.assertEqual(sorted(c[3].rsplit("/", 1)[1] for c in fake.gh("api")), ["check-runs", "status"])
        for ci, word in (("late_red", "ci"), ("status_red", "deploy"), ("skipped", "skipped")):
            with self.subTest(ci=ci):
                env, fake, _, ok = self.go(ci=ci)
                self.assertFalse(ok)
                self.assertIn(word, self.err)
                self.assertEqual(fake.gh("release", "create"), [])

    def test_a_push_that_lands_but_reports_failure_is_not_redone(self):
        env, fake, _, ok = self.go(lose_ack=1)
        self.assertTrue(ok, getattr(self, "err", ""))
        self.assertEqual(fake.calls.count(PUSH_MAIN), 1)
        self.assertEqual(git(env.origin, "log", "--format=%s", "main").splitlines().count("release: loopkit 0.14.4"), 1)
        self.assertEqual(len(fake.gh("release", "create")), 1)

    def test_any_failure_after_the_push_names_the_untagged_commit(self):
        for ci in ("garbage", "raise", "failure", "none"):
            with self.subTest(ci=ci):
                env, fake, _, ok = self.go(ci=ci, wait=0)
                self.assertFalse(ok)
                self.assertIn(f"main has {env.tip('main')} untagged; run release.py 7 again", self.err)
                self.assertEqual(fake.gh("release", "create"), [])

    def test_a_tag_taken_meanwhile_on_another_commit_refuses(self):
        env, fake, _, ok = self.go(tag_race=True)
        self.assertFalse(ok)
        self.assertIn("v0.14.4", self.err)
        self.assertIn("untagged", self.err)
        self.assertEqual(fake.gh("release", "create"), [])

    def test_the_self_check_reads_the_commit_that_is_pushed(self):
        def setup(env):  # a pre-commit hook that adds a line to the commit
            hook = os.path.join(env.work, ".git", "hooks", "pre-commit")
            put(env.work, ".git/hooks/pre-commit", f"#!/bin/sh\necho 'import os' >> {SCRIPTS}/config.py\ngit add {SCRIPTS}/config.py\n")
            os.chmod(hook, 0o755)

        env, fake, _, ok = self.go(setup=setup)
        self.assertFalse(ok)
        self.assertIn("config.py", self.err)
        self.assertEqual(fake.calls.count(PUSH_MAIN), 0)

    def test_resume_from_a_merged_pr_writes_the_version_commit(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = Env(tmp.name)
        squash = env.squash()  # the PR merged, then the earlier run died
        env, fake, _, ok = self.go(env=env, state="MERGED", squash=squash)
        self.assertTrue(ok, getattr(self, "err", ""))
        self.assertEqual(fake.gh("pr", "merge"), [])
        self.assertEqual(fake.watches(), [])
        self.assertEqual(git(env.origin, "log", "-2", "--format=%s", "main").splitlines(), ["release: loopkit 0.14.4", "squash"])
        self.assertEqual(len(fake.gh("release", "create")), 1)

    def test_resume_from_a_version_commit_without_its_tag_only_waits_and_tags(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env, first, _, ok = self.go(env=Env(tmp.name), ci="failure")
        self.assertFalse(ok)
        version = env.tip("main")
        env, fake, _, ok = self.go(env=env, state="MERGED", squash=first.squash)
        self.assertTrue(ok, getattr(self, "err", ""))
        self.assertEqual(fake.pushes()[0][2:], ["origin", f"{version}:refs/heads/release/0.14"])  # no new commit, no push to main
        self.assertEqual(env.tip("main"), version)
        (create,) = fake.gh("release", "create")
        self.assertEqual(create[create.index("--target") + 1], version)
        self.assertEqual(create[3], "v0.14.4")

    def test_resume_with_nothing_to_resume_refuses(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = Env(tmp.name)
        env, fake, _, ok = self.go(env=env, state="MERGED", squash=env.tip("main"))  # not the PR's squash: no `## Unreleased` on main
        self.assertFalse(ok)
        self.assertEqual(fake.gh("release", "create"), [])

    def test_a_version_commit_that_changes_another_line_is_refused_before_any_push(self):
        real = release.set_version

        def sneaky(repo, n):
            notes = real(repo, n)
            with open(os.path.join(repo, SCRIPTS, "config.py"), "a") as f:
                f.write("import os\n")
            return notes

        with mock.patch.object(release, "set_version", sneaky):
            env, fake, _, ok = self.go()
        self.assertFalse(ok)
        self.assertIn("config.py", self.err)
        self.assertEqual(fake.calls.count(PUSH_MAIN), 0)
        self.assertEqual(fake.gh("release", "create"), [])
        self.assertEqual(git(env.work, "status", "--porcelain"), "")

    def test_a_moved_version_line_is_refused(self):
        real = release.set_version

        def sneaky(repo, n):
            notes = real(repo, n)
            path = os.path.join(repo, SCRIPTS, "config.py")
            with open(path) as f:
                text = f.read()
            with open(path, "w") as f:
                f.write("import os\n" + text)  # the KIT line itself is untouched, a line is added
            return notes

        with mock.patch.object(release, "set_version", sneaky):
            env, fake, _, ok = self.go()
        self.assertFalse(ok)
        self.assertEqual(fake.calls.count(PUSH_MAIN), 0)

    def test_dry_run_pushes_and_merges_nothing(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = Env(tmp.name)
        before = git(env.origin, "rev-parse", "feat", "main", "release/0.14")
        env, fake, out, ok = self.go(dry=True, env=env)
        self.assertTrue(ok, getattr(self, "err", ""))
        self.assertEqual(git(env.origin, "rev-parse", "feat", "main", "release/0.14"), before)
        self.assertEqual(fake.pushes(), [])
        for words in (("pr", "merge"), ("release", "create")):
            self.assertEqual(fake.gh(*words), [])
        self.assertIn("gh pr merge 7 --squash --match-head-commit " + env.feat, out)
        self.assertIn("gh release create v0.14.4", out)
        said = [l for l in out.strip().splitlines() if not l.startswith("left on")]
        self.assertEqual(said[-1], "dry run: would release loopkit 0.14.4")
        self.assertNotIn("released loopkit", out)
        self.assertEqual(git(env.work, "branch", "--show-current"), "main")
        self.assertEqual(git(env.work, "status", "--porcelain"), "")

    # the L2's go: <git common dir>/loopkit-release-go holds the one PR number that may be released
    def refused_without_go(self, why, **kw):
        env, fake, _, ok = self.go(**kw)
        self.assertFalse(ok)
        self.assertEqual(self.err, why)
        self.assertEqual(fake.gh("pr", "merge"), [])
        self.assertEqual(fake.pushes(), [])
        self.assertEqual(fake.gh("release", "create"), [])
        self.assertEqual(env.tip("main"), git(env.origin, "rev-parse", "v0.14.3"))  # main is as it was
        return env, fake

    def test_no_go_file_refuses_before_any_merge_or_push(self):
        _, fake = self.refused_without_go("no go for #7: ask the L2", go=None)
        self.assertEqual(fake.watches(), [])

    def test_an_empty_or_unreadable_go_refuses(self):
        for text in ("", " \n", "seven\n"):
            with self.subTest(text=text):
                self.refused_without_go("no go for #7: ask the L2", go=text)

        def as_dir(env):  # unreadable: the path is a folder
            os.remove(env.gofile)
            os.mkdir(env.gofile)

        self.refused_without_go("no go for #7: ask the L2", setup=as_dir)

    def test_a_go_for_another_pr_refuses_naming_both(self):
        self.refused_without_go("no go for #7: ask the L2 (the go names #9)", go="9\n")
        self.refused_without_go("no go for #7: ask the L2 (the go names #70)", go="70")  # not a prefix match

    def test_the_go_may_be_written_with_a_hash_and_whitespace(self):
        for text in ("#7", " 7\n", "#7\n", "7", "\t#7  \n\n"):
            with self.subTest(text=text):
                env, _, _, ok = self.go(go=text)
                self.assertTrue(ok, getattr(self, "err", ""))

    def test_the_go_is_removed_after_the_tag_and_the_release(self):
        env, fake, _, ok = self.go()
        self.assertTrue(ok, getattr(self, "err", ""))
        self.assertEqual(len(fake.gh("release", "create")), 1)
        self.assertFalse(os.path.lexists(env.gofile))

    def test_a_go_the_l2_wrote_for_the_next_pr_during_the_run_survives(self):
        env, _, _, ok = self.go(next_go="8\n")
        self.assertTrue(ok, getattr(self, "err", ""))
        with open(env.gofile) as f:
            self.assertEqual(f.read(), "8\n")

    def test_a_run_that_stops_before_the_tag_keeps_the_go(self):
        for kw in ({"ci": "failure"}, {"checks_rc": 1}):
            with self.subTest(kw=kw):
                env, fake, _, ok = self.go(**kw)
                self.assertFalse(ok)
                self.assertEqual(fake.gh("release", "create"), [])
                with open(env.gofile) as f:
                    self.assertEqual(f.read(), "7\n")

    def test_resume_needs_the_go_too_and_removes_it(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = Env(tmp.name, go=None)
        squash = env.squash()
        env, fake, _, ok = self.go(env=env, state="MERGED", squash=squash)  # no go: no version commit
        self.assertFalse(ok)
        self.assertEqual(self.err, "no go for #7: ask the L2")
        self.assertEqual(env.tip("main"), squash)
        self.assertEqual(fake.pushes(), [])
        put(env.work, ".git/loopkit-release-go", "7\n")
        env, fake, _, ok = self.go(env=env, state="MERGED", squash=squash)
        self.assertTrue(ok, getattr(self, "err", ""))
        self.assertFalse(os.path.lexists(env.gofile))

    def test_go_is_read_from_the_common_dir_of_a_linked_worktree(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = Env(tmp.name)
        wt = os.path.join(tmp.name, "wt")
        git(env.work, "worktree", "add", "-q", "--detach", wt, "origin/main")
        out = io.StringIO()
        with mock.patch.object(release, "run", Fake(env)), mock.patch.multiple(release, POLL=0, HEAD_WAIT=5), redirect_stdout(out):
            release.release(7, wt, False)
        self.assertFalse(os.path.lexists(env.gofile))

    def test_dry_run_needs_no_go_and_says_so(self):
        for go, line in ((None, "go: none"), ("9\n", "go: #9"), ("#7", "go: #7"), ("", "go: none")):
            with self.subTest(go=go):
                env, fake, out, ok = self.go(dry=True, go=go)
                self.assertTrue(ok, getattr(self, "err", ""))
                self.assertIn(line + "\n", out)
                said = [l for l in out.strip().splitlines() if not l.startswith("left on")]
                self.assertEqual(said[-1], "dry run: would release loopkit 0.14.4")
                self.assertEqual(fake.pushes(), [])
                self.assertEqual(os.path.lexists(env.gofile), go is not None)  # a dry run removes nothing


if __name__ == "__main__":
    unittest.main()
