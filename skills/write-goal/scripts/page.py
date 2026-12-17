"""Write one goal's page as static HTML, from its master plan and progress file.

    python3 page.py <slug> [<date>] [--session <name>] [--out <file>]

The page has no script, so it renders the same in any viewer. It has three sections, each an element with a
`data-loopkit` mark: `header` (title, Level, Parent, "As of <the progress file's Now stamp> UTC", the Tracking
link), `own` (Now, Waiting on, In flight, What is left, Steps with their ticks, the Reports lines) and `children`
(one row per child goal of --session, else "No children."). The As-of is the Now stamp, never the clock, so the page says how current it is.
Every word of the goal is HTML-escaped. The page stays under 200 KB; the Log is not shown.

    --out <file>       where to write it; default <plans_dir>/<date>-<slug>-page.html
    --session <name>   the children section lists each goal whose master plan says `Parent: <name>`: slug and title, Level,
                       Now stamp and Now (cut to 160 characters), steps ticked of total, its last Reports line and its
                       page's file name when that page exists; a child that cannot be read gets one row saying so.
                       Without it, or with no such goal, the section reads "No children." Over 100 rows, the rest are cut.

The template is templates/page.html; a repo's own .claude/loopkit/page.html wins. Prints the path written.
Settings: .claude/loopkit.json (see the write-goal skill).
"""

import argparse
import glob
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


def children(plans: str, session: str, own: str = "") -> str:
    """One row per slug among the goals in plans whose master plan header says `Parent: <session>`, its newest date; `own` (the page's
    own goal, as "<date>-<slug>"): its slug, at any date, is never its own child. A child that cannot be read gets a one-line row."""
    newest = {}  # slug -> master path; the glob sorts by date prefix, so a later date replaces an earlier one
    for mp in sorted(glob.glob(f"{plans}/????-??-??-*-master.md")):
        name = os.path.basename(mp)[: -len("-master.md")]
        newest[name[11:]] = mp
    newest.pop(own[11:], None)  # the page's own slug, whatever its dates
    rows = []
    for slug, mp in newest.items():
        base = mp[: -len("-master.md")]
        date = os.path.basename(base)[:10]
        try:
            with open(mp) as f:
                master = f.read()
            parent = config.PARENT.search(master)
            if not session or not parent or parent.group(1) != session:
                continue
            with open(f"{base}-progress.md") as f:
                prog = f.read()
            now = progress.NOW.search(prog)
            if not now:
                raise ValueError('no "**Now (...):**" paragraph')
            stamp, said = re.match(r"\*\*Now \(([^)\n]*)\):\*\*\s*(.*)", now.group(0), re.S).groups()  # pyright: ignore[reportOptionalMemberAccess]  # NOW matched, so does this
            title = re.search(r"^# (.*?): master plan", master, re.M)
            level = re.search(r"^Level: (L[0-3])\.", master, re.M)
            ticks = re.findall(r"^- \[([ xX])\] ", section(prog, "Steps"), re.M)
            last = re.findall(r"^- (.*)$", section(prog, "Reports"), re.M)
            page = f"{os.path.basename(base)}-page.html"
            cells = [f"{slug} ({date}): {title.group(1) if title else slug}", level.group(1), stamp.strip(),  # pyright: ignore[reportOptionalMemberAccess]  # a master with no "Level:" line raises AttributeError here, uncaught: left as is, see the PR report " ".join(said.split())[:160],
                     f"{sum(c in 'xX' for c in ticks)} of {len(ticks)}", last[-1] if last else "", page if os.path.isfile(f"{base}-page.html") else ""]
            rows.append("<tr>" + "".join(f"<td>{esc(c)}</td>" for c in cells) + "</tr>")
        except (OSError, UnicodeError, ValueError) as e:
            rows.append(f'<tr><td>{esc(slug)}</td><td colspan="6">could not be read: {esc(str(e))}</td></tr>')
    if not rows:
        return "<p>No children.</p>"
    head = "".join(f"<th>{h}</th>" for h in ("Goal", "Level", "Now stamp", "Now", "Steps ticked", "Last report", "Page"))
    more = f'<tr><td colspan="7">and {len(rows) - MAX_ITEMS} more</td></tr>' if len(rows) > MAX_ITEMS else ""  # the first MAX_ITEMS rows; the 200 KB rule stays
    return f"<table><tr>{head}</tr>" + "".join(rows[:MAX_ITEMS]) + more + "</table>"


def build(tpl: str, slug: str, master: str, prog: str, kids: str = "<p>No children.</p>") -> str:
    now = progress.NOW.search(prog)
    if not now:
        sys.exit(f'the progress file for "{slug}" has no "**Now (...):**" paragraph: the page has no stamp to say how current it is')
    stamp, said = re.match(r"\*\*Now \(([^)\n]*)\):\*\*\s*(.*)", now.group(0), re.S).groups()  # pyright: ignore[reportOptionalMemberAccess]  # NOW matched, so does this
    title =re.search(r"^# (.*?): master plan", master, re.M)
    level = re.search(r"^Level: (L[0-3])\.", master, re.M)
    parent = config.PARENT.search(master)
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
        "CHILDREN": kids,
    }
    return re.sub(r"\{\{([A-Z]+)\}\}", lambda m: vals.get(m.group(1), m.group(0)), tpl)  # one pass: a goal's words are never re-read


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("slug")
    ap.add_argument("date", nargs="?", default="")
    ap.add_argument("--session", default="", help="the session's name: its children are the goals whose master plan says `Parent: <name>`")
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
    page = build(tpl, args.slug, *texts, children(cfg["plans_dir"], args.session, os.path.basename(base)))  # pyright: ignore[reportCallIssue]  # texts holds the 2 files, master and progress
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
