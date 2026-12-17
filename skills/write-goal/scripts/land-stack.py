"""Land the lowest PR of a stack, so no PR is closed and no commit is lost.

    python3 land-stack.py <PR> [<PR> ...] [--method squash|rebase] [--allow-no-checks] [--run]

PRs are given bottom first, each based on the one before. Without --run it prints what it would do. With --run it lands
the lowest open PR and stops; it never merges main up into the next branch, because a conflict there needs judgment:
it prints the commands, and the agent runs them, re-runs the assurance of each PR they moved, then runs this again.
With --method rebase it prints a rebase of the rest of the stack instead: a merge-up leaves a merge commit beside the
original copies of commits main now holds rewritten, which GitHub refuses to rebase. Each line replays one branch's own
commits from the head this read, and pushes with a lease on that head.

A PR of the stack that merged earlier (by this tool, a merge queue or by hand) is finished first, and the run stops
there: the PR above it is retargeted onto the merged PR's own base, then its branch is deleted, only while its tip is
still the merged commit and no open PR of this repo is based on it or comes from it. Otherwise the lowest open PR lands
only when:
  - it is open, from this repo, and `gh` and git's `origin` are the same repository;
  - it is based on main and holds main;
  - its checks are complete and the newest run of each is green (none registered stops it, unless --allow-no-checks);
  - check-pr.py passes on it (its assurance ran on its head);
  - no open PR but the next is based on its branch, and the next is based on its branch and holds every non-merge
    commit of it that main does not (a fix made below and never merged up would otherwise be lost).
It merges with --match-head-commit (a push after the checks cannot land unchecked) and confirms GitHub says MERGED (a
merge queue only queues; then it stops and nothing else changes).
A repo that lands only through a merge train sets "merge_label" in .claude/loopkit.json: the lowest PR then gets that
label (`gh pr edit --add-label`) and `gh pr merge` is never run; the run waits for MERGED (up to an hour) and goes on as
above (LAND_STACK_WAIT and LAND_STACK_POLL, in seconds, set the wait and the poll, at least 5). The label taken off
while the PR is open is a send-back: it stops; a rerun labels it again. A push after the checks stops it too.
"""

import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
FIELDS = "number,state,baseRefName,headRefName,headRefOid,isCrossRepository,statusCheckRollup,labels"
RED = ("FAILURE", "TIMED_OUT", "CANCELLED", "ACTION_REQUIRED", "STARTUP_FAILURE", "STALE", "ERROR")


def _call_seconds() -> int:
    v = os.environ.get("LAND_STACK_CALL_SECONDS", "120")
    if v.isascii() and v.isdigit() and int(v) > 0:
        return int(v)
    print(f"land-stack: LAND_STACK_CALL_SECONDS={v} is not a positive integer; using 120", file=sys.stderr)
    return 120


CALL_SECONDS = _call_seconds()  # one limit for every git and gh call
WRITES = (("gh", "pr", "merge"), ("gh", "pr", "edit"), ("git", "push"))
_fetched = False


def run(*cmd: str, seconds: int = CALL_SECONDS) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=seconds)
    except subprocess.TimeoutExpired:
        effect = "; it may have taken effect: run land-stack again to see" if any(cmd[:len(w)] == w for w in WRITES) else ""
        sys.exit(f"land-stack: {' '.join(cmd)} timed out after {seconds}s{effect}")


def fetch() -> None:
    """`git fetch origin`, once per run: every later read of origin/* in this run uses its result."""
    global _fetched
    if not _fetched:
        sh("git", "fetch", "-q", "origin")
        _fetched = True


def sh(*cmd: str) -> str:
    r = run(*cmd)
    if r.returncode:
        sys.exit(f"stopped: {' '.join(cmd)}\n{(r.stderr or r.stdout).strip()}")
    return r.stdout


def pr(n: str) -> dict:
    return json.loads(sh("gh", "pr", "view", n, "--json", FIELDS))


def open_prs(flag: str, branch: str) -> list[str]:
    found = json.loads(sh("gh", "pr", "list", flag, branch, "--state", "open", "--json", "number,isCrossRepository"))
    # --head matches the branch name in any fork too; only this repo's own branch is ours
    return [str(q["number"]) for q in found if flag != "--head" or not q.get("isCrossRepository")]


def same_repo() -> None:
    gh_repo = sh("gh", "repo", "view", "--json", "nameWithOwner", "-q", ".nameWithOwner").strip().lower()
    origin = re.sub(r"\.git$", "", sh("git", "remote", "get-url", "origin").strip()).lower()
    if not origin.endswith("/" + gh_repo) and not origin.endswith(":" + gh_repo):
        shown = re.sub(r"//[^/@]*@", "//", origin)  # an origin URL may carry a token
        sys.exit(f"stopped: gh talks to {gh_repo} but git's origin is {shown}: point them at the same repository")


def merge_label() -> str:
    """`merge_label` in .claude/loopkit.json: the label that puts a PR in the repo's merge train ("" lands with `gh pr merge`).
    Read from the file alone: a repo without the key, or with a file this cannot read, lands as it always did."""
    top = run("git", "rev-parse", "--show-toplevel").stdout.strip() or "."
    try:
        with open(os.path.join(top, ".claude", "loopkit.json")) as f:
            label = json.load(f).get("merge_label")
    except (OSError, ValueError, AttributeError):
        return ""
    if label is None:
        return ""
    if not isinstance(label, str) or not label.strip() or "," in label:
        sys.exit('stopped: merge_label in .claude/loopkit.json must be one non-empty label name without a comma')
    return label.strip()


def has_label(p: dict, label: str) -> bool:
    return label.casefold() in [x["name"].casefold() for x in p["labels"]]


def pr_retry(n: str, label: str) -> dict:
    """`pr`, but a failed read is tried a few times: a train can take an hour, and one dropped call must not end the wait."""
    for attempt in range(3):
        r = run("gh", "pr", "view", n, "--json", FIELDS)
        if r.returncode == 0:
            return json.loads(r.stdout)
        time.sleep(2 * attempt)
    sys.exit(f"stopped: cannot read #{n} ({(r.stderr or r.stdout).strip()[:200]}): the {label} label is still on; rerun to wait again")


def through_train(p: dict, label: str) -> dict:
    """Label the PR, never merge it, and wait for MERGED. A label taken off while it is open is a send-back: stop.
    A head pushed after the checks stops it too, and the label is taken off first: `--match-head-commit` does that on the merge path."""
    n, checked = str(p["number"]), p["headRefOid"]
    wait, poll = float(os.environ.get("LAND_STACK_WAIT", 3600)), float(os.environ.get("LAND_STACK_POLL", 15))
    if wait < 0 or poll < 0:
        sys.exit("stopped: LAND_STACK_WAIT and LAND_STACK_POLL must not be negative")
    poll = max(poll, 5)
    remember_checked(n, checked)  # a rerun after a stop has no other memory of what was checked
    if not has_label(p, label):
        sh("gh", "pr", "edit", n, "--add-label", label)
    deadline = time.monotonic() + wait
    while True:
        now = pr_retry(n, label)
        if now["state"] != "OPEN":
            return now
        if now["headRefOid"] != checked:
            moved = f"#{n}'s head moved after its checks ({checked[:9]} to {now['headRefOid'][:9]})"
            r = run("gh", "pr", "edit", n, "--remove-label", label)  # off, so the train does not merge what was not checked
            sys.exit(f"stopped: {moved}: removed the {label} label so the train cannot merge a head that check-pr and the goal's "
                     "checks never saw; run the checks on the new head, then rerun land-stack to label it again"
                     if r.returncode == 0 else
                     f"stopped: {moved}: could not remove the {label} label ({(r.stderr or r.stdout).strip()[:200]}): it is still on; "
                     "take it off by hand")
        if not has_label(now, label):
            sys.exit(f"stopped: #{n} lost the {label} label while open: the train sent it back; fix what it found, then "
                     "rerun to label it again")
        left = deadline - time.monotonic()
        if left <= 0:
            sys.exit(f"stopped: #{n} is still not merged after {wait:g}s: the {label} label is still on, nothing else changed; "
                     "rerun once it merges")
        time.sleep(min(poll, left))


def checked_path(n) -> str:
    """Where this tool remembers the head it checked before labelling #n: its own state, in the git dir, not a repo file."""
    return os.path.join(sh("git", "rev-parse", "--absolute-git-dir").strip(), "land-stack", f"checked-{n}")


def remember_checked(n: str, sha: str) -> None:
    path = checked_path(n)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(sha + "\n")


def verify_checked(p: dict) -> None:
    """A merged PR whose checked head was remembered goes on to finish() only if the merged head is that one (no way to tell
    a late push from a merge-up after it). No record (merged by hand or by another tool): as before."""
    path = checked_path(p["number"])
    if not os.path.exists(path):
        return
    with open(path) as f:
        checked = f.read().strip()
    if p["headRefOid"] != checked:
        sys.exit(f"stopped: #{p['number']}: the train merged {p['headRefOid'][:9]}, not the checked {checked[:9]}: check it by hand; "
                 f"nothing else changed; once checked, delete {path} and rerun")


def forget_checked(n) -> None:
    if os.path.exists(checked_path(n)):
        os.remove(checked_path(n))


def merge_up_steps(nxt: dict) -> str:
    b, n = nxt["headRefName"], nxt["number"]
    return (f"merge main up into #{n}'s branch, resolve any conflict by hand, push plainly:\n"
            f"  git fetch origin && git switch {b} && git merge origin/main && git push origin {b}\n"
            f"then re-run #{n}'s assurance on the new head, update its PR body, and run this again")


def home(branch: str, merged: dict) -> str:
    """Where a branch's commits live now: the first branch down that is not merged (`merged`: head name to its PR)."""
    while branch in merged:
        branch = merged[branch]["baseRefName"]
    return branch


def rebase_steps(stack: list[dict]) -> str:
    """For --method rebase, where a merge-up would leave a merge commit and the original copies of commits main holds
    rewritten: one line per open branch that must move. Each replays only its own commits, from the head it was stacked
    on, onto where that branch now is, and pushes with a lease on the head read here. No local branch is touched.
    `stack` is bottom first, as read before any retarget."""
    merged = {p["headRefName"]: p for p in stack if p["state"] == "MERGED"}
    open_ = {p["headRefName"]: p for p in stack if p["state"] == "OPEN"}
    lines, moved = [], set()
    for p in open_.values():
        base, head, oid = p["baseRefName"], p["headRefName"], p["headRefOid"]
        if base not in merged and base not in moved and (
                base != "main" or not run("git", "merge-base", "--is-ancestor", "origin/main", oid).returncode):
            continue  # nothing below it moved
        onto = home(base, merged)
        below = merged.get(base) or open_.get(base)
        replay = f"git rebase --onto origin/{onto} {below['headRefOid']}" if below else "git rebase origin/main"
        lines.append(f"  git switch --detach {oid} && {replay} &&\n"
                     f"  git push --force-with-lease=refs/heads/{head}:{oid} origin HEAD:refs/heads/{head}")
        moved.add(head)
    if not lines:
        return ""
    first = next(p for p in open_.values() if p["headRefName"] in moved)
    return ("rebase each branch below onto where the branch under it now is, bottom first, as one command that stops at "
            "the first failure. Each branch starts from the head read here, so local branches are untouched (but stale "
            "after: check `git log origin/<b>..<b>`, then `git switch -C <b> origin/<b>`), and its lease refuses a push "
            "made since; then run this again. On a conflict, resolve it, `GIT_EDITOR=true git rebase --continue`, then "
            "run the rest from that branch's push:\n  git fetch origin &&\n" + " &&\n".join(lines) +
            f"\nthen re-run the assurance of every PR moved here on its new head (#{first['number']} first), update each "
            "PR body, and run this again")


def finish(merged: dict, nxt: dict | None, onto: str) -> None:
    """A merged PR's branch: retarget the next PR off it onto `onto`, then delete it, but only while nothing else depends on it."""
    branch, oid = merged["headRefName"], merged["headRefOid"]
    if nxt and nxt["baseRefName"] == branch:  # onto the first branch below that is not merged: main, or one still open
        sh("gh", "pr", "edit", str(nxt["number"]), "--base", onto)  # before the branch goes: deleting a base closes its PRs
    tip = sh("git", "ls-remote", "origin", f"refs/heads/{branch}").split()  # the full ref: a bare name also matches a/<branch>
    if not tip:
        print(f"{branch} is already gone")
        return
    if tip[0] != oid:
        sys.exit(f"stopped: {branch} moved after #{merged['number']} merged (now {tip[0][:9]}, merged {oid[:9]}): "
                 "a later commit would be lost; land it in its own PR, then delete the branch by hand")
    users = sorted(set(open_prs("--base", branch) + open_prs("--head", branch)))
    if users:
        sys.exit(f"stopped: open PR #{', #'.join(users)} still use{'s' if len(users) == 1 else ''} {branch}: retarget or close them first")
    # The lease closes the race between the tip check above and this delete: a push in between makes it fail.
    r = run("git", "push", "-q", f"--force-with-lease=refs/heads/{branch}:{oid}", "origin", "--delete", branch)
    if r.returncode:
        now = run("git", "ls-remote", "origin", f"refs/heads/{branch}")
        if not now.returncode and not now.stdout.strip():
            print(f"{branch} is already gone")  # the repo deletes a branch on merge, and did so while this checked it
            return
        sys.exit(f"stopped: git push --delete {branch}:\n{(r.stderr or r.stdout).strip()}\n{now.stderr.strip()}".rstrip())
    print(f"{branch} deleted")


def latest(checks: list[dict]) -> list[dict]:
    """The newest run of each check: a run on a body edit or a re-run replaces the one it re-did on the same commit."""
    newest: dict = {}
    for c in checks:
        key = (c.get("workflowName") or "", c.get("name") or c.get("context"))
        if key not in newest or (c.get("startedAt") or "") >= (newest[key].get("startedAt") or ""):
            newest[key] = c
    return list(newest.values())


def check(p: dict, nxt: dict | None, allow_no_checks: bool, method: str, steps: str = "") -> None:
    n = p["number"]
    if p["isCrossRepository"]:
        sys.exit(f"stopped: #{n} comes from a fork; land it by hand")
    if p["baseRefName"] != "main":
        sys.exit(f"stopped: #{n} targets {p['baseRefName']}, not main: land the PR below it first")
    checks = p["statusCheckRollup"] or []
    if not checks and not allow_no_checks:
        sys.exit(f"stopped: #{n} has no checks registered yet; wait for CI, or pass --allow-no-checks for a repo without CI")
    failed = [c.get("name") or c.get("context") for c in latest(checks)
              if (c.get("conclusion") or "").upper() in RED or (c.get("state") or "").upper() in RED]
    if failed:
        sys.exit(f"stopped: #{n} has failed checks: {', '.join(map(str, failed))}")
    pending = [c.get("name") or c.get("context") for c in checks
               if ("status" in c and (c.get("status") or "").upper() != "COMPLETED")
               or (c.get("state") or "").upper() in ("PENDING", "EXPECTED")]
    if pending:
        sys.exit(f"stopped: #{n} has checks still running: {', '.join(map(str, pending))}")
    fetch()
    if run("git", "merge-base", "--is-ancestor", "origin/main", p["headRefOid"]).returncode:
        if method == "rebase":
            sys.exit(f"stopped: #{n}'s branch does not hold main: "
                     + (steps or "rebase it onto origin/main from the head it was stacked on, push it with a lease, "
                                 "re-run its assurance, then land it"))
        sys.exit(f"stopped: #{n}'s branch does not hold main: merge main up into it, re-run its assurance, then land it")
    r = run(sys.executable, os.path.join(HERE, "check-pr.py"), str(n), seconds=5 * CALL_SECONDS)  # it makes its own git and gh calls
    if r.returncode:
        sys.exit(f"stopped: check-pr.py fails on #{n}:\n{(r.stdout + r.stderr).strip()}")
    others = [q for q in open_prs("--base", p["headRefName"]) if not nxt or q != str(nxt["number"])]
    if others:
        sys.exit(f"stopped: #{', #'.join(others)} also target{'s' if len(others) == 1 else ''} {p['headRefName']}: "
                 "landing would close them; put them in the stack, or retarget them first")
    if nxt:
        if nxt["baseRefName"] != p["headRefName"]:
            sys.exit(f"stopped: #{nxt['number']} is not based on #{n}'s branch {p['headRefName']}: give the stack in order")
        lost = sh("git", "rev-list", "--no-merges", p["headRefOid"], f"^{nxt['headRefOid']}", "^origin/main").split()
        if lost:
            how = (f"rebase {nxt['headRefName']} onto {p['headRefName']}" if method == "rebase"
                   else f"merge {p['headRefName']} up into {nxt['headRefName']}")
            sys.exit(f"stopped: #{nxt['number']}'s branch lacks {len(lost)} commit(s) of #{n}'s ({lost[0][:9]}): {how} "
                     "first, or a fix made below is lost")


def main() -> None:
    args = sys.argv[1:]
    go, allow_no_checks = "--run" in args, "--allow-no-checks" in args
    method = "squash"
    if "--method" in args:
        i = args.index("--method")
        method = args[i + 1] if i + 1 < len(args) else ""
        del args[i:i + 2]
    args = [a for a in args if a not in ("--run", "--allow-no-checks")]
    if not args or method not in ("squash", "rebase") or not all(a.isdigit() for a in args):
        sys.exit(__doc__)
    states = {n: pr(n) for n in args}
    todo = [n for n in args if states[n]["state"] != "MERGED"]
    closed = next((n for n in todo if states[n]["state"] != "OPEN"), None)
    if closed:
        sys.exit(f"stopped: #{closed} is closed, not merged")
    first = states[todo[0]] if todo else None
    nxt = states[todo[1]] if len(todo) > 1 else None
    def present(branch: str) -> bool:
        r = run("git", "ls-remote", "--exit-code", "origin", f"refs/heads/{branch}")
        if r.returncode not in (0, 2):  # 2: no such branch; anything else is a failure, not an answer
            sys.exit(f"stopped: cannot read origin's branches:\n{r.stderr.strip()}")
        return r.returncode == 0
    leftover = [states[n] for n in args if states[n]["state"] == "MERGED" and present(states[n]["headRefName"])]
    merged = {states[n]["headRefName"]: states[n] for n in args if states[n]["state"] == "MERGED"}
    above = lambda d: next((states[m] for m in args[args.index(str(d["number"])) + 1:] if states[m]["state"] == "OPEN"), None)
    if not go:
        for d in leftover:
            print(f"- finish #{d['number']}, merged earlier: retarget the PR above it, delete {d['headRefName']} if unmoved and unused")
        if leftover:
            print("then stop; run it again to land the next PR")
        elif first:
            holds = f", and #{nxt['number']} holds all of it" if nxt else ""
            print(f"- check #{first['number']}: open, from this repo, based on main and holding it, checks green, "
                  f"check-pr ok, nothing else stacked on it{holds}")
            lands = (f"label #{first['number']} `{merge_label()}` (the merge train lands it; never `gh pr merge`), wait for"
                     if merge_label() else f"merge #{first['number']} (--{method}, matching its head), confirm")
            print(f"- {lands} MERGED, retarget the next PR, delete its branch")
            if nxt and method == "rebase":
                print("- then rebase the rest of the stack onto it; the run prints each line, with the heads it reads")
            elif nxt:
                print(f"- then {merge_up_steps(nxt)}")
        print("plan only; add --run to do it")
        return
    same_repo()
    if leftover:
        for d in leftover:
            verify_checked(d)  # before any finish(): a merged head nobody checked stops the whole run
        for d in leftover:  # bottom first; finish() retargets only a PR based on the merged branch
            finish(d, above(d), home(d["baseRefName"], merged))
            forget_checked(d["number"])
        if first:
            now = pr(str(first["number"]))
            fetch()
            held = now["baseRefName"] == "main" and not run("git", "merge-base", "--is-ancestor", "origin/main", now["headRefOid"]).returncode
            steps = rebase_steps([states[n] for n in args]) if method == "rebase" else ""
            print(f"next: {steps}" if steps else "next: run this again to land #%s" % now["number"]
                  if held or now["baseRefName"] != "main" or method == "rebase" else f"next: {merge_up_steps(now)}")
        return
    if not first:
        print("every PR in the stack is merged")
        return
    steps = ""
    if method == "rebase":  # the PR below landed on an earlier run and was retargeted off: rebuild the lines it printed
        fetch()
        below = next((states[m] for m in reversed(args[:args.index(str(first["number"]))])), None)
        stack = [states[n] for n in args]
        if below and below["state"] == "MERGED" and first["baseRefName"] == below["baseRefName"]:
            stack[args.index(str(first["number"]))] = dict(first, baseRefName=below["headRefName"])
        steps = rebase_steps(stack)
    label = merge_label()
    check(first, nxt, allow_no_checks, method, steps)
    if label:
        after = through_train(first, label)
        why = f"it is {after['state'].lower()}, not merged"
    else:
        result = run("gh", "pr", "merge", str(first["number"]), f"--{method}", "--match-head-commit", first["headRefOid"])
        after = pr(str(first["number"]))
        why = (result.stderr or "queued").strip()[:200]
    if after["state"] != "MERGED":
        sys.exit(f"stopped: #{first['number']} is not merged ({why}): nothing else changed; rerun once it merges")
    verify_checked(after)
    print(f"#{first['number']} landed" + ("" if label else f" ({method})"))
    finish(after, nxt, after["baseRefName"])
    forget_checked(first["number"])
    if not nxt:
        print("stack landed")
    elif method == "rebase":
        states[str(first["number"])] = after
        print(f"next: {rebase_steps([states[n] for n in args]) or 'run this again to land #%s' % nxt['number']}")
    else:
        print(f"next: {merge_up_steps(nxt)}")


if __name__ == "__main__":
    main()
