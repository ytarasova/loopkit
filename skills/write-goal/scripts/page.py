"""Write one goal's page as static HTML, from its master plan and progress file.

    python3 page.py <slug> [<date>] [--session <name>] [--out <file>]

The page has no script, so it renders the same in any viewer. It has three sections, each an element with a
`data-loopkit` mark: `header` (title, Level, Parent, "As of <the progress file's Now stamp> UTC", the Tracking
link), `own` (Now, Waiting on, In flight, What is left, Steps with their ticks, the Reports lines) and `children`
(reads "No children." for now). The As-of is the Now stamp, never the clock, so the page says how current it is.
Every word of the goal is HTML-escaped. The page stays under 200 KB; the Log is not shown.

    --out <file>       where to write it; default <plans_dir>/<date>-<slug>-page.html
    --session <name>   accepted and ignored until the children's roll-up (piece 2) lands

The template is templates/page.html; a repo's own .claude/loopkit/page.html wins. Prints the path written.
Settings: .claude/loopkit.json (see the write-goal skill).
"""

import argparse
import html
import os
import re
import sys

import config
import progress

MAX_BYTES = 200_000
MAX_ITEMS = 100  # per list: the page shows state, not history
MAX_CHARS = 300  # per line


def esc(s: str) -> str:
    s = " ".join(s.split())
    return html.escape(s if len(s) <= MAX_CHARS else s[: MAX_CHARS - 3] + "...")


def section(text: str, name: str) -> str:
    m = re.search(rf"^## {re.escape(name)}\b[^\n]*\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    return m.group(1) if m else ""


def bullets(body: str, last: bool = False) -> str:
    """The `- ` lines of a section as a list (the prose above them is the template's, not state)."""
    items = [m.group(1) for m in re.finditer(r"^- (.*)$", body, re.M)]
    items = items[-MAX_ITEMS:] if last else items[:MAX_ITEMS]
    return "<ul>" + "".join(f"<li>{esc(i)}</li>" for i in items) + "</ul>" if items else '<p class="empty">None.</p>'


def steps(body: str) -> str:
    items = [(m.group(1), m.group(2)) for m in re.finditer(r"^- \[([ xX])\] (.*)$", body, re.M)][:MAX_ITEMS]
    mark = lambda c: "&#10003;" if c in "xX" else "&#9744;"
    return "<ul>" + "".join(f"<li>{mark(c)} {esc(t)}</li>" for c, t in items) + "</ul>" if items else '<p class="empty">None.</p>'


def table(body: str) -> str:
    rows = [[c.strip() for c in m.group(1).split("|")] for m in re.finditer(r"^\|(.*)\|\s*$", body, re.M)]
    rows = [r for r in rows if not all(re.fullmatch(r":?-+:?", c) for c in r)]  # the |---| rule
    if len(rows) < 2:
        return '<p class="empty">None.</p>'
    cell = lambda tag, r: "<tr>" + "".join(f"<{tag}>{esc(c)}</{tag}>" for c in r) + "</tr>"
    return "<table>" + cell("th", rows[0]) + "".join(cell("td", r) for r in rows[1 : MAX_ITEMS + 1]) + "</table>"


def build(tpl: str, slug: str, master: str, prog: str) -> str:
    now = progress.NOW.search(prog)
    if not now:
        sys.exit(f'the progress file for "{slug}" has no "**Now (...):**" paragraph: the page has no stamp to say how current it is')
    stamp, said = re.match(r"\*\*Now \(([^)\n]*)\):\*\*\s*(.*)", now.group(0), re.S).groups()
    title = re.search(r"^# (.*?): master plan", master, re.M)
    level = re.search(r"^Level: (L[0-3])\.", master, re.M)
    parent = re.search(r"^Level: L[0-3]\. Parent: (.+?)\.?$", master, re.M)
    link = re.search(r"^(?:\*\*)?Tracking:(?:\*\*)? (https://\S+)(?: +ETA: *(.*))?$", prog, re.M)
    tracking = ""
    if link:
        eta = f" (ETA {esc(link.group(2))})" if link.group(2) else ""
        tracking = f'<dt>Tracking</dt><dd><a href="{html.escape(link.group(1))}">{esc(link.group(1))}</a>{eta}</dd>'
    vals = {
        "TITLE": esc(title.group(1) if title else slug),
        "LEVEL": esc(level.group(1) if level else "none"),
        "PARENT": esc(parent.group(1) if parent else "none"),
        "ASOF": esc(re.sub(r"\s*UTC$", "", stamp.strip())),
        "TRACKING": tracking,
        "NOW": esc(said),
        "WAITING": bullets(section(prog, "Waiting on")),
        "INFLIGHT": bullets(section(prog, "In flight")),
        "LEFT": table(section(prog, "What is left")),
        "STEPS": steps(section(prog, "Steps")),
        "REPORTS": bullets(section(prog, "Reports"), last=True),
        "CHILDREN": "<p>No children.</p>",
    }
    return re.sub(r"\{\{([A-Z]+)\}\}", lambda m: vals.get(m.group(1), m.group(0)), tpl)  # one pass: a goal's words are never re-read


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("slug")
    ap.add_argument("date", nargs="?", default="")
    ap.add_argument("--session", default="", help="accepted and ignored until the children's roll-up")
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    if args.date and not re.fullmatch(r"\d{4}-\d\d-\d\d", args.date):
        sys.exit(f'the date is YYYY-MM-DD (got "{args.date}")')
    out = os.path.abspath(args.out) if args.out else ""  # relative to where it was run, before moving to the repo's top
    config.to_top()
    cfg = config.load()
    base = config.goal_base(cfg, args.slug, args.date)
    texts = []
    for kind in ("master", "progress"):
        path = f"{base}-{kind}.md"
        if not os.path.isfile(path):
            sys.exit(f"no {kind} file at {path}: check the slug and the date")
        with open(path) as f:
            texts.append(f.read())
    local = ".claude/loopkit/page.html"
    with open(local if os.path.isfile(local) else os.path.join(config.SKILL, "templates", "page.html")) as f:
        tpl = f.read()
    page = build(tpl, args.slug, *texts)
    if len(page.encode()) >= MAX_BYTES:
        sys.exit(f"the page is {len(page.encode())} bytes; it must stay under {MAX_BYTES}")
    out = out or os.path.abspath(f"{base}-page.html")
    try:
        with open(out, "w") as f:
            f.write(page)
    except OSError as e:
        sys.exit(f"cannot write the page to {out}: {e.strerror}")
    print(out)


if __name__ == "__main__":
    main()
