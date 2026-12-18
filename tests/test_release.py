"""One happy-path test for scripts/release.py against a scratch repo with a bare origin and canned gh."""

import importlib.util
import io
import json
import os
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("release", os.path.join(ROOT, "scripts", "release.py"))
release = importlib.util.module_from_spec(spec)  # pyright: ignore[reportArgumentType]
spec.loader.exec_module(release)  # pyright: ignore[reportOptionalMemberAccess]
REAL_RUN = release.run
EMAIL = "fixture@example.invalid"
SCRIPTS = "skills/write-goal/scripts"
REPO = "acme/kit"
with open(os.path.join(ROOT, "changelog.d", "scriv.ini")) as _f:
    SCRIV_INI = _f.read()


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
    def __init__(self, root):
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
        put(self.seed, f"{SCRIPTS}/check-pr.py", "GATE = (0, 14, 99)  # set at merge\n")
        put(self.seed, "CHANGELOG.md", "# Changelog\n\n<!-- scriv-insert-here -->\n\n## 0.14.3\n\nOld.\n")
        put(self.seed, "changelog.d/scriv.ini", SCRIV_INI)
        put(self.seed, "f1.txt", "x\n")
        git(self.seed, "add", "-A")
        git(self.seed, "commit", "-q", "-m", "c3 (#3)")
        git(self.seed, "tag", "v0.14.3")
        git(self.seed, "push", "-q", "origin", "main", "--tags", "main:refs/heads/release/0.14")
        git(self.seed, "checkout", "-q", "-b", "feat")
        put(self.seed, "changelog.d/feat.md", "A fragment change.\n\n### Upgrading from <prev>\n\nNone.\n")
        git(self.seed, "add", "-A")
        git(self.seed, "commit", "-q", "-m", "feat")
        git(self.seed, "push", "-q", "origin", "feat")
        git(self.seed, "checkout", "-q", "main")
        self.work = clone(self.origin, os.path.join(root, "work"))
        self.feat = git(self.origin, "rev-parse", "feat")

    def squash(self):
        m = clone(self.origin, os.path.join(self.root, "merger-feat"))
        git(m, "merge", "-q", "--squash", "origin/feat")
        git(m, "commit", "-q", "-m", "squash (#7)")
        git(m, "push", "-q", "origin", "main")
        return git(m, "rev-parse", "HEAD")

    def show(self, path, ref="main"):
        return git(self.origin, "show", f"{ref}:{path}")

    def tip(self, branch):
        return git(self.origin, "rev-parse", branch)


class Fake:
    def __init__(self, env):
        self.env, self.calls, self.squash = env, [], None

    def __call__(self, cmd, cwd=None, timeout=None):
        self.calls.append(cmd)
        if cmd[0] in ("git", "uvx"):
            return REAL_RUN(cmd, cwd, timeout)
        what = cmd[1:3]
        if what == ["pr", "view"]:
            fields = cmd[cmd.index("--json") + 1]
            if fields == "mergeable":
                return 0, json.dumps({"mergeable": "MERGEABLE"})
            if fields.startswith("headRefName"):
                return 0, json.dumps({"headRefName": "feat", "headRefOid": self.env.feat, "baseRefName": "main",
                                      "isCrossRepository": False, "isDraft": False, "state": "OPEN"})
            if fields == "headRefOid":
                return 0, json.dumps({"headRefOid": self.env.feat})
            if fields == "mergeCommit":
                return 0, json.dumps({"mergeCommit": {"oid": self.squash}})
            if fields == "labels":
                return 0, json.dumps({"labels": []})
            return 0, json.dumps({"body": "## Signal\n\nSuccess: ok 1h\n"})
        if what == ["pr", "checks"]:
            return 0, '[{"name": "ci"}]' if "--json" in cmd else ""
        if what == ["pr", "merge"]:
            self.squash = self.env.squash()
            return 0, ""
        if cmd[1] == "api" and cmd[2:3] == ["--paginate"]:
            return 0, json.dumps({"name": "ci", "status": "completed", "conclusion": "success"}) if cmd[3].endswith("/check-runs") else ""
        if what == ["release", "create"]:
            return 0, ""
        raise AssertionError(f"unexpected {cmd}")


class ReleaseTest(unittest.TestCase):
    def test_release_happy_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = Env(tmp)
            fake = Fake(env)
            out = io.StringIO()
            with mock.patch.object(release, "run", fake), mock.patch.object(release, "POLL", 0), \
                    mock.patch.dict(os.environ, {"GITHUB_REPOSITORY": REPO}), redirect_stdout(out):
                release.release(7, env.work, False, full=True)
            self.assertIn('"version": "0.14.4"', env.show(".claude-plugin/plugin.json"))
            self.assertIn('KIT = "0.14.4"', env.show(f"{SCRIPTS}/config.py"))
            self.assertIn("## 0.14.4\n", env.show("CHANGELOG.md"))
            self.assertIn("GATE = (0, 14, 4)  # since 0.14.4", env.show(f"{SCRIPTS}/check-pr.py"))
            self.assertEqual(env.tip("release/0.14"), env.tip("main"))
            creates = [c for c in fake.calls if c[:3] == ["gh", "release", "create"]]
            self.assertEqual(len(creates), 1)
            self.assertEqual(creates[0][3], "v0.14.4")


if __name__ == "__main__":
    unittest.main()
