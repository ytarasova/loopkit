"""A day's throughput table for a repo, all authors together.

    python3 daily-report.py [--repo owner/name] [--day YYYY-MM-DD] [--off-branch-tags N]

The repo defaults to the current one, the day to today; a day is the machine's local day (the zone is printed).
Reads from `gh`, read-only, a few calls (the count is printed to stderr): `gh repo view`, the merged PRs by GraphQL search
(paged), the patches of the few PRs that might be version bumps, the quarantine file and tag list (paged), the default
branch's commits since the first merge (paged), one compare per tag off the branch (up to N, default 5), the post-merge
workflow's runs (paged) and the jobs of failed runs. A list that could not be read whole exits 1 and says so.
A value that could not be read is printed as unknown beside the number, with the PR numbers; never as 0.

  merged           PRs merged to the default branch that day, minus "left out": PRs with no changed lines, and version
                   bumps: every changed file is a changelog (CHANGELOG or CHANGELOG.md) or has a patch whose changed
                   lines are only a version line in a known place (old and new equal once the version number is removed):
                   `version` in plugin.json or package.json, `version` at the top or under [package] or [project] in
                   Cargo.toml or pyproject.toml (a hunk that cannot show the section is real work), a VERSION file, or
                   a `KIT =` line. Real code, dependency bumps and lock files are counted.
  live             a merged PR is live when a comment by github-actions[bot] has a line `live: <the PR's merge sha>` and
                   a `run:` line naming a run of .github/workflows/post-merge.yml (event push, default branch) whose head
                   is or contains that sha (anyone can comment on a public PR, so no other comment counts; with no such
                   workflow none does; the `live:` and `run:` lines count at the start of a line, outside quotes and
                   fences; a PR whose comments are cut off has none counted and is named), or a release tag covers its
                   merge commit: the branch's commits are listed newest first, a tag on one covers every merge at or
                   below it, a tag off the branch is settled by one compare of its merge base, within the budget. A PR is
                   live at the earliest covering tag; one a skipped tag might have made live earlier is "live unknown".
  ask to live      the median over live PRs. Ask time is the PR body's `Ask: <YYYY-MM-DDTHH:MMZ>` stamp, else the first
                   commit's time when there is no Ask line. Live time is the first trusted `live:` comment's time, else
                   the tag's. A malformed stamp, or an ask later than live, leaves the PR out ("ask unreadable"). PRs not
                   yet live are left out; the line says how many PRs used each source.
  flakes           entries of .claude/loopkit/quarantine.txt on the default branch added that day, and those in force
                   that day (added on or before it, until on or after it); today's file, so a later removal is missed.
  reverts          merged PRs titled `Revert "` or whose body says `Reverts #N` or `This reverts commit`.
  failed signals   the job `signal (<PR number>)` of the run its trusted comment names concluded failure; never the comment
                   text or the label. Read only from a finished run: cancelled, timed-out, running and missing runs and
                   jobs are "not read". "n/a" when the workflow does not exist.
"""

import argparse
import datetime
import json
import re
import statistics
import subprocess
import sys
from urllib.parse import quote

CAP = 1000  # a GitHub search returns at most this many results (GitHub's limit, not a setting of ours)
CALLS = 0  # gh calls made, printed to stderr at the end
LOCK = re.compile(r"(\.lock|-lock\.(json|ya?ml)|\.sum)$")
VERSION_NUMBER = re.compile(r"\d+\.\d+(\.\d+)*[-\w.+]*")
PR_FIELDS = """number title body mergedAt additions deletions baseRefName
  mergeCommit { oid committedDate }
  files(first: 100) { nodes { path additions deletions } pageInfo { hasNextPage } }
  commits(first: 1) { nodes { commit { committedDate } } }
  comments(last: 100) { nodes { body createdAt author { __typename login } } pageInfo { hasPreviousPage } }"""
SEARCH = """query($owner: String!, $name: String!, $q: String!, $endCursor: String) {
  repository(owner: $owner, name: $name) { defaultBranchRef { name } }
  search(query: $q, type: ISSUE, first: 100, after: $endCursor) { issueCount pageInfo { hasNextPage endCursor }
    nodes { ... on PullRequest { %s } } } }""" % PR_FIELDS
TAGS = """query($owner: String!, $name: String!, $expr: String!, $after: String) { repository(owner: $owner, name: $name) {
  q: object(expression: $expr) { ... on Blob { text } }
  refs(refPrefix: "refs/tags/", first: 100, after: $after, orderBy: {field: TAG_COMMIT_DATE, direction: DESC}) {
    pageInfo { hasNextPage endCursor }
    nodes { name target { oid ... on Commit { committedDate } ... on Tag { tagger { date } target { oid ... on Commit { committedDate } } } } } } } }"""
COMMITS = """query($owner: String!, $name: String!, $branch: String!, $since: GitTimestamp!, $endCursor: String) {
  repository(owner: $owner, name: $name) { object(expression: $branch) { ... on Commit {
    history(first: 100, since: $since, after: $endCursor) { pageInfo { hasNextPage endCursor } nodes { oid } } } } } }"""


def fail(msg: str) -> None:
    sys.exit(f"daily-report: {msg}")


def gh(*args: str, missing_ok: bool = False) -> str | None:
    global CALLS
    CALLS += 1
    p = subprocess.run(["gh", *args], capture_output=True, text=True)
    if p.returncode and missing_ok and "HTTP 404" in p.stderr:
        return None
    if p.returncode:
        fail(f"gh {' '.join(args[:2])} failed, so no numbers: {p.stderr.strip()[:300]}")
    return p.stdout


def graphql(query: str, variables: dict, paginate: bool = False) -> list:
    """Names, the day and every other value go in as variables, never into the query text."""
    args = ["api", "graphql", "-f", f"query={query}", *[a for k, v in variables.items() for a in ("-f", f"{k}={v}")]]
    pages = json.loads(gh(*args, *(["--paginate", "--slurp"] if paginate else [])))
    pages = pages if paginate else [pages]
    for page in pages:
        if page.get("errors") or not page.get("data"):
            fail(f"GraphQL answered with errors, so no numbers: {str(page.get('errors'))[:300]}")
    return [p["data"] for p in pages]


def rest(path: str, **fields: str) -> list | None:
    """Every page of a REST list (None on 404), as a list of pages."""
    args = ["api", "--method", "GET", path, "-f", "per_page=100", *[a for k, v in fields.items() for a in ("-f", f"{k}={v}")]]
    out = gh(*args, "--paginate", "--slurp", missing_ok=True)
    return None if out is None else json.loads(out)


def ts(s: str) -> datetime.datetime:
    return datetime.datetime.fromisoformat(s.replace("Z", "+00:00"))


def local_day(s: str) -> datetime.date:
    return ts(s).astimezone().date()


def version_line(name: str, line: str, section: str | None) -> bool:
    """Is `line` of file `name` a version line in a known place? `section` is the last [header] a toml hunk showed ("" for
    the top of the file, None when the hunk cannot say)."""
    if LOCK.search(name):
        return False
    if re.match(r"KIT\s*=", line):
        return True
    if name in ("plugin.json", "package.json"):
        return bool(re.match(r'\s*"version"\s*:', line))
    if name in ("pyproject.toml", "Cargo.toml"):
        return bool(re.match(r"version\s*=", line)) and section in ("", "[package]", "[project]")
    return name.startswith("VERSION") and bool(re.fullmatch(r"\s*v?\d+(\.\d+)*\S*\s*", line))


def is_bump(files: list) -> bool:
    """REST pull-request files (`filename`, `patch`): only changelogs and version lines changed, nothing else."""
    for f in files:
        name = f["filename"].rsplit("/", 1)[-1]
        if name in ("CHANGELOG", "CHANGELOG.md"):
            continue
        old, new, section = [], [], None
        for line in (f.get("patch") or "").splitlines():
            if line.startswith("@@"):
                section = "" if re.match(r"@@ -1[ ,]", line) else None
            elif line[:1] in ("-", "+", " "):
                if re.match(r"\s*\[", line[1:]):
                    section = line[1:].strip()
                if line[0] != " ":
                    (old if line[0] == "-" else new).append((line[1:], section))
        if not old or len(old) != len(new):
            return False
        for (a, sa), (b, sb) in zip(old, new):
            if not (version_line(name, a, sa) and version_line(name, b, sb)) or VERSION_NUMBER.sub("", a) != VERSION_NUMBER.sub("", b):
                return False
    return True


def fetch_prs(repo: str, day: datetime.date) -> tuple[str, list]:
    """The day's merged PRs, normalized: the search covers the local day's exact start and end."""
    utc = datetime.timezone.utc
    start = datetime.datetime.combine(day, datetime.time()).astimezone(utc)
    end = datetime.datetime.combine(day + datetime.timedelta(days=1), datetime.time()).astimezone(utc) - datetime.timedelta(seconds=1)
    window = f"{start:%Y-%m-%dT%H:%M:%SZ}..{end:%Y-%m-%dT%H:%M:%SZ}"
    owner, name = repo.split("/")
    pages = graphql(SEARCH, {"owner": owner, "name": name, "q": f"repo:{repo} is:pr is:merged merged:{window}"}, paginate=True)
    branch = pages[0]["repository"]["defaultBranchRef"]["name"]
    nodes = [n for p in pages for n in p["search"]["nodes"]]
    if pages[0]["search"]["issueCount"] > CAP or len(nodes) != pages[0]["search"]["issueCount"]:
        fail(f"the search returned {len(nodes)} of {pages[0]['search']['issueCount']} PRs (cap {CAP}), so its numbers would be partial")
    prs = []
    for n in nodes:
        if n["baseRefName"] != branch or local_day(n["mergedAt"]) != day:
            continue
        num, files = n["number"], n["files"]["nodes"]
        # a candidate bump: every file is a changelog or a paired change (the same lines added as removed); only its patches are read
        maybe = bool(files) and not n["files"]["pageInfo"]["hasNextPage"] and all(
            f["path"].rsplit("/", 1)[-1] in ("CHANGELOG", "CHANGELOG.md") or f["additions"] == f["deletions"] > 0 for f in files)
        bump = maybe and is_bump([f for pg in rest(f"repos/{repo}/pulls/{num}/files") for f in pg])
        prs.append({
            "number": num, "title": n["title"], "body": n["body"] or "", "merged": n["mergedAt"], "bump": bump,
            "cut": n["comments"]["pageInfo"]["hasPreviousPage"],  # older comments exist that were not read: this PR's comment check is unread
            "lines": n["additions"] + n["deletions"],
            "comments": [(c["body"], c["createdAt"], bool(c["author"]) and c["author"]["login"].removesuffix("[bot]") == "github-actions"
                          and c["author"]["__typename"] == "Bot") for c in n["comments"]["nodes"]],
            "first_commit": (n["commits"]["nodes"] or [{"commit": {"committedDate": n["mergedAt"]}}])[0]["commit"]["committedDate"],
            "sha": n["mergeCommit"]["oid"] if n["mergeCommit"] else "", "sha_time": n["mergeCommit"]["committedDate"] if n["mergeCommit"] else "",
        })
    return branch, prs


def plain(body: str) -> str:
    """A comment's own lines: no fenced blocks, no quoted (`>`) lines."""
    return "\n".join(l for l in re.sub(r"^ {0,3}```.*?^ {0,3}```[^\n]*$", "", body, flags=re.M | re.S).splitlines() if not l.lstrip().startswith(">"))


def comment_run(body: str, repo: str) -> int | None:
    m = re.search(rf"^run: *https://github\.com/{re.escape(repo)}/actions/runs/(\d+)\b", plain(body), re.M)
    return int(m.group(1)) if m else None


def live_line(body: str, sha: str) -> bool:
    return bool(sha) and bool(re.search(rf"^live: *{sha}\s*$", plain(body), re.M))


def tag_list(page, since: datetime.datetime) -> tuple[list, str]:
    """([(tag time, name, commit oid)] newest first, the quarantine text or ""). `page(after)` answers (nodes, next cursor or
    None, quarantine blob or None); pages are read until a tag's commit is older than `since`."""
    tags, after, text = [], None, None
    while True:
        nodes, nxt, blob = page(after)
        text = text if text is not None else (blob or {}).get("text") or ""
        for t in nodes:
            g = t["target"]
            commit = g["target"] if "target" in g else g  # an annotated tag points at its commit
            when = (g.get("tagger") or {}).get("date") or commit.get("committedDate")
            if when and commit.get("oid") and ts(commit["committedDate"]) >= since:  # an older commit holds no merge of the day
                tags.append((ts(when), t["name"], commit["oid"]))
        last = nodes and (nodes[-1]["target"].get("target") or nodes[-1]["target"]).get("committedDate")
        if not nxt or (last and ts(last) < since):
            return tags, text
        after = nxt


def settle(commits: list, prs: list, tags: list, merge_base, budget: int) -> tuple[dict, set]:
    """({merge sha: time of the earliest tag covering it}, numbers of PRs left unsettled). `commits` are the default branch's
    shas newest first: a tag whose commit is in the list covers every merge at or below it. A tag off the list costs one
    `merge_base(tag name)` call (the branch commit it grew from, which it then covers up to), for the `budget` earliest such
    tags; a PR some unread tag could still make live earlier is unsettled, never given a later tag's time."""
    pos = {oid: i for i, oid in enumerate(commits)}
    cover = [(pos[oid], when) for when, _, oid in tags if oid in pos]
    off = sorted((when, name) for when, name, oid in tags if oid not in pos)
    for when, name in off[:budget]:
        base = pos.get(merge_base(name))
        if base is not None:
            cover.append((base, when))
    live, unsure = {}, set()
    for p in prs:
        i = pos.get(p["sha"])
        times = [when for at, when in cover if i is not None and at <= i]
        early = min(times) if times else None
        if i is None or any(when >= ts(p["sha_time"]) and (early is None or when < early) for when, _ in off[budget:]):
            unsure.add(p["number"])
        elif early:
            live[p["sha"]] = early
    return live, unsure


def fetch_tags(repo: str, branch: str, prs: list, budget: int) -> tuple[str, dict, set]:
    """(the quarantine text or "", {merge sha: tag time}, numbers of PRs left unsettled): the branch's commits since the first
    merge once (paged), the tag list (paged), and `settle`."""
    owner, name = repo.split("/")
    since = min(ts(p["sha_time"]) for p in prs if p["sha"]) if any(p["sha"] for p in prs) else None
    if since is None:
        return "", {}, set()
    base = {"owner": owner, "name": name}

    def page(after):
        data = graphql(TAGS, {**base, "expr": f"{branch}:.claude/loopkit/quarantine.txt", **({"after": after} if after else {})})[0]["repository"]
        refs = data["refs"]
        return refs["nodes"], refs["pageInfo"]["endCursor"] if refs["pageInfo"]["hasNextPage"] else None, data["q"]

    tags, text = tag_list(page, since)
    pages = graphql(COMMITS, {**base, "branch": branch, "since": f"{since:%Y-%m-%dT%H:%M:%SZ}"}, paginate=True)
    commits = [n["oid"] for pg in pages for n in pg["repository"]["object"]["history"]["nodes"]]

    def merge_base(tag: str) -> str:
        out = gh("api", f"repos/{repo}/compare/{quote(branch, safe='')}...{quote(tag, safe='')}", "--jq", ".merge_base_commit.sha", missing_ok=True)
        return (out or "").strip()

    live, unsure = settle(commits, prs, tags, merge_base, budget)
    return text, live, unsure


def fetch_runs(repo: str, branch: str, day: datetime.date, prs: list) -> tuple[dict, dict] | None:
    """({run id: {"conclusion", "contains": merge shas its head is or contains}}, {run id: {PR number: signal job conclusion}}),
    for post-merge.yml push runs on the default branch; None when the workflow does not exist yet. Runs are read for the
    day and the day after; jobs only for failed runs that a trusted-looking comment names."""
    utc = datetime.timezone.utc
    start = datetime.datetime.combine(day, datetime.time()).astimezone(utc)
    end = datetime.datetime.combine(day + datetime.timedelta(days=2), datetime.time()).astimezone(utc)
    pages = rest(f"repos/{repo}/actions/workflows/post-merge.yml/runs", event="push", branch=branch,
                 created=f"{start:%Y-%m-%dT%H:%M:%SZ}..{end:%Y-%m-%dT%H:%M:%SZ}")
    if pages is None:
        return None
    raw = {r["id"]: r for p in pages for r in p["workflow_runs"]}
    if len(raw) != pages[0]["total_count"]:
        fail(f"the post-merge runs list holds {len(raw)} of {pages[0]['total_count']} runs, so its numbers would be partial")
    runs = {i: {"conclusion": r["conclusion"], "contains": set()} for i, r in raw.items()}
    jobs = {}
    for p in prs:
        for body, _, bot in p["comments"]:
            rid = comment_run(body, repo)
            if not (bot and rid in raw and live_line(body, p["sha"])):
                continue
            head = raw[rid]["head_sha"]
            if head == p["sha"]:
                runs[rid]["contains"].add(p["sha"])
            else:  # the run's head must contain the merge: one comparison
                cmp = gh("api", f"repos/{repo}/compare/{p['sha']}...{head}", "--jq", ".status", missing_ok=True)
                if cmp and cmp.strip() in ("ahead", "identical"):
                    runs[rid]["contains"].add(p["sha"])
            if runs[rid]["conclusion"] == "failure" and rid not in jobs:
                jobs[rid] = {int(m.group(1)): j["conclusion"] for pg in rest(f"repos/{repo}/actions/runs/{rid}/jobs") for j in pg["jobs"]
                             if (m := re.fullmatch(r"signal \((\d+)\)", j["name"]))}
    return runs, jobs


def quarantine(text: str) -> list:
    """[(added, until)] of each entry line: `<test> | <owner> | <issue> | <added> | <until>`."""
    rows = [[c.strip() for c in l.split("|")] for l in text.splitlines() if l.strip() and not l.lstrip().startswith("#")]
    return [(r[3], r[4]) for r in rows if len(r) >= 5]


def span(d: datetime.timedelta) -> str:
    m = round(d.total_seconds() / 60)
    return f"{m // 60}h {m % 60:02d}m" if m >= 60 else f"{m}m"


def ask_time(p: dict) -> tuple[datetime.datetime | None, str]:
    """(the ask time or None if unreadable, its source): the body's `Ask:` stamp in the agreed form, else the first commit
    when the body has no Ask line at all."""
    lines = re.findall(r"^Ask:.*$", p["body"], re.M)
    if not lines:
        return ts(p["first_commit"]), "commit"
    m = re.fullmatch(r"Ask: (\d{4}-\d\d-\d\dT\d\d:\d\dZ)( .*)?", lines[0].rstrip())
    try:
        return (ts(m.group(1)) if m else None), "ask"
    except ValueError:
        return None, "ask"


def count(prs: list, tags: tuple, quarantine_text: str | None, day: datetime.date, repo: str = "o/r", post: tuple | None = None) -> dict:
    """Pure counting over fetched data: `day` is read in the machine's local zone. `tags` is ({merge sha: tag time}, PR
    numbers whose tags could not all be read). `post` is fetch_runs' answer, None when there is no post-merge workflow
    (no `live:` comment counts then, and failed signals are unknown)."""
    tag_live, tag_unsure = tags
    runs, jobs = post or ({}, {})
    out = {"left_out": [], "merged": [], "live": [], "unknown": [], "asks": [], "src": {"ask": 0, "commit": 0}, "bad": [],
           "reverts": [], "failed": [], "read": [], "cut": [], "post": post is not None}
    for p in (p for p in prs if local_day(p["merged"]) == day):
        if not p["lines"] or p["bump"]:
            out["left_out"].append(p["number"])
            continue
        n = p["number"]
        out["merged"].append(n)
        if p["cut"]:
            out["cut"].append(n)  # its comments were not all read: no comment is trusted for it
        good = sorted((c for c in p["comments"] if not p["cut"] and c[2] and (r := comment_run(c[0], repo)) in runs
                       and p["sha"] in runs[r]["contains"] and live_line(c[0], p["sha"])), key=lambda c: c[1])
        live_at = ts(good[0][1]) if good else tag_live.get(p["sha"])
        if live_at:
            out["live"].append(n)
            ask, src = ask_time(p)
            if ask is None or ask > live_at:
                out["bad"].append(n)
            else:
                out["asks"].append(live_at - ask)
                out["src"][src] += 1
        elif n in tag_unsure:
            out["unknown"].append(n)
        if p["title"].startswith('Revert "') or re.search(r"Reverts #\d+|This reverts commit", p["body"]):
            out["reverts"].append(n)
        if good:  # the signal, from the finished run the trusted comment names
            run = comment_run(good[-1][0], repo)
            conclusion = runs[run]["conclusion"]
            job = jobs.get(run, {}).get(n) if conclusion == "failure" else "success" if conclusion == "success" else None
            if job == "failure":
                out["failed"].append(n)
            if job in ("failure", "success"):
                out["read"].append(n)
    if quarantine_text is not None:
        rows, d = quarantine(quarantine_text), str(day)
        out["flakes"] = (sum(a == d for a, _ in rows), sum(a <= d <= u for a, u in rows))
    return out


def table(repo: str, day: datetime.date, c: dict) -> str:
    start = datetime.datetime.combine(day, datetime.time()).astimezone()
    names = lambda l: ", ".join(f"#{n}" for n in l)
    live = (f"{len(c['live'])}" + (f"   (live unknown: {len(c['unknown'])} ({names(c['unknown'])}))" if c["unknown"] else "")
            + (f"   (comments not all read, so no comment counted: {names(c['cut'])})" if c["cut"] else ""))
    med = "n/a (no PR with a readable ask is live)"
    if c["asks"]:
        wait = len(c["merged"]) - len(c["live"]) - len(c["unknown"])
        med = (f"{span(statistics.median(c['asks']))} over {len(c['asks'])} PRs ({c['src']['ask']} from an Ask line, "
               f"{c['src']['commit']} from the first commit; {wait} not yet live, left out)")
    if c["bad"]:
        med += f"; ask unreadable: {names(c['bad'])}"
    if not c["post"]:
        sig = "n/a (no post-merge workflow to read)"
    else:
        unread = [n for n in c["merged"] if n not in c["read"]]
        sig = (f"{len(c['failed'])}" + (f": {names(c['failed'])}" if c["failed"] else "")
               + f" (read for {len(c['read'])} of {len(c['merged'])}" + (f"; not read: {names(unread)})" if unread else ")"))
    flakes = "n/a (no quarantine file on the default branch)" if "flakes" not in c else f"{c['flakes'][0]} added, {c['flakes'][1]} in force"
    return "\n".join([
        f"{repo}, {day}, local zone {start.strftime('%Z (UTC%z)')}",
        f"merged to default   {len(c['merged'])}   (left out: {len(c['left_out'])})",
        f"merged and live     {live}" if c["merged"] else "merged and live     n/a (nothing merged)",
        f"median ask to live  {med}",
        f"flakes              {flakes}",
        f"reverts             {len(c['reverts'])}: {names(c['reverts'])}" if c["reverts"] else "reverts             none",
        f"failed signals      {sig}",
    ])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--repo")
    ap.add_argument("--off-branch-tags", type=int, default=5, help="tags not on the default branch to settle, one compare call each")
    ap.add_argument("--day", type=datetime.date.fromisoformat, default=datetime.date.today())
    a = ap.parse_args()
    repo = a.repo or json.loads(gh("repo", "view", "--json", "nameWithOwner"))["nameWithOwner"]
    branch, prs = fetch_prs(repo, a.day)
    text, live, unsure = fetch_tags(repo, branch, [p for p in prs if not p["bump"] and p["lines"]], a.off_branch_tags)
    post = fetch_runs(repo, branch, a.day, prs)
    print(table(repo, a.day, count(prs, (live, unsure), text if text else None, a.day, repo, post)))
    print(f"gh calls: {CALLS}", file=sys.stderr)


if __name__ == "__main__":
    main()
