#!/usr/bin/env python3
"""Mutation testing on the lines a branch changed, by cosmic-ray (run through uvx; the kit never imports it).

    mutate.py <file>... --test "<command that runs only the covering tests>" [--risk R1|R2] [--minutes N] [--base <commit>]

Commit first: it tests HEAD, in a detached git worktree it removes on exit, so your files are never mutated. --test runs WITHOUT a
shell (cosmic-ray splits it with shlex): no `VAR=x cmd`, no `&&`; wrap those in `python3 -c` or a script. cosmic-ray's own flow:
baseline (the test passes unmutated, else the run stops), init, cr-filter-git (lines changed versus --base, default the merge-base
with origin/main), exec (local distributor), dump. `exec` runs under `heavy` and a Python timeout; the box (R1 10, R2 20 minutes)
includes the wait for the lock. Prints a `Survivor:` line per mutant that lived (append why it stands) and `N of M killed`; a mutant
the box did not reach or whose test could not start is `Not run:`, and the count is `N of M killed, K not run` (`(time box)` when the
box cut the run). Python only; for TypeScript run `npx stryker run --incremental`."""

import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile

BOX = {"R1": 10, "R2": 20}  # minutes
CR = ["uvx", "--from", "cosmic-ray"]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("files", nargs="+")
    ap.add_argument("--test", required=True)
    ap.add_argument("--risk", choices=sorted(BOX), default="R1")
    ap.add_argument("--minutes", type=float)
    ap.add_argument("--base")
    a = ap.parse_args()
    if any(not f.endswith(".py") for f in a.files):
        sys.exit("mutate: Python files only; for TypeScript run `npx stryker run --incremental`")
    git = lambda *x, **kw: subprocess.run(["git", *x], capture_output=True, text=True, check=True, **kw).stdout.strip()
    top, base = git("rev-parse", "--show-toplevel"), a.base or git("merge-base", "origin/main", "HEAD")
    files = [os.path.relpath(os.path.abspath(f), top) for f in a.files]
    live, notrun, killed, cut = [], [], 0, False
    with tempfile.TemporaryDirectory(prefix="mutate.") as tmp:
        tree, cfg, db = f"{tmp}/tree", f"{tmp}/c.toml", f"{tmp}/s.sqlite"
        git("-C", top, "worktree", "add", "-q", "--detach", tree, "HEAD")
        try:
            with open(cfg, "w") as c:
                c.write(f"[cosmic-ray]\nmodule-path = {json.dumps(files)}\ntimeout = 60.0\nexcluded-modules = []\ntest-command = {json.dumps(a.test)}\n"
                        f'[cosmic-ray.distributor]\nname = "local"\n[cosmic-ray.filters.git-filter]\nbranch = {json.dumps(base)}\n')
            cr = lambda *x, **kw: subprocess.run([*CR, *x], cwd=tree, capture_output=True, text=True, **kw)
            if cr("cosmic-ray", "baseline", cfg).returncode:
                sys.exit("mutate: the test command fails unmutated (it runs without a shell)")
            for cmd in (["cosmic-ray", "init", cfg, db], ["cr-filter-git", "--config", cfg, db]):
                cr(*cmd, check=True)
            lock = ["heavy", "mutate-" + os.path.basename(top)] if shutil.which("heavy") else []  # HEAVY_LOCK passes through
            p = subprocess.Popen([*lock, *CR, "cosmic-ray", "exec", cfg, db], cwd=tree, start_new_session=True)
            try:
                rc = p.wait(timeout=60 * (a.minutes or BOX[a.risk]))
            except subprocess.TimeoutExpired:  # the box, which covers the wait for the lock: TERM the group (heavy passes it on), never KILL
                os.killpg(p.pid, signal.SIGTERM)
                rc = p.wait()
            if rc not in (0, 143, -15):  # 143, -15: stopped by the box above
                sys.exit(f"mutate: cosmic-ray exec failed ({rc})")
            for line in cr("cosmic-ray", "dump", db, check=True).stdout.splitlines():
                item, res = json.loads(line)
                m = item["mutations"][0]
                where = f"{m['module_path']}:{m['start_pos'][0]} {m['operator_name']}"
                if res is None:
                    cut = True
                    notrun.append(f"Not run: {where}")
                elif res["worker_outcome"] == "skipped":  # not on a changed line
                    continue
                elif res["test_outcome"] == "survived":
                    change = " -> ".join(x[1:].strip() for x in res["diff"].splitlines() if x[:1] in "+-" and x[:3] not in ("---", "+++"))
                    live.append(f"Survivor: {where}, {change}")
                elif res["test_outcome"] == "killed" or res["worker_outcome"] == "timeout":
                    killed += 1
                else:
                    notrun.append(f"Not run: {where} (the test could not start: {res['test_outcome']})")
        finally:
            git("-C", top, "worktree", "remove", "--force", tree)
    ran = killed + len(live)
    count = f"{killed} of {ran} killed" + (f", {len(notrun)} not run" + (" (time box)" if cut else "") if notrun else "")
    print("\n".join(live + notrun + [count]) if ran or notrun else f"mutation: not-applicable, no changed line of {', '.join(files)}")


if __name__ == "__main__":
    main()
