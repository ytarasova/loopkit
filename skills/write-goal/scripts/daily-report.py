"""A day's throughput table for a repo, all authors together.

    python3 daily-report.py [--repo owner/name] [--day YYYY-MM-DD]

The repo defaults to the current one, the day to today; a day is the machine's local day (the zone is printed).
Reads from `gh`, read-only: one `gh repo view`, the merged PRs by GraphQL search (paged), and one GraphQL call for the
quarantine file and the tags (plus one per 40 tag checks). When a call fails or a list is cut off it exits 1 and says so.

  merged           PRs merged to the default branch that day, minus "left out": PRs with no changed lines, and PRs
                   whose every changed file is a version or changelog file (by file name, not title).
  live             a merged PR is live when a comment has a line `live: <sha>`, or a release tag contains its merge
                   commit (the earliest 5 tags dated after the merge are checked; a tag on another line may be missed).
  ask to live      the median over live PRs. Ask time is the PR body's `Ask: <YYYY-MM-DDTHH:MMZ>` stamp, else the first
                   commit's time. Live time is the first `live:` comment's time, else the tag's. PRs not yet live are
                   left out of the median and the count says how many.
  flakes           entries of .claude/loopkit/quarantine.txt on the default branch added that day, and those in force
                   that day (added on or before it, until on or after it); today's file, so a later removal is missed.
  reverts          merged PRs titled `Revert "` or whose body says `Reverts #N` or `This reverts commit`.
  failed signals   merged PRs labelled `signal-failed` or with a comment line `signal: fail`.
"""

import argparse
import datetime
import json
import re
import statistics
import subprocess
import sys

CAP = 1000  # a GitHub search returns at most this many results
VERSION_FILE = re.compile(
    r"(^|/)(CHANGELOG[^/]*|VERSION[^/]*|plugin\.json|package(-lock)?\.json|pyproject\.toml|Cargo\.(toml|lock)|uv\.lock)$", re.I
)
PR_FIELDS = """number title body mergedAt additions deletions baseRefName
  mergeCommit { oid committedDate }
  labels(first: 50) { nodes { name } pageInfo { hasNextPage } }
  files(first: 100) { nodes { path } pageInfo { hasNextPage } }
  commits(first: 1) { nodes { commit { committedDate } } }
  comments(last: 100) { nodes { body createdAt } pageInfo { hasPreviousPage } }"""
SEARCH = """query($q: String!, $endCursor: String) { repository(owner: "%s", name: "%s") { defaultBranchRef { name } }
  search(query: $q, type: ISSUE, first: 100, after: $endCursor) { issueCount pageInfo { hasNextPage endCursor }
    nodes { ... on PullRequest { %s } } } }"""
TAGS = """query { repository(owner: "%s", name: "%s") {
  q: object(expression: "%s:.claude/loopkit/quarantine.txt") { ... on Blob { text } }
  refs(refPrefix: "refs/tags/", first: 100, orderBy: {field: TAG_COMMIT_DATE, direction: DESC}) { pageInfo { hasNextPage }
    nodes { name target { ... on Commit { committedDate } ... on Tag { tagger { date } target { ... on Commit { committedDate } } } } } } } }"""


def fail(msg: str) -> None:
    sys.exit(f"daily-report: {msg}")


def gh(*args: str) -> str:
    p = subprocess.run(["gh", *args], capture_output=True, text=True)
    if p.returncode:
        fail(f"gh {' '.join(args[:2])} failed, so no numbers: {p.stderr.strip()[:300]}")
    return p.stdout


def graphql(query: str, *fields: str, paginate: bool = False) -> list:
    args = ["api", "graphql", "-f", f"query={query}", *[a for f in fields for a in ("-f", f)]]
    pages = json.loads(gh(*args, *(["--paginate", "--slurp"] if paginate else [])))
    pages = pages if paginate else [pages]
    for page in pages:
        if page.get("errors") or not page.get("data"):
            fail(f"GraphQL answered with errors, so no numbers: {str(page.get('errors'))[:300]}")
    return [p["data"] for p in pages]


def ts(s: str) -> datetime.datetime:
    return datetime.datetime.fromisoformat(s.replace("Z", "+00:00"))


def whole(conn: dict, what: str, number: int, back: bool = False) -> list:
    if conn["pageInfo"]["hasPreviousPage" if back else "hasNextPage"]:
        fail(f"PR #{number} has more {what} than one page holds, so its numbers would be partial")
    return conn["nodes"]


def fetch_prs(owner: str, name: str, day: datetime.date) -> tuple[str, list]:
    """The day's merged PRs, normalized. The search window is the UTC days around the local day (any zone is within a day)."""
    q = f"repo:{owner}/{name} is:pr is:merged merged:{day - datetime.timedelta(days=1)}..{day + datetime.timedelta(days=1)}"
    pages = graphql(SEARCH % (owner, name, PR_FIELDS), f"q={q}", paginate=True)
    branch = pages[0]["repository"]["defaultBranchRef"]["name"]
    nodes = [n for p in pages for n in p["search"]["nodes"]]
    if pages[0]["search"]["issueCount"] > CAP or len(nodes) != pages[0]["search"]["issueCount"]:
        fail(f"the search returned {len(nodes)} of {pages[0]['search']['issueCount']} PRs (cap {CAP}), so its numbers would be partial")
    prs = []
    for n in nodes:
        if n["baseRefName"] != branch:
            continue
        num = n["number"]
        files = n["files"]["nodes"]  # more than a page of files is fine: one non-version file in the first page already decides
        prs.append({
            "number": num, "title": n["title"], "body": n["body"] or "", "merged": n["mergedAt"],
            "lines": n["additions"] + n["deletions"], "files": [f["path"] for f in files] + ["?"] * n["files"]["pageInfo"]["hasNextPage"],  # "?" is a file not seen
            "labels": [x["name"] for x in whole(n["labels"], "labels", num)],
            "comments": [(c["body"], c["createdAt"]) for c in whole(n["comments"], "comments", num, back=True)],
            "first_commit": (n["commits"]["nodes"] or [{"commit": {"committedDate": n["mergedAt"]}}])[0]["commit"]["committedDate"],
            "sha": n["mergeCommit"]["oid"] if n["mergeCommit"] else "", "sha_time": n["mergeCommit"]["committedDate"] if n["mergeCommit"] else "",
        })
    return branch, prs


def fetch_tags(owner: str, name: str, branch: str, prs: list) -> tuple[str, dict]:
    """The quarantine text ("" if none) and {merge sha: time of the earliest tag that contains it} for the PRs given."""
    repo = graphql(TAGS % (owner, name, branch))[0]["repository"]
    tags = sorted(
        ((t["target"].get("tagger") or {}).get("date") or t["target"].get("committedDate") or t["target"]["target"]["committedDate"], t["name"])
        for t in repo["refs"]["nodes"] if t["target"]
    )
    tags = [(ts(when), tag) for when, tag in tags]
    if repo["refs"]["pageInfo"]["hasNextPage"] and prs and tags and min(ts(p["sha_time"]) for p in prs if p["sha"]) < tags[0][0]:
        fail("the tag list is cut off before the merges, so liveness would be partial")
    asks = [(p["sha"], when, tag) for p in prs if p["sha"] for when, tag in [t for t in tags if t[0] >= ts(p["sha_time"])][:5]]
    live = {}
    for i in range(0, len(asks), 40):
        chunk = asks[i:i + 40]
        body = " ".join(f'c{j}: ref(qualifiedName: "refs/tags/{tag}") {{ compare(headRef: {json.dumps(sha)}) {{ status }} }}'
                        for j, (sha, _, tag) in enumerate(chunk))
        got = graphql(f'query {{ repository(owner: "{owner}", name: "{name}") {{ {body} }} }}')[0]["repository"]
        for j, (sha, when, _) in enumerate(chunk):  # the sha is behind the tag, or the tag is on it: the tag contains it
            if got[f"c{j}"]["compare"]["status"] in ("BEHIND", "IDENTICAL") and (sha not in live or when < live[sha]):
                live[sha] = when
    return (repo["q"] or {}).get("text") or "", live


def quarantine(text: str) -> list:
    """[(added, until)] of each entry line: `<test> | <owner> | <issue> | <added> | <until>`."""
    rows = [[c.strip() for c in l.split("|")] for l in text.splitlines() if l.strip() and not l.lstrip().startswith("#")]
    return [(r[3], r[4]) for r in rows if len(r) >= 5]


def span(d: datetime.timedelta) -> str:
    m = round(d.total_seconds() / 60)
    return f"{m // 60}h {m % 60:02d}m" if m >= 60 else f"{m}m"


def count(prs: list, tag_live: dict, quarantine_text: str | None, day: datetime.date) -> dict:
    """Pure counting over fetched data: `day` is read in the machine's local zone."""
    mine = [p for p in prs if ts(p["merged"]).astimezone().date() == day]
    out = {"left_out": [], "merged": [], "live": [], "asks": [], "reverts": [], "failed": []}
    for p in mine:
        if not p["lines"] or (p["files"] and all(VERSION_FILE.search(f) for f in p["files"])):
            out["left_out"].append(p["number"])
            continue
        out["merged"].append(p["number"])
        live_at = next((c[1] for c in sorted(p["comments"], key=lambda c: c[1]) if re.search(r"^live: *[0-9a-f]{7,40}\b", c[0], re.M)), None)
        live_at = live_at or tag_live.get(p["sha"])
        if live_at:
            out["live"].append(p["number"])
            m = re.search(r"^Ask: *(\d{4}-\d\d-\d\dT\d\d:\d\dZ)", p["body"], re.M)
            out["asks"].append(ts(live_at if isinstance(live_at, str) else live_at.isoformat()) - ts(m.group(1) if m else p["first_commit"]))
        if p["title"].startswith('Revert "') or re.search(r"Reverts #\d+|This reverts commit", p["body"]):
            out["reverts"].append(p["number"])
        if "signal-failed" in p["labels"] or any(re.search(r"^signal: *fail", c[0], re.M | re.I) for c in p["comments"]):
            out["failed"].append(p["number"])
    if quarantine_text is not None:
        rows, d = quarantine(quarantine_text), str(day)
        out["flakes"] = (sum(a == d for a, _ in rows), sum(a <= d <= u for a, u in rows))
    return out


def table(repo: str, day: datetime.date, c: dict) -> str:
    start = datetime.datetime.combine(day, datetime.time()).astimezone()
    nums = lambda l: f"{len(l)}: " + ", ".join(f"#{n}" for n in l) if l else "none"
    done, med = len(c["live"]), "n/a (no PR is live yet)"
    if c["asks"]:
        med = f"{span(statistics.median(c['asks']))} over {len(c['asks'])} PRs ({len(c['merged']) - done} not yet live, left out)"
    flakes = "n/a (no quarantine file on the default branch)" if "flakes" not in c else f"{c['flakes'][0]} added, {c['flakes'][1]} in force"
    return "\n".join([
        f"{repo}, {day}, local zone {start.strftime('%Z (UTC%z)')}",
        f"merged to default   {len(c['merged'])}" + (f"   (left out: {len(c['left_out'])})" if c["left_out"] else "   (left out: 0)"),
        f"merged and live     {done}" if c["merged"] else "merged and live     n/a (nothing merged)",
        f"median ask to live  {med}",
        f"flakes              {flakes}",
        f"reverts             {nums(c['reverts'])}",
        f"failed signals      {nums(c['failed'])}",
    ])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--repo")
    ap.add_argument("--day", type=datetime.date.fromisoformat, default=datetime.date.today())
    a = ap.parse_args()
    repo = a.repo or json.loads(gh("repo", "view", "--json", "nameWithOwner"))["nameWithOwner"]
    owner, name = repo.split("/")
    branch, prs = fetch_prs(owner, name, a.day)
    mine = [p for p in prs if ts(p["merged"]).astimezone().date() == a.day]
    text, live = fetch_tags(owner, name, branch, mine)
    print(table(repo, a.day, count(prs, live, text if text else None, a.day)))


if __name__ == "__main__":
    main()
