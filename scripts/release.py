#!/usr/bin/env python3
"""Release a PR as the next loopkit 0.14.N, picked at merge time. The PR itself is never changed.

usage: release.py <pr-number> [--dry-run] [--full] [--repo <path>]
       release.py --post-merge version [--no-push] | push --sha <version-commit> | publish --sha <version-commit> [--repo <path>]

By default release.py <pr> does the PR side only (a, b) and stops: the release workflow (.github/workflows/release.yml)
runs `--post-merge` on the push to main and does c to e. `--full` does c to e here too (scratch repos, the tests, or
a stuck workflow); then the workflow finds nothing to release (no fragment, no `## Unreleased`) and releases nothing.

A PR's change note is one fragment file, changelog.d/<anything unique>.md, collected at release time by scriv
(pinned below; config in changelog.d/scriv.ini) into the new `## 0.14.N` section of CHANGELOG.md. An old-style PR
that still has a `## Unreleased` section works too; it is always collected at the marker with any fragments, into the
same `## 0.14.N`.

--post-merge version: on origin/main, when it has a changelog fragment or its CHANGELOG has `## Unreleased`, and its
   tip is not itself a release commit, makes the version commit (c, with the same diff self-check), pushes it to
   main, prints `sha=` and `version=` (and appends them to $GITHUB_OUTPUT). Nothing to release: prints so, exits 0.
   --no-push stops before the push; `--post-merge push --sha S` then pushes S (HEAD) to main, so the step that runs uvx
   needs no write token and the push step runs nothing but git.
--post-merge publish --sha S: S must be a `release: loopkit 0.14.N` commit on main; tags v0.14.N on it, fast-forwards
   release/0.14 to it, creates the GitHub release --latest. The notes are the CHANGELOG section plus every PR number
   found in the squash commits' `(#n)` since the previous tag. The workflow runs ci.yml on S between the two.

a. Refuses on a dirty tree, a fork, draft or closed PR, a base other than main, a PR that GitHub does not call
   MERGEABLE (a conflict with main; UNKNOWN is retried a few times), a head with no changelog fragment and no
   `## Unreleased` in its CHANGELOG, or a `## 0.14.N` already there. A head behind main is fine: main's CI on the
   combined tree, in the release workflow, is the batch check (a red main means reverting the PR at fault).
b. Waits for the PR's checks on its unchanged head (15 min), then squash-merges pinned to that head.
c. On a detached origin/main: N = highest v0.14.<n> tag + 1 goes into plugin.json, config.py KIT, the new CHANGELOG
   `## 0.14.N` section (the fragments collected, and the `## Unreleased` section if there is one; the fragment files
   are deleted) and every `NAME = (0, 14, x)  # set at merge` constant under skills/write-goal/scripts/*.py
   (the marker becomes `# since 0.14.N`). The commit's own diff must be only those changes, else it refuses
   before any push. One commit `release: loopkit 0.14.N`, plain push to main; rejected once (main moved) it is
   redone on the new main, twice it refuses.
d. Waits for main's checks on that commit (15 min; none or red: no tag, nothing else is pushed).
e. Fast-forwards release/0.14 to it (plain push), creates the GitHub release v0.14.N targeting it, prints the
   PR's Signal line and the command that appends the reading to the release notes.
f. Resume: on a MERGED PR whose squash commit is on main, it continues at c (main still has a fragment or
   `## Unreleased`), or at d when the version commit exists but its tag does not.

--dry-run does a, then c locally on the PR head (no push) and prints every push and gh write instead of running it.
"""
import argparse
import glob
import json
import os
import re
import shlex
import subprocess
import sys
import time

CHECKS_LIMIT = 15 * 60
HEAD_WAIT = 120  # seconds GitHub gets to show a head's checks
POLL = 5
TIMEOUT = 300  # seconds any git or gh call gets unless the caller gives its own
SCRIPTS = "skills/write-goal/scripts"
MERGEABLE_TRIES = 6  # polls while GitHub still says UNKNOWN
FRAGMENTS = "changelog.d"
HIDE = "\u2063"  # invisible separator: keeps scriv's own marker text in a fragment from cutting the section
EXCLUDE_NEWER = "2026-12-17T00:00:00Z"  # uv ignores any package published after this, so scriv's dependencies cannot move either
SCRIV = ["uvx", "--exclude-newer", EXCLUDE_NEWER, "scriv==1.8.2"]  # pinned: a release never changes under us
UNRELEASED = r"^## Unreleased[ \t]*$"
PUSH_MAIN = ["git", "push", "origin", "HEAD:refs/heads/main"]


class Refuse(Exception):
    pass


def run(cmd, cwd=None, timeout=None):
    """The one place a command runs (tests swap it). Returns (returncode, output)."""
    try:
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return 124, "timed out"
    except FileNotFoundError:
        return 127, f"{cmd[0]}: command not found (install it and put it on PATH; uv provides uvx)"
    return p.returncode, p.stdout if p.returncode == 0 else p.stdout + p.stderr


def sh(cmd, repo, timeout=None):
    return run(list(cmd), repo, timeout or TIMEOUT)


def ok(repo, *cmd):
    rc, out = sh(cmd, repo)
    if rc:
        raise Refuse(f"`{' '.join(cmd)}` failed: {out.strip().splitlines()[-1] if out.strip() else rc}")
    return out.strip()


def gh(slug, *args):
    """A gh command aimed at an explicit repo, whatever the checkout's remotes say."""
    return ("gh", *args, "--repo", slug)


def slug(repo):
    """owner/repo of the GitHub repo: $GITHUB_REPOSITORY (Actions sets it), else origin's URL."""
    s = os.environ.get("GITHUB_REPOSITORY")
    if not s:
        m = re.search(r"github\.com[:/]([^/\s]+/[^/\s]+?)(?:\.git)?/?$", ok(repo, "git", "remote", "get-url", "origin"))
        s = m and m[1]
    if not s:
        raise Refuse("cannot tell the GitHub repo: set GITHUB_REPOSITORY=owner/repo")
    return s


def ancestor(repo, a, b):
    return sh(["git", "merge-base", "--is-ancestor", a, b], repo)[0] == 0


def remote_tags(repo):
    found = [int(m[1]) for m in re.finditer(r"refs/tags/v0\.14\.(\d+)$", ok(repo, "git", "ls-remote", "--tags", "origin"), re.M)]
    if not found:
        raise Refuse("no v0.14.<n> tag on origin")
    return found


def edit(path, pattern, repl, what):
    with open(path) as f:
        text = f.read()
    new, k = re.subn(pattern, repl, text, count=1, flags=re.M)
    if not k:
        raise Refuse(f"{what} not found in {os.path.relpath(path)}")
    with open(path, "w") as f:
        f.write(new)


def fragments_at(repo, ref):
    """The changelog fragment files (changelog.d/*.md) in a commit's tree."""
    return [p for p in ok(repo, "git", "ls-tree", "-r", "--name-only", ref, "--", FRAGMENTS).splitlines() if re.fullmatch(rf"{FRAGMENTS}/[^/]+\.md", p)]


def unreleased_span(text):
    """(start, stop) character offsets of the `## Unreleased` section, or None."""
    m = re.search(UNRELEASED, text, re.M)
    if not m:
        return None
    nxt = re.search(r"^## ", text[m.end():], re.M)
    return m.start(), m.end() + nxt.start() if nxt else len(text)


def set_version(repo, n):
    """Write 0.14.<n> into the four places. Returns the CHANGELOG section's body."""
    v, prev = f"0.14.{n}", f"0.14.{n - 1}"
    edit(os.path.join(repo, ".claude-plugin/plugin.json"), r'("version"\s*:\s*")[^"]*(")', rf"\g<1>{v}\g<2>", '"version"')
    edit(os.path.join(repo, f"{SCRIPTS}/config.py"), r'^(KIT = ")[^"]*(")', rf"\g<1>{v}\g<2>", "KIT")
    path = os.path.join(repo, "CHANGELOG.md")
    with open(path) as f:
        text = f.read()
    span, frags = unreleased_span(text), sorted(glob.glob(os.path.join(repo, FRAGMENTS, "*.md")))
    if not span and not frags:
        raise Refuse(f"nothing to release: no {FRAGMENTS}/*.md fragment and no `## Unreleased` heading in CHANGELOG.md")
    if span:  # an old-style section always goes through the collect, so it lands at the marker with any fragments
        with open(os.path.join(repo, FRAGMENTS, "00-unreleased.md"), "w") as f:
            f.write(text[span[0]:span[1]].split("\n", 1)[1].strip() + "\n")
        text = text[:span[0]] + text[span[1]:]
        with open(path, "w") as f:
            f.write(text)
    for p in glob.glob(os.path.join(repo, FRAGMENTS, "*.md")):  # scriv cuts a fragment at its own marker text: hide it while collecting
        with open(p) as f:
            frag = f.read()
        with open(p, "w") as f:
            f.write(re.sub(r"scriv-(insert|end)-here", rf"scriv-{HIDE}\1-here", frag))
    ok(repo, *SCRIV, "collect", "--version", v, "--no-add", "--no-edit")  # scriv would read add/edit from git config
    with open(path) as f:
        text = f.read()
    sec = re.search(rf"^## {re.escape(v)}[ \t]*$(.*?)(?=^## |\Z)", text, re.M | re.S)
    if not sec:
        raise Refuse(f"CHANGELOG.md has no `## {v}` section after collecting the fragments")
    body = sec.group(1).replace(HIDE, "")
    if text[sec.end(1):]:
        body = body.rstrip("\n") + "\n\n"  # scriv leaves no blank line before the next heading when the file had none
    body = re.sub(r"^(### Upgrading from )(?:<prev>|Unreleased)[ \t]*$", rf"\g<1>{prev}", body, flags=re.M)
    with open(path, "w") as f:
        f.write(text[:sec.start(1)] + body + text[sec.end(1):])
    for py in sorted(glob.glob(os.path.join(repo, f"{SCRIPTS}/*.py"))):
        with open(py) as f:
            src = f.read()
        new = re.sub(rf"^(\w+ = )\(0, 14, \d+\)([ \t]+)# set at merge", rf"\g<1>(0, 14, {n})\g<2># since {v}", src, flags=re.M)
        if new != src:
            with open(py, "w") as f:
                f.write(new)
    return body.strip()


def pair_ok(path, old, new, n):
    """True when `new` is `old` with this release's version put in, in the way set_version does it."""
    v = f"0.14.{n}"
    if path == ".claude-plugin/plugin.json":
        m = re.fullmatch(r'(  "version": ")0\.14\.\d+(",)', old)
        return bool(m) and new == m[1] + v + m[2]
    if re.fullmatch(rf"{SCRIPTS}/[^/]+\.py", path):
        m = re.fullmatch(r'(KIT = ")0\.14\.\d+(".*)', old)
        if m and path == f"{SCRIPTS}/config.py":
            return new == m[1] + v + m[2]
        m = re.fullmatch(r"(\w+ = )\(0, 14, \d+\)([ \t]+)# set at merge(.*)", old)
        return bool(m) and new == f"{m[1]}(0, 14, {n}){m[2]}# since {v}{m[3]}"
    return False


def check_changelog_hunks(old_text, hunks, n):
    """CHANGELOG.md may lose lines only from its `## Unreleased` section, and gains the `## 0.14.<n>` section (exactly
    one `## ` heading, no leftover `<prev>`): the fragments' text is whatever the PRs wrote."""
    span = unreleased_span(old_text)
    lo = old_text[:span[0]].count("\n") + 1 if span else 0
    hi = old_text[:span[1]].count("\n") if span else -1  # the lines lo..hi are the Unreleased section
    added = []
    for h in hunks:
        head, *body = h.split("\n")
        mm = re.match(r"-(\d+)(?:,(\d+))? \+\d+(?:,\d+)? @@", head)
        if not mm:
            raise Refuse("CHANGELOG.md: cannot read a hunk header")
        start, cnt = int(mm[1]), 1 if mm[2] is None else int(mm[2])
        if cnt and not (lo <= start and start + cnt - 1 <= hi):
            raise Refuse("CHANGELOG.md: the version commit removes a line outside the `## Unreleased` section")
        added += [x[1:] for x in body if x.startswith("+")]
    if [x for x in added if x.startswith("## ")] != [f"## 0.14.{n}"]:
        raise Refuse(f"CHANGELOG.md: the version commit must add exactly one `## 0.14.{n}` section")
    if [x for x in added if re.fullmatch(r"### Upgrading from (?:<prev>|Unreleased)[ \t]*", x)]:
        raise Refuse("CHANGELOG.md: the version commit leaves an `### Upgrading from <prev>` heading")


def check_version_diff(repo, n):
    """Refuse unless HEAD (the commit about to be pushed, hooks included) differs from HEAD^ only by this release's
    changes: plain modifications of plugin.json, CHANGELOG.md and the gate files, deletions of changelog fragments,
    every changed line of plugin.json and the gate files replaced in place (hunks with equal - and + counts, paired in
    order), CHANGELOG.md changed only as `check_changelog_hunks` says, no mode change, nothing added. The writer and
    this check are both ours: it guards the writer, not a reviewer."""
    def g(*a):
        rc, out = sh(["git", "-c", "core.quotePath=false", *a], repo)
        if rc:
            raise Refuse(f"`git {' '.join(a)}` failed: {out.strip()[:200]}")
        return out
    tok = g("diff", "--raw", "-z", "--no-renames", "--no-color", "--no-textconv", "HEAD^", "HEAD").split("\0")[:-1]
    paths = []
    for meta, path in zip(tok[::2], tok[1::2]):
        m = meta.split()
        gone = len(m) == 5 and m[4] == "D" and re.fullmatch(rf"{FRAGMENTS}/[^/]+\.md", path)  # a collected fragment
        if not gone and (len(m) != 5 or m[4] != "M" or m[0][1:] != m[1]):
            raise Refuse(f"the version commit would not be a plain edit of {path} (added, deleted, or mode changed)")
        if not gone and path not in (".claude-plugin/plugin.json", "CHANGELOG.md") and not re.fullmatch(rf"{SCRIPTS}/[^/]+\.py", path):
            raise Refuse(f"the version commit would change {path}, which no release touches")
        paths.append(path)
    sections = re.split(r"^diff --git .*\n", g("diff", "-U0", "--no-color", "--no-renames", "--no-ext-diff", "--no-textconv", "--text", "HEAD^", "HEAD"), flags=re.M)[1:]
    if not paths or len(sections) != len(paths):
        raise Refuse("the version commit's diff does not match its file list")
    for path, sec in zip(paths, sections):
        hunks = re.split(r"^@@ ", sec, flags=re.M)[1:]
        if not hunks:
            raise Refuse(f"{path}: the version commit has no changed line there")
        if path.startswith(f"{FRAGMENTS}/"):
            continue  # a deleted fragment: nothing else to read
        if path == "CHANGELOG.md":
            check_changelog_hunks(g("show", "HEAD^:CHANGELOG.md"), hunks, n)
            continue
        for h in hunks:
            head, *body = h.split("\n")
            mm = re.match(r"-\d+(?:,(\d+))? \+\d+(?:,(\d+))? @@", head)
            if not mm:
                raise Refuse(f"{path}: cannot read a hunk header")
            a, b = (1 if x is None else int(x) for x in mm.groups())
            minus = [x[1:] for x in body if x.startswith("-")]
            plus = [x[1:] for x in body if x.startswith("+")]
            if a != b or a == 0 or len(minus) != a or len(plus) != b:
                raise Refuse(f"{path}: the version commit adds, removes or moves a line (not only a version substitution)")
            for o, nw in zip(minus, plus):
                if not pair_ok(path, o, nw, n):
                    raise Refuse(f"{path}: `{nw}` is not this release's substitution of `{o}`")


def commit_version(repo, base, n):
    """On a detached `base`, the commit `release: loopkit 0.14.<n>`, its diff self-checked, not pushed. Returns its sha."""
    ok(repo, "git", "checkout", "-q", "--detach", base)
    set_version(repo, n)
    ok(repo, "git", "add", "-u")
    ok(repo, "git", "commit", "-q", "-m", f"release: loopkit 0.14.{n}")
    check_version_diff(repo, n)  # of the commit as made (hooks included), before any push
    return ok(repo, "git", "rev-parse", "HEAD")


def push_main(repo, new):
    """Plain push of the version commit (HEAD) to main. Rejected: fine only if it landed anyway (the answer was lost)."""
    if sh(PUSH_MAIN, repo)[0]:
        ok(repo, "git", "fetch", "origin")
        if not ancestor(repo, new, "origin/main"):  # not: the push landed, only its answer was lost
            raise Refuse("main moved while the version commit was made: the run for the newer push releases it")


def post_merge_push(repo, sha):
    """Workflow step 1b: pushes the version commit made by `version --no-push`. The only step that holds a write token."""
    if ok(repo, "git", "rev-parse", "HEAD") != sha:
        raise Refuse(f"HEAD is not the version commit {sha[:9]}")
    push_main(repo, sha)


def post_merge_version(repo, push=True):
    """Workflow step 1, on the push to main. Returns the version commit's sha, or None when there is nothing to release.
    push=False (--no-push) only makes the commit: the step that runs uvx then needs no write token."""
    if ok(repo, "git", "status", "--porcelain"):
        raise Refuse("working tree is dirty")
    ok(repo, "git", "fetch", "origin")
    log = ok(repo, "git", "show", "origin/main:CHANGELOG.md")
    subject = ok(repo, "git", "log", "-1", "--format=%s", "origin/main")
    if re.fullmatch(r"release: loopkit 0\.14\.\d+", subject) or not (re.search(UNRELEASED, log, re.M) or fragments_at(repo, "origin/main")):
        print("nothing to release: main has no changelog fragment and no `## Unreleased`, or its tip is a release commit")
        return None
    n = max(remote_tags(repo)) + 1
    if re.search(rf"^## 0\.14\.{n}[ \t]*$", log, re.M):
        raise Refuse(f"CHANGELOG.md already has `## 0.14.{n}` (a version commit whose tag was never made): see README, Releasing, \"A red main after a version commit\"")
    new = commit_version(repo, "origin/main", n)
    if push:
        push_main(repo, new)
    print(f"sha={new}\nversion=0.14.{n}")
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as f:
            f.write(f"sha={new}\nversion=0.14.{n}\n")
    return new


def post_merge_publish(repo, sha):
    """Workflow step 2, after ci.yml passed on `sha`: the tag, release/0.14, the GitHub release."""
    s = slug(repo)
    ok(repo, "git", "fetch", "--tags", "origin")
    m = re.fullmatch(r"release: loopkit (0\.14\.(\d+))", ok(repo, "git", "log", "-1", "--format=%s", sha))
    if not m:
        raise Refuse(f"{sha[:9]} is not a `release: loopkit 0.14.N` commit")
    v, n = m[1], int(m[2])
    if not ancestor(repo, sha, "origin/main"):
        raise Refuse(f"{sha[:9]} is not on origin/main")
    if not ancestor(repo, "origin/release/0.14", sha):
        raise Refuse(f"origin/release/0.14 is not an ancestor of {sha}")
    taken = [l.split()[0] for l in ok(repo, "git", "ls-remote", "origin", f"refs/tags/v{v}", f"refs/tags/v{v}^{{}}").splitlines() if l.strip()]
    if taken and sha not in taken:
        raise Refuse(f"tag v{v} exists on another commit ({taken[-1][:9]})")
    sec = re.search(rf"^## {re.escape(v)}[ \t]*$(.*?)(?=^## |\Z)", ok(repo, "git", "show", f"{sha}:CHANGELOG.md"), re.M | re.S)
    prs = sorted({int(p) for subj in ok(repo, "git", "log", "--format=%s", f"v0.14.{n - 1}..{sha}").splitlines() for p in re.findall(r"\(#(\d+)\)\s*$", subj)})
    notes = (sec.group(1).strip() if sec else "") + (f"\n\nPull requests: {', '.join(f'#{p}' for p in prs)}" if prs else "")
    ok(repo, "git", "push", "origin", f"{sha}:refs/heads/release/0.14")
    if not taken:
        ok(repo, "git", "push", "origin", f"{sha}:refs/tags/v{v}")
    ok(repo, *gh(s, "release", "create", f"v{v}", "--verify-tag", "--title", f"loopkit {v}", "--latest", "--notes", notes))
    print(f"released loopkit {v}")


def release(pr, repo, dry, full=True):
    """Run the release; whatever happens, leave the checkout where it started."""
    def r(*cmd):
        rc, out = sh(cmd, repo)
        return rc, out.strip()

    if r("git", "status", "--porcelain")[1]:
        raise Refuse("working tree is dirty")
    rc, start = r("git", "symbolic-ref", "-q", "--short", "HEAD")
    if rc:
        start = r("git", "rev-parse", "HEAD")[1]
    st = {"moved": False}
    try:
        return _release(pr, repo, dry, st, full)
    finally:
        if st["moved"]:
            r("git", "switch", "-q", "--discard-changes", *(["--detach"] if rc else []), start)
            print(f"left on {start}")


def _release(pr, repo, dry, st, full):
    def r(*cmd, timeout=None):
        rc, out = sh(cmd, repo, timeout)
        return rc, out.strip()

    def ok(*cmd):
        rc, out = r(*cmd)
        if rc:
            raise Refuse(f"`{' '.join(cmd)}` failed: {out.splitlines()[-1] if out else rc}")
        return out

    S = slug(repo)

    def w(*cmd, timeout=None):  # a push, a merge or a gh write: printed, not run, under --dry-run
        if dry:
            print("would run:", " ".join(shlex.quote(c) for c in cmd))
            return 0, ""
        return r(*cmd, timeout=timeout)

    def wait_for(pred, what):
        end = time.monotonic() + HEAD_WAIT
        while not pred():
            if time.monotonic() >= end:
                raise Refuse(what)
            time.sleep(POLL)

    def tags():
        return remote_tags(repo)

    def view(fields):
        return json.loads(ok(*gh(S, "pr", "view", str(pr), "--json", fields)))

    def mergeable():  # GitHub's own merge test against main (UNKNOWN while it computes it)
        for i in range(MERGEABLE_TRIES):
            state = view("mergeable")["mergeable"]
            if state != "UNKNOWN":
                break
            time.sleep(POLL)
        if state == "CONFLICTING":
            raise Refuse(f"PR {pr} conflicts with main: merge origin/main into it, resolve, and rerun")
        if state != "MERGEABLE":
            raise Refuse(f"PR {pr} is not mergeable (GitHub says {state}): rerun in a minute")

    def hold():  # the L2's hold label: "yes", "no", or "unknown" when the labels cannot be read
        rc, out = r(*gh(S, "pr", "view", str(pr), "--json", "labels"))
        try:
            names = [l["name"] for l in json.loads(out)["labels"]] if rc == 0 else None
        except (ValueError, KeyError, TypeError):
            return "unknown"
        return "unknown" if names is None else "yes" if any(n.casefold() == "hold" for n in names) else "no"

    def refuse_if_held():
        held = hold()
        if held == "yes":
            raise Refuse(f"PR #{pr} is on hold: ask the L2")
        if held == "unknown":
            raise Refuse(f"PR #{pr}: cannot read its labels, so it may be on hold: ask the L2")

    info = view("headRefName,headRefOid,state,baseRefName,isCrossRepository,isDraft")
    merged = info["state"] == "MERGED" and not dry
    if info["state"] != "OPEN" and not merged:
        raise Refuse(f"PR {pr} is {info['state']}")
    if info["baseRefName"] != "main":
        raise Refuse(f"PR {pr}'s base is {info['baseRefName']}, not main")
    if info["isCrossRepository"]:
        raise Refuse(f"PR {pr} is from a fork")
    if info["isDraft"] and not merged:
        raise Refuse(f"PR {pr} is a draft")
    head = info["headRefOid"]
    if not merged:  # the hold is read first: before any fetch, wait or write (a merged PR's resume reads no labels)
        if dry:
            print(f"hold: {hold()}")
        else:
            refuse_if_held()
    ok("git", "fetch", "origin")

    def ancestor(a, b):
        return r("git", "merge-base", "--is-ancestor", a, b)[0] == 0

    if merged:  # resume: the squash commit is on main
        squash = (view("mergeCommit").get("mergeCommit") or {}).get("oid")
        if not squash or not ancestor(squash, "origin/main"):
            raise Refuse(f"PR {pr} is merged, but its squash commit {squash} is not on origin/main; finish by hand")
    else:
        n = max(tags()) + 1
        log = ok("git", "show", f"{head}:CHANGELOG.md")
        if not re.search(UNRELEASED, log, re.M) and not fragments_at(repo, head):
            raise Refuse(f"the PR has no {FRAGMENTS}/*.md fragment and CHANGELOG.md has no `## Unreleased` heading")
        if re.search(rf"^## 0\.14\.{n}[ \t]*$", log, re.M):
            raise Refuse(f"CHANGELOG.md already has `## 0.14.{n}` (an earlier run stopped before the release was created): remove that heading or finish by hand")
        mergeable()
        if not dry:  # the PR's own checks, on its unchanged head
            def has_checks():
                try:
                    return bool(json.loads(r(*gh(S, "pr", "checks", str(pr), "--json", "name"))[1]))
                except ValueError:
                    return False
            wait_for(has_checks, f"no checks reported for PR {pr}'s head")
        if w(*gh(S, "pr", "checks", str(pr), "--watch", "--interval", "30"), timeout=CHECKS_LIMIT)[0]:
            raise Refuse(f"PR {pr}: a check failed, or they did not finish in 15 minutes")
        if not dry:
            if view("headRefOid")["headRefOid"] != head:
                raise Refuse(f"PR {pr}'s head changed while its checks ran; run it again")
        mergeable()  # main may have moved under the checks
        if not dry:
            refuse_if_held()  # a hold set during the checks wait stops the merge
        if w(*gh(S, "pr", "merge", str(pr), "--squash", "--match-head-commit", head))[0]:
            raise Refuse(f"gh pr merge {pr} failed")
        squash = "<squash-commit>"
        if not dry:
            squash = (view("mergeCommit").get("mergeCommit") or {}).get("oid")
            if not squash:
                raise Refuse(f"PR {pr} merged, but gh shows no merge commit; run release.py {pr} again to finish")
            ok("git", "fetch", "origin")
            if not ancestor(squash, "origin/main"):
                raise Refuse(f"PR {pr} is merged as {squash}, but origin/main does not contain it; run release.py {pr} again to finish")

    if not full:
        print(f"PR {pr} is merged; the release workflow writes the version commit and the release (or rerun with --full)")
        return None

    sha = None
    if not dry:  # a version commit on top of the squash whose tag is missing: continue at the checks
        for line in ok("git", "log", "--format=%H %s", f"{squash}..origin/main").splitlines():
            m = re.fullmatch(r"([0-9a-f]{40}) release: loopkit 0\.14\.(\d+)", line)
            if m:
                if int(m[2]) in tags():
                    raise Refuse(f"PR {pr} is already released as v0.14.{m[2]}")
                sha, n = m[1], int(m[2])
                break

    def version_commit(attempt):
        ok("git", "fetch", "origin")
        n = max(tags()) + 1
        st["moved"] = True
        new = commit_version(repo, head if dry else "origin/main", n)  # a dry run has no squash: the PR head stands in
        if dry:
            print(f"local release commit {new} (a detached commit; `git branch <name> {new}` keeps it)")
        if w(*PUSH_MAIN)[0]:
            ok("git", "fetch", "origin")
            if ancestor(new, "origin/main"):  # the push landed, only its answer was lost
                return new, n
            if attempt >= 1:
                raise Refuse(f"main moved again; PR {pr} is merged, so run it again: release.py {pr} resumes at the version commit")
            print("main moved; writing the version commit again on the new main")
            return version_commit(attempt + 1)
        return new, n

    if sha is None:
        sha, n = version_commit(0)
    v = f"0.14.{n}"

    def finish():  # main has the version commit from here on: whatever fails says so
        log = ok("git", "show", f"{sha}:CHANGELOG.md")
        sec = re.search(rf"^## {re.escape(v)}[ \t]*$(.*?)(?=^## |\Z)", log, re.M | re.S)
        notes = sec.group(1).strip() if sec else ""

        # d. main's own checks on the version commit: every page of check runs, and the commit statuses
        runs_cmd = ("gh", "api", "--paginate", f"repos/{S}/commits/{sha}/check-runs", "--jq",
                    ".check_runs[] | {name, status, conclusion}")
        status_cmd = ("gh", "api", "--paginate", f"repos/{S}/commits/{sha}/status", "--jq",
                      '.statuses[] | {name: .context, status: (if .state == "pending" then "in_progress" else "completed" end), conclusion: .state}')
        if dry:
            w(*runs_cmd)
            w(*status_cmd)
        else:
            start, end = time.monotonic(), time.monotonic() + CHECKS_LIMIT
            while True:
                runs = [json.loads(x) for c in (runs_cmd, status_cmd) for x in ok(*c).splitlines() if x.strip()]
                if not runs and time.monotonic() - start >= HEAD_WAIT:
                    raise Refuse(f"no checks reported for main's {sha[:9]}")
                if runs and all(c["status"] == "completed" for c in runs):
                    bad = [c["name"] for c in runs if c["conclusion"] not in ("success", "skipped", "neutral")]
                    if bad:
                        raise Refuse(f"checks failed on main's {sha[:9]}: {', '.join(bad)}")
                    if not any(c["conclusion"] == "success" for c in runs):
                        raise Refuse(f"main's checks on {sha[:9]} were all skipped or neutral: none passed")
                    break
                if time.monotonic() >= end:
                    raise Refuse(f"main's checks on {sha[:9]} did not finish in 15 minutes")
                time.sleep(POLL)

        # e. release/0.14 and the tag
        if not dry:
            ok("git", "fetch", "origin")
            if not ancestor("origin/release/0.14", sha):
                raise Refuse(f"origin/release/0.14 is not an ancestor of {sha}")
            taken = [l.split()[0] for l in ok("git", "ls-remote", "origin", f"refs/tags/v{v}", f"refs/tags/v{v}^{{}}").splitlines() if l.strip()]
            if taken and sha not in taken:
                raise Refuse(f"tag v{v} now exists on another commit ({taken[-1][:9]})")
        if w("git", "push", "origin", f"{sha}:refs/heads/release/0.14")[0]:
            raise Refuse("pushing release/0.14 failed")
        if w(*gh(S, "release", "create", f"v{v}", "--target", sha, "--title", f"loopkit {v}", "--latest", "--notes", notes))[0]:
            raise Refuse(f"creating release v{v} failed")

    if dry:
        finish()
        print(f"dry run: would release loopkit {v}")
        return v
    try:
        finish()
    except Exception as e:  # a Refuse or a traceback: either way main is ahead of the tags
        raise Refuse(f"main has {sha} untagged; run release.py {pr} again ({e})") from e

    body = view("body")["body"]
    sig = re.search(r"^## Signal[ \t]*\n(.*?)(?=^## |\Z)", body, re.M | re.S)
    line = next((l.strip() for l in (sig.group(1) if sig else "").splitlines() if "success" in l.lower()), "(the PR body has no Signal Success line)")
    print(f"released loopkit {v}\nRead the signal: {line}")
    print(f"then append the reading: write the release notes plus a line `Signal: Success (<what was read, when>)` to <file>, and run\n  gh release edit v{v} --notes-file <file>")
    return v


def main(argv=None):
    ap = argparse.ArgumentParser(description="Release a PR as the next loopkit 0.14.N")
    ap.add_argument("pr", type=int, nargs="?")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--full", action="store_true", help="also write the version commit and the release here (the workflow does it otherwise)")
    ap.add_argument("--post-merge", choices=("version", "push", "publish"), help="the release workflow's steps")
    ap.add_argument("--sha", help="the version commit, for --post-merge push and publish")
    ap.add_argument("--no-push", action="store_true", help="--post-merge version: make the version commit, push nothing")
    ap.add_argument("--repo", default=os.getcwd())
    a = ap.parse_args(argv)
    if (a.pr is None) == (a.post_merge is None) or (a.post_merge in ("push", "publish")) != bool(a.sha) or (a.no_push and a.post_merge != "version"):
        ap.error("give a PR number, or --post-merge version [--no-push], or --post-merge push|publish --sha <commit>")
    try:
        if a.post_merge == "version":
            post_merge_version(a.repo, push=not a.no_push)
        elif a.post_merge == "push":
            post_merge_push(a.repo, a.sha)
        elif a.post_merge:
            post_merge_publish(a.repo, a.sha)
        else:
            release(a.pr, a.repo, a.dry_run, full=a.full)
    except Refuse as e:
        print(f"release: refused: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
