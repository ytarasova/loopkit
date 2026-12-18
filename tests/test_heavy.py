"""heavy's slot count: a whole number, or cpus/<d> (this machine's CPUs divided by d, at least 1)."""
import os
import subprocess
from pathlib import Path

HEAVY = Path(__file__).resolve().parent.parent / "bin" / "heavy"


def slots_shown(tmp_path, value):
    env = {**os.environ, "HEAVY_LOCK": str(tmp_path / "lock"), "HEAVY_SLOTS": value}
    out = subprocess.run([str(HEAVY), "status"], env=env, capture_output=True, text=True, check=True).stdout
    return sum(1 for line in out.splitlines() if line.startswith("slot "))


def test_cpus_divisor_sets_slots_from_cpu_count(tmp_path):
    cpus = os.cpu_count() or 1
    assert slots_shown(tmp_path, "cpus/1") == cpus
    assert slots_shown(tmp_path, "cpus/999") == 1
    assert slots_shown(tmp_path, "4") == 4
    assert slots_shown(tmp_path, "cpus/0") == 2  # not a valid count: falls through to the default
