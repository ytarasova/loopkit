#!/usr/bin/env python3
"""Release a PR as the next loopkit 0.14.N, picked at merge time.

usage: release.py <pr-number> [--dry-run] [--repo <path>]

1. N = highest v0.14.<n> tag + 1 (refuses on a dirty tree).
2. Checks out the PR branch, merges origin/main (a conflict refuses, except in CHANGELOG.md alone:
   two sections added at the top are both kept, the PR's above main's), sets N in plugin.json,
   config.py KIT, the CHANGELOG's `## Unreleased` section, and every
   `NAME = (0, 14, x)  # set at merge` constant under skills/write-goal/scripts/*.py;
   that marker is replaced by `# since 0.14.N`, so a later release does not touch the constant again.
   One commit, plain push.
3. Waits for the PR's checks (15 min); any failure refuses.
4. If origin/main moved, reverts the release commit (a new commit, no reset, no force) and starts
   over once from step 1 (twice refuses); squash-merges, pushes the
   squash commit to release/0.14 (plain), creates the GitHub release v0.14.N.
5. Prints the PR's Signal line and the command that appends the reading to the release notes.

--dry-run does steps 1-2 for real (a local commit) and prints every push and gh write instead of running it.
"""
import argparse
import glob
import json
import os
import re
import shlex
import subprocess
import sys

CHECKS_LIMIT = 15 * 60
HEAD_WAIT = 120  # seconds GitHub gets to show the pushed head and its checks
POLL = 5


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


def keep_both(path):
    """Resolve every conflict hunk in a file by keeping ours, then theirs."""
    with open(path) as f:
        text = f.read()
    text = re.sub(r"<<<<<<< [^\n]*\n(.*?)(?:\|\|\|\|\|\|\| [^\n]*\n.*?)?=======\n(.*?)>>>>>>> [^\n]*\n", r"\1\2", text, flags=re.S)
    if "<<<<<<<" in text:
        raise Refuse(f"{path}: could not resolve the conflict")
    with open(path, "w") as f:
        f.write(text)


def set_version(repo, n):
    """Write 0.14.<n> into the four places. Returns the CHANGELOG section's body."""
    v, prev = f"0.14.{n}", f"0.14.{n - 1}"
    edit(os.path.join(repo, ".claude-plugin/plugin.json"), r'("version"\s*:\s*")[^"]*(")', rf"\g<1>{v}\g<2>", '"version"')
    edit(os.path.join(repo, "skills/write-goal/scripts/config.py"), r'^(KIT = ")[^"]*(")', rf"\g<1>{v}\g<2>", "KIT")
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
    for py in sorted(glob.glob(os.path.join(repo, "skills/write-goal/scripts/*.py"))):
        with open(py) as f:
            src = f.read()
        new = re.sub(rf"^(\w+ = )\(0, 14, \d+\)([ \t]+)# set at merge", rf"\g<1>(0, 14, {n})\g<2># since {v}", src, flags=re.M)
        if new != src:
            with open(py, "w") as f:
                f.write(new)
    return body.strip()


def release(pr, repo, dry, attempt=0, undo=None):
    def r(*cmd, timeout=None):
        rc, out = run(list(cmd), repo, timeout)
        return rc, out.strip()

    def ok(*cmd):
        rc, out = r(*cmd)
        if rc:
            raise Refuse(f"`{' '.join(cmd)}` failed: {out.splitlines()[-1] if out else rc}")
        return out

    def w(*cmd, timeout=None):  # a push or a gh write: printed, not run, under --dry-run
        if dry:
            print("would run:", " ".join(shlex.quote(c) for c in cmd))
            return 0, ""
        return r(*cmd, timeout=timeout)

    if ok("git", "status", "--porcelain"):
        raise Refuse("working tree is dirty")
    ok("git", "fetch", "origin", "--tags")
    tags = [int(t[6:]) for t in ok("git", "tag", "--list", "v0.14.*").split() if re.fullmatch(r"v0\.14\.\d+", t)]
    if not tags:
        raise Refuse("no v0.14.<n> tag")
    n = max(tags) + 1
    v = f"0.14.{n}"
    info = json.loads(ok("gh", "pr", "view", str(pr), "--json", "headRefName,headRefOid,state"))
    if info["state"] != "OPEN":
        raise Refuse(f"PR {pr} is {info['state']}")
    branch = info["headRefName"]
    ok("git", "checkout", "-B", branch, f"origin/{branch}")
    if ok("git", "rev-parse", "HEAD") != info["headRefOid"]:
        raise Refuse(f"origin/{branch} is not the PR's head {info['headRefOid']}")
    if undo:  # a retry: the earlier release commit goes, as a new commit, so the branch is `## Unreleased` again
        ok("git", "revert", "--no-edit", undo)
    if r("git", "merge", "--no-edit", "origin/main")[0]:
        files = ok("git", "diff", "--name-only", "--diff-filter=U").split()
        if files != ["CHANGELOG.md"]:
            r("git", "merge", "--abort")
            raise Refuse("merging origin/main conflicts in " + ", ".join(files))
        keep_both(os.path.join(repo, "CHANGELOG.md"))
        ok("git", "add", "CHANGELOG.md")
        ok("git", "commit", "--no-edit")
    main_sha = ok("git", "rev-parse", "origin/main")
    notes = set_version(repo, n)
    ok("git", "add", "-u")
    ok("git", "commit", "-q", "-m", f"release: loopkit {v}")
    release_commit = ok("git", "rev-parse", "HEAD")
    if w("git", "push")[0]:
        raise Refuse("git push failed (not forcing)")
    sha = ok("git", "rev-parse", "HEAD")

    if w("gh", "pr", "checks", str(pr), "--watch", "--interval", "30", timeout=CHECKS_LIMIT)[0]:
        raise Refuse(f"PR {pr}: a check failed, or they did not finish in 15 minutes")
    if not dry:
        ok("git", "fetch", "origin")
        if ok("git", "rev-parse", "origin/main") != main_sha:
            if attempt >= 1:
                raise Refuse("origin/main moved again; run it again")
            print("origin/main moved; starting over once")
            return release(pr, repo, dry, attempt + 1, release_commit)
    if w("gh", "pr", "merge", str(pr), "--squash", "--match-head-commit", sha)[0]:
        raise Refuse(f"gh pr merge {pr} failed")
    squash = "<squash-commit>"
    if not dry:
        squash = (json.loads(ok("gh", "pr", "view", str(pr), "--json", "mergeCommit")).get("mergeCommit") or {}).get("oid")
        if not squash:
            raise Refuse(f"PR {pr} merged, but gh shows no merge commit; finish by hand")
        ok("git", "fetch", "origin")
        if r("git", "merge-base", "--is-ancestor", "origin/release/0.14", squash)[0]:
            raise Refuse(f"PR {pr} is merged as {squash}, but origin/release/0.14 is not its ancestor; finish by hand")
    if w("git", "push", "origin", f"{squash}:refs/heads/release/0.14")[0]:
        raise Refuse(f"PR {pr} is merged as {squash}; pushing release/0.14 failed; finish by hand")
    if w("gh", "release", "create", f"v{v}", "--target", squash, "--title", f"loopkit {v}", "--latest", "--notes", notes)[0]:
        raise Refuse(f"PR {pr} is merged as {squash}; creating release v{v} failed; finish by hand")

    body = json.loads(ok("gh", "pr", "view", str(pr), "--json", "body"))["body"]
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
