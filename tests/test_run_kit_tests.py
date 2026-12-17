"""scripts/run-kit-tests: its step list covers every test file, and a failing step fails the run with its whole output."""
import importlib.machinery
import importlib.util
import io
import os
import unittest
from contextlib import redirect_stdout
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
path = os.path.join(ROOT, "scripts", "run-kit-tests")  # no .py: the loader is named
spec = importlib.util.spec_from_file_location("run_kit_tests", path, loader=importlib.machinery.SourceFileLoader("run_kit_tests", path))
test_all = importlib.util.module_from_spec(spec)
spec.loader.exec_module(test_all)


class TestAll(unittest.TestCase):
    def test_every_test_file_is_a_step(self):
        named = " ".join(" ".join(args) for _, args, _ in test_all.STEPS)
        for where in ("tests", os.path.join(".github", "privacy")):
            for f in sorted(os.listdir(os.path.join(ROOT, where))):
                if f.startswith("test_") and f.endswith(".py"):
                    self.assertIn(f, named, f"{f} is in no step of scripts/run-kit-tests")

    def test_shards_deal_every_test_out_once(self):
        shards = [a[4:] for label, a in test_all.pieces(8) if label.startswith("test_release ")]
        self.assertEqual(len(shards), 3)
        flat = sorted(i for s in shards for i in s)
        self.assertEqual(flat, test_all.test_ids("tests/test_release.py"))
        self.assertEqual(len(flat), len(set(flat)))

    def test_a_failed_step_is_printed_whole_and_fails_the_run(self):
        steps = (("good", ("-c", "print('fine')"), 1), ("bad", ("-c", "print('line one'); import sys; print('line two', file=sys.stderr); sys.exit(3)"), 1))
        out = io.StringIO()
        with mock.patch.object(test_all, "STEPS", steps), redirect_stdout(out):
            code = test_all.main(["-j", "2"])
        self.assertEqual(code, 1)
        text = out.getvalue()
        self.assertIn("FAIL bad", text)
        self.assertIn("line one\nline two\n", text)
        self.assertNotIn("fine", text)  # a passing step's output is not shown
        self.assertIn("FAILED: bad", text)


if __name__ == "__main__":
    unittest.main()
