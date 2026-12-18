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
# The named words exist in this file only reversed, so it never trips the gate it tests.
HANDLE = "avosaraty"[::-1]
COMPANY = "mtyap"[::-1]
REPO = "mroftalp-yrdnuof"[::-1]
PREFIXES = ("ltp"[::-1], "iap"[::-1])
WORDS = {"person": [HANDLE], "company": [COMPANY], "internal-repo": [REPO], "issue-prefix": list(PREFIXES)}
OWN_REPO = HANDLE + "/loopkit"
CASES = {  # label -> an added line that must hit it
    "home-path": "cd " + HOME,
    "home-worktrees": "cd " + HOME + ".worktrees/kit/y",
    "internal-repo": "see " + REPO + " docs",
    "company": "built at " + COMPANY.capitalize(),
    "issue-prefix": "fixes " + PREFIXES[0].upper() + "-123",
    "person": "owner " + HANDLE,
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
        for line in ("fixes " + PREFIXES[1] + "-45", "fixes " + PREFIXES[0] + "-7", "fixes " + PREFIXES[1].upper() + "-9"):
            self.assertEqual([n for _, _, n in hits(diff("a.md", added=[line]))], ["issue-prefix"], line)

    def test_every_named_word_is_refused_with_its_label_and_never_echoed(self):
        for label, words in WORDS.items():
            if label == "issue-prefix":
                continue
            for w in words:
                lines = (w, w.upper(), "x " + w + ".", "a-" + w, w + "-12", w + "12", "x" + w, w + "x", "my" + w + "y",
                         w.capitalize() + "Bot", "get" + w.capitalize(), "(" + w + ")")
                for line in lines:
                    self.assertEqual(hits(diff("a.md", added=[line])), [("a.md", 1, label)], (label, line))

    def test_issue_prefix_needs_digits(self):
        for p in PREFIXES:
            for line in (p + "-123", p + "123", p.upper() + "-9", "see " + p + "-1."):
                self.assertEqual(hits(diff("a.md", added=[line])), [("a.md", 1, "issue-prefix")], line)
            for line in (p, p.upper(), "the " + p + " docs", "x" + p, p + "x", "the " + p + "nt", "my" + p + "y", p + "-x"):
                self.assertEqual(hits(diff("a.md", added=[line])), [], line)

    def test_any_tracker_key_is_refused_but_not_look_alikes(self):
        key = "QZ" + "X"  # made up, glued here so this file never trips the gate it tests
        for line in ("fixes " + key + "-123", key + "-1", "feat/" + key + "-42-thing", "(" + key + "-7)", "see " + key + "-99.",
                     "A" + "B2" + "-10", "ABCDEFGHI" + "J-5"):
            self.assertEqual(hits(diff("a.md", added=[line])), [("a.md", 1, "issue-prefix")], line)
        for line in ("UTF-8", "SHA-256", "ISO-8601", "AES-256", "MD5-1", "R2", "ABC-123", "XYZ-9", "RFC-2119", "CVE-2024-1234",
                     "x" + key + "-1", key + "-x", key + "-", "A-1", "ABCDEFGHIJ" + "K-5", "L1-L3", "0.14-1", "k" + key.lower() + "-1",
                     "utf-8 and sha-256"):
            self.assertEqual(hits(diff("a.md", added=[line])), [], line)

    def test_substring_bounds_with_made_up_words(self):
        import hashlib

        def hit(text, word):
            h = {hashlib.sha256(word.encode()).hexdigest(): "w"}
            return check._names(text, ([], h)) == ["w"]
        w24, b24 = "ab" * 12, "cd" * 12
        self.assertFalse(hit("xa1bcx", "a1bc"))   # only letters are hashed
        self.assertTrue(hit("xabcx", "abc"))      # shortest word hashed is 3 letters
        self.assertFalse(hit("xabx", "ab"))
        self.assertTrue(hit("x" + w24 + "y", w24))  # longest is SPAN letters
        self.assertFalse(hit(w24 + "a", w24 + "a"))
        self.assertTrue(hit("ab-cd", "b-c"))        # across a dash: any letter suffix + any letter prefix
        self.assertTrue(hit(w24 + "-cd", w24 + "-cd"))
        self.assertFalse(hit("z" + w24 + "-cd", "z" + w24 + "-cd"))
        self.assertTrue(hit("ab-" + b24, "b-" + b24))
        self.assertFalse(hit("ab-" + b24 + "c", "b-" + b24 + "c"))

    def test_overlong_line_or_path_is_refused_never_passed(self):
        ok, bad = "a" * 20000, "a" * 20001
        self.assertEqual(hits(diff("a.md", added=[ok])), [])
        self.assertEqual(hits(diff("a.md", added=[bad])), [("a.md", 1, "line too long to check")])
        self.assertEqual([n for _, _, n in hits(diff("a/" + bad + ".md", added=["ok"]))], ["line too long to check"])
        self.assertEqual(hits(diff("a.md", added=[bad + " " + HANDLE])), [("a.md", 1, "line too long to check")])

    def test_worst_case_lines_are_fast(self):
        import time

        def best(line):
            text = diff("a.md", added=[line])
            runs = []
            for _ in range(3):
                t = time.process_time()
                hits(text)
                runs.append(time.process_time() - t)
            return min(runs)

        pairs = (
            ("a" * 5000, "a" * 20000),
            ("abcdefghijklmnopqrstuvwx-" * 200, "abcdefghijklmnopqrstuvwx-" * 800),
            ("-" * 5000, "-" * 20000),
            ("a-" * 2500, "a-" * 10000),
        )
        for short, long in pairs:
            short_t, long_t = best(short), best(long)
            self.assertLessEqual(
                long_t, short_t * 4 * 2,
                f"{long[:30]!r}: {long_t:.4f}s vs 4x {short_t:.4f}s ({long_t / (short_t or 1e-9):.2f}x)",
            )

    def test_hyphenated_lookbehind_matches_old_pattern(self):
        import random
        import re
        import string

        old = re.compile(r"[a-z]+(?:-[a-z]+)+")
        rng = random.Random(7)
        alphabet = string.ascii_lowercase + "- 1."
        fixed = (
            "", "-", "a-", "-a", "a--b", "ab-cd-ef gh-ij", "a1b-c",
            "-ab", "ab-", "--", "a--b-", "-ab-cd",
            "é-a", "a-é", "éa-b", "ñ" * 20, "ññ-a", "a-ññ",
            "Ab-cd", "AB-CD",
            "a" * 3000 + "-b", "a" * 3000,
        )
        samples = list(fixed) + [
            "".join(rng.choices(alphabet, k=rng.randint(0, 40)))
            for _ in range(3000)
        ]
        for s in samples:
            self.assertEqual(
                [m.group() for m in check.HYPHENATED.finditer(s)],
                [m.group() for m in old.finditer(s)],
                s[:60],
            )

    def test_patterns_file_holds_only_hashes_for_named_words(self):
        import hashlib
        text = check.PATTERNS.read_text(encoding="utf-8")
        for label, words in WORDS.items():
            for w in words:
                self.assertNotIn(w, text.lower())
                self.assertIn(f"hash\t{label}\t{hashlib.sha256(w.encode()).hexdigest()}", text)

    def test_hit_names_file_and_line(self):
        text = diff("docs/a.md", added=["fine", "cd " + HOME])
        self.assertEqual(hits(text), [("docs/a.md", 2, "home-path")])

    def test_clean_diff_passes(self):
        self.assertEqual(hits(diff("docs/a.md", added=["hello world", "see ./skills/x"])), [])

    def test_removed_line_passes(self):
        self.assertEqual(hits(diff("docs/a.md", removed=["cd " + HOME])), [])

    def test_context_line_passes(self):
        self.assertEqual(hits(diff("docs/a.md", context=["cd " + HOME], added=["ok"])), [])

    def test_path_in_header_is_scanned_without_echoing_it(self):
        text = diff("docs/" + HANDLE + ".md", added=["ok"])
        self.assertEqual([n for _, _, n in hits(text)], ["person"])
        self.assertNotIn(HANDLE, "".join(f for f, _, _ in hits(text)))

    def test_renamed_file_path_is_scanned(self):
        text = f"diff --git a/old.md b/new-{HANDLE}.md\nsimilarity index 100%\nrename from old.md\nrename to new-{HANDLE}.md\n"
        self.assertEqual([n for _, _, n in hits(text)], ["person"])

    def test_home_path_must_start_a_path(self):
        u = "/Us" + "ers/bob"
        for line in ("api" + u.lower() + "/list", "src" + u.lower() + "/x.py", "a-" + u, "a." + u, "x" + u):
            self.assertEqual(hits(diff("a.md", added=[line])), [], line)
        for line in (u, " " + u.lower(), '"' + u, "(" + u, "C:\\Us" + "ers\\bob"):
            self.assertEqual([n for _, _, n in hits(diff("a.md", added=[line]))], ["home-path"], line)

    def test_own_repo_name_passes(self):
        self.assertEqual(hits(diff("README.md", added=["gh " + OWN_REPO])), [])

    def test_handle_next_to_own_repo_name_still_fails(self):
        self.assertEqual([n for _, _, n in hits(diff("a.md", added=[OWN_REPO + " by " + HANDLE]))], ["person"])

    def test_plugin_json_author_passes(self):
        text = diff(".claude-plugin/plugin.json", added=['  "author": "' + HANDLE + '",'])
        self.assertEqual(hits(text), [])

    def test_plugin_json_author_object_passes_but_a_lone_name_line_fails(self):
        obj = ['  "author": {', '    "name": "' + HANDLE + '"', "  }", '  "description": "x"']
        self.assertEqual(hits(diff(".claude-plugin/plugin.json", added=obj)), [])
        text = diff(".claude-plugin/plugin.json", added=['    "name": "' + HANDLE + '"'])
        self.assertEqual([n for _, _, n in hits(text)], ["person"])
        after = ['  "author": {', "  }", '  "name": "' + HANDLE + '"']
        self.assertEqual([n for _, _, n in hits(diff(".claude-plugin/plugin.json", added=after))], ["person"])

    def test_handle_in_any_case_fails(self):
        self.assertEqual([n for _, _, n in hits(diff("a.md", added=["by " + HANDLE.upper()]))], ["person"])

    def test_home_path_in_any_case_and_windows_forms_fail(self):
        for line in ("cd /us" + "ers/someone", "cd C:\\Us" + "ers\\someone", "cd \\\\Us" + "ers\\\\someone"):
            self.assertEqual([n for _, _, n in hits(diff("a.md", added=[line]))], ["home-path"], line)

    def test_own_repo_allowance_is_exact(self):
        for line in (OWN_REPO + "-private", OWN_REPO + "_x", OWN_REPO + " " + HANDLE):
            self.assertEqual([n for _, _, n in hits(diff("a.md", added=[line]))], ["person"], line)
        for line in (OWN_REPO, OWN_REPO + ".git", "(" + OWN_REPO + ")", "x/" + OWN_REPO + "/pulls"):
            self.assertEqual(hits(diff("a.md", added=[line])), [], line)

    def test_plugin_json_other_lines_still_checked(self):
        text = diff(".claude-plugin/plugin.json", added=['  "description": "' + HANDLE + '"'])
        self.assertEqual([n for _, _, n in hits(text)], ["person"])

    def test_plugin_json_author_allowance_is_for_the_handle_only(self):
        text = diff(".claude-plugin/plugin.json", added=['  "author": "' + HOME + '"'])
        self.assertEqual([n for _, _, n in hits(text)], ["home-path"])

    def test_pattern_file_passes(self):
        text = diff(".github/privacy/patterns.txt", added=list(CASES.values()))
        self.assertEqual(hits(text), [])

    def test_line_numbers_follow_the_hunk_header(self):
        text = ("diff --git a/f b/f\n--- a/f\n+++ b/f\n@@ -4,0 +5,2 @@\n+ok\n+" + CASES["company"] + "\n")
        self.assertEqual(hits(text), [("f", 6, "company")])


class BypassTests(unittest.TestCase):
    """Crafted diffs piped into `check.py -`, the way a hostile PR would shape them."""

    def run_cli(self, text):
        r = subprocess.run([sys.executable, str(HERE / "check.py"), "-"], input=text.encode("utf-8"), capture_output=True)
        return r.returncode, r.stdout.decode()

    def test_added_line_that_looks_like_a_file_header(self):
        for first in ("++ x " + HOME, "++ /dev/null"):
            code, out = self.run_cli(diff("a.md", added=[first, "cd " + HOME]))
            self.assertEqual(code, 1, first)
            self.assertIn("a.md:2: home-path", out)
        code, out = self.run_cli(diff("a.md", added=["++ x " + HOME]))
        self.assertIn("a.md:1: home-path", out)

    def test_second_file_after_a_hunk_is_still_scanned(self):
        text = diff("a.md", added=["ok"]) + diff("b.md", added=["cd " + HOME])
        self.assertIn("b.md:1: home-path", self.run_cli(text)[1])

    def test_unicode_line_separators_do_not_hide_the_rest_of_a_line(self):
        for sep in ("\x0c", "\x0b", "\x85", "\u2028", "\u2029", "\r", "\x1c"):
            code, out = self.run_cli(diff("a.md", added=["ok" + sep + "cd " + HOME]))
            self.assertEqual((code, "a.md:1: home-path" in out), (1, True), repr(sep))

    def test_gitattributes_cannot_hide_lines(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            def git(*a):
                subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=d, check=True, capture_output=True)
            git("init", "-q", "-b", "main")
            (Path(d) / "a.md").write_text("one\n")
            git("add", "."); git("commit", "-qm", "base")
            (Path(d) / ".gitattributes").write_text("* -diff\n")
            (Path(d) / "a.md").write_text("one\ncd " + HOME + "\n")
            git("add", "."); git("commit", "-qm", "head")
            r = subprocess.run([sys.executable, str(HERE / "check.py"), "HEAD~1", "HEAD"], cwd=d, capture_output=True, text=True)
            self.assertEqual((r.returncode, "a.md:2: home-path" in r.stdout), (1, True), r.stdout + r.stderr)

    def test_workflow_runs_the_base_checkout_and_never_expands_into_run(self):
        yml = (HERE.parent / "workflows" / "privacy.yml").read_text()
        self.assertIn("ref: ${{ github.event.pull_request.base.sha }}", yml)
        self.assertIn("refs/pull/", yml)
        self.assertIn("skipped (bootstrap)", yml)
        for line in yml.splitlines():
            if "run:" in line:
                self.assertNotIn("${{", line)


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
