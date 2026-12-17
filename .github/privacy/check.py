#!/usr/bin/env python3
"""Privacy gate: fail when a diff ADDS a line (or a file path) matching a pattern in patterns.txt (this repo is public).

    python3 .github/privacy/check.py <base> <head>   # diffs `git diff --unified=0 <base>...<head>`
    python3 .github/privacy/check.py -               # reads a unified diff on stdin

Prints `<file>:<line>: <pattern name>` per hit, never the line itself, then exits 1; prints `ok` and exits 0 otherwise.
"""
import re
import subprocess
import sys
from pathlib import Path

PATTERNS = Path(__file__).resolve().parent / "patterns.txt"
OWN_REPO = re.compile(r"(?i)ytarasova/loopkit(?![\w-])")  # the repo's own name is not a leak; loopkit-private is
PATTERN_FILE = ".github/privacy/patterns.txt"  # holds the patterns themselves
PLUGIN_JSON = ".claude-plugin/plugin.json"  # its author object names the handle on purpose
HUNK = re.compile(r"^@@ -\d+(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def load_patterns(path=PATTERNS):
    out = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        if raw.strip() and not raw.lstrip().startswith("#"):
            name, regex = raw.split("\t", 1)
            out.append((name, re.compile(regex)))
    return out


def _names(text, patterns):
    text = OWN_REPO.sub(" ", text)
    return [name for name, rx in patterns if rx.search(text)]


def scan(diff_text, patterns=None):
    """Yield (file, line number in the new file, pattern name) for every added line and added path that matches.

    Headers are told from content by state, never by prefix: inside a hunk (counted from its @@ line) every "+" line is
    content, even one that reads like "+++ b/x".
    """
    patterns = load_patterns() if patterns is None else patterns
    path, shown, lineno, old_left, new_left, in_author = None, None, 0, 0, 0, False

    def header_path(p):  # a path that itself hits is reported as "(path)", never echoed
        nonlocal shown
        for name in _names(p, patterns):
            yield "(path)", 0, name
        shown = "(path)" if _names(p, patterns) else p

    for line in diff_text.split("\n"):
        if old_left > 0 or new_left > 0:  # inside a hunk
            if line.startswith("+"):
                new_left -= 1
                text = line[1:]
                if path != PATTERN_FILE:
                    for name in _names(text, patterns):
                        if not (path == PLUGIN_JSON and name == "person-handle" and _in_author(text, in_author)):
                            yield shown, lineno, name
                    if path == PLUGIN_JSON:
                        in_author = _author_state(text, in_author)
                lineno += 1
            elif line.startswith("-"):
                old_left -= 1
            elif line.startswith(" "):
                old_left -= 1
                new_left -= 1
                lineno += 1
            elif line.startswith("diff --git "):
                old_left = new_left = 0  # malformed hunk: trust the header
            continue
        if line.startswith("diff --git "):
            path, shown = None, None
        elif line.startswith("+++ "):
            p = line[4:].removeprefix("b/")
            path = None if p == "/dev/null" else p
            if path:
                yield from header_path(path)
        elif line.startswith("rename to ") or line.startswith("copy to "):
            yield from header_path(line.split(" to ", 1)[1].removeprefix("b/"))
        elif (m := HUNK.match(line)):
            old_left, lineno, new_left = int(m.group(1) or 1), int(m.group(2)), int(m.group(3) or 1)
            in_author = False


def _in_author(text, in_author):
    # --unified=0 shows no neighbours, so the author object is judged from the added lines themselves: the "author" key,
    # or the lines inside an object that key opened. A name line anywhere else is a hit.
    return '"author"' in text or in_author


def _author_state(text, in_author):
    if '"author"' in text:
        return text.rstrip().endswith("{")
    return in_author and "}" not in text


def main(argv):
    if len(argv) == 2 and argv[1] == "-":
        raw = sys.stdin.buffer.read()
    elif len(argv) == 3:
        # --text: a .gitattributes `-diff`/`binary` cannot hide lines; no external diff or textconv can rewrite them
        raw = subprocess.run(["git", "diff", "--unified=0", "--text", "--no-ext-diff", "--no-textconv", "--no-color",
                              f"{argv[1]}...{argv[2]}"], capture_output=True, check=True).stdout
    else:
        print(__doc__, file=sys.stderr)
        return 2
    found = list(scan(raw.decode("utf-8", errors="replace")))
    for path, lineno, name in found:
        print(f"{path}:{lineno}: {name}")
    if not found:
        print("ok")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
