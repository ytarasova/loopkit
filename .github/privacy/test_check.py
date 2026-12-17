#!/usr/bin/env python3
"""Tests for check.py. Fixtures are made up and built from pieces, so this file never trips the gate it tests."""
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check  # noqa: E402

HOME = "/Us" + "ers/someone/x"
HANDLE = "ytara" + "sova"
OWN_REPO = HANDLE + "/loopkit"
CASES = {  # pattern name -> an added line that must hit it
    "home-path": "cd " + HOME,
    "home-worktrees": "cd " + HOME + ".worktrees/kit/y",
    "internal-repo": "see foundry" + "-platform docs",
    "company-name": "built at Pay" + "tm",
    "issue-id": "fixes PT" + "L-123",
    "person-handle": "owner " + HANDLE,
}


def diff(path, added=(), removed=(), context=()):
    """A one-hunk unified diff (--unified=0 style, plus optional context lines) for one file."""
    body = [" " + c for c in context] + ["-" + r for r in removed] + ["+" + a for a in added]
    return (f"diff --git a/{path} b/{path}\n--- a/{path}\n+++ b/{path}\n"
            f"@@ -1,{len(removed) + len(context)} +1,{len(added) + len(context)} @@\n" + "\n".join(body) + "\n")


def hits(text):
    return [(f, n, name) for f, n, name in check.scan(text)]


class PatternTests(unittest.TestCase):
    def test_each_pattern_fails_and_is_named(self):
        text = diff("docs/a.md", added=list(CASES.values()))
        found = {name for _, _, name in hits(text)}
        for name in CASES:
            self.assertIn(name, found)

    def test_issue_id_in_any_case(self):
        for line in ("fixes pa" + "i-45", "fixes p" + "tl-7", "fixes PA" + "I-9"):
            self.assertEqual([n for _, _, n in hits(diff("a.md", added=[line]))], ["issue-id"])

    def test_hit_names_file_and_line(self):
        text = diff("docs/a.md", added=["fine", "cd " + HOME])
        self.assertEqual(hits(text), [("docs/a.md", 2, "home-path")])

    def test_clean_diff_passes(self):
        self.assertEqual(hits(diff("docs/a.md", added=["hello world", "see ./skills/x"])), [])

    def test_removed_line_passes(self):
        self.assertEqual(hits(diff("docs/a.md", removed=["cd " + HOME])), [])

    def test_context_line_passes(self):
        self.assertEqual(hits(diff("docs/a.md", context=["cd " + HOME], added=["ok"])), [])

    def test_header_lines_are_not_added_lines(self):
        self.assertEqual(hits(diff("docs/" + HANDLE + ".md", added=["ok"])), [])

    def test_own_repo_name_passes(self):
        self.assertEqual(hits(diff("README.md", added=["gh " + OWN_REPO])), [])

    def test_handle_next_to_own_repo_name_still_fails(self):
        self.assertEqual([n for _, _, n in hits(diff("a.md", added=[OWN_REPO + " by " + HANDLE]))], ["person-handle"])

    def test_plugin_json_author_passes(self):
        text = diff(".claude-plugin/plugin.json", added=['  "author": "' + HANDLE + '",'])
        self.assertEqual(hits(text), [])
        text = diff(".claude-plugin/plugin.json", added=['    "name": "' + HANDLE + '"'])
        self.assertEqual(hits(text), [])

    def test_plugin_json_other_lines_still_checked(self):
        text = diff(".claude-plugin/plugin.json", added=['  "description": "' + HANDLE + '"'])
        self.assertEqual([n for _, _, n in hits(text)], ["person-handle"])

    def test_plugin_json_author_allowance_is_for_the_handle_only(self):
        text = diff(".claude-plugin/plugin.json", added=['  "author": "' + HOME + '"'])
        self.assertEqual([n for _, _, n in hits(text)], ["home-path"])

    def test_pattern_file_passes(self):
        text = diff(".github/privacy/patterns.txt", added=list(CASES.values()))
        self.assertEqual(hits(text), [])

    def test_line_numbers_follow_the_hunk_header(self):
        text = ("diff --git a/f b/f\n--- a/f\n+++ b/f\n@@ -4,0 +5,2 @@\n+ok\n+" + CASES["company-name"] + "\n")
        self.assertEqual(hits(text), [("f", 6, "company-name")])


class CliTests(unittest.TestCase):
    def run_cli(self, text):
        return subprocess.run([sys.executable, str(HERE / "check.py"), "-"], input=text, capture_output=True, text=True)

    def test_hit_exits_1_and_does_not_echo_the_line(self):
        r = self.run_cli(diff("a.md", added=["cd " + HOME]))
        self.assertEqual(r.returncode, 1)
        self.assertIn("a.md:1: home-path", r.stdout)
        self.assertNotIn("someone", r.stdout + r.stderr)

    def test_clean_prints_ok(self):
        r = self.run_cli(diff("a.md", added=["fine"]))
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "ok"))


if __name__ == "__main__":
    unittest.main()
