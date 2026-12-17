#!/usr/bin/env python3
"""Tests for bin/heavy. Each test has its own HEAVY_LOCK in a temp folder and HEAVY_POLL=1; jobs are `sleep`, never CPU work.
HEAVY_BIN names the script under test (default: bin/heavy of this repo), so a mutated copy can be run against the suite.
Run: python3 tests/test_heavy.py"""
# A failed match or lookup raises in a test, which fails it: the Optional rules would only add asserts.
# pyright: reportOptionalMemberAccess=false
import os
import re
import shutil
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
CEILING = int(os.environ.get("HEAVY_TEST_CEILING", "120"))  # how long a wait may take on a loaded machine; a mutation run shortens it


class HeavyTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(prefix="heavy-test-")
        self.addCleanup(d.cleanup)
        self.dir = Path(d.name)
        self.lock = str(self.dir / "lock")
        self.procs = []
        self.addCleanup(self.stop_all)

    def stop_all(self):
        # TERM first: heavy passes it to its check's process group, so no sleep outlives the test. Every process runs in its own
        # session, so a KILL to its group at the end (even when the test failed or timed out) leaves no waiter behind.
        for p in self.procs:
            if p.poll() is None:
                p.send_signal(signal.SIGTERM)
        for p in self.procs:
            try:
                p.wait(timeout=CEILING)
            except subprocess.TimeoutExpired:
                pass
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except OSError:
                pass
            p.wait()
            for f in (p.stdin, p.stdout, p.stderr):
                if f:
                    f.close()
        self.kill_in_dir()

    def in_dir(self):  # live processes (not zombies) whose command line names this test's temp dir
        out = subprocess.run(["ps", "-wwaxo", "pid=,stat=,args="], capture_output=True, text=True, timeout=CEILING).stdout  # -ww: no cut at 80 columns
        return [int(ln.split(None, 2)[0]) for ln in out.splitlines() if str(self.dir) in ln and ln.split(None, 2)[1][:1] != "Z"
                and int(ln.split(None, 2)[0]) != os.getpid()]

    def kill_in_dir(self):
        for pid in self.in_dir():
            try:
                os.kill(pid, signal.SIGKILL)
            except OSError:
                pass

    def sh(self, argv, timeout=CEILING, input=None, **kw):  # subprocess.run in its own session; a timeout or error kills the group
        p = subprocess.Popen(argv, stdin=subprocess.PIPE if input is not None else subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, text=True, start_new_session=True, **kw)
        try:
            out, err = p.communicate(input, timeout=timeout)
        finally:
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except OSError:
                pass
            p.wait()
        return subprocess.CompletedProcess(argv, p.returncode, out, err)

    def env(self, **extra):
        e = {k: v for k, v in os.environ.items() if not k.startswith("HEAVY_")}
        e.update(HEAVY_LOCK=self.lock, HEAVY_POLL="1")
        e.update(extra)
        return e

    def start(self, *args, script=None, env=None, session=False, stdin=subprocess.DEVNULL, **extra):
        p = subprocess.Popen(
            ["bash", script or HEAVY, *args], env=self.env(**extra) if env is None else env,
            stdin=stdin, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True,  # session: kept for callers
        )
        self.procs.append(p)
        return p

    def run_heavy(self, *args, timeout=CEILING, cwd=None, **env):
        return self.sh(["bash", HEAVY, *args], env=self.env(**env), timeout=timeout, cwd=cwd)

    def until(self, ok, secs=CEILING):  # a ceiling for a loaded machine, never a budget: the loop ends the moment ok() holds
        end = time.time() + secs
        while not ok():
            if time.time() > end:
                self.fail("timed out")
            time.sleep(0.05)

    def settled(self, p, n=1):
        # Held by p's check: the owner line has the check's pid (written just after the launch), not heavy's own.
        return self.owned(n) and f" {p.pid} " not in self.held(n).read_text().split("\n")[0]

    def dwell(self, polls=3):
        # A "still waiting" assertion has no event to wait for: let the waiter go round its poll loop a few times (HEAVY_POLL=1).
        time.sleep(polls)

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
        self.dwell()
        self.assertFalse(mark.exists())  # both slots held
        a.send_signal(signal.SIGTERM)
        self.assertEqual(c.wait(timeout=120), 0)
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
        self.dwell()
        self.assertIsNone(w.poll())  # fresh: someone holds it
        w.send_signal(signal.SIGTERM)
        w.wait(timeout=CEILING)
        self.assertTrue(self.held().exists())  # not ours: left alone
        old = time.time() - 2 * 3600
        os.utime(self.lock, (old, old))  # the same as touch -t on the folder
        r = self.run_heavy("me", "true", HEAVY_SLOTS="1")
        self.assertEqual(r.returncode, 0)
        self.assertIn("over 60 min", r.stderr)
        self.assertFalse(Path(self.lock).exists())

    def test_slot_changed_between_check_and_clear_is_not_cleared(self):
        # A stand-in `find` (used only for the 60-minute rule) says the slot is old; on its second call, the one after the
        # two-poll confirmation, someone else takes the slot as it answers, so only the re-check before the rm saves it.
        Path(self.lock).mkdir()
        self.held().write_text("by hand\n")
        bindir = self.dir / "fakebin"
        bindir.mkdir()
        find = bindir / "find"
        find.write_text(
            f'#!/bin/bash\n[ -e "{self.dir}/first" ] || {{ touch "{self.dir}/first"; echo "$1"; exit; }}\n'
            f'[ -e "{self.dir}/done" ] || {{ touch "{self.dir}/done"; echo "taker {os.getpid()} 2020-01-01T00:00:00Z x" > "{self.lock}/owner"; }}\necho "$1"\n')
        find.chmod(find.stat().st_mode | stat.S_IEXEC)
        env = self.env(HEAVY_SLOTS="1")
        env["PATH"] = f"{bindir}:{env['PATH']}"
        w = self.start("me", "true", env=env)
        self.until(lambda: (self.dir / "done").exists() and len(self.queue()) == 1)  # the stand-in find ran; the waiter is queued
        self.dwell()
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
        self.dwell()
        self.assertIsNone(w.poll())  # one free slot, but the older ticket has it
        self.assertFalse(Path(self.lock).exists())
        older.unlink()
        self.assertEqual(w.wait(timeout=120), 0)

    def test_non_file_in_queue_is_skipped(self):
        (Path(self.lock + ".queue") / f"1-{os.getpid()}").mkdir(parents=True)  # a live pid: counted, it would block
        self.assertEqual(self.run_heavy("me", "true", HEAVY_SLOTS="1", timeout=120).returncode, 0)
        self.assertEqual(self.queue(), [f"1-{os.getpid()}"])  # skipped, not removed
        self.assertEqual([l for l in self.status() if l.startswith("queue:")], [])

    def test_signals_release_slot_and_pass_through_as_128_plus_n(self):
        for sig, code in ((signal.SIGTERM, 143), (signal.SIGINT, 130), (signal.SIGHUP, 129)):
            pidfile = self.dir / f"child-{code}"
            p = self.start("me", "sh", "-c", f"echo $$ > {pidfile}; exec sleep 30")
            self.until(lambda: pidfile.exists() and pidfile.read_text().strip())
            child = int(pidfile.read_text())
            p.send_signal(sig)
            self.assertEqual(p.wait(timeout=CEILING), code)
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
            self.assertEqual(p.wait(timeout=CEILING), code)
            self.assertFalse(Path(self.lock).exists())
            # gone, or a zombie nobody has reaped yet (a container without an init)
            gone = lambda: subprocess.run(["ps", "-o", "stat=", "-p", str(grandchild)], capture_output=True, text=True, timeout=CEILING).stdout.strip()[:1] in ("", "Z")
            self.until(gone)  # the grandchild went with the check

    def test_sigterm_while_waiting_removes_ticket(self):
        self.start("h", "sleep", "30", HEAVY_SLOTS="1")
        self.until(lambda: self.owned())
        w = self.start("w", "true", HEAVY_SLOTS="1")
        self.until(lambda: len(self.queue()) == 1)
        w.send_signal(signal.SIGTERM)
        self.assertEqual(w.wait(timeout=60), 143)  # at once, not after the poll (the INT test below measures that)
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
        r = self.sh(["bash", HEAVY, "w", "cat"], env=self.env(), input="hello\n", timeout=120)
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
        self.until(lambda: self.settled(p))
        text = self.held().read_text()
        self.assertEqual(text.count("\n"), 2)  # line 1: the owner line; line 2: heavy's own pid
        self.assertTrue(all(c == "\n" or c >= " " for c in text), repr(text))
        line1, line2 = text.split("\n")[:2]
        self.assertRegex(line1, r"^me \d+ \d{4}-\d\d-\d\dT\S+Z sh -c sleep 30 # a b$")
        self.assertRegex(line2, rf"^{p.pid}(@\S+)?$")  # one field: the pid, then @ and its start time when ps knows it

    def test_slot_taken_over_by_someone_else_is_not_removed(self):
        p = self.start("me", "sleep", "30")
        self.until(lambda: self.settled(p))
        self.held().write_text(f"other {DEAD} 2020-01-01T00:00:00Z make x\n")
        p.send_signal(signal.SIGTERM)
        self.assertEqual(p.wait(timeout=CEILING), 143)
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
        self.until(lambda: len(self.queue()) == 1)
        self.dwell()
        self.assertFalse(mark.exists())  # one slot, held
        Path(self.lock + ".slots").write_text("2\n")
        self.assertEqual(w.wait(timeout=120), 0)
        self.assertTrue(mark.exists())

    def test_status_lists_slots_then_queue_in_order(self):
        q = Path(self.lock + ".queue")
        q.mkdir()
        for name, who in (("100-1", "c"), ("99-2", "b"), ("5-2", "a2"), ("5-12", "a1"), ("7-10", "t10"), ("7-9", "t9")):
            (q / name).write_text(f"{who} 1 2020 cmd\n")
        # Same epoch: by pid as a number (9 before 10), not as text.
        self.assertEqual(
            self.status(),
            ["slot 1: free", "slot 2: free", "queue: a2 1 2020 cmd", "queue: a1 1 2020 cmd", "queue: t9 1 2020 cmd",
             "queue: t10 1 2020 cmd", "queue: b 1 2020 cmd", "queue: c 1 2020 cmd"],
        )

    def hand_owner(self, text):
        Path(self.lock).mkdir()
        self.held().write_text(text)

    def test_owner_with_dead_check_but_live_heavy_pid_is_not_taken_over(self):
        self.hand_owner(f"old {DEAD} 2020-01-01T00:00:00Z x\n{os.getpid()}\n")
        p = self.start("w", "true", HEAVY_SLOTS="1")
        self.dwell(4)  # several polls: the old two-poll rule would have cleared it by now
        self.assertIsNone(p.poll())
        self.assertTrue(self.held().read_text().startswith("old "))

    def test_owner_with_both_pids_dead_is_taken_over(self):
        self.hand_owner(f"old {DEAD} 2020-01-01T00:00:00Z x\n{DEAD}\n")
        r = self.run_heavy("me", "true", HEAVY_SLOTS="1")
        self.assertEqual(r.returncode, 0)
        self.assertIn("taking it over", r.stderr)

    def test_status_shows_only_the_first_owner_line(self):
        self.hand_owner(f"old {DEAD} 2020-01-01T00:00:00Z x\n{os.getpid()}\n")
        self.assertEqual(self.status(), [f"slot 1: old {DEAD} 2020-01-01T00:00:00Z x [cleanup pending]", "slot 2: free"])

    def test_status_says_cleanup_pending_only_when_the_check_is_dead_and_its_heavy_is_alive(self):
        # Condition (stateless, so status can tell it): line 1's check pid is dead AND line 2's heavy is alive. Not "overdue":
        # status cannot know how many polls a waiter has counted.
        line1 = f"old {DEAD} 2020-01-01T00:00:00Z x"
        for owner, pending in (
            (f"{line1}\n{os.getpid()}\n", True), (f"{line1}\n{DEAD}\n", False), (f"{line1}\n", False),
            (f"old {os.getpid()} 2020-01-01T00:00:00Z x\n{os.getpid()}\n", False),
            (f"{line1}\n{os.getpid()}@MonJan100:00:002001\n", False),  # a live pid with another start: reused
        ):
            with self.subTest(owner=owner):
                Path(self.lock).mkdir(exist_ok=True)
                self.held().write_text(owner)
                self.assertEqual(self.status()[0].endswith(" [cleanup pending]"), pending)

    def test_the_hold_count_starts_again_when_the_owner_line_changes(self):
        # Bound 3. The waiter is stepped through its polls by a gated `sleep` (fixtures/gated-sleep.sh): tick.n appears
        # when poll n's wait begins, go.n lets it end. Owner A is counted on polls 1 and 2; then the owner file becomes B
        # (another dead check, another live line 2). With the count tied to the owner line, B holds the slot through
        # polls 3, 4 and 5 (count 1 to 3). Without it B would inherit A's 2, reach the bound on poll 4 and be cleared
        # on poll 5.
        bindir = self.dir / "fakesleep"
        bindir.mkdir()
        shutil.copy(HERE / "fixtures" / "gated-sleep.sh", bindir / "sleep")
        (bindir / "sleep").chmod(0o755)
        env = self.env(HEAVY_SLOTS="1", HEAVY_HOLD_POLLS="3", GATE_DIR=str(self.dir))
        env["PATH"] = f"{bindir}:{env['PATH']}"
        self.addCleanup((self.dir / "go.all").touch)
        tick, go = (lambda n: self.dir / f"tick.{n}"), (lambda n: (self.dir / f"go.{n}").touch())
        self.hand_owner(f"A {DEAD} 2020-01-01T00:00:00Z x\n{os.getpid()}\n")
        p = self.start("w", "true", env=env)
        self.until(tick(1).exists)
        go(1)
        self.until(tick(2).exists)  # polls 1 and 2 have run: A is counted twice
        self.held().write_text(f"B {DEAD} 2020-01-01T00:00:00Z y\n{os.getpid()}\n")
        for n in (2, 3, 4):
            go(n)
            self.until(lambda n=n: tick(n + 1).exists() or p.poll() is not None)
        self.assertIsNone(p.poll())  # poll 5 ran and the waiter is waiting again
        self.assertTrue(tick(5).exists())
        self.assertTrue(self.held().read_text().startswith("B "))
        (self.dir / "go.all").touch()
        self.assertEqual(p.wait(timeout=CEILING), 0)  # B is cleared once its own bound has passed
        err = p.stderr.read()
        self.assertIn("y; taking it over", err)  # the message names owner line 1 only (B's command is "y"),
        self.assertNotIn(f"\n{os.getpid()}; taking it over", err)  # not line 2

    def test_reference_waiter_waits_on_a_two_line_owner_whose_check_pid_is_alive(self):
        self.hand_owner(f"old {os.getpid()} 2020-01-01T00:00:00Z x\n{DEAD}\n")
        p = self.start("w", "true", script=REFERENCE, HEAVY_SLOTS="1")
        self.dwell(4)  # its awk '{print $2}' must read the check's pid from line 1 and ignore line 2
        self.assertIsNone(p.poll())
        self.assertTrue(self.held().read_text().startswith("old "))

    def test_reference_waiter_waits_when_line_2_is_a_pid_with_a_start_time(self):
        self.hand_owner(f"old {os.getpid()} 2020-01-01T00:00:00Z x\n{DEAD}@ThuDec1706:00:002026\n")
        p = self.start("w", "true", script=REFERENCE, HEAVY_SLOTS="1")
        self.dwell(4)  # line 2 is one field with no whitespace, so its awk '{print $2}' still gets the check's pid from line 1
        self.assertIsNone(p.poll())
        self.assertTrue(self.held().read_text().startswith("old "))

    def fake_ps(self, out=None):
        # env for a waiter whose `ps -o lstart=` prints the fixed start "Thu Dec 17 06:00:00 2026" (or `out`, "" for nothing)
        bindir = self.dir / "fakeps"
        bindir.mkdir(exist_ok=True)
        shutil.copy(HERE / "fixtures" / "fake-ps.sh", bindir / "ps")
        (bindir / "ps").chmod(0o755)
        e = self.env(HEAVY_SLOTS="1")
        e["PATH"] = f"{bindir}:{e['PATH']}"
        if out is not None:
            e["FAKE_PS_OUT"] = out
        return e

    def test_live_heavy_pid_with_the_recorded_start_keeps_the_slot(self):
        self.hand_owner(f"old {DEAD} 2020-01-01T00:00:00Z x\n{os.getpid()}@ThuDec1706:00:002026\n")
        p = self.start("w", "true", env=self.fake_ps())
        self.dwell(4)
        self.assertIsNone(p.poll())
        self.assertTrue(self.held().read_text().startswith("old "))

    def test_live_pid_with_another_start_time_is_a_reused_pid_and_the_slot_is_cleared(self):
        self.hand_owner(f"old {DEAD} 2020-01-01T00:00:00Z x\n{os.getpid()}@ThuDec1706:00:002025\n")
        p = self.start("w", "true", env=self.fake_ps())
        self.assertEqual(p.wait(timeout=CEILING), 0)
        self.assertIn("taking it over", p.stderr.read())

    def test_backstop_clears_a_slot_whose_heavy_pid_cannot_be_checked(self):
        # ps prints nothing, or line 2 is a bare pid: the pid alone keeps the slot, but only for HEAVY_HOLD_POLLS polls.
        for line2 in (f"{os.getpid()}@ThuDec1706:00:002026", f"{os.getpid()}"):
            with self.subTest(line2=line2):
                Path(self.lock).mkdir(exist_ok=True)
                self.held().write_text(f"old {DEAD} 2020-01-01T00:00:00Z x\n{line2}\n")
                env = self.fake_ps(out="")
                env["HEAVY_HOLD_POLLS"] = "2"
                p = self.start("w", "true", env=env)
                self.assertEqual(p.wait(timeout=CEILING), 0)
                self.assertIn("taking it over", p.stderr.read())

    def test_heavy_pid_equal_to_the_waiters_own_pid_is_ignored(self):
        # A reused heavy pid can be a waiter's own: it is alive, so it must not keep the slot. The owner names a live pid
        # first, then is rewritten to name the waiter itself (bound 999: only the own-pid rule can end this wait).
        self.hand_owner(f"old {DEAD} 2020-01-01T00:00:00Z x\n{os.getpid()}\n")
        p = self.start("w", "true", HEAVY_SLOTS="1", HEAVY_HOLD_POLLS="999")
        self.until(lambda: len(self.queue()) == 1)
        self.held().write_text(f"old {DEAD} 2020-01-01T00:00:00Z x\n{p.pid}\n")
        self.until(lambda: p.poll() is not None, secs=30)
        self.assertEqual(p.returncode, 0)
        self.assertIn("taking it over", p.stderr.read())

    def test_status_shows_holder(self):
        p = self.start("holder", "sleep", "30")
        self.until(lambda: self.settled(p))
        out = self.status()
        self.assertRegex(out[0], rf"^slot 1: holder \d+ \d{{4}}-\d\d-\d\dT\S+Z sleep 30$")
        self.assertEqual(out[1], "slot 2: free")

    def test_mkdir_that_is_not_exclusive_still_gives_one_holder(self):
        # uutils coreutils (Ubuntu 26.04) mkdir succeeds on an existing folder; the owner file is the claim.
        bindir = self.dir / "fakebin"
        bindir.mkdir()
        fake = bindir / "mkdir"
        # The first call plays the race: a rival's mkdir wins and writes its owner file, then ours "succeeds" too.
        fake.write_text(
            f'#!/bin/bash\n[ "$1" = -p ] && exec /bin/mkdir "$@"\nif [ ! -e "{self.dir}/raced" ]; then touch "{self.dir}/raced"; /bin/mkdir "$1"; '
            f'echo "rival {os.getpid()} 2020-01-01T00:00:00Z x" > "$1/owner"; exit 0; fi\nexec /bin/mkdir "$@"\n')
        fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
        env = self.env(HEAVY_SLOTS="1")
        env["PATH"] = f"{bindir}:{env['PATH']}"
        mark = self.dir / "second"
        w = self.start("second", "touch", str(mark), env=env)
        self.until(lambda: (self.dir / "raced").exists() and len(self.queue()) == 1)
        self.dwell()
        self.assertIsNone(w.poll())  # the rival keeps the slot; heavy did not take it
        self.assertFalse(mark.exists())
        self.assertIn("rival", self.held().read_text())

    def test_slot_is_not_cleared_while_its_holder_is_still_cleaning_up(self):
        # The check is gone but its heavy is still inside its cleanup (a stalled rm of the owner file). Its own pid on owner line 2
        # keeps the slot, so no waiter clears it and the late rm cannot delete a new claim. The rm stand-in
        # (fixtures/gated-rm.sh) stalls until the test says go, so there is no timing to tune.
        self.gated_cleanup({}, {})

    def test_start_time_is_compared_in_one_timezone_and_locale(self):
        # `ps -o lstart=` prints in the caller's TZ and locale (the REAL ps here, not the fake). The holder claims in New York
        # time and, when the machine has it, a German LANG; the waiter reads in UTC and LC_ALL=C. The holder is past its check and
        # held in cleanup (gated rm); the waiter must not take the slot.
        holder = {"TZ": "America/New_York", "LC_ALL": ""}
        if "de_DE.UTF-8" in subprocess.run(["locale", "-a"], capture_output=True, text=True).stdout.split():
            holder["LANG"] = "de_DE.UTF-8"
        self.gated_cleanup(holder, {"TZ": "UTC", "LC_ALL": "C"})

    def test_start_time_is_read_in_one_timezone_and_locale_by_the_waiter_too(self):
        # The other end: the holder is in UTC and the C locale, the waiter reads in Tokyo time and, when available, German.
        waiter = {"TZ": "Asia/Tokyo"}
        if "de_DE.UTF-8" in subprocess.run(["locale", "-a"], capture_output=True, text=True).stdout.split():
            waiter["LC_ALL"] = "de_DE.UTF-8"
        self.gated_cleanup({"TZ": "UTC", "LC_ALL": "C"}, waiter)

    def gated_cleanup(self, h1_env, h2_env):
        bindir = self.dir / "fakebin"
        bindir.mkdir()
        shutil.copy(HERE / "fixtures" / "gated-rm.sh", bindir / "rm")
        (bindir / "rm").chmod(0o755)
        gated = self.env(HEAVY_SLOTS="1", GATE_DIR=str(self.dir), **h1_env)
        gated["PATH"] = f"{bindir}:{gated['PATH']}"
        self.addCleanup((self.dir / "go").touch)  # never leave the stand-in waiting
        started2 = self.dir / "started2"
        h1 = self.start("h1", "true", env=gated)
        self.until((self.dir / "cleaning").exists)  # h1's check has run; its cleanup is stuck in rm
        h2 = self.start("h2", "touch", str(started2), HEAVY_SLOTS="1", **h2_env)
        self.until(lambda: len(self.queue()) == 1)
        self.dwell(4)  # several polls of h2 while h1 cleans up
        self.assertFalse(started2.exists())
        self.assertTrue(self.held().read_text().startswith("h1 "))
        (self.dir / "go").touch()
        self.assertEqual(h2.wait(timeout=CEILING), 0)
        self.assertTrue(started2.exists())
        self.assertNotIn("taking it over", h2.stderr.read())
        self.assertEqual(h1.wait(timeout=CEILING), 0)

    def test_pid_in_owner_line_is_the_checks_so_sigkill_to_heavy_keeps_the_slot(self):
        pidfile = self.dir / "check-pid"
        p = self.start("me", "sh", "-c", f"echo $$ > {pidfile}; exec sleep 30", HEAVY_SLOTS="1", session=True)
        self.until(lambda: pidfile.exists() and pidfile.read_text().strip())
        check = int(pidfile.read_text())
        self.addCleanup(lambda: os.kill(check, signal.SIGKILL) if self.alive(check) else None)
        self.until(lambda: self.held().read_text().split()[1:2] == [str(check)])  # the owner line names the check
        os.killpg(p.pid, signal.SIGKILL)  # heavy and its check's group leader die together only if the check is in heavy's group
        p.wait(timeout=CEILING)
        self.assertTrue(self.alive(check))  # the check has its own group: it survives
        self.assertTrue(self.held().exists())
        self.assertEqual(self.status()[0].split()[2:4], ["me", str(check)])  # held while the check lives
        os.kill(check, signal.SIGKILL)
        self.until(lambda: not self.alive(check))
        r = self.run_heavy("next", "true", HEAVY_SLOTS="1")  # now the pid is gone: stale, taken over
        self.assertEqual(r.returncode, 0)
        self.assertIn("taking it over", r.stderr)

    @staticmethod
    def alive(pid):
        out = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True, timeout=CEILING).stdout.strip()
        return out[:1] not in ("", "Z")

    def test_check_reading_a_terminal_gets_dev_null_and_ends(self):
        import pty
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        p = self.start("w", "cat", stdin=slave)  # heavy's stdin is a terminal
        self.assertEqual(p.wait(timeout=CEILING), 0)  # cat reads /dev/null, not the terminal, and ends

    def test_int_to_a_waiter_ends_the_wait_at_once(self):
        self.start("h", "sleep", "60", HEAVY_SLOTS="1", HEAVY_POLL="30")
        self.until(lambda: self.owned())
        # A background sleep ignores INT under some shells (bash 5 without job control); a stand-in sleep does so everywhere.
        bindir = self.dir / "fakebin"
        bindir.mkdir()
        fake = bindir / "sleep"
        fake.write_text('#!/bin/bash\ntrap "" INT\nexec /bin/sleep "$@"\n')
        fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
        env = self.env(HEAVY_SLOTS="1", HEAVY_POLL="30")
        env["PATH"] = f"{bindir}:{env['PATH']}"
        w = self.start("w", "true", env=env)
        self.until(lambda: len(self.queue()) == 1)
        self.dwell(1)  # past the ticket, into the sleep
        t = time.time()
        w.send_signal(signal.SIGINT)
        self.assertEqual(w.wait(timeout=CEILING), 130)
        self.assertLess(time.time() - t, 20)  # not the 30 s poll the sleep would have run out
        self.assertEqual(self.queue(), [])

    def cross(self, first_script, second_script):
        a, b = self.dir / "first", self.dir / "second"
        h1 = self.start("h1", "sleep", "30", HEAVY_SLOTS="2")
        self.start("h2", "sleep", "30", HEAVY_SLOTS="2")
        self.until(lambda: self.owned(1) and self.owned(2))
        older = self.start("older", "touch", str(a), script=first_script, HEAVY_SLOTS="2")
        self.until(lambda: len(self.queue()) == 1)
        first = int(self.queue()[0].split("-")[0])
        self.until(lambda: int(time.time()) > first)  # a later epoch second than the first ticket's: no tie to settle
        newer = self.start("newer", "touch", str(b), script=second_script, HEAVY_SLOTS="2")
        self.until(lambda: len(self.queue()) == 2)
        h1.send_signal(signal.SIGTERM)  # one slot frees
        self.assertEqual(older.wait(timeout=120), 0)
        self.assertEqual(newer.wait(timeout=120), 0)
        self.assertLessEqual(a.stat().st_mtime_ns, b.stat().st_mtime_ns)

    # --- HEAVY_MAX_HOLD: a hard cap on one check's run time ---

    def check_pid(self, n=1):
        return int(self.held(n).read_text().split("\n")[0].split()[1])

    STOPPED = r"^heavy: {who} stopped after (\d+)s \(cap {cap}s from {src}\): {cmd}; slot freed$"

    def stopped(self, stderr, who, cap, src, cmd):
        m = re.search(self.STOPPED.format(who=who, cap=cap, src=src, cmd=re.escape(cmd)), stderr, re.M)
        self.assertIsNotNone(m, stderr)
        return int(m.group(1))

    def checks(self, text):
        Path(self.lock + ".checks").write_text(text)

    def logs(self):
        p = Path(self.lock + ".log")
        return p.read_text().split("\n")[:-1] if p.exists() else []

    def repo(self, name="app"):
        d = self.dir / name
        d.mkdir(exist_ok=True)
        return os.path.realpath(d)

    def timer_sleeps(self, secs):
        out = subprocess.run(["ps", "-wwaxo", "stat=,args="], capture_output=True, text=True, timeout=CEILING).stdout
        return [ln for ln in out.splitlines() if ln.split(None, 1)[0][:1] != "Z" and ln.split(None, 1)[1:] == [f"sleep {secs}"]]

    def procs_with(self, args):  # live processes whose command line is exactly `args`; any found are killed at cleanup
        out = subprocess.run(["ps", "-wwaxo", "pid=,stat=,args="], capture_output=True, text=True, timeout=CEILING).stdout
        found = []
        for ln in out.splitlines():
            pid, stat, rest = (ln.split(None, 2) + ["", ""])[:3]
            if rest == args and stat[:1] != "Z":
                found.append(int(pid))
        return found

    def kill_leftovers(self, args):
        for pid in self.procs_with(args):
            os.kill(pid, signal.SIGKILL)

    def test_a_child_that_ignores_term_is_killed_even_when_the_group_leader_left_on_term(self):
        self.addCleanup(self.kill_leftovers, "sleep 4321")
        r = self.run_heavy("lead", "bash", "-c", '(trap "" TERM; exec sleep 4321 >/dev/null 2>&1) & wait', HEAVY_MAX_HOLD="1", HEAVY_KILL_GRACE="1")
        self.assertEqual(r.returncode, 124)
        self.assertEqual(self.procs_with("sleep 4321"), [])  # no process of the check's group outlives the freed slot

    def test_a_sigkilled_heavy_leaves_its_check_uncapped_and_its_timer_signals_nothing(self):  # the documented limit: never kill heavy with -9
        self.addCleanup(self.kill_leftovers, "sleep 4322")
        h = self.start("gone", "sh", "-c", "exec sleep 4322 >/dev/null 2>&1", HEAVY_SLOTS="1", HEAVY_MAX_HOLD="2", HEAVY_KILL_GRACE="1")
        self.until(lambda: self.settled(h))
        pid = self.check_pid()
        h.send_signal(signal.SIGKILL)
        h.wait(timeout=CEILING)
        time.sleep(4)  # past the cap and the grace
        self.assertEqual(self.procs_with("sleep 4322"), [pid])  # nothing signalled the check, so it runs on
        self.assertFalse([s for s in self.dir.iterdir() if ".cap." in s.name])  # and no marker was written
        os.kill(pid, signal.SIGKILL)  # ended by its own pid

    def test_a_dead_heavy_its_parent_has_not_reaped_still_ends_its_timer(self):  # a zombie passes kill -0 and shows its old start time
        self.addCleanup(self.kill_leftovers, "sleep 4329")
        h = self.start("zombie", "sh", "-c", "exec sleep 4329 >/dev/null 2>&1", HEAVY_SLOTS="1", HEAVY_MAX_HOLD="2", HEAVY_KILL_GRACE="1")
        self.until(lambda: self.settled(h))
        pid = self.check_pid()
        h.send_signal(signal.SIGKILL)  # and never h.wait(): this python parent does not reap it
        time.sleep(4)  # past the cap and the grace
        self.assertEqual(self.procs_with("sleep 4329"), [pid])  # the timer's parent is no longer heavy: nothing was signalled
        self.assertFalse([s for s in self.dir.iterdir() if ".cap." in s.name])
        os.kill(pid, signal.SIGKILL)

    def test_no_start_time_from_ps_counts_as_gone_so_the_timer_signals_nothing(self):
        stub = self.dir / "bin"
        stub.mkdir()
        (stub / "ps").write_text('#!/bin/sh\ncase "$*" in *lstart*) exit 0 ;; esac\nexec "$(PATH=/usr/bin:/bin command -v ps)" "$@"\n')
        (stub / "ps").chmod(0o755)
        self.addCleanup(self.kill_leftovers, "sleep 4330")
        h = self.start("nops", "sleep", "4330", HEAVY_SLOTS="1", HEAVY_MAX_HOLD="2", HEAVY_KILL_GRACE="1", PATH=f"{stub}:{os.environ['PATH']}")
        self.until(lambda: self.owned())
        pid = self.until_pid("sleep 4330")
        time.sleep(4)
        self.assertEqual(self.procs_with("sleep 4330"), [pid])  # lstart answered nothing: heavy counts as gone, the check is left alone
        os.kill(pid, signal.SIGKILL)

    def until_pid(self, args):
        self.until(lambda: len(self.procs_with(args)) == 1)
        return self.procs_with(args)[0]

    def test_a_heavy_whose_start_time_differs_is_never_signalled_for(self):  # the pid-reuse case: the timer's recorded start time is faked
        h = self.start("reuse", "sleep", "4328", HEAVY_SLOTS="1", HEAVY_MAX_HOLD="2", HEAVY_KILL_GRACE="1", HEAVY_TEST_HS="Mon Jan  1 00:00:00 2001")
        self.addCleanup(self.kill_leftovers, "sleep 4328")
        self.until(lambda: self.settled(h))
        pid = self.check_pid()
        time.sleep(4)  # past the cap and the grace
        self.assertEqual(self.procs_with("sleep 4328"), [pid])  # the timer saw another start time and left the check alone
        os.kill(pid, signal.SIGKILL)
        self.assertEqual(h.wait(timeout=CEILING), 137)  # the check's own death, not a cap exit
        self.assertNotIn("stopped after", h.stderr.read())

    def test_a_cap_kill_is_logged_only_with_exit_124(self):
        self.addCleanup(self.kill_leftovers, "sleep 4324")
        # the leader leaves on TERM, a child ignores it: heavy waits out the grace with the group still alive
        h = self.start("sig", "bash", "-c", '(trap "" TERM; exec sleep 4324 >/dev/null 2>&1) & wait', HEAVY_SLOTS="1", HEAVY_MAX_HOLD="1", HEAVY_KILL_GRACE="8")
        self.until(lambda: self.settled(h))
        self.until(lambda: [s for s in self.dir.iterdir() if ".cap." in s.name])  # the cap has fired: heavy is in its grace wait
        time.sleep(0.5)
        h.send_signal(signal.SIGHUP)  # heavy ends with 129 before it can report the cap
        h.wait(timeout=CEILING)
        lines = self.logs()
        self.assertEqual(len(lines), 1)
        f = lines[0].split("\t")
        self.assertEqual((f[3] == "124"), (f[5] == "cap-kill"), lines[0])

    def test_a_stale_cap_marker_with_the_same_pid_does_not_make_a_passing_run_exit_124(self):
        wrapper = f'touch "{self.lock}.cap.$$"; exec bash "{HEAVY}" quick true'  # heavy's pid is this shell's: its marker is stale
        r = self.sh(["bash", "-c", wrapper], env=self.env(HEAVY_MAX_HOLD="300"))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("cap-kill", self.logs()[0])

    def test_a_cap_hit_prints_one_stderr_line_and_a_failed_log_write_prints_nothing(self):
        r = self.run_heavy("one", "sleep", "30", HEAVY_MAX_HOLD="1", HEAVY_KILL_GRACE="1")
        self.assertEqual(r.returncode, 124)
        self.assertEqual(len(r.stderr.strip().splitlines()), 1, r.stderr)
        other = str(self.dir / "other")
        Path(other + ".log").mkdir()  # the log path cannot be appended to
        r = self.run_heavy("nolog", "bash", "-c", "exit 3", HEAVY_LOCK=other)
        self.assertEqual((r.returncode, r.stderr), (3, ""))

    def test_stopping_a_test_leaves_no_process_that_names_its_temp_dir(self):
        self.start("hold", "sleep", "4323", HEAVY_SLOTS="1")
        self.until(lambda: self.owned())
        self.start("wait", "touch", str(self.dir / "never"), HEAVY_SLOTS="1")  # a waiter whose command line names the temp dir
        self.until(lambda: len(self.queue()) == 1)
        self.assertTrue(self.in_dir())
        self.stop_all()
        self.assertEqual(self.in_dir(), [])

    def test_the_log_is_created_private(self):
        self.assertEqual(self.run_heavy("priv", "true").returncode, 0)
        self.assertEqual(stat.S_IMODE(os.stat(self.lock + ".log").st_mode), 0o600)

    def test_cap_stops_a_sleeping_check_frees_the_slot_and_the_waiter_runs(self):
        mark = self.dir / "waiter"
        t0 = time.time()
        h = self.start("holder", "sleep", "30", HEAVY_SLOTS="1", HEAVY_MAX_HOLD="2", HEAVY_KILL_GRACE="1")
        self.until(lambda: self.settled(h))
        pid = self.check_pid()
        w = self.start("waiter", "touch", str(mark), HEAVY_SLOTS="1")
        self.assertEqual(h.wait(timeout=CEILING), 124)
        self.assertLess(time.time() - t0, 20)  # not the 30 s the check would have slept
        self.stopped(h.stderr.read(), "holder", 2, "env", "sleep 30")
        self.assertEqual(w.wait(timeout=CEILING), 0)  # the slot was freed: the queued waiter ran
        self.assertTrue(mark.exists())
        self.assertFalse(Path(self.lock).exists())
        self.until(lambda: not self.alive(pid))  # the check's process is gone

    def test_cap_kills_a_check_that_ignores_term_after_the_grace(self):
        fixture = self.dir / "stubborn.sh"
        fixture.write_text(f'trap \'touch "{self.dir}/termed"\' TERM\nwhile :; do sleep 1; done\n')
        h = self.start("stubborn", "bash", str(fixture), HEAVY_SLOTS="1", HEAVY_MAX_HOLD="2", HEAVY_KILL_GRACE="1")
        self.until(lambda: self.settled(h))
        pid = self.check_pid()
        self.assertEqual(h.wait(timeout=CEILING), 124)  # the check never leaves on TERM, so only the KILL ended it
        self.assertTrue((self.dir / "termed").exists())  # TERM came first
        self.until(lambda: not self.alive(pid))
        self.assertFalse(Path(self.lock).exists())

    def test_check_that_ends_before_the_cap_passes_its_exit_code_and_logs_nothing(self):
        r = self.run_heavy("quick", "bash", "-c", "exit 7", HEAVY_MAX_HOLD="300")
        self.assertEqual(r.returncode, 7)
        self.assertNotIn("stopped after", r.stderr)
        self.assertFalse([s for s in self.dir.iterdir() if ".cap." in s.name])  # no marker left behind
        self.assertNotIn("cap-kill", self.logs()[0])

    def test_no_cap_unless_one_is_set(self):
        r = self.run_heavy("plain", "sleep", "3", HEAVY_KILL_GRACE="1")  # no env, no checks list
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stderr, "")

    def test_env_zero_disables_a_list_cap(self):
        app = self.repo()
        self.checks(f"[repo {app}] cap=1\n")
        r = self.run_heavy("z", "sleep", "3", cwd=app, HEAVY_MAX_HOLD="0", HEAVY_KILL_GRACE="1")
        self.assertEqual(r.returncode, 0)

    def test_section_cap_applies(self):
        app = self.repo()
        self.checks(f"[repo {app}] cap=2\nmake lint\n")
        r = self.run_heavy("s", "sleep", "30", cwd=app, HEAVY_KILL_GRACE="1")
        self.assertEqual(r.returncode, 124)
        self.stopped(r.stderr, "s", 2, "section", "sleep 30")

    def test_line_cap_beats_the_section_cap_and_the_longest_line_wins(self):
        app = self.repo()
        self.checks(f"[repo {app}] cap=1000\nsleep  cap=900\nsleep 30  cap=2\n# comment\n")
        r = self.run_heavy("l", "sleep", "30", cwd=app, HEAVY_KILL_GRACE="1")
        self.assertEqual(r.returncode, 124)
        self.stopped(r.stderr, "l", 2, "line", "sleep 30")

    def test_dollar_line_allows_only_options_after_it(self):
        app = self.repo()
        fixture = self.dir / "nap.sh"
        fixture.write_text("sleep 3\n")  # ignores its arguments
        self.checks(f"[repo {app}]\nbash {fixture} $ cap=1\n")
        self.assertEqual(self.run_heavy("d", "bash", str(fixture), "arg", cwd=app, HEAVY_KILL_GRACE="1").returncode, 0)  # an argument: not this line
        r = self.run_heavy("d", "bash", str(fixture), "-x", cwd=app, HEAVY_KILL_GRACE="1")  # an option: matches, capped
        self.assertEqual(r.returncode, 124)

    def test_env_beats_line_and_section_caps(self):
        app = self.repo()
        self.checks(f"[repo {app}] cap=1000\nsleep 30 cap=900\n")
        r = self.run_heavy("e", "sleep", "30", cwd=app, HEAVY_MAX_HOLD="2", HEAVY_KILL_GRACE="1")
        self.assertEqual(r.returncode, 124)
        self.stopped(r.stderr, "e", 2, "env", "sleep 30")

    def test_cwd_outside_every_section_gets_no_cap(self):
        self.checks(f"[repo {self.repo('other')}] cap=1\n")
        r = self.run_heavy("o", "sleep", "3", cwd=self.repo("app"), HEAVY_KILL_GRACE="1")
        self.assertEqual(r.returncode, 0)

    def test_worktree_and_subfolder_match_their_section(self):
        app = self.repo()
        wt = Path(app + ".worktrees") / "feat" / "sub"
        wt.mkdir(parents=True)
        self.checks(f"[repo {app}] cap=2\n")
        for cwd in (wt, Path(app)):
            r = self.run_heavy("w", "sleep", "30", cwd=cwd, HEAVY_KILL_GRACE="1")
            self.assertEqual(r.returncode, 124, cwd)
            self.stopped(r.stderr, "w", 2, "section", "sleep 30")

    def test_header_cap_survives_a_later_header_of_another_repo(self):
        app = self.repo()
        self.checks(f"[repo {app}] cap=2\nmake lint\n[repo {self.repo('other')}]\n")
        r = self.run_heavy("k", "sleep", "30", cwd=app, HEAVY_KILL_GRACE="1")
        self.assertEqual(r.returncode, 124)
        self.stopped(r.stderr, "k", 2, "section", "sleep 30")

    def test_a_later_headers_own_cap_does_not_leak_into_the_matching_section(self):
        app = self.repo()
        self.checks(f"[repo {app}] cap=2\n[repo {self.repo('other')}] cap=1000\n")
        r = self.run_heavy("n", "sleep", "30", cwd=app, HEAVY_KILL_GRACE="1")
        self.assertEqual(r.returncode, 124)
        self.stopped(r.stderr, "n", 2, "section", "sleep 30")

    def test_with_two_matching_headers_the_later_ones_cap_wins(self):
        app = self.repo()
        self.checks(f"[repo {app}] cap=1000\n[repo {self.repo('other')}] cap=1\n[repo {app}] cap=2\n")
        r = self.run_heavy("m", "sleep", "30", cwd=app, HEAVY_KILL_GRACE="1")
        self.assertEqual(r.returncode, 124)
        self.stopped(r.stderr, "m", 2, "section", "sleep 30")

    def test_unmatched_cwd_gets_no_cap_when_other_headers_have_caps(self):
        self.checks(f"[repo {self.repo('x')}] cap=1\n[repo {self.repo('y')}] cap=1\n")
        r = self.run_heavy("u", "sleep", "3", cwd=self.repo("app"), HEAVY_KILL_GRACE="1")
        self.assertEqual(r.returncode, 0)

    def test_status_shows_the_last_cap_hit(self):
        self.assertFalse([ln for ln in self.status() if "last cap hit" in ln])  # none before a hit
        r = self.run_heavy("capped", "sleep", "30", HEAVY_SLOTS="1", HEAVY_MAX_HOLD="1", HEAVY_KILL_GRACE="1")
        self.assertEqual(r.returncode, 124)
        last = [ln for ln in self.status(HEAVY_SLOTS="1") if ln.startswith("last cap hit: ")]
        self.assertEqual(len(last), 1)
        self.assertRegex(last[0], r"^last cap hit: capped \d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ stopped after [1-9]\d*s: sleep 30$")
        self.assertEqual(self.status(HEAVY_SLOTS="1")[-1], last[0])  # after the slots and the queue

    # --- the per-job log ---

    # who, start, elapsed, rc, load, cap-kill, enqueue, wait, command
    ISO = r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ"
    LOGLINE = rf"^(\S+)\t({ISO})\t(\d+)\t(\d+)\t(\d+(?:\.\d+)?)?\t(cap-kill)?\t({ISO})\t(\d+)\t(.*)$"

    def test_a_normal_job_writes_one_well_formed_log_line(self):
        r = self.run_heavy("norm", "bash", "-c", "exit 7")
        self.assertEqual(r.returncode, 7)
        lines = self.logs()
        self.assertEqual(len(lines), 1)
        self.assertEqual(len(lines[0].split("\t")), 9)
        m = re.match(self.LOGLINE, lines[0])
        self.assertIsNotNone(m, lines[0])
        self.assertEqual((m.group(1), m.group(4), m.group(6), m.group(9)), ("norm", "7", None, "bash -c exit 7"))
        self.assertLess(int(m.group(3)), 60)

    def test_a_job_that_got_a_slot_at_once_logs_wait_0(self):
        self.assertEqual(self.run_heavy("free", "true", HEAVY_SLOTS="1").returncode, 0)
        m = re.match(self.LOGLINE, self.logs()[0])
        self.assertIsNotNone(m)
        self.assertEqual(m.group(8), "0")
        self.assertLessEqual(m.group(7), m.group(2))  # enqueued no later than it started

    def test_a_job_that_waited_behind_a_held_slot_logs_the_wait(self):
        self.start("h", "sleep", "2", HEAVY_SLOTS="1", HEAVY_POLL="1")
        self.until(lambda: self.owned())
        w = self.start("w", "true", HEAVY_SLOTS="1", HEAVY_POLL="1")
        self.assertEqual(w.wait(timeout=CEILING), 0)
        self.until(lambda: len(self.logs()) == 2)
        m = re.match(self.LOGLINE, [ln for ln in self.logs() if ln.startswith("w\t")][0])
        self.assertIsNotNone(m)
        self.assertGreaterEqual(int(m.group(8)), 1)  # held 2 s from before the waiter queued; whole seconds truncate
        self.assertLess(m.group(7), m.group(2))  # queued strictly before it started
        said = [ln for ln in w.stderr.read().splitlines() if ln.startswith("heavy: acquired")]
        self.assertEqual(len(said), 1)
        self.assertRegex(said[0], r"^heavy: acquired \d\d:\d\d:\d\d \(waited \d+s\)$")
        self.assertIn(f"(waited {m.group(8)}s)", said[0])  # the same whole-second wait the log holds

    def test_a_job_with_a_free_slot_prints_no_acquired_line(self):
        self.assertNotIn("acquired", self.run_heavy("free", "true", HEAVY_SLOTS="1").stderr)

    def test_a_reader_that_left_stderr_does_not_kill_a_queued_job_that_got_its_slot(self):
        self.start("h", "sleep", "2", HEAVY_SLOTS="1", HEAVY_POLL="1")
        self.until(lambda: self.owned())
        mark = self.dir / "ran"
        # head -1 leaves after the "waiting" line; the later "acquired" line then has no reader (SIGPIPE must not end heavy)
        self.sh(["bash", "-c", 'bash "$0" w touch "$1" 2>&1 | head -1', HEAVY, str(mark)],
            env=self.env(HEAVY_SLOTS="1", HEAVY_POLL="1"), timeout=30)
        self.until(lambda: mark.exists(), 15)
        self.until(lambda: not self.held().exists(), 15)
        self.until(lambda: len([ln for ln in self.logs() if ln.startswith("w\t")]) == 1, 15)

    def test_a_job_whose_clock_ticks_over_a_second_without_queueing_logs_wait_0(self):
        fake = self.dir / "bin"
        fake.mkdir()
        (fake / "date").write_text(
            '#!/bin/bash\n'
            'if [ "$*" = "+%s" ]; then\n'
            f'  n=$(cat "{self.dir}/n" 2>/dev/null || echo 0); echo $((n + 1)) > "{self.dir}/n"\n'
            '  /bin/date +%s | { read t; echo $((t + n)); }\n'   # the first reading is true, every later one a second on
            'else exec /bin/date "$@"; fi\n')
        (fake / "date").chmod(0o755)
        r = self.run_heavy("free", "true", HEAVY_SLOTS="1", PATH=f"{fake}:{os.environ['PATH']}")
        self.assertEqual(r.returncode, 0, r.stderr)
        m = re.match(self.LOGLINE, self.logs()[0])
        self.assertIsNotNone(m)
        self.assertEqual(m.group(8), "0")

    def test_status_reads_the_command_of_an_old_seven_field_cap_kill_line(self):
        iso = "2026-01-02T03:04:05Z"
        old = f"oldwho\t{iso}\t5\t124\t0.5\tcap-kill\tsleep 9\n"
        new = f"newwho\t{iso}\t6\t124\t0.5\tcap-kill\t{iso}\t0\tsleep 8\n"
        log = Path(self.lock + ".log")
        log.write_text(new + old)
        self.assertIn(f"last cap hit: oldwho {iso} stopped after 5s: sleep 9", self.status(HEAVY_SLOTS="1"))
        log.write_text(old + new)
        self.assertIn(f"last cap hit: newwho {iso} stopped after 6s: sleep 8", self.status(HEAVY_SLOTS="1"))

    def test_a_cap_kill_writes_one_line_with_cap_kill_and_124(self):
        r = self.run_heavy("kill", "sleep", "30", HEAVY_MAX_HOLD="1", HEAVY_KILL_GRACE="1")
        self.assertEqual(r.returncode, 124)
        lines = self.logs()
        self.assertEqual(len(lines), 1)
        m = re.match(self.LOGLINE, lines[0])
        self.assertIsNotNone(m, lines[0])
        self.assertEqual((m.group(4), m.group(6), m.group(9)), ("124", "cap-kill", "sleep 30"))

    def test_a_command_with_a_tab_or_newline_stays_on_one_log_line(self):
        self.assertEqual(self.run_heavy("tabs", "bash", "-c", "true\t#a\ntrue").returncode, 0)
        lines = self.logs()
        self.assertEqual(len(lines), 1)
        self.assertEqual(len(lines[0].split("\t")), 9)
        self.assertEqual(lines[0].split("\t")[8], "bash -c true #a true")

    def test_a_waiter_stopped_in_the_queue_writes_no_log_line(self):
        self.start("h", "sleep", "30", HEAVY_SLOTS="1")
        self.until(lambda: self.owned())
        w = self.start("w", "true", HEAVY_SLOTS="1")
        self.until(lambda: len(self.queue()) == 1)
        w.send_signal(signal.SIGTERM)
        self.assertEqual(w.wait(timeout=CEILING), 143)
        self.assertEqual(self.logs(), [])

    def test_no_timer_process_is_left_after_a_normal_exit(self):
        self.assertEqual(self.timer_sleeps(7654), [])
        r = self.run_heavy("quick", "true", HEAVY_MAX_HOLD="7654")
        self.assertEqual(r.returncode, 0)
        self.until(lambda: self.timer_sleeps(7654) == [])

    def test_signal_to_heavy_is_still_forwarded_with_a_cap_set(self):
        h = self.start("sig", "sleep", "30", HEAVY_SLOTS="1", HEAVY_MAX_HOLD="7655")
        self.until(lambda: self.settled(h))
        pid = self.check_pid()
        h.send_signal(signal.SIGTERM)
        self.assertEqual(h.wait(timeout=CEILING), 143)
        self.assertNotIn("HEAVY_MAX_HOLD", h.stderr.read())
        self.until(lambda: not self.alive(pid) and self.timer_sleeps(7655) == [])

    # --- lock=<name> on a [repo] header of the default base's checks file picks that repo's lock ---

    def mapped(self, header_tail="lock=kit-heavy.lock", mapped_checks=None):
        """A scratch HOME whose default base maps the repo `app`; returns (app, default base, mapped base)."""
        app = self.repo()
        state = self.dir / "home" / ".local" / "state"
        state.mkdir(parents=True, exist_ok=True)
        (state / "ark-heavy.lock.checks").write_text(f"[repo {app}] {header_tail}\n")
        if mapped_checks is not None:
            (state / "kit-heavy.lock.checks").write_text(mapped_checks.format(app=app))
        return app, state / "ark-heavy.lock", state / "kit-heavy.lock"

    def run_default(self, *args, cwd, **extra):  # no HEAVY_LOCK: the default base lives under the scratch HOME
        e = self.env(**extra)
        del e["HEAVY_LOCK"]
        e.update(extra, HOME=str(self.dir / "home"))
        return self.sh(["bash", HEAVY, *args], env=e, cwd=cwd)

    def log_of(self, base):
        p = Path(str(base) + ".log")
        return p.read_text().splitlines() if p.exists() else []

    def test_mapped_repo_check_runs_in_the_mapped_lock(self):
        app, default, kit = self.mapped()
        r = self.run_default("m", "bash", "-c", f"test -f {kit}/owner && test ! -e {default}/owner", cwd=app)
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        self.assertEqual(len(self.log_of(kit)), 1)
        self.assertEqual(self.log_of(default), [])

    def test_status_follows_the_mapping_too(self):
        app, default, kit = self.mapped()
        self.start("s", "sleep", "30", HEAVY_LOCK=str(kit))  # a holder in the mapped lock
        self.until(lambda: (kit / "owner").exists() and (kit / "owner").read_text() != "")
        self.assertIn("slot 1: s ", self.run_default("status", cwd=app).stdout)
        self.assertIn("slot 1: free", self.run_default("status", cwd=self.repo("other")).stdout)

    def test_heavy_lock_env_beats_the_mapping(self):
        app, default, kit = self.mapped()
        self.checks(f"[repo {app}] lock=other.lock\n")  # the env base's own file maps too: a map that ignored HEAVY_LOCK would follow it
        r = self.run_default("e", "true", cwd=app, HEAVY_LOCK=self.lock)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(len(self.logs()), 1)
        self.assertEqual((self.log_of(kit), self.log_of(default), self.log_of(self.dir / "other.lock")), ([], [], []))

    def test_bad_lock_names_fall_back_to_the_default_with_one_line(self):
        for bad in ("../x", "a/b", ".", "..", ""):
            app, default, kit = self.mapped(f"lock={bad}")
            r = self.run_default("b", "true", cwd=app)
            self.assertEqual(r.returncode, 0, bad)
            # bash's own job-control noise (a racing setpgid) is not ours: count only heavy's line
            self.assertEqual(len([ln for ln in r.stderr.splitlines() if ln.startswith("heavy: ignoring lock=")]), 1, (bad, r.stderr))
            self.assertEqual(len(self.log_of(default)), 1, bad)
            self.assertFalse((self.dir / "home" / ".local" / "x.log").exists())
            Path(str(default) + ".log").unlink()

    def test_overlong_and_default_prefixed_names_fall_back_with_the_line(self):
        # capitals too: on a case-insensitive filesystem ARK-HEAVY.LOCK.queue IS the default lock's own .queue folder
        for bad in ("a" * 201, "ark-heavy.lock.queue", "ark-heavy.lock.2", "ARK-HEAVY.LOCK.queue", "Kit-Heavy.lock"):
            app, default, kit = self.mapped(f"lock={bad}")
            r = self.run_default("n", "true", cwd=app)
            self.assertEqual(r.returncode, 0, bad)
            self.assertEqual(len([ln for ln in r.stderr.splitlines() if ln.startswith("heavy: ignoring lock=")]), 1, (bad, r.stderr))
            self.assertEqual(len(self.log_of(default)), 1, bad)
            Path(str(default) + ".log").unlink()
        app, default, kit = self.mapped(f"lock={'a' * 200}")  # 200 is allowed
        self.assertEqual(self.run_default("n", "true", cwd=app).stderr, "")
        self.assertEqual(len(self.log_of(default.parent / ("a" * 200))), 1)

    def test_a_bad_name_with_a_gone_stderr_reader_still_runs_the_check(self):
        app, default, kit = self.mapped("lock=../x")
        r_fd, w_fd = os.pipe()
        os.close(r_fd)  # the read end is gone: writing the warning raises SIGPIPE
        e = self.env()
        del e["HEAVY_LOCK"]
        e["HOME"] = str(self.dir / "home")
        p = subprocess.Popen(["bash", HEAVY, "g", "true"], env=e, cwd=app, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=w_fd, start_new_session=True)
        os.close(w_fd)
        try:
            rc = p.wait(timeout=30)
        finally:
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except OSError:
                pass
        self.assertEqual(rc, 0)
        self.assertEqual(len(self.log_of(default)), 1)

    def test_a_worktree_of_the_repo_uses_its_lock_but_a_sibling_does_not(self):
        app, default, kit = self.mapped()
        wt = Path(app + ".worktrees") / "x"
        wt.mkdir(parents=True)
        other = Path(app + "-other")
        other.mkdir()
        self.assertEqual(self.run_default("w", "true", cwd=wt).stderr, "")
        self.assertEqual((len(self.log_of(kit)), self.log_of(default)), (1, []))
        self.assertEqual(self.run_default("o", "true", cwd=other).stderr, "")
        self.assertEqual((len(self.log_of(kit)), len(self.log_of(default))), (1, 1))

    def test_a_symlinked_cwd_matches_the_repo(self):
        app, default, kit = self.mapped()
        link = self.dir / "link"
        link.symlink_to(app)
        # PWD names the link, as a shell that cd'd through it would leave it: plain `pwd` would say the link
        self.assertEqual(self.run_default("l", "true", cwd=link, PWD=str(link)).stderr, "")
        self.assertEqual((len(self.log_of(kit)), self.log_of(default)), (1, []))

    def test_unmapped_repo_uses_the_default_lock(self):
        app, default, kit = self.mapped()
        r = self.run_default("u", "true", cwd=self.repo("other"))
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        self.assertEqual((len(self.log_of(default)), self.log_of(kit)), (1, []))

    def test_caps_come_from_the_mapped_locks_checks_file(self):
        for tail in ("lock=kit-heavy.lock", "lock=kit-heavy.lock cap=1", "cap=1 lock=kit-heavy.lock"):
            app, default, kit = self.mapped(tail, mapped_checks="[repo {app}] " + tail.replace("lock=kit-heavy.lock", "").strip() + "\n")
            r = self.run_default("c", "sleep", "3", cwd=app, HEAVY_KILL_GRACE="1")
            want = 124 if "cap=1" in tail else 0
            self.assertEqual(r.returncode, want, (tail, r.stderr))
            if want == 124:
                self.stopped(r.stderr, "c", 1, "section", "sleep 3")
        # a cap only in the default base's file does not apply: the mapped base's file is the one read
        app, default, kit = self.mapped("lock=kit-heavy.lock cap=1", mapped_checks="")
        self.assertEqual(self.run_default("c", "sleep", "3", cwd=app, HEAVY_KILL_GRACE="1").returncode, 0)

    # --- a gone stderr reader (heavy w cmd 2>&1 | head -1) must not kill heavy: the read end is closed right after the start ---

    def gone_reader(self, *args, **env):
        w = self.start(*args, **env)
        w.stderr.close()
        return w

    def test_a_waiter_whose_stderr_reader_is_gone_still_runs_its_check(self):
        h = self.start("h", "sleep", "2", HEAVY_SLOTS="1")
        self.until(lambda: self.owned())
        mark = self.dir / "ran"
        w = self.gone_reader("w", "touch", str(mark), HEAVY_SLOTS="1")
        self.assertEqual(w.wait(timeout=CEILING), 0)
        self.assertTrue(mark.exists())
        self.assertEqual(h.wait(timeout=CEILING), 0)
        self.assertFalse(self.held().exists())
        self.assertEqual(self.queue(), [])
        self.assertEqual(len([ln for ln in self.logs() if ln.startswith("w\t")]), 1)

    def test_a_capped_check_whose_stderr_reader_is_gone_frees_its_slot(self):
        w = self.gone_reader("w", "sleep", "30", HEAVY_SLOTS="1", HEAVY_MAX_HOLD="1", HEAVY_KILL_GRACE="1")
        self.assertEqual(w.wait(timeout=CEILING), 124)
        self.assertFalse(self.held().exists())
        self.assertFalse(Path(self.lock).exists())
        lines = self.logs()
        self.assertEqual(len(lines), 1)
        self.assertIn("\tcap-kill\t", lines[0])

    def test_a_stale_takeover_whose_stderr_reader_is_gone_still_takes_the_slot(self):
        Path(self.lock).mkdir()
        self.held().write_text(f"old {DEAD} 2020-01-01T00:00:00Z make x\n")
        w = self.gone_reader("w", "true", HEAVY_SLOTS="1")
        self.assertEqual(w.wait(timeout=CEILING), 0)
        self.assertFalse(Path(self.lock).exists())
        self.assertEqual(self.queue(), [])
        self.assertEqual(len(self.logs()), 1)

    def test_the_real_head_1_pipe_form_over_a_stale_slot_exits_0_and_frees_the_slot(self):
        # head leaves after the waiting line; the stale-takeover line that follows then meets a closed pipe
        Path(self.lock).mkdir()
        self.held().write_text(f"old {DEAD} 2020-01-01T00:00:00Z make x\n")
        r = self.sh(["bash", "-c", f'bash "{HEAVY}" w true 2>&1 | head -1; echo "rc=${{PIPESTATUS[0]}}"'], env=self.env(HEAVY_SLOTS="1"))
        self.assertEqual(r.stdout.splitlines()[-1], "rc=0")
        self.assertIn("waiting, place 1", r.stdout)
        self.assertFalse(Path(self.lock).exists())

    def test_a_check_killed_by_a_signal_with_the_reader_gone_does_not_sigpipe_heavy(self):
        # bash itself prints a job report ("Abort trap: 6") to stderr when the check dies of a signal; a closed pipe must not kill heavy
        for _ in range(5):
            w = self.gone_reader("w", "bash", "-c", "kill -ABRT $$", HEAVY_SLOTS="1")
            self.assertEqual(w.wait(timeout=CEILING), 134)  # 128 + ABRT, not 141 (SIGPIPE)
            self.assertFalse(self.held().exists())
            self.assertFalse(Path(self.lock).exists())
        self.assertEqual(len(self.logs()), 5)

    PROBE = "yes | head -1 >/dev/null; echo ${PIPESTATUS[0]}"  # 141 = yes died of SIGPIPE; 1 = it inherited an ignore

    def test_the_check_keeps_the_default_sigpipe(self):
        # heavy ignores SIGPIPE for itself only: the check prints its own disposition, never head's output
        r = self.run_heavy("w", "timeout", "10", "bash", "-c", self.PROBE, HEAVY_SLOTS="1", timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout, "141\n")

    def test_the_guard_catches_a_heavy_started_with_sigpipe_ignored(self):
        wrapper = self.dir / "ignoring-heavy"
        wrapper.write_text(f"trap '' PIPE\nexec bash \"{HEAVY}\" \"$@\"\n")
        r = self.sh(["bash", str(wrapper), "w", "timeout", "10", "bash", "-c", self.PROBE], env=self.env(HEAVY_SLOTS="1"), timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotEqual(r.stdout, "141\n")

    def test_a_cap_line_with_the_reader_gone_does_not_leak_onto_stdout(self):
        # bash 3.2: once SIGPIPE is ignored, a say whose reader is gone keeps its text and flushes it to stdout at exit
        w = self.gone_reader("w", "sleep", "5", HEAVY_SLOTS="1", HEAVY_MAX_HOLD="1", HEAVY_KILL_GRACE="1")
        self.assertEqual(w.wait(timeout=CEILING), 124)
        self.assertNotIn("stopped after", w.stdout.read())

    def test_a_cap_line_with_a_live_reader_still_reaches_stderr(self):
        w = self.start("w", "sleep", "5", HEAVY_SLOTS="1", HEAVY_MAX_HOLD="1", HEAVY_KILL_GRACE="1")
        self.assertEqual(w.wait(timeout=CEILING), 124)
        self.assertIn("stopped after", w.stderr.read())
        self.assertNotIn("stopped after", w.stdout.read())

    def test_reference_waiter_first_then_kit_waiter(self):
        self.cross(REFERENCE, HEAVY)

    def test_kit_waiter_first_then_reference_waiter(self):
        self.cross(HEAVY, REFERENCE)


if __name__ == "__main__":
    unittest.main()
