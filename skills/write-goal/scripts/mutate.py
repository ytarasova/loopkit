#!/usr/bin/env python3
"""Mutation testing on the lines a branch changed, by cosmic-ray (run through uvx; the kit never imports it).

    mutate.py <file>... --test "<command that runs only the covering tests>" [--risk R1|R2] [--minutes N] [--base origin/main]

cosmic-ray's own flow: init, cr-filter-git (the lines changed versus --base), exec (local distributor, in a private copy of the
tree), its dump. `exec` runs under `heavy` and `timeout`; the box (R1 10, R2 20 minutes) includes the wait for the lock. Prints a
`Survivor:` line per mutant that lived (append why it stands) and `N of M killed`; if the box cut the run, `N of M killed, K not
run (time box)` and a `Not run:` line each. Python only; for TypeScript run `npx stryker run --incremental`."""

import argparse
import json
import os
import shutil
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
    ap.add_argument("--base", default="origin/main")
    a = ap.parse_args()
    if any(not f.endswith(".py") for f in a.files):
        sys.exit("mutate: Python files only; for TypeScript run `npx stryker run --incremental`")
    top = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, check=True).stdout.strip()
    files = [os.path.relpath(os.path.abspath(f), top) for f in a.files]
    os.chdir(top)
    live, notrun, killed, ran = [], [], 0, 0
    with tempfile.TemporaryDirectory(prefix="mutate.") as tmp:
        tree = shutil.copytree(top, f"{tmp}/tree", ignore=shutil.ignore_patterns(".git", "__pycache__", "node_modules"))  # exec mutates in place
        for i, f in enumerate(files):
            cfg, db = f"{tmp}/{i}.toml", f"{tmp}/{i}.sqlite"
            with open(cfg, "w") as c:
                c.write(f"[cosmic-ray]\nmodule-path = {json.dumps(f)}\ntimeout = 60.0\nexcluded-modules = []\ntest-command = {json.dumps(a.test)}\n"
                        f'[cosmic-ray.distributor]\nname = "local"\n[cosmic-ray.filters.git-filter]\nbranch = {json.dumps(a.base)}\n')
            for cmd in (["cosmic-ray", "init", cfg, db], ["cr-filter-git", "--config", cfg, db]):
                subprocess.run([*CR, *cmd], check=True, capture_output=True)
            lock = ["heavy", "mutate-" + os.path.basename(top)] if shutil.which("heavy") else []  # HEAVY_LOCK passes through
            subprocess.run(["timeout", str(60 * (a.minutes or BOX[a.risk])), *lock, *CR, "cosmic-ray", "exec", cfg, db], cwd=tree, capture_output=True)
            for line in subprocess.run([*CR, "cosmic-ray", "dump", db], capture_output=True, text=True, check=True).stdout.splitlines():
                item, res = json.loads(line)
                m = item["mutations"][0]
                where = f"{f}:{m['start_pos'][0]} {m['operator_name']}"
                if res is None:
                    notrun.append(f"Not run: {where}")
                elif res["worker_outcome"] != "skipped":  # skipped: not on a changed line
                    ran += 1
                    killed += res["test_outcome"] != "survived"
                    change = " -> ".join(x[1:].strip() for x in res["diff"].splitlines() if x[:1] in "+-" and x[:3] not in ("---", "+++"))
                    live += [f"Survivor: {where}, {change}"] if res["test_outcome"] == "survived" else []
    if ran or notrun:
        print("\n".join(live + notrun + [f"{killed} of {ran} killed" + (f", {len(notrun)} not run (time box)" if notrun else "")]))
    else:
        print(f"mutation: not-applicable, no line of {', '.join(files)} changed versus {a.base} holds a mutant")


if __name__ == "__main__":
    main()
