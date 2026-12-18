"""Tests for scripts/copy_kit.py: kit copies into adopting repos never include kit tests."""

import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
COPY_KIT = os.path.join(SCRIPTS, "copy_kit.py")


class CopyKitTests(unittest.TestCase):
    def test_copy_kit_excludes_all_kit_tests(self):
        if SCRIPTS not in sys.path:
            sys.path.insert(0, SCRIPTS)
        import copy_kit

        with tempfile.TemporaryDirectory() as tmp:
            dst = os.path.join(tmp, "adopter-skills")
            copy_kit.copy_kit(os.path.join(ROOT, "skills"), dst)

            for dirpath, dirnames, filenames in os.walk(dst):
                self.assertNotIn("tests", dirnames, f"unexpected tests dir in {dirpath}")
                for name in [*dirnames, *filenames]:
                    self.assertFalse(name.startswith("test_"), f"unexpected kit test {name} in {dirpath}")

            for rel in ("new-goal.py", "check-goal.py", "check-pr.py", "config.py"):
                self.assertTrue(os.path.isfile(os.path.join(dst, "write-goal", "scripts", rel)), rel)

    def test_copy_kit_excludes_synthetic_skill_tests_and_root_tests(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, "src")
            dst = os.path.join(tmp, "dst")
            os.makedirs(os.path.join(src, "skills", "extra", "scripts"))
            os.makedirs(os.path.join(src, "tests"))
            os.makedirs(os.path.join(src, "skills", "extra", "scripts", "__pycache__"))
            for rel, content in (
                ("skills/extra/scripts/tool.py", "print('ok')\n"),
                ("skills/extra/scripts/test_extra.py", "def test_x(): pass\n"),
                ("tests/test_root.py", "def test_r(): pass\n"),
                ("skills/extra/scripts/__pycache__/tool.cpython-312.pyc", "x"),
            ):
                with open(os.path.join(src, rel), "w", encoding="utf-8") as f:
                    f.write(content)

            p = subprocess.run([sys.executable, COPY_KIT, src, dst], capture_output=True, text=True, timeout=30)
            self.assertEqual(p.returncode, 0, p.stderr)

            for dirpath, dirnames, filenames in os.walk(dst):
                self.assertNotIn("tests", dirnames)
                self.assertNotIn("__pycache__", dirnames)
                for name in [*dirnames, *filenames]:
                    self.assertFalse(name.startswith("test_"), name)

            self.assertTrue(os.path.isfile(os.path.join(dst, "skills", "extra", "scripts", "tool.py")))


if __name__ == "__main__":
    unittest.main()
