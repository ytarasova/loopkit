#!/usr/bin/env python3
"""Privacy gate: fail when a diff ADDS a line matching a pattern in patterns.txt (this repo is public).

    python3 .github/privacy/check.py <base> <head>   # diffs `git diff --unified=0 <base>...<head>`
    python3 .github/privacy/check.py -               # reads a unified diff on stdin

Prints `<file>:<line>: <pattern name>` per hit, never the line itself, then exits 1; prints `ok` and exits 0 otherwise.
"""
import re
import subprocess
import sys
from pathlib import Path

PATTERNS = Path(__file__).resolve().parent / "patterns.txt"
OWN_REPO = "ytarasova/loopkit"  # the repo's own name is not a leak
PATTERN_FILE = ".github/privacy/patterns.txt"  # holds the patterns themselves
PLUGIN_JSON = ".claude-plugin/plugin.json"  # its author field names the handle on purpose
HUNK = re.compile(r"^@@ -\S+ \+(\d+)")


def load_patterns(path=PATTERNS):
    out = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        if raw.strip() and not raw.lstrip().startswith("#"):
            name, regex = raw.split("\t", 1)
            out.append((name, re.compile(regex)))
    return out


def scan(diff_text, patterns=None):
    """Yield (file, line number in the new file, pattern name) for every added line that matches."""
    patterns = load_patterns() if patterns is None else patterns
    path, lineno = None, 0
    for line in diff_text.splitlines():
        if line.startswith("+++ "):
            path = line[4:].removeprefix("b/") if line != "+++ /dev/null" else None
        elif (m := HUNK.match(line)):
            lineno = int(m.group(1))
        elif line.startswith("+") and path is not None:
            text = line[1:]
            if path != PATTERN_FILE:
                for name, rx in patterns:
                    if rx.search(text.replace(OWN_REPO, "")) and not _author_line(path, name, text):
                        yield path, lineno, name
            lineno += 1
        # "-" lines, context lines and "diff --git"/"---" headers never count


def _author_line(path, name, text):
    # --unified=0 shows no neighbours, so "inside the author object" is judged by the line: the author key or its name.
    return path == PLUGIN_JSON and name == "person-handle" and re.search(r'"(author|name)"', text) is not None


def main(argv):
    if len(argv) == 2 and argv[1] == "-":
        diff_text = sys.stdin.read()
    elif len(argv) == 3:
        diff_text = subprocess.run(["git", "diff", "--unified=0", f"{argv[1]}...{argv[2]}"],
                                   capture_output=True, text=True, check=True).stdout
    else:
        print(__doc__, file=sys.stderr)
        return 2
    found = list(scan(diff_text))
    for path, lineno, name in found:
        print(f"{path}:{lineno}: {name}")
    if not found:
        print("ok")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
