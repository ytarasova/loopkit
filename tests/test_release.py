"""scripts/release.py against a scratch repo with a bare origin; `gh` is faked through the runner, nothing touches GitHub."""
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("release", os.environ.get("RELEASE_PY") or os.path.join(ROOT, "scripts", "release.py"))  # RELEASE_PY: a mutant copy
release = importlib.util.module_from_spec(spec)  # pyright: ignore[reportArgumentType]  # the file exists, so the spec does
spec.loader.exec_module(release)  # pyright: ignore[reportOptionalMemberAccess]  # and so does its loader
REAL_RUN = release.run
EMAIL = "fixture@example.invalid"
SCRIPTS = "skills/write-goal/scripts"
PUSH_MAIN = ["git", "push", "origin", "HEAD:refs/heads/main"]
REPO = "acme/kit"
with open(os.path.join(ROOT, "changelog.d", "scriv.ini")) as _f:
    SCRIV_INI = _f.read()  # the repo's own config, so the tests run the real tool with the real settings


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

    def __init__(self, root, unreleased=True, extra_tags=(), stray=False, fragment=False):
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
        put(self.seed, "CHANGELOG.md", "# Changelog\n\n<!-- scriv-insert-here -->\n\n## 0.14.3\n\nOld.\n")
        put(self.seed, "changelog.d/scriv.ini", SCRIV_INI)
        for i in (1, 2, 3):
            put(self.seed, f"f{i}.txt", "x\n")
            git(self.seed, "add", "-A")
            git(self.seed, "commit", "-q", "-m", f"c{i} (#{i})")  # already released: never in a later release's notes
            git(self.seed, "tag", f"v0.14.{i}")
        for t in extra_tags:
            put(self.seed, f"{t}.txt", "x\n")
            git(self.seed, "add", "-A")
            git(self.seed, "commit", "-q", "-m", t)
            git(self.seed, "tag", t)
        git(self.seed, "push", "-q", "origin", "main", "--tags", "main:refs/heads/release/0.14")
        git(self.seed, "checkout", "-q", "-b", "feat")
        if unreleased:
            log = "# Changelog\n\n<!-- scriv-insert-here -->\n\n## Unreleased\n\nA change.\n\n### Upgrading from <prev>\n\nNothing.\n\n"
            log += "## 0.14.4\n\nStray.\n\n" if stray else ""
            put(self.seed, "CHANGELOG.md", log + "## 0.14.3\n\nOld.\n")
        if fragment:
            put(self.seed, "changelog.d/feat.md", "A fragment change.\n\n| Change | Where |\n| --- | --- |\n| row feat | `feat.py` |\n\n### Upgrading from <prev>\n\nFragment upgrade.\n")
        with open(os.path.join(self.seed, SCRIPTS, "check-pr.py"), "a") as f:
            f.write("GATE = (0, 14, 99)  # set at merge\n")
        git(self.seed, "add", "-A")
        git(self.seed, "commit", "-q", "-m", "feat")
        git(self.seed, "push", "-q", "origin", "feat")
        git(self.seed, "checkout", "-q", "main")
        self.work = clone(self.origin, os.path.join(root, "work"))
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

    def add_pr(self, branch, text):
        """Another PR branch, cut from the original main, whose only change is one fragment file."""
        git(self.seed, "checkout", "-q", "-b", branch, "v0.14.3")
        put(self.seed, f"changelog.d/{branch}.md", text)
        git(self.seed, "add", "-A")
        git(self.seed, "commit", "-q", "-m", branch)
        git(self.seed, "push", "-q", "origin", branch)
        git(self.seed, "checkout", "-q", "main")

    def squash(self, msg="squash", branch="feat"):
        m = clone(self.origin, os.path.join(self.root, f"merger{self.moved}-{branch}"))
        git(m, "merge", "-q", "--squash", f"origin/{branch}")
        git(m, "commit", "-q", "-m", msg)
        git(m, "push", "-q", "origin", "main")
        return git(m, "rev-parse", "HEAD")

    def commit_main(self, msg, files=None):
        """Another commit on origin/main with this subject (and these files, if given)."""
        self.moved += 1
        git(self.seed, "checkout", "-q", "main")
        git(self.seed, "fetch", "-q", "origin")
        git(self.seed, "reset", "-q", "--hard", "origin/main")
        for path, text in (files or {f"n{self.moved}.txt": "z\n"}).items():
            put(self.seed, path, text)
        git(self.seed, "add", "-A")
        git(self.seed, "commit", "-q", "-m", msg)
        git(self.seed, "push", "-q", "origin", "main")
        return git(self.seed, "rev-parse", "HEAD")

    def show(self, path, ref="main"):
        return git(self.origin, "show", f"{ref}:{path}")

    def tip(self, ref="main"):
        return git(self.origin, "rev-parse", ref)


class Fake:
    """The runner: real git, canned gh."""

    def __init__(self, env, checks_rc=0, moves=0, ci="success", reject=0, no_checks=False, squash=None, lose_ack=0, tag_race=False,
                 mergeable=("MERGEABLE",), labels=(), hold_in_checks=False, **pr):
        self.env, self.checks_rc, self.moves, self.calls, self.squash = env, checks_rc, moves, [], squash
        self.mergeable = list(mergeable)  # what GitHub answers, one per ask; the last one repeats
        self.labels = labels  # label names, or "fail" | "timeout" | "garbage" | "empty" | "null" | "obj" for an unreadable answer
        self.hold_in_checks = hold_in_checks  # the L2 sets `hold` while the checks wait runs
        self.timeouts = []
        self.ci, self.reject, self.no_checks, self.pending = ci, reject, no_checks, 1
        self.lose_ack, self.tag_race = lose_ack, tag_race
        self.pr = {"baseRefName": "main", "isCrossRepository": False, "isDraft": False, "state": "OPEN", **pr}

    def __call__(self, cmd, cwd=None, timeout=None):
        self.calls.append(cmd)
        self.timeouts.append(timeout)
        if cmd[0] == "git":
            if cmd == PUSH_MAIN and self.reject:
                self.reject -= 1
                self.env.move_main()  # main moves under the script: the plain push is rejected
            if cmd == PUSH_MAIN and self.lose_ack:
                self.lose_ack -= 1
                REAL_RUN(cmd, cwd, timeout)  # the push lands, the answer is lost
                return 1, "connection reset"
            return REAL_RUN(cmd, cwd, timeout)
        if cmd[0] == "uvx":  # the real changelog tool: never faked
            return REAL_RUN(cmd, cwd, timeout)
        what = cmd[1:3]
        if what == ["pr", "view"]:
            fields = cmd[cmd.index("--json") + 1]
            if fields == "mergeable":
                return 0, json.dumps({"mergeable": self.mergeable.pop(0) if len(self.mergeable) > 1 else self.mergeable[0]})
            if fields.startswith("headRefName"):
                return 0, json.dumps({"headRefName": "feat", "headRefOid": self.env.feat, **self.pr})
            if fields == "headRefOid":
                return 0, json.dumps({"headRefOid": self.env.feat})
            if fields == "mergeCommit":
                return 0, json.dumps({"mergeCommit": {"oid": self.squash}})
            if fields == "labels":
                if self.labels == "fail":
                    return 1, "gh: boom"
                if self.labels == "timeout":
                    return 124, "timed out"
                if self.labels == "garbage":
                    return 0, "not json"
                if self.labels in ("empty", "null", "obj"):
                    return 0, {"empty": "", "null": "null", "obj": "{}"}[self.labels]
                return 0, json.dumps({"labels": [{"name": n} for n in self.labels]})
            return 0, json.dumps({"body": "x\n\n## Signal\n\nSuccess: the gate fires on a real repo\n\n## Other\n"})
        if what == ["pr", "checks"] and "--json" in cmd:
            return 0, "[]" if self.no_checks else '[{"name": "ci"}]'
        if what == ["pr", "checks"]:
            if self.hold_in_checks:
                self.labels = ("hold",)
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
            return 0, ""
        raise AssertionError(f"unexpected {cmd}")

    def gh(self, *words):
        return [c for c in self.calls if c[0] == "gh" and c[1:1 + len(words)] == list(words)]

    def watches(self):
        return [c for c in self.calls if c[:3] == ["gh", "pr", "checks"] and "--watch" in c]

    def pushes(self):
        return [c for c in self.calls if c[:2] == ["git", "push"]]


class ReleaseTest(unittest.TestCase):
    def go(self, dry=False, setup=None, wait=5, env=None, fake=None, full=True, **kw):
        if env is None:
            tmp = tempfile.TemporaryDirectory()
            self.addCleanup(tmp.cleanup)
            env = Env(tmp.name, unreleased=kw.pop("unreleased", True), extra_tags=kw.pop("extra_tags", ()), stray=kw.pop("stray", False),
                      fragment=kw.pop("fragment", False))
        if setup:
            setup(env)
        fake = fake or Fake(env, **kw)
        out = io.StringIO()
        with mock.patch.object(release, "run", fake), mock.patch.multiple(release, POLL=0, HEAD_WAIT=wait), \
                mock.patch.dict(os.environ, {"GITHUB_REPOSITORY": REPO}), redirect_stdout(out):
            try:
                release.release(7, env.work, dry, full=full)
            except release.Refuse as e:
                self.err = str(e)
                return env, fake, out.getvalue(), False
        return env, fake, out.getvalue(), True

    def pm(self, env, fake=None, publish=True):
        """The workflow's two steps against a scratch repo: (sha or None, fake, ok)."""
        fake = fake or Fake(env)
        self.sha = None
        with mock.patch.object(release, "run", fake), mock.patch.multiple(release, POLL=0), \
                mock.patch.dict(os.environ, {"GITHUB_REPOSITORY": REPO}), redirect_stdout(io.StringIO()):
            try:
                self.sha = release.post_merge_version(env.work)
                if self.sha and publish:
                    release.post_merge_publish(env.work, self.sha)
            except release.Refuse as e:
                self.err = str(e)
                return None, fake, False
        return self.sha, fake, True

    def assert_repo_and_timeout(self, fake):
        gh = [c for c in fake.calls if c[0] == "gh"]
        self.assertTrue(gh)
        for c in gh:
            if c[1] == "api":
                self.assertTrue(c[-2].startswith(f"repos/{REPO}/") or c[3].startswith(f"repos/{REPO}/"), c)
            else:
                self.assertEqual(c[c.index("--repo") + 1], REPO, c)
        self.assertTrue(all(fake.timeouts), [c for c, t in zip(fake.calls, fake.timeouts) if not t])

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
            self.mine = git(env.work, "rev-parse", "feat")  # pyright: ignore[reportAttributeAccessIssue]  # a test's own scratch attribute

        env, fake, _, ok = self.go(setup=setup)
        self.assertTrue(ok)
        self.assertEqual(git(env.work, "rev-parse", "feat"), self.mine)  # pyright: ignore[reportAttributeAccessIssue]  # set in setup above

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
                env, fake, _, ok = self.go(**kw)  # pyright: ignore[reportArgumentType]  # kw is a PR field or two, spread into go's **kw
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

    def test_a_head_behind_main_but_mergeable_and_green_is_squashed(self):  # UC2
        env, fake, out, ok = self.go(setup=lambda e: e.move_main(), full=False)
        self.assertTrue(ok, getattr(self, "err", ""))
        self.assertEqual(len(fake.watches()), 1)
        (merge,) = fake.gh("pr", "merge")
        self.assertEqual(merge[merge.index("--match-head-commit") + 1], env.feat)
        self.assertEqual(git(env.origin, "log", "-1", "--format=%s", "main"), "squash")
        self.assertEqual(git(env.origin, "log", "-2", "--format=%s", "main").splitlines()[1], "m1")
        self.assertEqual(git(env.origin, "merge-base", "feat", "main~1"), git(env.origin, "rev-parse", "v0.14.3"))  # feat never had m1

    def test_main_moving_during_ci_does_not_stop_the_merge(self):
        env, fake, _, ok = self.go(moves=1)
        self.assertTrue(ok, getattr(self, "err", ""))
        self.assertEqual(len(fake.gh("pr", "merge")), 1)

    def test_a_conflicting_pr_refuses_with_a_clear_line_before_waiting_or_merging(self):
        env, fake, _, ok = self.go(mergeable=("CONFLICTING",))
        self.assertFalse(ok)
        self.assertIn("conflicts with main", self.err)
        self.assertIn("merge origin/main into it", self.err)
        self.assertEqual(fake.watches(), [])
        self.assertEqual(fake.gh("pr", "merge"), [])
        self.assertEqual(git(env.work, "branch", "--show-current"), "main")

    def test_a_conflict_that_appears_while_the_checks_run_refuses_before_the_merge(self):
        env, fake, _, ok = self.go(mergeable=("MERGEABLE", "CONFLICTING"))
        self.assertFalse(ok)
        self.assertIn("conflicts with main", self.err)
        self.assertEqual(len(fake.watches()), 1)
        self.assertEqual(fake.gh("pr", "merge"), [])

    def test_unknown_mergeable_is_retried_then_bounded(self):
        env, fake, _, ok = self.go(mergeable=("UNKNOWN", "UNKNOWN", "MERGEABLE"))
        self.assertTrue(ok, getattr(self, "err", ""))
        env, fake, _, ok = self.go(mergeable=("UNKNOWN",))
        self.assertFalse(ok)
        self.assertIn("UNKNOWN", self.err)
        self.assertEqual(fake.gh("pr", "merge"), [])
        self.assertEqual(len([c for c in fake.calls if c[:3] == ["gh", "pr", "view"] and "mergeable" in c]), release.MERGEABLE_TRIES)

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

    # --- the L2's hold label ---

    def test_a_held_pr_is_refused_before_the_checks_the_merge_and_any_push(self):
        env, fake, _, ok = self.go(labels=("bug", "hold"))
        self.assertFalse(ok)
        self.assertEqual(self.err, "PR #7 is on hold: ask the L2")
        self.assertEqual(fake.watches(), [])
        self.assertEqual(fake.gh("pr", "merge"), [])
        self.assertEqual(fake.pushes(), [])
        (call,) = fake.gh("pr", "view", "7", "--json", "labels")
        self.assertEqual(call[call.index("--repo") + 1], REPO)

    def test_the_hold_is_read_before_any_git_fetch(self):
        env, fake, _, ok = self.go(labels=("hold",))
        self.assertFalse(ok)
        self.assertEqual([c for c in fake.calls if c[:2] == ["git", "fetch"]], [])

    def test_hold_matches_in_any_case(self):
        env, fake, _, ok = self.go(labels=("Hold",))
        self.assertFalse(ok)
        self.assertEqual(self.err, "PR #7 is on hold: ask the L2")

    def test_a_hold_set_during_the_checks_wait_stops_the_merge(self):
        env, fake, _, ok = self.go(hold_in_checks=True)
        self.assertFalse(ok)
        self.assertEqual(self.err, "PR #7 is on hold: ask the L2")
        self.assertEqual(len(fake.watches()), 1)
        self.assertEqual(fake.gh("pr", "merge"), [])
        self.assertEqual(fake.pushes(), [])

    def test_an_unheld_pr_proceeds(self):
        env, fake, _, ok = self.go(labels=("bug", "holdfast"))  # only the exact label counts
        self.assertTrue(ok, getattr(self, "err", ""))
        self.assertEqual(len(fake.gh("pr", "merge")), 1)
        names = [c[1:3] + [c[c.index("--json") + 1] if "--json" in c else ""] for c in fake.calls if c[0] == "gh"]
        self.assertLess(names.index(["pr", "view", "labels"]), names.index(["pr", "checks", ""]))
        self.assert_repo_and_timeout(fake)

    def test_unreadable_labels_refuse(self):
        for how in ("fail", "timeout", "garbage", "empty", "null", "obj"):
            with self.subTest(how=how):
                env, fake, _, ok = self.go(labels=how)
                self.assertFalse(ok)
                self.assertEqual(self.err, "PR #7: cannot read its labels, so it may be on hold: ask the L2")
                self.assertEqual(fake.watches(), [])
                self.assertEqual(fake.gh("pr", "merge"), [])
                self.assertEqual(fake.pushes(), [])

    def test_dry_run_prints_the_hold_line_and_goes_on(self):
        for labels, word in (((), "no"), (("hold",), "yes"), ("fail", "unknown")):
            with self.subTest(labels=labels):
                env, fake, out, ok = self.go(dry=True, labels=labels)
                self.assertTrue(ok, getattr(self, "err", ""))
                self.assertIn(f"hold: {word}\n", out)
                self.assertIn("gh pr merge 7 --squash", out)
                self.assertEqual(fake.gh("pr", "merge"), [])

    def test_post_merge_never_reads_labels(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = Env(tmp.name)
        env.squash("feat (#11)")
        sha, fake, ok = self.pm(env, Fake(env, labels=("hold",)))
        self.assertTrue(ok, getattr(self, "err", ""))
        self.assertEqual(fake.gh("pr", "view"), [])

    # --- the workflow's side: release.py --post-merge version | publish ---

    def test_post_merge_makes_the_version_commit_and_tag(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = Env(tmp.name)
        env.squash("feat (#11)")
        sha, fake, ok = self.pm(env)
        self.assertTrue(ok, getattr(self, "err", ""))
        self.assertEqual(sha, env.tip("main"))
        self.assertEqual(git(env.origin, "log", "-1", "--format=%s|%ae", "main"), f"release: loopkit 0.14.4|{EMAIL}")
        self.assertIn('"version": "0.14.4"', env.show(".claude-plugin/plugin.json"))
        self.assertIn('KIT = "0.14.4"', env.show(f"{SCRIPTS}/config.py"))
        self.assertIn("GATE = (0, 14, 4)  # since 0.14.4", env.show(f"{SCRIPTS}/check-pr.py"))
        log = env.show("CHANGELOG.md")
        self.assertIn("## 0.14.4\n", log)
        self.assertNotIn("Unreleased", log)
        self.assertEqual(env.tip("v0.14.4^{commit}"), sha)
        self.assertEqual(env.tip("release/0.14"), sha)
        (create,) = fake.gh("release", "create")
        self.assertEqual(create[3], "v0.14.4")
        self.assertIn("--latest", create)
        self.assertIn("A change.", create[create.index("--notes") + 1])
        for c in fake.calls:
            self.assertFalse({"--force", "-f", "--force-with-lease", "--mirror"} & set(c), c)
        self.assert_repo_and_timeout(fake)

    def test_post_merge_without_unreleased_releases_nothing(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = Env(tmp.name, unreleased=False)
        env.squash("docs only (#11)")
        tags, tip = git(env.origin, "tag"), env.tip("main")
        sha, fake, ok = self.pm(env)
        self.assertTrue(ok, getattr(self, "err", ""))
        self.assertIsNone(sha)
        self.assertEqual((git(env.origin, "tag"), env.tip("main")), (tags, tip))
        self.assertEqual(fake.pushes(), [])
        self.assertEqual(fake.gh("release"), [])

    def test_the_version_commit_itself_releases_nothing(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = Env(tmp.name)
        env.squash("feat (#11)")
        sha, _, ok = self.pm(env)
        self.assertTrue(ok)
        again, fake, ok = self.pm(env)  # the run its own push would start
        self.assertTrue(ok, getattr(self, "err", ""))
        self.assertIsNone(again)
        self.assertEqual((env.tip("main"), fake.pushes(), fake.gh("release")), (sha, [], []))

    def test_a_release_subject_never_releases_even_with_unreleased_left(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = Env(tmp.name)
        env.squash("feat (#11)")
        env.commit_main("release: loopkit 0.14.9")
        tip = env.tip("main")
        sha, fake, ok = self.pm(env)
        self.assertTrue(ok, getattr(self, "err", ""))
        self.assertIsNone(sha)
        self.assertEqual((env.tip("main"), fake.pushes()), (tip, []))

    def test_a_pr_titled_release_loopkit_notes_is_not_a_version_commit(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = Env(tmp.name)
        env.squash("release: loopkit notes (#11)")
        sha, fake, ok = self.pm(env)
        self.assertTrue(ok, getattr(self, "err", ""))
        self.assertEqual(sha, env.tip("main"))
        self.assertEqual(git(env.origin, "log", "-1", "--format=%s", "main"), "release: loopkit 0.14.4")

    def test_two_squash_commits_since_the_last_tag_release_as_one_version(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = Env(tmp.name)
        env.squash("feat (#11)")
        env.commit_main("second change (#12)")
        sha, fake, ok = self.pm(env)
        self.assertTrue(ok, getattr(self, "err", ""))
        subjects = git(env.origin, "log", "--format=%s", "main").splitlines()
        self.assertEqual(subjects.count("release: loopkit 0.14.4"), 1)
        self.assertNotIn("release: loopkit 0.14.5", subjects)
        (create,) = fake.gh("release", "create")
        notes = create[create.index("--notes") + 1]
        self.assertIn("#11", notes)
        self.assertIn("#12", notes)
        self.assertNotIn("#3", notes)  # released before the last tag
        self.assertNotIn("#1,", notes)

    def test_post_merge_diff_self_check_refuses_an_extra_changed_line(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = Env(tmp.name)
        env.squash("feat (#11)")
        real, tip = release.set_version, env.tip("main")

        def sneaky(repo, n):
            notes = real(repo, n)
            with open(os.path.join(repo, SCRIPTS, "config.py"), "a") as f:
                f.write("import os\n")
            return notes

        with mock.patch.object(release, "set_version", sneaky):
            sha, fake, ok = self.pm(env)
        self.assertFalse(ok)
        self.assertIn("config.py", self.err)
        self.assertEqual((env.tip("main"), fake.pushes(), fake.gh("release")), (tip, [], []))

    # --- changelog fragments (changelog.d/*.md, collected by the real scriv, run through `uvx`) ---

    @staticmethod
    def section(log, v="0.14.4"):
        return re.search(rf"^## {re.escape(v)}\n(.*?)(?=^## |\Z)", log, re.M | re.S).group(1)  # pyright: ignore[reportOptionalMemberAccess]  # a missing section fails the test

    def scratch(self, **kw):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return Env(tmp.name, **kw)

    def test_two_prs_with_one_fragment_each_squash_back_to_back_and_release_as_one_version(self):  # UC1
        env = self.scratch(unreleased=False, fragment=True)
        env.add_pr("feat2", "Second change.\n\n| Change | Where |\n| --- | --- |\n| row two | `two.py` |\n")
        env.squash("one (#11)")
        env.squash("two (#12)", "feat2")  # no CHANGELOG touched by either: no conflict
        sha, fake, ok = self.pm(env)
        self.assertTrue(ok, getattr(self, "err", ""))
        log = env.show("CHANGELOG.md")
        self.assertEqual(len(re.findall(r"^## 0\.14\.4$", log, re.M)), 1)
        self.assertTrue(log.startswith("# Changelog\n\n<!-- scriv-insert-here -->\n"))
        sec = self.section(log)
        for text in ("A fragment change.", "row feat", "Second change.", "row two", "### Upgrading from 0.14.3\n", "Fragment upgrade."):
            self.assertIn(text, sec)
        self.assertNotIn("<prev>", log)
        self.assertNotIn("Unreleased", log)
        self.assertEqual(git(env.origin, "ls-tree", "--name-only", "main", "changelog.d/"), "changelog.d/scriv.ini")  # fragments gone
        self.assertEqual(set(git(env.origin, "diff", "--name-status", "main~1", "main").splitlines()),
                         {"M\tCHANGELOG.md", "M\t.claude-plugin/plugin.json", f"M\t{SCRIPTS}/config.py", f"M\t{SCRIPTS}/check-pr.py",
                          "D\tchangelog.d/feat.md", "D\tchangelog.d/feat2.md"})
        self.assertEqual(git(env.origin, "log", "--format=%s", "main").splitlines().count("release: loopkit 0.14.4"), 1)
        (create,) = fake.gh("release", "create")
        notes = create[create.index("--notes") + 1]
        for text in ("A fragment change.", "Second change.", "#11", "#12"):
            self.assertIn(text, notes)
        (tool,) = [c for c in fake.calls if c[0] == "uvx"]
        self.assertEqual(tool, [*release.SCRIV, "collect", "--version", "0.14.4", "--no-add", "--no-edit"])  # git config cannot open an editor
        self.assertRegex(release.SCRIV[-1], r"^scriv==\d+\.\d+\.\d+$")  # pinned
        i = release.SCRIV.index("--exclude-newer")  # and its dependencies cannot move
        self.assertRegex(release.SCRIV[i + 1], r"^\d{4}-\d\d-\d\d(T00:00:00Z)?$")
        self.assertLess(i, len(release.SCRIV) - 1)  # an option of uvx comes before the tool name
        self.assertEqual(env.tip("v0.14.4^{commit}"), sha)

    def test_the_real_changelog_collects(self):
        """scriv refuses a CHANGELOG with a non-version heading (`## Earlier`) unless a scriv-end-here marker precedes it."""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        shutil.copy(os.path.join(ROOT, "CHANGELOG.md"), tmp.name)
        put(tmp.name, "changelog.d/scriv.ini", SCRIV_INI)
        put(tmp.name, "changelog.d/one.md", "A change.\n")
        rc, out = REAL_RUN([*release.SCRIV, "collect", "--version", "0.14.9999", "--no-add", "--no-edit"], tmp.name, 300)
        self.assertEqual(rc, 0, out)
        with open(os.path.join(tmp.name, "CHANGELOG.md")) as f:
            log = f.read()
        self.assertEqual(len(re.findall(r"^## 0\.14\.9999$", log, re.M)), 1)
        self.assertIn("A change.", self.section(log, "0.14.9999"))

    FRAG = ("Intro paragraph: it comes first.\n\n| Change | Where |\n| --- | --- |\n"
            "| row one, with one `<!-- scriv-insert-here -->` marker and a `<!-- scriv-end-here -->` one | `a.py` |\n"
            "| row two | `b.py` |\n\n### Upgrading from <prev>\n\nUpgrade text.\n")

    def test_a_collected_section_keeps_the_whole_fragment_and_a_blank_line_before_the_next_heading(self):  # UC1
        env = self.scratch(unreleased=False)
        env.commit_main("log (#10)", {"CHANGELOG.md": "# Changelog\n\n<!-- scriv-insert-here -->\n## 0.14.3\n\nOld.\n"})  # as the real file: no blank line
        env.add_pr("whole", self.FRAG)
        env.squash("one (#11)", "whole")
        sha, fake, ok = self.pm(env)
        self.assertTrue(ok, getattr(self, "err", ""))
        want = self.FRAG.replace("<prev>", "0.14.3")
        sec = self.section(env.show("CHANGELOG.md"))
        self.assertEqual(sec, "\n" + want + "\n")  # every line verbatim, in order, one blank line before `## 0.14.3`
        (create,) = fake.gh("release", "create")
        self.assertIn(want.strip(), create[create.index("--notes") + 1])

    def test_version_no_push_commits_locally_and_push_pushes_it(self):
        env = self.scratch()
        env.squash("feat (#11)")
        tip = env.tip("main")
        with mock.patch.object(release, "run", Fake(env)), mock.patch.dict(os.environ, {"GITHUB_REPOSITORY": REPO}), redirect_stdout(io.StringIO()):
            sha = release.post_merge_version(env.work, push=False)
            self.assertEqual((env.tip("main"), git(env.work, "rev-parse", "HEAD")), (tip, sha))  # made here, pushed nowhere
            self.assertEqual(git(env.work, "log", "-1", "--format=%s"), "release: loopkit 0.14.4")
            self.assertEqual(release.main(["--post-merge", "push", "--sha", sha, "--repo", env.work]), 0)
        self.assertEqual(env.tip("main"), sha)
        with self.assertRaises(SystemExit), redirect_stdout(io.StringIO()), mock.patch("sys.stderr", io.StringIO()):
            release.main(["--post-merge", "publish", "--sha", sha, "--no-push"])  # --no-push is for `version` only

    def test_push_refuses_a_head_that_is_not_the_version_commit(self):
        env = self.scratch()
        env.squash("feat (#11)")
        with mock.patch.object(release, "run", Fake(env)), mock.patch.dict(os.environ, {"GITHUB_REPOSITORY": REPO}), redirect_stdout(io.StringIO()):
            release.post_merge_version(env.work, push=False)
            with self.assertRaises(release.Refuse):
                release.post_merge_push(env.work, env.tip("main"))
        self.assertNotIn("0.14.4", env.show("CHANGELOG.md"))

    def test_an_old_style_unreleased_pr_still_releases_through_the_collect(self):
        env = self.scratch()
        env.squash("feat (#11)")
        sha, fake, ok = self.pm(env)
        self.assertTrue(ok, getattr(self, "err", ""))
        self.assertEqual(len([c for c in fake.calls if c[0] == "uvx"]), 1)
        log = env.show("CHANGELOG.md")
        sec = self.section(log)
        self.assertIn("A change.", sec)
        self.assertIn("### Upgrading from 0.14.3\n", sec)
        self.assertNotIn("Unreleased", log)
        self.assertEqual(env.tip("v0.14.4^{commit}"), sha)

    def test_unreleased_and_a_fragment_land_in_one_section(self):
        env = self.scratch(fragment=True)
        env.squash("feat (#11)")
        sha, fake, ok = self.pm(env)
        self.assertTrue(ok, getattr(self, "err", ""))
        log = env.show("CHANGELOG.md")
        self.assertEqual(len(re.findall(r"^## 0\.14\.4$", log, re.M)), 1)
        sec = self.section(log)
        for text in ("A change.", "Nothing.", "A fragment change.", "row feat", "Fragment upgrade."):
            self.assertIn(text, sec)
        self.assertEqual(log.count("### Upgrading from 0.14.3"), 1)
        self.assertNotIn("<prev>", log)
        self.assertNotIn("Unreleased", log)
        self.assertEqual(git(env.origin, "ls-tree", "--name-only", "main", "changelog.d/"), "changelog.d/scriv.ini")
        self.assertIn("## 0.14.3\n\nOld.", log)  # the earlier release is untouched

    def test_unreleased_only_lands_at_the_marker_not_in_place(self):
        env = self.scratch(unreleased=False)
        env.commit_main("log (#11)", {"CHANGELOG.md": "# Changelog\n\n## 0.14.3\n\nOld.\n\n<!-- scriv-insert-here -->\n\n## Unreleased\n\nA change.\n\n## 0.14.2\n\nOlder.\n"})
        sha, fake, ok = self.pm(env)
        self.assertTrue(ok, getattr(self, "err", ""))
        log = env.show("CHANGELOG.md")
        self.assertEqual(re.findall(r"^## .*$", log, re.M), ["## 0.14.3", "## 0.14.4", "## 0.14.2"])  # at the marker, below what is above it
        self.assertLess(log.index("<!-- scriv-insert-here -->"), log.index("## 0.14.4"))

    def test_no_fragment_and_no_unreleased_releases_nothing(self):
        env = self.scratch(unreleased=False)  # changelog.d holds only scriv.ini
        env.squash("docs only (#11)")
        tip, tags = env.tip("main"), git(env.origin, "tag")
        sha, fake, ok = self.pm(env)
        self.assertTrue(ok, getattr(self, "err", ""))
        self.assertIsNone(sha)
        self.assertEqual((env.tip("main"), git(env.origin, "tag"), fake.pushes(), fake.gh("release"), [c for c in fake.calls if c[0] == "uvx"]),
                         (tip, tags, [], [], []))

    def test_a_fragment_pr_goes_through_the_pr_side_too(self):
        env, fake, out, ok = self.go(unreleased=False, fragment=True)
        self.assertTrue(ok, getattr(self, "err", ""))
        self.assertIn("A fragment change.", self.section(env.show("CHANGELOG.md")))
        self.assertEqual(git(env.origin, "ls-tree", "--name-only", "main", "changelog.d/"), "changelog.d/scriv.ini")
        env, fake, out, ok = self.go(unreleased=False, fragment=True, dry=True)
        self.assertTrue(ok, getattr(self, "err", ""))
        self.assertEqual(fake.pushes(), [])

    def test_the_self_check_refuses_an_extra_changed_file(self):
        env = self.scratch(unreleased=False, fragment=True)
        env.squash("feat (#11)")
        real, tip = release.set_version, env.tip("main")

        def sneaky(repo, n):
            notes = real(repo, n)
            with open(os.path.join(repo, "f1.txt"), "w") as f:  # a tracked file no release touches, one line replaced in place
                f.write("y\n")
            return notes

        with mock.patch.object(release, "set_version", sneaky):
            sha, fake, ok = self.pm(env)
        self.assertFalse(ok)
        self.assertIn("f1.txt", self.err)
        self.assertEqual((env.tip("main"), fake.pushes(), fake.gh("release")), (tip, [], []))

    def test_the_self_check_refuses_a_changelog_line_lost_outside_the_released_section(self):
        env = self.scratch(unreleased=False, fragment=True)
        env.squash("feat (#11)")
        real, tip = release.set_version, env.tip("main")

        def sneaky(repo, n):
            notes = real(repo, n)
            path = os.path.join(repo, "CHANGELOG.md")
            with open(path) as f:
                text = f.read()
            with open(path, "w") as f:
                f.write(text.replace("Old.", "Changed."))
            return notes

        with mock.patch.object(release, "set_version", sneaky):
            sha, fake, ok = self.pm(env)
        self.assertFalse(ok)
        self.assertIn("CHANGELOG.md", self.err)
        self.assertEqual((env.tip("main"), fake.pushes()), (tip, []))

    def test_post_merge_refuses_a_dirty_tree(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = Env(tmp.name)
        env.squash("feat (#11)")
        put(env.work, "stray.txt", "z\n")
        _, fake, ok = self.pm(env)
        self.assertFalse(ok)
        self.assertIn("dirty", self.err)
        self.assertEqual(fake.pushes(), [])

    def test_post_merge_with_an_untagged_version_commit_below_refuses(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = Env(tmp.name)
        env.squash("feat (#11)")
        _, _, ok = self.pm(env, publish=False)  # version commit pushed, its tag never made
        self.assertTrue(ok)
        log = env.show("CHANGELOG.md")
        env.commit_main("more (#12)", {"CHANGELOG.md": log.replace("## 0.14.4", "## Unreleased\n\nMore.\n\n## 0.14.4", 1)})
        tip = env.tip("main")
        _, fake, ok = self.pm(env)
        self.assertFalse(ok)
        self.assertIn("## 0.14.4", self.err)
        self.assertEqual((env.tip("main"), fake.pushes()), (tip, []))

    def test_post_merge_push_rejected_does_not_release(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = Env(tmp.name)
        env.squash("feat (#11)")
        _, fake, ok = self.pm(env, Fake(env, reject=1))  # main moves under the push
        self.assertFalse(ok)
        self.assertIn("main moved", self.err)
        self.assertEqual(fake.gh("release"), [])
        self.assertEqual(git(env.origin, "tag", "-l", "v0.14.4"), "")

    def test_post_merge_push_that_lands_but_reports_failure_goes_on(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = Env(tmp.name)
        env.squash("feat (#11)")
        sha, fake, ok = self.pm(env, Fake(env, lose_ack=1))
        self.assertTrue(ok, getattr(self, "err", ""))
        self.assertEqual(fake.calls.count(PUSH_MAIN), 1)
        self.assertEqual(env.tip("v0.14.4^{commit}"), sha)

    def test_publish_refuses_what_is_not_a_version_commit(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = Env(tmp.name)
        squash = env.squash("feat (#11)")
        fake = Fake(env)
        with mock.patch.object(release, "run", fake), mock.patch.dict(os.environ, {"GITHUB_REPOSITORY": REPO}):
            with self.assertRaisesRegex(release.Refuse, "not a `release: loopkit"):
                release.post_merge_publish(env.work, squash)
        self.assertEqual((fake.pushes(), fake.gh("release")), ([], []))

    def test_publish_refuses_a_version_commit_that_is_not_on_main(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = Env(tmp.name)
        git(env.seed, "checkout", "-q", "-b", "side", "main")
        put(env.seed, "side.txt", "s\n")
        git(env.seed, "add", "-A")
        git(env.seed, "commit", "-q", "-m", "release: loopkit 0.14.4")
        git(env.seed, "push", "-q", "origin", "side")
        side = git(env.seed, "rev-parse", "HEAD")
        fake = Fake(env)
        with mock.patch.object(release, "run", fake), mock.patch.dict(os.environ, {"GITHUB_REPOSITORY": REPO}):
            with self.assertRaisesRegex(release.Refuse, "is not on origin/main"):
                release.post_merge_publish(env.work, side)
        self.assertEqual((fake.pushes(), fake.gh("release")), ([], []))

    def test_publish_refuses_a_tag_taken_on_another_commit(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = Env(tmp.name)
        env.squash("feat (#11)")
        sha, _, ok = self.pm(env, publish=False)
        self.assertTrue(ok)
        git(env.origin, "tag", "v0.14.4", env.feat)  # taken between the two steps
        fake = Fake(env)
        with mock.patch.object(release, "run", fake), mock.patch.dict(os.environ, {"GITHUB_REPOSITORY": REPO}):
            with self.assertRaisesRegex(release.Refuse, "v0.14.4 exists on another commit"):
                release.post_merge_publish(env.work, sha)
        self.assertEqual(fake.gh("release"), [])

    def test_publish_refuses_when_release_branch_is_not_behind(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = Env(tmp.name)
        env.squash("feat (#11)")
        git(env.origin, "update-ref", "refs/heads/release/0.14", env.feat)  # not an ancestor of the version commit
        _, fake, ok = self.pm(env)
        self.assertFalse(ok)
        self.assertIn("release/0.14 is not an ancestor", self.err)
        self.assertEqual([c for c in fake.pushes() if c != PUSH_MAIN], [])  # refused before pushing a ref, not by git's own rejection
        self.assertEqual(fake.gh("release"), [])

    def test_every_gh_call_carries_the_repo_and_every_call_a_timeout(self):
        env, fake, _, ok = self.go()
        self.assertTrue(ok, getattr(self, "err", ""))
        self.assert_repo_and_timeout(fake)
        env, fake, _, ok = self.go(dry=True)
        self.assertTrue(ok, getattr(self, "err", ""))
        self.assert_repo_and_timeout(fake)

    def test_the_gh_repo_comes_from_the_environment_or_the_origin_url(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        work = clone(Env(tmp.name).origin, os.path.join(tmp.name, "w2"))
        with mock.patch.dict(os.environ):
            os.environ.pop("GITHUB_REPOSITORY", None)
            with self.assertRaises(release.Refuse):
                release.slug(work)  # a path is no GitHub repo
            for url in ("git@github.com:acme/kit.git", "https://github.com/acme/kit", "https://github.com/acme/kit.git"):
                git(work, "remote", "set-url", "origin", url)
                self.assertEqual(release.slug(work), "acme/kit", url)
            os.environ["GITHUB_REPOSITORY"] = "other/repo"
            self.assertEqual(release.slug(work), "other/repo")

    def test_a_human_run_stops_after_the_squash_unless_full(self):
        env, fake, _, ok = self.go(full=False)
        self.assertTrue(ok, getattr(self, "err", ""))
        self.assertEqual(len(fake.gh("pr", "merge")), 1)
        self.assertEqual((fake.calls.count(PUSH_MAIN), fake.gh("release")), (0, []))
        self.assertEqual(git(env.origin, "log", "-1", "--format=%s", "main"), "squash")
        with mock.patch.object(release, "release") as rel:
            self.assertEqual(release.main(["7"]), 0)
            self.assertIs(rel.call_args.kwargs["full"], False)
            release.main(["7", "--full"])
            self.assertIs(rel.call_args.kwargs["full"], True)


if __name__ == "__main__":
    unittest.main()
