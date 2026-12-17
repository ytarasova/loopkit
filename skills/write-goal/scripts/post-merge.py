"""The logic of .github/workflows/post-merge.yml, so it can be tested: python3 post-merge.py find | command <name> | report

  find     env BEFORE, AFTER, DEFAULT_BRANCH, GH_REPO. Walks the first-parent commits BEFORE..AFTER (at most 50; more fails loudly,
           a zero or non-ancestor BEFORE means AFTER alone), asks which merged PR each one is, and prints `prs=<json>`,
           `runs=<json>` and `any_run=<true|false>` for $GITHUB_OUTPUT. A PR is [{number, sha, state, name}]; state is one of
           fork, bot, edited, none, unknown or run, and name is a validated signal_checks name or "". Only `run` runs a check.
  command  prints the command of signal_checks[<name>] from the checked-out tree, or exits 1 for a name that is malformed or unknown.
  report   env PRS (find's `prs`), GH_REPO, GITHUB_RUN_ID, GITHUB_RUN_ATTEMPT, GITHUB_SERVER_URL. Reads each `signal (<number>)` job's
           result and keeps one comment per PR (live, signal, run lines) and the `signal-failed` label in step with it.
           It posts fixed text, the sha and the run link only: never the check's output or any text from the PR.

The body names a check; the command is never taken from it (`.claude/loopkit.json`, signal_checks, read from main's tree).
"""

import datetime
import functools
import importlib.util
import json
import os
import re
import subprocess
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))  # appended, never first: run with -I, a merged json.py beside this file must not replace the stdlib's
import config  # noqa: E402

MAX_COMMITS = 50
NAME = r"[a-z0-9-]{1,40}"
BOT = "github-actions[bot]"
LABEL = "signal-failed"
WHY = {"fork": "the PR is from a fork", "bot": "the PR is from a bot", "none": "the PR names no Signal check",
       "edited": "the PR body was edited after the merge, or its edit time could not be read"}


def gh(*args: str) -> str:
    r = subprocess.run(["gh", *args], capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"gh {' '.join(args[:2])} failed: {r.stderr.strip()[:300]}")
    return r.stdout


def lines(path: str, jq: str) -> list:
    return [json.loads(x) for x in gh("api", path, "--paginate", "--jq", jq).splitlines() if x.strip()]


@functools.lru_cache(maxsize=None)
def check_pr():  # its section() reads a body as GitHub shows it: hidden comments and fenced blocks are not text
    spec = importlib.util.spec_from_file_location("check_pr", os.path.join(os.path.dirname(os.path.abspath(__file__)), "check-pr.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def commits(before: str, after: str) -> list:
    def git(*a: str) -> subprocess.CompletedProcess:
        return subprocess.run(["git", *a], capture_output=True, text=True)
    if git("merge-base", "--is-ancestor", before, after).returncode != 0:  # a zero BEFORE (a new branch) or a force push is no ancestor
        return [after]
    found = git("rev-list", "--first-parent", "--reverse", f"{before}..{after}").stdout.split()
    if len(found) > MAX_COMMITS:
        sys.exit(f"{len(found)} commits in one push; this reads at most {MAX_COMMITS} and will not drop some. Run it by hand for the rest.")
    return found


def edited_after_merge(repo: str, number: int) -> bool:
    owner, name = repo.split("/", 1)
    q = "query($o:String!,$n:String!,$p:Int!){repository(owner:$o,name:$n){pullRequest(number:$p){lastEditedAt mergedAt}}}"
    try:
        out = json.loads(gh("api", "graphql", "-f", f"query={q}", "-f", f"o={owner}", "-f", f"n={name}", "-F", f"p={number}",
                            "--jq", ".data.repository.pullRequest|tojson"))
        when = lambda s: datetime.datetime.fromisoformat(s.replace("Z", "+00:00"))
        return bool(out["lastEditedAt"]) and when(out["lastEditedAt"]) > when(out["mergedAt"])
    except (SystemExit, ValueError, KeyError, TypeError, AttributeError):  # unreadable is edited: nothing runs
        return True


def find(env: dict) -> None:
    repo, default = env["GH_REPO"], env["DEFAULT_BRANCH"]
    config.to_top()
    known = config.load()["signal_checks"]
    out = []
    for sha in commits(env["BEFORE"], env["AFTER"]):
        jq = ".[]|{number,merged_at,merge_commit_sha,base:{ref:.base.ref,repo:.base.repo.id},head:.head.repo.id,bot:(.user.type==\"Bot\"),body}|tojson"
        for pr in lines(f"repos/{repo}/commits/{sha}/pulls", jq):
            if not (pr["merged_at"] and pr["merge_commit_sha"] == sha and pr["base"]["ref"] == default):
                continue
            m = re.search(r"^[ \t]*Signal check:[ \t]*(.*?)[ \t]*$", check_pr().section(pr["body"] or "", "Signal"), re.M)
            name = m.group(1) if m and re.fullmatch(NAME, m.group(1)) else ""
            if pr["head"] != pr["base"]["repo"]:
                state = "fork"
            elif pr["bot"]:
                state = "bot"
            elif edited_after_merge(repo, pr["number"]):
                state = "edited"
            else:
                state = "none" if not m else "run" if name in known else "unknown"
            out.append({"number": pr["number"], "sha": sha, "state": state, "name": name if state in ("run", "unknown") else ""})
    runs = [p for p in out if p["state"] == "run"]
    print(f"prs={json.dumps(out)}\nruns={json.dumps(runs)}\nany_run={'true' if runs else 'false'}")


def command(name: str) -> None:
    config.to_top()
    known = config.load()["signal_checks"]
    if not re.fullmatch(NAME, name) or name not in known:
        sys.exit("no such signal check in signal_checks")
    print(known[name])


def report(env: dict) -> None:
    repo, run = env["GH_REPO"], env["GITHUB_RUN_ID"]
    url = f"{env['GITHUB_SERVER_URL']}/{repo}/actions/runs/{run}"
    jobs = {j["name"]: j["conclusion"] for j in lines(f"repos/{repo}/actions/runs/{run}/attempts/{env['GITHUB_RUN_ATTEMPT']}/jobs",
                                                      ".jobs[]|{name,conclusion}|tojson")}
    def post(pr: dict) -> None:
        n, sha, state = pr["number"], pr["sha"], pr["state"]
        if state == "run":
            done = jobs.get(f"signal ({n})")
            signal = {"success": "pass", "failure": "fail"}.get(done, "did not finish")
        else:
            signal = "not run, " + (WHY.get(state) or ("the Signal check name is malformed" if not pr["name"] else "the Signal check name is not in signal_checks"))
        marker = f"<!-- loopkit-post-merge sha={sha} -->"
        body = f"{marker}\nlive: {sha}\nsignal: {signal}\nrun: {url}\n"
        mine = [c["id"] for c in lines(f"repos/{repo}/issues/{n}/comments", ".[]|{id,login:.user.login,body}|tojson") if c["login"] == BOT and marker in c["body"]]
        if mine:
            gh("api", "-X", "PATCH", f"repos/{repo}/issues/comments/{mine[0]}", "-f", f"body={body}")
        else:
            gh("api", f"repos/{repo}/issues/{n}/comments", "-f", f"body={body}")
        has = LABEL in lines(f"repos/{repo}/issues/{n}/labels", ".[]|.name|tojson")
        if signal == "fail" and not has:
            gh("api", f"repos/{repo}/issues/{n}/labels", "-f", f"labels[]={LABEL}")
        elif signal != "fail" and has:
            gh("api", "-X", "DELETE", f"repos/{repo}/issues/{n}/labels/{LABEL}")
    failed = []
    for pr in json.loads(env["PRS"]):  # one PR's failed call does not stop the next PR's comment
        try:
            post(pr)
        except (Exception, SystemExit) as e:  # gh() exits with its message; anything else is a bug that must not hide the next PR
            print(f"PR {pr['number']}: {e!r}" if isinstance(e, Exception) else f"PR {pr['number']}: {e}", file=sys.stderr)
            failed.append(pr["number"])
    if failed:
        sys.exit(f"report failed for PR {', '.join(map(str, failed))}")


def main() -> None:
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "find":
        find(os.environ)
    elif cmd == "command" and len(sys.argv) == 3:
        command(sys.argv[2])
    elif cmd == "report":
        report(os.environ)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
