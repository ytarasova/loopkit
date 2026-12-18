"""The flake quarantine: tests skipped on purpose, each with an owner, an issue and a last day. Never a silent skip.

    quarantine.py add <test> --owner <who> --issue <ref> [--until YYYY-MM-DD]    until defaults to 7 days from today
    quarantine.py check    exit 1 naming each entry past its until day and each malformed line; 0 otherwise (also with no file)
    quarantine.py list     the test names still in force, one per line, for any runner to skip

The file is `.claude/loopkit/quarantine.txt` at the repo top, one entry per line (`#` comments and blank lines ignored):
`<test name> | <owner> | <issue> | <added YYYY-MM-DD> | <until YYYY-MM-DD>`. An entry is good through its until day.
`in_force()` returns the same for a runner to import: ({name: (issue, until)}, [problems]).
"""

import argparse
import datetime
import os
import subprocess
import sys

from config import to_top

FILE = ".claude/loopkit/quarantine.txt"


def day(s: str) -> datetime.date:
    """A YYYY-MM-DD date or ValueError (fromisoformat alone takes other forms from Python 3.11)."""
    if len(s) != 10:
        raise ValueError(s)
    return datetime.date.fromisoformat(s)


def read(path: str) -> list:
    """Each entry line as (line number, text, its five fields or None when malformed). No file: no entries."""
    if not os.path.exists(path):
        return []
    out = []
    with open(path) as f:
        for n, line in enumerate(f, 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            fields = [x.strip() for x in line.split("|")]
            try:
                if len(fields) != 5 or not all(fields):
                    raise ValueError
                day(fields[3]), day(fields[4])  # pyright: ignore[reportUnusedExpression]  # each call only checks its date, or raises
            except ValueError:
                fields = None
            out.append((n, line, fields))
    return out


def top() -> str:
    """The git top level of the working directory (the repo that runs the suite), or "." outside git; no chdir."""
    out = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    return out.stdout.strip() or "."


def in_force(root: str = ".", today: datetime.date | None = None) -> tuple[dict, list]:
    """The entries of the file under `root` still good today, and one problem line for each expired or malformed entry."""
    today = today or datetime.date.today()
    force, problems = {}, []
    path = FILE
    for n, line, f in read(os.path.join(root, FILE)):
        if f is None:
            problems.append(f"{path}:{n}: malformed (want: test | owner | issue | added YYYY-MM-DD | until YYYY-MM-DD): {line}")
        elif day(f[4]) < today:
            problems.append(f"{path}:{n}: {f[0]} expired on {f[4]} ({f[2]}): fix the test or remove the line")
        else:
            force[f[0]] = (f[2], f[4])
    return force, problems


def add(test: str, owner: str, issue: str, until: str | None, today: datetime.date, path: str = FILE) -> str | None:
    """Add one entry stamped with today (until: the day added plus 7 when None); returns the reason it refused, or None once written."""
    if until is None:
        until = (today + datetime.timedelta(days=7)).isoformat()
    test = test.strip()
    for k, v in (("test", test), ("owner", owner), ("issue", issue), ("until", until)):
        if not v.strip():
            return f"{k} is missing or blank"
        if k == "test" and v.startswith("#"):
            return 'test starts with "#": that line is a comment and would hold nothing'
        if any(c in v for c in "|\r\n"):
            return f'{k} has a "|" or a newline'
    try:
        last = day(until.strip())
    except ValueError:
        return f"until {until!r} is not a YYYY-MM-DD date"
    if last < today:
        return f"until {until} is already past"
    if any(f and f[0] == test.strip() for _, _, f in read(path)):
        return f"{test} is already listed"
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "a") as f:
        f.write(" | ".join([test.strip(), owner.strip(), issue.strip(), today.isoformat(), until.strip()]) + "\n")
    return None


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add")
    a.add_argument("test")
    for k in ("owner", "issue"):
        a.add_argument(f"--{k}", default="")
    a.add_argument("--until", help="last day it is skipped, YYYY-MM-DD; default: 7 days from today")
    sub.add_parser("check")
    sub.add_parser("list")
    args = p.parse_args()
    to_top()
    if args.cmd == "add":
        err = add(args.test, args.owner, args.issue, args.until, datetime.date.today())
        if err:
            sys.exit(f"quarantine.py: refused: {err}")
        print(f"quarantined {args.test.strip()}")
        return
    force, problems = in_force()
    if args.cmd == "list":
        for name in force:
            print(name)
    elif problems:
        print("\n".join(problems))
        sys.exit(1)


if __name__ == "__main__":
    main()
