#!/usr/bin/env python3
"""Tests for bin/heavy. Each test has its own HEAVY_LOCK in a temp folder and HEAVY_POLL=1; jobs are `sleep`, never CPU work.
HEAVY_BIN names the script under test (default: bin/heavy of this repo), so a mutated copy can be run against the suite.
Run: python3 tests/test_heavy.py"""
import os
import signal
import stat
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
HEAVY = os.environ.get("HEAVY_BIN") or str(HERE.parent / "bin" / "heavy")
REFERENCE = str(HERE / "fixtures" / "heavy-reference.sh")
DEAD = "2147483646"  # a pid no machine has


class HeavyTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(prefix="heavy-test-")
        self.addCleanup(d.cleanup)
        self.dir = Path(d.name)
        self.lock = str(self.dir / "lock")
        self.procs = []
        self.addCleanup(self.stop_all)

    def stop_all(self):
        # TERM first: heavy passes it to its check's process group, so no sleep outlives the test.
        for p in self.procs:
            if p.poll() is None:
                p.send_signal(signal.SIGTERM)
        for p in self.procs:
            try:
                p.wait(timeout=10)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
            for f in (p.stdin, p.stdout, p.stderr):
                if f:
                    f.close()

    def env(self, **extra):
        e = {k: v for k, v in os.environ.items() if not k.startswith("HEAVY_")}
        e.update(HEAVY_LOCK=self.lock, HEAVY_POLL="1")
        e.update(extra)
        return e

    def start(self, *args, script=None, env=None, **extra):
        p = subprocess.Popen(
            ["bash", script or HEAVY, *args], env=self.env(**extra) if env is None else env,
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        self.procs.append(p)
        return p

    def run_heavy(self, *args, timeout=30, **env):
        return subprocess.run(["bash", HEAVY, *args], env=self.env(**env), capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)

    def until(self, ok, secs=30):
        end = time.time() + secs
        while not ok():
            if time.time() > end:
                self.fail("timed out")
            time.sleep(0.05)

    def held(self, n=1):
        return Path(self.lock if n == 1 else f"{self.lock}.{n}") / "owner"

    def owned(self, n=1):
        # Held and settled: the owner is written first and the holder's ticket goes just after, so wait for both.
        return self.held(n).exists() and bool(self.held(n).read_text()) and self.queue() == []

    def queue(self):
        q = Path(self.lock + ".queue")
        return sorted(p.name for p in q.iterdir()) if q.exists() else []

    def status(self, **env):
        return self.run_heavy("status", **env).stdout.splitlines()

    def test_two_slots_held_third_waits_then_runs(self):
        mark = self.dir / "third"
        a = self.start("one", "sleep", "30")
        self.start("two", "sleep", "30")
        self.until(lambda: self.owned(1) and self.owned(2))
        c = self.start("three", "touch", str(mark))
        self.until(lambda: len(self.queue()) == 1)
        time.sleep(1.5)
        self.assertFalse(mark.exists())  # both slots held
        a.send_signal(signal.SIGTERM)
        self.assertEqual(c.wait(timeout=30), 0)
        self.assertTrue(mark.exists())
        self.assertEqual(c.stderr.read().count("waiting, place 1 in the queue"), 1)  # said once
        self.assertEqual(self.queue(), [])

    def test_dead_pid_slot_is_taken_over(self):
        Path(self.lock).mkdir()
        self.held().write_text(f"old {DEAD} 2020-01-01T00:00:00Z make x\n")
        r = self.run_heavy("me", "true", HEAVY_SLOTS="1")
        self.assertEqual(r.returncode, 0)
        self.assertIn("taking it over", r.stderr)
        self.assertFalse(Path(self.lock).exists())

    def test_slot_with_no_pid_is_taken_over_only_after_60_minutes(self):
        Path(self.lock).mkdir()
        self.held().write_text("by hand\n")
        w = self.start("me", "true", HEAVY_SLOTS="1")
        self.until(lambda: len(self.queue()) == 1)
        time.sleep(2.5)
        self.assertIsNone(w.poll())  # fresh: someone holds it
        w.send_signal(signal.SIGTERM)
        w.wait(timeout=10)
        self.assertTrue(self.held().exists())  # not ours: left alone
        old = time.time() - 2 * 3600
        os.utime(self.lock, (old, old))  # the same as touch -t on the folder
        r = self.run_heavy("me", "true", HEAVY_SLOTS="1")
        self.assertEqual(r.returncode, 0)
        self.assertIn("over 60 min", r.stderr)
        self.assertFalse(Path(self.lock).exists())

    def test_slot_changed_between_check_and_clear_is_not_cleared(self):
        # A stand-in `find` (used only for the 60-minute rule) says the slot is old, and as it does, someone else takes the slot.
        Path(self.lock).mkdir()
        self.held().write_text("by hand\n")
        bindir = self.dir / "fakebin"
        bindir.mkdir()
        find = bindir / "find"
        find.write_text(f'#!/bin/bash\n[ -e "{self.dir}/done" ] || {{ touch "{self.dir}/done"; echo "taker {os.getpid()} 2020-01-01T00:00:00Z x" > "{self.lock}/owner"; }}\necho "$1"\n')
        find.chmod(find.stat().st_mode | stat.S_IEXEC)
        env = self.env(HEAVY_SLOTS="1")
        env["PATH"] = f"{bindir}:{env['PATH']}"
        w = self.start("me", "true", env=env)
        time.sleep(3)
        self.assertIsNone(w.poll())  # the taker (a live pid) keeps the slot
        self.assertIn("taker", self.held().read_text())

    def test_dead_ticket_is_cleared_and_does_not_block(self):
        q = Path(self.lock + ".queue")
        q.mkdir()
        (q / f"1-{DEAD}").write_text(f"dead {DEAD} 2020-01-01T00:00:00Z make x\n")
        self.assertEqual(self.run_heavy("me", "true", HEAVY_SLOTS="1").returncode, 0)
        self.assertEqual(self.queue(), [])

    def test_older_live_ticket_goes_first(self):
        q = Path(self.lock + ".queue")
        q.mkdir()
        older = q / f"1-{os.getpid()}"  # a live pid, older than ours
        older.write_text("older 1 2020-01-01T00:00:00Z x\n")
        w = self.start("me", "true", HEAVY_SLOTS="1")
        self.until(lambda: len(self.queue()) == 2)
        time.sleep(2.5)
        self.assertIsNone(w.poll())  # one free slot, but the older ticket has it
        self.assertFalse(Path(self.lock).exists())
        older.unlink()
        self.assertEqual(w.wait(timeout=15), 0)

    def test_non_file_in_queue_is_skipped(self):
        (Path(self.lock + ".queue") / f"1-{os.getpid()}").mkdir(parents=True)  # a live pid: counted, it would block
        self.assertEqual(self.run_heavy("me", "true", HEAVY_SLOTS="1", timeout=15).returncode, 0)
        self.assertEqual(self.queue(), [f"1-{os.getpid()}"])  # skipped, not removed
        self.assertEqual([l for l in self.status() if l.startswith("queue:")], [])

    def test_signals_release_slot_and_pass_through_as_128_plus_n(self):
        for sig, code in ((signal.SIGTERM, 143), (signal.SIGINT, 130), (signal.SIGHUP, 129)):
            pidfile = self.dir / f"child-{code}"
            p = self.start("me", "sh", "-c", f"echo $$ > {pidfile}; exec sleep 30")
            self.until(lambda: pidfile.exists() and pidfile.read_text().strip())
            child = int(pidfile.read_text())
            p.send_signal(sig)
            self.assertEqual(p.wait(timeout=10), code)
            self.assertFalse(Path(self.lock).exists())
            self.assertEqual(self.queue(), [])
            with self.assertRaises(ProcessLookupError):
                os.kill(child, 0)  # the check is gone with heavy

    def test_signal_reaches_the_checks_children_too(self):
        for sig, code in ((signal.SIGTERM, 143), (signal.SIGINT, 130), (signal.SIGHUP, 129)):
            pidfile = self.dir / f"grandchild-{code}"
            # the check runs a grandchild in the foreground (a `&` job would ignore INT) and its pid goes to a file
            p = self.start("me", "sh", "-c", f"sh -c 'echo $$ > {pidfile}; exec sleep 30'; :")
            self.until(lambda: pidfile.exists() and pidfile.read_text().strip())
            grandchild = int(pidfile.read_text())
            os.kill(grandchild, 0)  # alive now
            p.send_signal(sig)
            self.assertEqual(p.wait(timeout=10), code)
            self.assertFalse(Path(self.lock).exists())
            # gone, or a zombie nobody has reaped yet (a container without an init)
            gone = lambda: subprocess.run(["ps", "-o", "stat=", "-p", str(grandchild)], capture_output=True, text=True, timeout=10).stdout.strip()[:1] in ("", "Z")
            self.until(gone, secs=5)  # the grandchild went with the check

    def test_sigterm_while_waiting_removes_ticket(self):
        self.start("h", "sleep", "30", HEAVY_SLOTS="1")
        self.until(lambda: self.owned())
        w = self.start("w", "true", HEAVY_SLOTS="1")
        self.until(lambda: len(self.queue()) == 1)
        w.send_signal(signal.SIGTERM)
        self.assertEqual(w.wait(timeout=5), 143)  # at once, not after the poll
        self.assertEqual(self.queue(), [])
        self.assertTrue(self.held().exists())

    def test_exit_code_passes_through(self):
        self.assertEqual(self.run_heavy("me", "sh", "-c", "exit 7").returncode, 7)
        self.assertFalse(Path(self.lock).exists())

    def test_child_killed_by_signal_gives_128_plus_n(self):
        self.assertEqual(self.run_heavy("me", "sh", "-c", "kill -9 $$").returncode, 137)
        self.assertFalse(Path(self.lock).exists())

    def test_missing_command_is_127_and_frees_slot(self):
        r = self.run_heavy("me", "no-such-command-heavy-test")
        self.assertEqual(r.returncode, 127)
        self.assertFalse(Path(self.lock).exists())
        self.assertEqual(self.queue(), [])

    def test_stdin_reaches_the_command(self):
        r = subprocess.run(["bash", HEAVY, "w", "cat"], env=self.env(), input="hello\n", capture_output=True, text=True, timeout=30)
        self.assertEqual((r.returncode, r.stdout), (0, "hello\n"))

    def test_no_slots_file_prints_nothing_on_stderr(self):
        r = self.run_heavy("me", "true")
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        self.assertEqual(self.run_heavy("status").stderr, "")

    def test_last_word_ending_in_whitespace_still_frees_slot(self):
        for last in ("x ", "x\n", "\t", ""):
            r = self.run_heavy("me", "echo", last)
            self.assertEqual(r.returncode, 0)
            self.assertFalse(Path(self.lock).exists(), repr(last))

    def test_owner_is_one_trimmed_line_without_control_characters(self):
        p = self.start("me", "sh", "-c", "sleep 30 #\x01a\nb\t")
        self.until(lambda: self.owned())
        text = self.held().read_text()
        self.assertEqual(text.count("\n"), 1)
        self.assertTrue(all(c == "\n" or c >= " " for c in text), repr(text))
        self.assertRegex(text, rf"^me {p.pid} \d{{4}}-\d\d-\d\dT\S+Z sh -c sleep 30 # a b\n$")

    def test_slot_taken_over_by_someone_else_is_not_removed(self):
        p = self.start("me", "sleep", "30")
        self.until(lambda: self.owned())
        self.held().write_text(f"other {DEAD} 2020-01-01T00:00:00Z make x\n")
        p.send_signal(signal.SIGTERM)
        self.assertEqual(p.wait(timeout=10), 143)
        self.assertIn("other", self.held().read_text())

    def test_bad_who_is_refused_with_2(self):
        for who in ("", "a b", "x\ty", "x\ny", "x\x01y", " "):
            self.assertEqual(self.run_heavy(who, "true").returncode, 2, repr(who))
        self.assertEqual(self.run_heavy("only-who").returncode, 2)
        self.assertFalse(Path(self.lock).exists())
        self.assertEqual(self.queue(), [])

    def test_slot_count_sources_and_bad_values(self):
        n = lambda **env: len([l for l in self.status(**env) if l.startswith("slot ")])
        self.assertEqual(n(), 2)  # the kit's default
        slots = Path(self.lock + ".slots")
        slots.write_text("3\n")
        self.assertEqual(n(), 3)  # the file beats the default
        self.assertEqual(n(HEAVY_SLOTS="4"), 4)  # the env beats the file
        for bad in ("", "0", "abc", "1.5", "1000", "-2", "2 3"):
            slots.write_text(bad)
            self.assertEqual(n(), 2, repr(bad))  # a bad file falls to the default
            self.assertEqual(n(HEAVY_SLOTS="5"), 5, repr(bad))
        slots.write_text("3\n")
        for bad in ("", "0", "abc", "1.5", "1000"):
            self.assertEqual(n(HEAVY_SLOTS=bad), 3, repr(bad))  # a bad env falls to the file
        self.assertEqual(n(HEAVY_SLOTS="1"), 1)  # (999 is allowed, but listing 999 slots takes too long to run here)

    def test_changed_slots_file_is_picked_up_mid_wait(self):
        mark = self.dir / "mark"
        Path(self.lock + ".slots").write_text("1\n")
        self.start("h", "sleep", "30", HEAVY_SLOTS="")
        self.until(lambda: self.owned())
        w = self.start("w", "touch", str(mark))
        time.sleep(2.5)
        self.assertFalse(mark.exists())  # one slot, held
        Path(self.lock + ".slots").write_text("2\n")
        self.assertEqual(w.wait(timeout=15), 0)
        self.assertTrue(mark.exists())

    def test_status_lists_slots_then_queue_in_order(self):
        q = Path(self.lock + ".queue")
        q.mkdir()
        for name, who in (("100-1", "c"), ("99-2", "b"), ("5-2", "a2"), ("5-12", "a1")):
            (q / name).write_text(f"{who} 1 2020 cmd\n")
        self.assertEqual(
            self.status(),
            ["slot 1: free", "slot 2: free", "queue: a1 1 2020 cmd", "queue: a2 1 2020 cmd", "queue: b 1 2020 cmd", "queue: c 1 2020 cmd"],
        )

    def test_status_shows_holder(self):
        p = self.start("holder", "sleep", "30")
        self.until(lambda: self.owned())
        out = self.status()
        self.assertRegex(out[0], rf"^slot 1: holder {p.pid} \d{{4}}-\d\d-\d\dT\S+Z sleep 30$")
        self.assertEqual(out[1], "slot 2: free")

    def cross(self, first_script, second_script):
        a, b = self.dir / "first", self.dir / "second"
        h1 = self.start("h1", "sleep", "30", HEAVY_SLOTS="2")
        self.start("h2", "sleep", "30", HEAVY_SLOTS="2")
        self.until(lambda: self.owned(1) and self.owned(2))
        older = self.start("older", "touch", str(a), script=first_script, HEAVY_SLOTS="2")
        self.until(lambda: len(self.queue()) == 1)
        time.sleep(1.1)  # a later epoch second: no tie to settle
        newer = self.start("newer", "touch", str(b), script=second_script, HEAVY_SLOTS="2")
        self.until(lambda: len(self.queue()) == 2)
        h1.send_signal(signal.SIGTERM)  # one slot frees
        self.assertEqual(older.wait(timeout=60), 0)
        self.assertEqual(newer.wait(timeout=60), 0)
        self.assertLessEqual(a.stat().st_mtime_ns, b.stat().st_mtime_ns)

    def test_reference_waiter_first_then_kit_waiter(self):
        self.cross(REFERENCE, HEAVY)

    def test_kit_waiter_first_then_reference_waiter(self):
        self.cross(HEAVY, REFERENCE)


if __name__ == "__main__":
    unittest.main()
