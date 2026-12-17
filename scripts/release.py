#!/usr/bin/env python3
"""Release a PR as the next loopkit 0.14.N, picked at merge time. The PR itself is never changed.

usage: release.py <pr-number> [--dry-run] [--repo <path>]

0. First, before anything writes: refuses unless <git common dir>/loopkit-release-go (written by the project
   orchestrator, the L2) holds this PR's number (`7` or `#7`): "no go for #<n>: ask the L2". It is removed once the tag
   and the GitHub release exist; a run that stops earlier keeps it, so a rerun still has its go. --dry-run needs none:
   it prints `go: #<m>` or `go: none`.
a. Refuses on a dirty tree, a fork, draft or closed PR, a base other than main, a PR head that does not contain
   origin/main ("main moved: ..."), no `## Unreleased` in the head's CHANGELOG, or a `## 0.14.N` already there.
b. Waits for the PR's checks on its unchanged head (15 min), then squash-merges pinned to that head.
c. On a detached origin/main: N = highest v0.14.<n> tag + 1 goes into plugin.json, config.py KIT, the CHANGELOG's
   `## Unreleased` section and every `NAME = (0, 14, x)  # set at merge` constant under skills/write-goal/scripts/*.py
   (the marker becomes `# since 0.14.N`). The commit's own diff must be only those substitutions, else it refuses
   before any push. One commit `release: loopkit 0.14.N`, plain push to main; rejected once (main moved) it is
   redone on the new main, twice it refuses.
d. Waits for main's checks on that commit (15 min; none or red: no tag, nothing else is pushed).
e. Fast-forwards release/0.14 to it (plain push), creates the GitHub release v0.14.N targeting it, prints the
   PR's Signal line and the command that appends the reading to the release notes.
f. Resume: on a MERGED PR whose squash commit is on main, it continues at c (main's CHANGELOG still has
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
SCRIPTS = "skills/write-goal/scripts"
MOVED = "main moved: merge origin/main, rerun the suite, restate Assurance, rerun release.py"


class Refuse(Exception):
    pass


def run(cmd, cwd=None, timeout=None):
    """The one place a command runs (tests swap it). Returns (returncode, output)."""
    try:
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return 124, "timed out"
    return p.returncode, p.stdout if p.returncode == 0 else p.stdout + p.stderr


def edit(path, pattern, repl, what):
    with open(path) as f:
        text = f.read()
    new, k = re.subn(pattern, repl, text, count=1, flags=re.M)
    if not k:
        raise Refuse(f"{what} not found in {os.path.relpath(path)}")
    with open(path, "w") as f:
        f.write(new)


def set_version(repo, n):
    """Write 0.14.<n> into the four places. Returns the CHANGELOG section's body."""
    v, prev = f"0.14.{n}", f"0.14.{n - 1}"
    edit(os.path.join(repo, ".claude-plugin/plugin.json"), r'("version"\s*:\s*")[^"]*(")', rf"\g<1>{v}\g<2>", '"version"')
    edit(os.path.join(repo, f"{SCRIPTS}/config.py"), r'^(KIT = ")[^"]*(")', rf"\g<1>{v}\g<2>", "KIT")
    path = os.path.join(repo, "CHANGELOG.md")
    with open(path) as f:
        text = f.read()
    m = re.search(r"^## Unreleased[ \t]*$", text, re.M)
    if not m:
        raise Refuse("CHANGELOG.md has no `## Unreleased` heading")
    nxt = re.search(r"^## ", text[m.end():], re.M)
    stop = m.end() + nxt.start() if nxt else len(text)
    body = re.sub(r"^(### Upgrading from )(?:<prev>|Unreleased)[ \t]*$", rf"\g<1>{prev}", text[m.end():stop], flags=re.M)
    with open(path, "w") as f:
        f.write(text[:m.start()] + f"## {v}" + body + text[stop:])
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
    if path == "CHANGELOG.md":
        if re.fullmatch(r"## Unreleased[ \t]*", old):
            return new == f"## {v}"
        return bool(re.fullmatch(r"### Upgrading from (?:<prev>|Unreleased)[ \t]*", old)) and new == f"### Upgrading from 0.14.{n - 1}"
    if re.fullmatch(rf"{SCRIPTS}/[^/]+\.py", path):
        m = re.fullmatch(r'(KIT = ")0\.14\.\d+(".*)', old)
        if m and path == f"{SCRIPTS}/config.py":
            return new == m[1] + v + m[2]
        m = re.fullmatch(r"(\w+ = )\(0, 14, \d+\)([ \t]+)# set at merge(.*)", old)
        return bool(m) and new == f"{m[1]}(0, 14, {n}){m[2]}# since {v}{m[3]}"
    return False


def check_version_diff(repo, n):
    """Refuse unless HEAD (the commit about to be pushed, hooks included) differs from HEAD^ only by this release's substitutions: plain modifications of
    plugin.json, CHANGELOG.md and the gate files, every changed line replaced in place (hunks with equal - and +
    counts, paired in order), no mode change, nothing added or deleted. The writer and this check are both ours:
    it guards the writer, not a reviewer."""
    def g(*a):
        rc, out = run(["git", "-c", "core.quotePath=false", *a], repo)
        if rc:
            raise Refuse(f"`git {' '.join(a)}` failed: {out.strip()[:200]}")
        return out
    tok = g("diff", "--raw", "-z", "--no-renames", "--no-color", "--no-textconv", "HEAD^", "HEAD").split("\0")[:-1]
    paths = []
    for meta, path in zip(tok[::2], tok[1::2]):
        m = meta.split()
        if len(m) != 5 or m[4] != "M" or m[0][1:] != m[1]:
            raise Refuse(f"the version commit would not be a plain edit of {path} (added, deleted, or mode changed)")
        if path not in (".claude-plugin/plugin.json", "CHANGELOG.md") and not re.fullmatch(rf"{SCRIPTS}/[^/]+\.py", path):
            raise Refuse(f"the version commit would change {path}, which no release touches")
        paths.append(path)
    sections = re.split(r"^diff --git .*\n", g("diff", "-U0", "--no-color", "--no-renames", "--no-ext-diff", "--no-textconv", "--text", "HEAD^", "HEAD"), flags=re.M)[1:]
    if not paths or len(sections) != len(paths):
        raise Refuse("the version commit's diff does not match its file list")
    for path, sec in zip(paths, sections):
        hunks = re.split(r"^@@ ", sec, flags=re.M)[1:]
        if not hunks:
            raise Refuse(f"{path}: the version commit has no changed line there")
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


def go_for(repo):
    """(the go file's path, the PR number it holds or None). The L2 writes <git common dir>/loopkit-release-go."""
    rc, out = run(["git", "rev-parse", "--git-common-dir"], repo)
    if rc:
        raise Refuse(f"`git rev-parse --git-common-dir` failed: {out.strip()[:200]}")
    path = os.path.join(repo, out.strip(), "loopkit-release-go")  # absolute when git says so, else against the repo
    try:
        with open(path) as f:
            m = re.fullmatch(r"#?(\d+)", f.read(100).strip())
    except (OSError, ValueError):  # missing, a folder, unreadable, not text
        return path, None
    return path, int(m[1]) if m else None


def release(pr, repo, dry):
    """Run the release; whatever happens, leave the checkout where it started."""
    def r(*cmd):
        rc, out = run(list(cmd), repo)
        return rc, out.strip()

    go, held = go_for(repo)  # first: nothing below may write without the L2's go
    if dry:
        print(f"go: #{held}" if held else "go: none")
    elif held != pr:
        raise Refuse(f"no go for #{pr}: ask the L2" + (f" (the go names #{held})" if held else ""))
    if r("git", "status", "--porcelain")[1]:
        raise Refuse("working tree is dirty")
    rc, start = r("git", "symbolic-ref", "-q", "--short", "HEAD")
    if rc:
        start = r("git", "rev-parse", "HEAD")[1]
    st = {"moved": False, "go": go}
    try:
        return _release(pr, repo, dry, st)
    finally:
        if st["moved"]:
            r("git", "switch", "-q", "--discard-changes", *(["--detach"] if rc else []), start)
            print(f"left on {start}")


def _release(pr, repo, dry, st):
    def r(*cmd, timeout=None):
        rc, out = run(list(cmd), repo, timeout)
        return rc, out.strip()

    def ok(*cmd):
        rc, out = r(*cmd)
        if rc:
            raise Refuse(f"`{' '.join(cmd)}` failed: {out.splitlines()[-1] if out else rc}")
        return out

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

    def ancestor(a, b):
        return r("git", "merge-base", "--is-ancestor", a, b)[0] == 0

    def tags():
        found = [int(m[1]) for m in re.finditer(r"refs/tags/v0\.14\.(\d+)$", ok("git", "ls-remote", "--tags", "origin"), re.M)]
        if not found:
            raise Refuse("no v0.14.<n> tag on origin")
        return found

    def view(fields):
        return json.loads(ok("gh", "pr", "view", str(pr), "--json", fields))

    ok("git", "fetch", "origin")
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

    if merged:  # resume: the squash commit is on main
        squash = (view("mergeCommit").get("mergeCommit") or {}).get("oid")
        if not squash or not ancestor(squash, "origin/main"):
            raise Refuse(f"PR {pr} is merged, but its squash commit {squash} is not on origin/main; finish by hand")
    else:
        n = max(tags()) + 1
        if not ancestor("origin/main", head):
            raise Refuse(MOVED)
        log = ok("git", "show", f"{head}:CHANGELOG.md")
        if not re.search(r"^## Unreleased[ \t]*$", log, re.M):
            raise Refuse("CHANGELOG.md has no `## Unreleased` heading")
        if re.search(rf"^## 0\.14\.{n}[ \t]*$", log, re.M):
            raise Refuse(f"CHANGELOG.md already has `## 0.14.{n}` (an earlier run stopped before the release was created): remove that heading or finish by hand")
        if not dry:  # the PR's own checks, on its unchanged head
            def has_checks():
                try:
                    return bool(json.loads(r("gh", "pr", "checks", str(pr), "--json", "name")[1]))
                except ValueError:
                    return False
            wait_for(has_checks, f"no checks reported for PR {pr}'s head")
        if w("gh", "pr", "checks", str(pr), "--watch", "--interval", "30", timeout=CHECKS_LIMIT)[0]:
            raise Refuse(f"PR {pr}: a check failed, or they did not finish in 15 minutes")
        if not dry:
            ok("git", "fetch", "origin")
            if view("headRefOid")["headRefOid"] != head:
                raise Refuse(f"PR {pr}'s head changed while its checks ran; run it again")
            if not ancestor("origin/main", head):
                raise Refuse(MOVED)
        if w("gh", "pr", "merge", str(pr), "--squash", "--match-head-commit", head)[0]:
            raise Refuse(f"gh pr merge {pr} failed")
        squash = "<squash-commit>"
        if not dry:
            squash = (view("mergeCommit").get("mergeCommit") or {}).get("oid")
            if not squash:
                raise Refuse(f"PR {pr} merged, but gh shows no merge commit; run release.py {pr} again to finish")
            ok("git", "fetch", "origin")
            if not ancestor(squash, "origin/main"):
                raise Refuse(f"PR {pr} is merged as {squash}, but origin/main does not contain it; run release.py {pr} again to finish")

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
        ok("git", "checkout", "-q", "--detach", head if dry else "origin/main")  # a dry run has no squash: the PR head stands in
        set_version(repo, n)
        ok("git", "add", "-u")
        ok("git", "commit", "-q", "-m", f"release: loopkit 0.14.{n}")
        check_version_diff(repo, n)  # of the commit as made (hooks included), before any push
        sha = ok("git", "rev-parse", "HEAD")
        if dry:
            print(f"local release commit {sha} (a detached commit; `git branch <name> {sha}` keeps it)")
        if w("git", "push", "origin", "HEAD:refs/heads/main")[0]:
            ok("git", "fetch", "origin")
            if ancestor(sha, "origin/main"):  # the push landed, only its answer was lost
                return sha, n
            if attempt >= 1:
                raise Refuse(f"main moved again; PR {pr} is merged, so run it again: release.py {pr} resumes at the version commit")
            print("main moved; writing the version commit again on the new main")
            return version_commit(attempt + 1)
        return sha, n

    if sha is None:
        sha, n = version_commit(0)
    v = f"0.14.{n}"

    def finish():  # main has the version commit from here on: whatever fails says so
        log = ok("git", "show", f"{sha}:CHANGELOG.md")
        sec = re.search(rf"^## {re.escape(v)}[ \t]*$(.*?)(?=^## |\Z)", log, re.M | re.S)
        notes = sec.group(1).strip() if sec else ""

        # d. main's own checks on the version commit: every page of check runs, and the commit statuses
        runs_cmd = ("gh", "api", "--paginate", f"repos/{{owner}}/{{repo}}/commits/{sha}/check-runs", "--jq",
                    ".check_runs[] | {name, status, conclusion}")
        status_cmd = ("gh", "api", "--paginate", f"repos/{{owner}}/{{repo}}/commits/{sha}/status", "--jq",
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
        if w("gh", "release", "create", f"v{v}", "--target", sha, "--title", f"loopkit {v}", "--latest", "--notes", notes)[0]:
            raise Refuse(f"creating release v{v} failed")

    if dry:
        finish()
        print(f"dry run: would release loopkit {v}")
        return v
    try:
        finish()
    except Exception as e:  # a Refuse or a traceback: either way main is ahead of the tags
        raise Refuse(f"main has {sha} untagged; run release.py {pr} again ({e})") from e
    try:  # the tag and the release exist: the go is spent (a run that stopped earlier kept it; a go for the next PR stays)
        if go_for(repo)[1] == pr:
            os.remove(st["go"])
    except (OSError, Refuse):
        pass

    body = view("body")["body"]
    sig = re.search(r"^## Signal[ \t]*\n(.*?)(?=^## |\Z)", body, re.M | re.S)
    line = next((l.strip() for l in (sig.group(1) if sig else "").splitlines() if "success" in l.lower()), "(the PR body has no Signal Success line)")
    print(f"released loopkit {v}\nRead the signal: {line}")
    print(f"then append the reading: write the release notes plus a line `Signal: Success (<what was read, when>)` to <file>, and run\n  gh release edit v{v} --notes-file <file>")
    return v


def main(argv=None):
    ap = argparse.ArgumentParser(description="Release a PR as the next loopkit 0.14.N")
    ap.add_argument("pr", type=int)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--repo", default=os.getcwd())
    a = ap.parse_args(argv)
    try:
        release(a.pr, a.repo, a.dry_run)
    except Refuse as e:
        print(f"release: refused: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
