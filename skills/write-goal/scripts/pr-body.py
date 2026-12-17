"""Write a PR's body from the run, so its Assurance is what the checks printed and never what a person remembers.

    python3 pr-body.py --ask "<the ask>" --at <YYYY-MM-DDTHH:MMZ> --acceptance "<how we know it is met>"
        --risk R0|R1|R2 --because "<reason>" [--check <name>=<saved output file>]... [--run <name>=<command>]...
        [--ucs <n>] [--out <path>]

Prints the body to stdout, or writes it to --out. Each check in the repo's `assurance` list gets its output in a fence
(longer than any fence inside it): the file given by --check, or the command given by --run, run here and shown as
"$ <command>" and what it printed. A command that fails stops this with its output and writes no body. The `tests` check
is the full suite: the green run of the `suite_workflow` setting on the head commit, found through gh and written as
"full suite: CI <run url>"; with no green run on the head yet it is left blank (never an older run). Every other fact a
person must supply (the summary, a use case's live run, the signal, the review lines, the release notes, the guide) is a
"{{FILL: ...}}" blank, which check-pr.py refuses until it is filled. Output that check-pr.py's credential scan would
refuse is refused here, by line number, before anything is written. So is any uncommitted change in the tree (the body names
the head commit). A --check file's output is marked in the body as the builder's own: this script did not run it.
"""

import argparse
import importlib
import json
import os
import re
import subprocess
import sys

import config

check_pr = importlib.import_module("check-pr")


def blank(what: str) -> str:
    return "{{FILL: " + what + "}}"


def fence(text: str) -> str:
    """The text in a fenced block whose fence is longer than any run of backticks inside it."""
    ticks = "`" * max(3, max((len(t) for t in re.findall(r"`+", text)), default=0) + 1)
    return f"{ticks}\n{text.rstrip(chr(10))}\n{ticks}"


def pair(arg: str) -> tuple[str, str]:
    name, _, value = arg.partition("=")
    if not name.strip() or not value.strip():
        sys.exit(f"expected <check>=<value>, got {arg!r}")
    return name.strip(), value.strip()


def suite_url(sha: str, workflow: str) -> str | None:
    """The URL of a green run of `workflow` on `sha` (gh api, the run judged by check-pr.py's own rule), or None."""
    try:
        r = subprocess.run(["gh", "api", f"repos/{{owner}}/{{repo}}/actions/runs?head_sha={sha}&status=success&per_page=100"],
                           capture_output=True, text=True)
        runs = json.loads(r.stdout)["workflow_runs"] if r.returncode == 0 else []
    except (FileNotFoundError, ValueError, KeyError):
        runs = []
    return next((x["html_url"] for x in runs if not check_pr.run_refusal(x, sha, workflow)), None)


def main() -> None:
    ap = argparse.ArgumentParser(description="Write a PR body from the run.")
    ap.add_argument("--ask", required=True)
    ap.add_argument("--at", required=True, help="when it was asked, YYYY-MM-DDTHH:MMZ")
    ap.add_argument("--acceptance", required=True)
    ap.add_argument("--risk", required=True, choices=["R0", "R1", "R2"])
    ap.add_argument("--because", required=True)
    ap.add_argument("--check", action="append", default=[], metavar="NAME=FILE")
    ap.add_argument("--run", action="append", default=[], metavar="NAME=COMMAND")
    ap.add_argument("--ucs", type=int, default=1, help="use cases to leave a blank for")
    ap.add_argument("--out")
    a = ap.parse_args()
    if not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\dZ", a.at):
        sys.exit(f"--at is {a.at!r}; use YYYY-MM-DDTHH:MMZ")
    out = os.path.abspath(a.out) if a.out else ""
    shown: dict[str, str] = {}  # check name -> the text of its fence
    saved: set[str] = set()  # the names whose output came from a --check file: the builder's own, not run here
    for name, path in map(pair, a.check):
        with open(path) as f:
            text = f.read()
        if not text.strip():
            sys.exit(f"{path} is empty: a check with no output proves nothing")
        shown[name] = text
        saved.add(name)
    for name, cmd in map(pair, a.run):
        r = subprocess.run(cmd, shell=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)  # the caller's own command line
        if r.returncode:
            sys.exit(f"{name} failed (exit {r.returncode}): no body written\n$ {cmd}\n{r.stdout}")
        shown[name] = f"$ {cmd}\n{r.stdout}"
    config.to_top()
    cfg = config.load()
    if set(shown) - set(cfg["assurance"]):
        sys.exit(f"not in the repo's assurance list {cfg['assurance']}: {sorted(set(shown) - set(cfg['assurance']))}")
    dirty = subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True, check=True).stdout.strip()
    if dirty:  # the body names the head commit: files that differ from it make that a claim about code never run
        sys.exit("no body written: uncommitted changes, so the output does not belong to the head commit (commit or stash them):\n" + dirty[:400])
    sha = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()

    parts = [blank("what changed, in plain words"), "",
             f"Ask: {a.at} {a.ask}", f"Acceptance: {a.acceptance}", f"Risk: {a.risk} because {a.because}", "",
             "## Assurance", "", f"Run here on commit {sha}, the head, except the output marked as saved by the builder.", ""]
    for name in cfg["assurance"]:
        if name == "mutation" and a.risk == "R0" and name not in shown:
            continue  # R0 needs no mutation result
        parts += [f"### {name}", ""]
        if name == "tests":
            url = suite_url(sha, cfg["suite_workflow"])
            if not url:
                print(f"note: no green run of {cfg['suite_workflow']} on {sha[:9]} yet: push it, wait for CI, and fill the "
                      "full suite line (an older run is never written)", file=sys.stderr)
            parts += [f"full suite: CI {url or blank('the green run of ' + cfg['suite_workflow'] + ' on ' + sha[:9])}", ""]
        if name in shown:
            if name in saved:
                parts += ["Output the builder saved and gave; pr-body.py did not run it, and cannot say which commit it ran on:", ""]
            parts += [fence(shown[name]), ""]
        elif name != "tests":
            parts += [fence(blank(f"run {name} and paste its output")), ""]
    parts += ["## Evidence", ""]
    for n in range(1, a.ucs + 1):
        parts += [f"### UC{n} {blank('who does what, and what they end up with')}", "",
                  fence(blank('"$ <command>" and its real output on the running thing')), ""]
    parts += ["## Signal", "", f"- Success: {blank('what is read, its threshold, and the window')}",
              f"- Failure: {blank('what is read, its threshold, and the window')}", "",
              "## Review", "", f"- Simplify: {blank('result')}",
              f"- Self-review, by a fresh {blank('model')} context: {blank('result')}",
              f"- Security review: {blank('result')}", f"- Constitution: {blank('cross-check result')}", "",
              "## Release notes", "", blank("what changed, for whom, what they now see or do, or: No user-visible change."), "",
              "## User guide", "", blank("the guide, by repo path or https URL"), ""]
    body = "\n".join(parts)
    bad = check_pr.credentials(body)
    if bad:
        sys.exit("no body written; a check's output " + "; ".join(bad))
    if out:
        with open(out, "w") as f:
            f.write(body)
    else:
        print(body, end="")


if __name__ == "__main__":
    main()
