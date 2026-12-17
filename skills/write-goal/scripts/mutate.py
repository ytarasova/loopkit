#!/usr/bin/env python3
"""Mutation testing for the lines a branch changed, with cosmic-ray (run by uvx; the kit never imports it).

    mutate.py <file>... --test "<command>" [--risk R1|R2] [--minutes N] [--base origin/main]

Run from inside the repo. `--test` is the command that runs ONLY the tests covering <file>... (it must pass unmutated). The flow is
cosmic-ray's own: a config file, `cosmic-ray init`, `cr-filter-git` (only lines changed versus --base), `cosmic-ray exec` with the
local distributor (one mutant at a time; the http distributor with `cosmic-ray http-worker` is the way to parallel workers), run in a
private copy of the tree so yours is never mutated. `exec` runs under `heavy` (the machine-wide lock; HEAVY_LOCK passes through)
inside the time box, which includes the wait for the lock: --minutes, else 10 for R1 and 20 for R2. Python files only: for
TypeScript run `npx stryker run --incremental`.

Prints one `Survivor: <file>:<line> <operator>, <the change>` line per mutant that lived (append why it stands: equivalent, or the
test that now kills it), then the line check-pr.py reads, `N of M killed`. If the box cut the run: `N of M killed, K not run
(time box)` and a `Not run:` line per mutant that did not. No changed line to mutate: says so, exit 0.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

BOX = {"R1": 10, "R2": 20}  # minutes


def cosmic_bin() -> str:
    """The bin folder of cosmic-ray's uvx environment (uv's cache keeps it between runs)."""
    r = subprocess.run(["uvx", "--from", "cosmic-ray", "python3", "-c", "import sys;print(sys.prefix)"],
                       capture_output=True, text=True, check=True)
    return os.path.join(r.stdout.strip(), "bin")


def toml(path: str, test: str, base: str, timeout: float) -> str:
    return (f"[cosmic-ray]\nmodule-path = {json.dumps(path)}\ntimeout = {timeout}\nexcluded-modules = []\n"
            f"test-command = {json.dumps(test)}\n\n[cosmic-ray.distributor]\nname = \"local\"\n\n"
            f"[cosmic-ray.filters.git-filter]\nbranch = {json.dumps(base)}\n")


def report(bin_: str, db: str) -> list:
    """The output lines from the session: a Survivor line per mutant that lived, a Not run line per mutant with no result, then the count."""
    dump = subprocess.run([f"{bin_}/cosmic-ray", "dump", db], capture_output=True, text=True, check=True).stdout
    live, notrun, killed, ran = [], [], 0, 0
    for line in dump.splitlines():
        item, res = json.loads(line)
        m = item["mutations"][0]
        where = f"{m['module_path']}:{m['start_pos'][0]} {m['operator_name']}"
        if res is None:
            notrun.append(f"Not run: {where}")
        elif res["worker_outcome"] != "skipped":  # skipped: not on a changed line
            ran += 1
            if res["test_outcome"] == "survived":
                old = [x[1:].strip() for x in res["diff"].splitlines() if x.startswith("-") and not x.startswith("---")]
                new = [x[1:].strip() for x in res["diff"].splitlines() if x.startswith("+") and not x.startswith("+++")]
                live.append(f"Survivor: {where}, {' '.join(old)} -> {' '.join(new)}"[:200])
            else:
                killed += 1  # killed, incompetent or timed out
    return live, notrun, killed, ran


def lines(live: list, notrun: list, killed: int, ran: int) -> list:
    """The output: Survivor lines, Not run lines, then the line check-pr.py reads."""
    return live + notrun + [f"{killed} of {ran} killed" + (f", {len(notrun)} not run (time box)" if notrun else "")]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("files", nargs="+")
    ap.add_argument("--test", required=True, help="the command that runs only the tests covering the files")
    ap.add_argument("--risk", choices=sorted(BOX), default="R1")
    ap.add_argument("--minutes", type=float)
    ap.add_argument("--base", default="origin/main")
    a = ap.parse_args()
    if any(not f.endswith(".py") for f in a.files):
        sys.exit("mutate: Python files only; for TypeScript run `npx stryker run --incremental`")
    if not shutil.which("uvx"):
        sys.exit("mutate: uvx not found (install uv); without it, hand mutants")
    deadline = time.time() + 60 * (a.minutes if a.minutes else BOX[a.risk])
    top = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True).stdout.strip()
    files = [os.path.relpath(os.path.abspath(f), top) for f in a.files]
    os.chdir(top)
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    t0 = time.time()
    if subprocess.run(a.test, shell=True, env=env).returncode:
        sys.exit("mutate: the test command fails on the unmutated tree; fix that first")
    bin_ = cosmic_bin()
    with tempfile.TemporaryDirectory(prefix="mutate.") as tmp:
        work = os.path.join(tmp, "tree")  # exec mutates in place: a copy, never the repo
        total = [[], [], 0, 0]  # survivors, not run, killed, ran
        for i, f in enumerate(files):
            cfg, db = os.path.join(tmp, f"{i}.toml"), os.path.join(tmp, f"{i}.sqlite")
            with open(cfg, "w") as c:
                c.write(toml(f, a.test, a.base, max(10.0, 5 * (time.time() - t0))))
            for cmd in ([f"{bin_}/cosmic-ray", "init", cfg, db], [f"{bin_}/cr-filter-git", "--config", cfg, db]):
                r = subprocess.run(cmd, capture_output=True, text=True)
                if r.returncode:
                    sys.exit(f"mutate: {os.path.basename(cmd[0])} failed for {f}: {(r.stderr or r.stdout).strip()[-300:]}")
            if i == 0:
                shutil.copytree(top, work, ignore=shutil.ignore_patterns(".git", "__pycache__", "node_modules"))
            run = [f"{bin_}/cosmic-ray", "exec", cfg, db]
            if shutil.which("heavy"):
                run = ["heavy", "mutate-" + os.path.basename(top).replace(" ", "-"), *run]
            p = subprocess.Popen(run, cwd=work, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                p.wait(timeout=max(1.0, deadline - time.time()))
            except subprocess.TimeoutExpired:
                p.terminate()  # TERM, never KILL: heavy passes it on and frees its slot or ticket
                p.wait()
            live, notrun, killed, ran = report(bin_, db)
            total = [total[0] + live, total[1] + notrun, total[2] + killed, total[3] + ran]
    if not (total[1] or total[3]):
        print(f"mutation: not-applicable, no line of {', '.join(files)} changed versus {a.base} holds a mutant")
    else:
        print("\n".join(lines(*total)))
    print(f"mutate: {time.time() - t0:.0f} s", file=sys.stderr)


if __name__ == "__main__":
    main()
