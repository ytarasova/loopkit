"""Check one goal's page: does it render, and is it as current as the progress file?

    python3 check-page.py <slug> [<date>] [--html <file>]
    python3 check-page.py --html <file>

Exit 0 prints `ok`; exit 1 prints one line per failure. Notes (a script left unchecked) go to stderr.

  1. The HTML: <plans_dir>/<date>-<slug>-page.html, or --html <file> (always opened as a file, even when it is `-`).
     A missing, unreadable, empty or blank file fails.
  2. Render: <!-- comments --> are ignored (script bodies are left as they are). Each node call has a 10 s limit, and
     only the first 50 scripts (1 MB) are checked with node; the rest get a note. `data-loopkit="header"`, `"own"` and `"children"` must each be an
     attribute of an element, not text. Inline JSON scripts (application/json, importmap) must parse. Classic scripts
     (no type, or a JavaScript type) are checked with `node --check`, modules with `node --check --input-type=module`;
     with no node on PATH, or for any other type, a script gets a note.
  3. Currency: the page's "As of <stamp> UTC" must be at or after the progress file's Now stamp.

With --html and no slug only the render check runs (there is no progress file to compare). Settings: .claude/loopkit.json.
"""

import argparse
import html.parser
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

import config
import progress

MARKS = ("header", "own", "children")
JS_TYPES = ("", "text/javascript", "application/javascript", "text/ecmascript", "application/ecmascript")
STAMP = r"\d{4}-\d\d-\d\d \d\d:\d\d"
NODE_TIMEOUT = 10  # seconds per node call
NODE_SCRIPTS, NODE_BYTES = 50, 1_000_000  # scripts checked with node, and their total body size


class Scan(html.parser.HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.marks: set[str] = set()
        self.scripts: list[tuple[dict, str]] = []  # (attrs, body) of each inline script
        self.open: list | None = None
        self.text: list[str] = []  # visible text: no comments (the parser sends those elsewhere), no script bodies

    def handle_starttag(self, tag: str, attrs: list) -> None:
        a = {k: v or "" for k, v in attrs}
        self.marks.add(a.get("data-loopkit", ""))
        if tag == "script":
            self.open = [a, ""]
            self.scripts.append(self.open)  # type: ignore[arg-type]

    def handle_data(self, data: str) -> None:
        if self.open is not None:
            self.open[1] += data
        else:
            self.text.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "script":
            self.open = None


def node_error(cmd: list[str], src: str = "") -> str:
    """The parser's first line when node rejects the source, else ''."""
    got = subprocess.run(cmd, input=src, capture_output=True, text=True, timeout=NODE_TIMEOUT)  # may raise TimeoutExpired
    if not got.returncode:
        return ""
    lines = (got.stderr or "").splitlines()
    return next((l for l in lines if re.match(r"\w*Error:", l)), lines[0] if lines else f"exit {got.returncode}")


def render(slug: str, text: str, notes: list[str], scan: Scan | None = None) -> list[str]:
    scan = scan or Scan()
    scan.feed(text)
    scan.close()
    where = f'page "{slug}" does not render:'
    fails = [f'{where} it has no data-loopkit="{m}" element.' for m in MARKS if m not in scan.marks]
    node = shutil.which("node")
    used = size = 0
    for n, (a, body) in enumerate(scan.scripts, 1):
        if "src" in a:
            continue
        kind = a.get("type", "").strip().lower()
        label = f'script {n} ("{a.get("id") or kind or "classic"}")'
        err = ""
        if kind in ("application/json", "importmap"):
            try:
                json.loads(body)
            except ValueError as e:
                err = str(e)
        elif kind in JS_TYPES or kind == "module":
            if not node:
                notes.append(f"script {n} not checked (no node)")
            elif used >= NODE_SCRIPTS or size + len(body) > NODE_BYTES:
                if not any(x.startswith("scripts beyond") for x in notes):
                    notes.append(f"scripts beyond the first {NODE_SCRIPTS} (or 1 MB) not checked")
            else:
                used, size = used + 1, size + len(body)
                try:
                    if kind == "module":
                        err = node_error(["node", "--check", "--input-type=module", "-"], body)
                    else:
                        with tempfile.TemporaryDirectory() as d:
                            path = os.path.join(d, "s.js")
                            with open(path, "w") as f:
                                f.write(body)
                            err = node_error(["node", "--check", path])
                except subprocess.TimeoutExpired:
                    fails.append(f"{where} its {label} did not finish checking in {NODE_TIMEOUT:g} s.")
        else:
            notes.append(f'script {n} not checked (type "{kind}")')
        if err:
            fails.append(f"{where} its {label} does not parse: {err}.")
    return fails


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("slug", nargs="?", default="")
    ap.add_argument("date", nargs="?", default="")
    ap.add_argument("--html", default="")
    args = ap.parse_args()
    if not args.slug and not args.html:
        ap.error("give a slug, or --html <file>")
    if args.date and not re.fullmatch(r"\d{4}-\d\d-\d\d", args.date):
        sys.exit(f'the date is YYYY-MM-DD (got "{args.date}")')
    path = os.path.abspath(args.html) if args.html else ""  # relative to where it was run, before moving to the repo's top
    shown = args.html or ""
    name = args.slug or args.html
    config.to_top()
    base = config.goal_base(config.load(), args.slug, args.date) if args.slug else ""
    if not path:
        path = shown = f"{base}-page.html"
    try:
        with open(path) as f:
            text = f.read()
    except (OSError, UnicodeDecodeError):
        print(f'page "{name}" has no HTML at {shown}.')
        sys.exit(1)
    if not text.strip():
        print(f'page "{name}" has an empty HTML.')
        sys.exit(1)
    notes: list[str] = []
    scan = Scan()
    fails = render(name, text, notes, scan)
    if args.slug:
        prog = f"{base}-progress.md"
        if not os.path.isfile(prog):
            sys.exit(f"no progress file at {prog}: check the slug and the date")
        with open(prog) as f:
            now = progress.NOW.search(f.read())
        seen = re.search(rf"As of\W*({STAMP}) UTC", " ".join(scan.text))
        want = re.match(rf"\*\*Now \(({STAMP})", now.group(0)) if now else None
        if want and not seen:
            fails.append(f'page "{name}" is out of date: it has no "As of {STAMP} UTC"; rebuild it with page.py {name}.')
        elif want and seen and seen.group(1) < want.group(1):  # zero-padded, so the text order is the time order
            fails.append(f'page "{name}" is out of date: as of {seen.group(1)}, the progress file at {want.group(1)}; rebuild it with page.py {name}.')
    print(*notes, sep="\n", file=sys.stderr) if notes else None
    print(*fails, sep="\n") if fails else print("ok")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
