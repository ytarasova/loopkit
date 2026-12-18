"""Happy-path tests for new-goal.py, check-goal.py, and check-pr.py, plus quarantine_gate for conftest.py."""

import contextlib
import datetime
import importlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATES = os.path.join(os.path.dirname(HERE), "templates")
IN_PROCESS = ("check-goal.py", "check-pr.py", "new-goal.py")
_modules: dict = {}

GOOD_PR = (
    "Built by: neon\n"
    "Risk: R1 because it adds one export path behind the existing report page.\n\n"
    "## Assurance\n\n```\n$ make tests\n12 passed\n$ make lint\n0 errors\n```\n\n"
    "## Evidence\n\n### UC1 An admin exports a report and gets a CSV\n\n```\n$ curl -s /export\n200 a,b\n```\n\n"
    "## Signal\n\n- Success: exports.ok above 99% for 1 h\n- Failure: exports.error above 1% in 10 min\n\n"
    "## Review\n\n- Simplify: 2 lines removed\n- Self-review, by a fresh opus context: clean\n"
    "- Security review: no input, auth or data exposure change; clean\n- Constitution: cross-checked, clean\n\n"
    "## Release notes\n\nAdmins can export any report as a CSV from the Reports page and open it in a spreadsheet.\n\n"
    "## User guide\n\nhttps://docs.example.com/reports, new section \"Export a report\".\n"
)


def fill(m: re.Match) -> str:
    hint = m.group(1)
    if "tracking page" in hint:
        return "https://claude.ai/artifact/Y9izCC9Ru1TzoDgcAQK7PB"
    if "the run's finish" in hint or "the plan's finish" in hint:
        return "2999-01-01 09:00 " + time.strftime("%Z")
    if "e.g. 2h 30m" in hint:
        return "2h 30m"
    if "Opus 5.5 or Fable 5.2" in hint:
        return "Opus 5.5"
    if "parent issue" in hint:
        return "ABC-57: Parent issue"
    if "R0, R1 or R2" in hint:
        return "R1"
    if "quoted" in hint:
        return '"filled"'
    if "time budget" in hint:
        return "1h"
    if "haiku, sonnet, opus or fable" in hint:
        return "sonnet, a specified function"
    if "gates that must hold" in hint:
        return "G1"
    if "the number" in hint:
        return "404 at 09:10"
    if hint.strip().startswith("window"):
        return "10 min of the deploy"
    return "filled"


def run(script: str, *args: str, cwd: str) -> subprocess.CompletedProcess:
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    mod = _modules.get(script) or _modules.setdefault(script, importlib.import_module(script[:-3]))
    saved = (list(sys.argv), os.getcwd())
    out, err, code = io.StringIO(), io.StringIO(), 0
    try:
        sys.argv = [os.path.join(HERE, script), *args]
        os.chdir(cwd)
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                mod.main()
            except SystemExit as e:
                code = e.code if isinstance(e.code, int) else 0 if e.code is None else 1
                if isinstance(e.code, str):
                    print(e.code, file=sys.stderr)
    finally:
        sys.argv, _ = saved[0], os.chdir(saved[1])
        if "check-goal.py" in _modules:
            _modules["check-goal.py"].reset_git_facts()
    return subprocess.CompletedProcess([script, *args], code, out.getvalue(), err.getvalue())


def _adopted_repo(tmp: str) -> str:
    repo = os.path.join(tmp, "r")
    subprocess.run(["git", "init", "-q", repo], check=True)
    os.makedirs(f"{repo}/.claude/loopkit")
    with open(f"{repo}/.claude/loopkit.json", "w") as f:
        json.dump({"owner": "Sam", "runner": "make", "bypass": ["npx"], "assurance": ["tests", "lint"]}, f)
    with open(f"{TEMPLATES}/goal-pr.md") as f:
        adopted = re.sub(r"\{\{PROJECT:[^}]*\}\}", "`make test`", f.read())
    with open(f"{repo}/.claude/loopkit/goal.md", "w") as f:
        f.write(adopted)
    return repo


def new_goal_happy_test() -> None:
    """One happy path for new-goal.py: scaffolds goal, master, and progress files in an adopted repo."""
    with tempfile.TemporaryDirectory() as tmp:
        repo = _adopted_repo(tmp)
        r = run("new-goal.py", "--slug", "t", "--title", "T", "--date", "2026-01-01", "--parent", "lead", cwd=repo)
        assert r.returncode == 0, r.stderr
        for kind in ("goal", "master", "progress"):
            assert os.path.isfile(f"{repo}/docs/plans/2026-01-01-t-{kind}.md")


def check_goal_happy_test() -> None:
    """One happy path for check-goal.py: passes on filled scaffolded goal, master, and progress files."""
    with tempfile.TemporaryDirectory() as tmp:
        repo = _adopted_repo(tmp)
        assert run("new-goal.py", "--slug", "t", "--title", "T", "--date", "2026-01-01", "--parent", "lead", cwd=repo).returncode == 0
        base = f"{repo}/docs/plans/2026-01-01-t"
        for kind in ("goal", "master", "progress"):
            with open(f"{base}-{kind}.md") as f:
                filled = re.sub(r"\{\{FILL:([^}]*)\}\}", fill, f.read())
            with open(f"{base}-{kind}.md", "w") as f:
                f.write(filled)
        r = run("check-goal.py", "t", cwd=repo)
        assert r.returncode == 0 and r.stdout.strip().endswith("ok"), (r.stdout, r.stderr)


_UNSET = object()


def _run_pr(
    tmp: str,
    arg: str,
    files: list[str],
    body: str | None = None,
    surfaces: dict[str, list[str]] | None = None,
    url: str | None = "https://github.com/o/r/pull/7",
    number: int = 7,
    api_fail: str = "",
    api_stdout: str | None = None,
    changed_files: int | None | object = _UNSET,
) -> subprocess.CompletedProcess:
    repo = _adopted_repo(tmp)
    if surfaces is not None:
        cfg_path = f"{repo}/.claude/loopkit.json"
        with open(cfg_path) as f:
            cfg = json.load(f)
        cfg["surfaces"] = surfaces
        with open(cfg_path, "w") as f:
            json.dump(cfg, f)
    pr_body = (body or GOOD_PR).replace("## Assurance\n\n", "## Assurance\n\nRan on abcdef1.\n\n", 1)
    pr_data: dict = {
        "body": pr_body,
        "headRefOid": "abcdef1234567",
        "number": number,
        "baseRefName": "main",
    }
    if url is not None:
        pr_data["url"] = url
    if changed_files is _UNSET:
        pr_data["changedFiles"] = len(files)
    elif changed_files is not None:
        pr_data["changedFiles"] = changed_files
    m = re.fullmatch(r"https?://[^/]+/([^/]+)/([^/]+)/pull/(\d+)(?:/.*)?", url or "")
    try:
        host = urllib.parse.urlsplit(url or "").hostname or ""
    except ValueError:
        host = ""
    if m and host and not host.startswith("-"):
        owner, rname, num = m.groups()
        expected_endpoint = f"repos/{owner}/{rname}/pulls/{num}/files"
        expected_host = host
    else:
        expected_endpoint = ""
        expected_host = ""
    bin_dir = f"{tmp}/bin"
    os.makedirs(bin_dir, exist_ok=True)
    with open(f"{bin_dir}/gh.json", "w") as f:
        json.dump(
            {
                "pr": pr_data,
                "files": files,
                "expected_pr_arg": arg,
                "expected_endpoint": expected_endpoint,
                "expected_host": expected_host,
                "api_fail": api_fail,
                "api_stdout": api_stdout,
            },
            f,
        )
    with open(f"{bin_dir}/gh.py", "w") as f:
        f.write(
            "import json, os, sys\n"
            "with open(os.path.join(os.path.dirname(__file__), 'gh.json')) as f:\n"
            "    cfg = json.load(f)\n"
            "args = sys.argv[1:]\n"
            "if args[:2] == ['pr', 'view']:\n"
            "    if len(args) != 5 or args[2] != cfg['expected_pr_arg'] or args[3] != '--json':\n"
            "        print(f'unexpected gh pr view call: {args}', file=sys.stderr)\n"
            "        sys.exit(2)\n"
            "    fields = [k for k in args[4].split(',') if k]\n"
            "    print(json.dumps({k: cfg['pr'][k] for k in fields if k in cfg['pr']}))\n"
            "elif args[:1] == ['api']:\n"
            "    pos, host, paginate = [], '', False\n"
            "    i = 1\n"
            "    while i < len(args):\n"
            "        if args[i] == '--hostname' and i + 1 < len(args):\n"
            "            host = args[i + 1]\n"
            "            i += 2\n"
            "        elif args[i] == '--paginate':\n"
            "            paginate = True\n"
            "            i += 1\n"
            "        else:\n"
            "            pos.append(args[i])\n"
            "            i += 1\n"
            "    endpoint = pos[0].split('?', 1)[0] if len(pos) == 1 else ''\n"
            "    if (\n"
            "        not cfg['expected_endpoint']\n"
            "        or not cfg['expected_host']\n"
            "        or endpoint != cfg['expected_endpoint']\n"
            "        or not paginate\n"
            "        or host != cfg['expected_host']\n"
            "    ):\n"
            "        print(f'unexpected gh api call: {args}', file=sys.stderr)\n"
            "        sys.exit(2)\n"
            "    if cfg['api_fail']:\n"
            "        print(json.dumps([{'filename': p} for p in cfg['files'][:1]]))\n"
            "        print(cfg['api_fail'], file=sys.stderr)\n"
            "        sys.exit(1)\n"
            "    if cfg['api_stdout'] is not None:\n"
            "        sys.stdout.write(cfg['api_stdout'])\n"
            "        sys.exit(0)\n"
            "    files = cfg['files']\n"
            "    if not files:\n"
            "        print('[]')\n"
            "    else:\n"
            "        for j in range(0, len(files), 100):\n"
            "            sys.stdout.write(json.dumps([{'filename': p} for p in files[j:j + 100]]))\n"
            "else:\n"
            "    print(f'unexpected gh call: {args}', file=sys.stderr)\n"
            "    sys.exit(2)\n"
        )
    gh_bin = f"{bin_dir}/gh"
    with open(gh_bin, "w") as f:
        f.write(f"#!/bin/sh\nexec '{sys.executable}' '{bin_dir}/gh.py' \"$@\"\n")
    os.chmod(gh_bin, 0o755)
    old_path = os.environ.get("PATH", "")
    os.environ["PATH"] = bin_dir + os.pathsep + old_path
    try:
        return run("check-pr.py", arg, cwd=repo)
    finally:
        os.environ["PATH"] = old_path


def check_pr_happy_test() -> None:
    """One happy path for check-pr.py: passes a complete PR body file."""
    with tempfile.TemporaryDirectory() as tmp:
        repo = _adopted_repo(tmp)
        with open(f"{repo}/body.md", "w") as f:
            f.write(GOOD_PR)
        r = run("check-pr.py", "body.md", cwd=repo)
        assert r.returncode == 0 and r.stdout.strip() == "ok", (r.stdout, r.stderr)


def check_pr_guide_past_100_files_test() -> None:
    """A PR changing more than 100 files sees the user guide at file 150 via gh api."""
    with tempfile.TemporaryDirectory() as tmp:
        files = [f"src/f{i}.py" for i in range(149)] + ["docs/guide.md"]
        body = GOOD_PR.replace(
            "https://docs.example.com/reports, new section \"Export a report\".",
            "docs/guide.md, new section \"Export a report\".",
        )
        r = _run_pr(
            tmp,
            "https://github.com/other/repo/pull/42",
            files,
            body=body,
            url="https://github.com/other/repo/pull/42",
            number=42,
        )
        assert r.returncode == 0 and r.stdout.strip() == "ok", (r.stdout, r.stderr)


def check_pr_surface_past_100_files_test() -> None:
    """A PR changing more than 100 files catches a UI surface file at position 150."""
    with tempfile.TemporaryDirectory() as tmp:
        files = [f"src/f{i}.py" for i in range(149)] + ["web/page.tsx"]
        r = _run_pr(tmp, "7", files, surfaces={"ui": ["^web/"]})
        assert r.returncode == 1 and "changes ui files" in r.stdout, (r.stdout, r.stderr)


def check_pr_api_failure_test() -> None:
    """A failing gh api call fails check-pr.py instead of checking a truncated list."""
    with tempfile.TemporaryDirectory() as tmp:
        files = [f"src/f{i}.py" for i in range(5)]
        r = _run_pr(tmp, "7", files, api_fail="gh: HTTP 500")
        assert r.returncode == 1 and "cannot list PR files" in r.stdout and "ok" not in r.stdout.splitlines(), (
            r.stdout,
            r.stderr,
        )


def check_pr_3000_files_incomplete_test() -> None:
    """At GitHub's 3000-file cap, check-pr.py returns [] and fails when changedFiles is absent or larger."""
    files = ["web/page.tsx"] + [f"src/f{i}.py" for i in range(2999)]
    for changed in (None, 3001):
        with tempfile.TemporaryDirectory() as tmp:
            r = _run_pr(tmp, "7", files, surfaces={"ui": ["^web/"]}, changed_files=changed)
            assert (
                r.returncode == 1
                and "incomplete" in r.stdout
                and "3000" in r.stdout
                and "ok" not in r.stdout.splitlines()
                and "changes ui files" not in r.stdout
            ), (changed, r.stdout, r.stderr)


def check_pr_enterprise_host_test() -> None:
    """An enterprise PR URL queries gh api on its own --hostname."""
    with tempfile.TemporaryDirectory() as tmp:
        url = "https://git.example.com/other/repo/pull/42"
        r = _run_pr(tmp, url, ["src/a.py"], url=url, number=42)
        assert r.returncode == 0 and r.stdout.strip() == "ok", (r.stdout, r.stderr)


def check_pr_bad_hostname_test() -> None:
    """A PR URL whose hostname starts with '-' or is empty is refused."""
    for bad_url in ("https://-bad.example.com/o/r/pull/7", "https://:443/o/r/pull/7"):
        with tempfile.TemporaryDirectory() as tmp:
            r = _run_pr(tmp, "7", ["src/a.py"], url=bad_url)
            assert (
                r.returncode == 1
                and "cannot list PR files: unexpected PR url" in r.stdout
                and "ok" not in r.stdout.splitlines()
            ), (bad_url, r.stdout, r.stderr)


def check_pr_unexpected_url_test() -> None:
    """An unexpected PR url fails check-pr.py without an ok line."""
    with tempfile.TemporaryDirectory() as tmp:
        r = _run_pr(tmp, "7", ["src/a.py"], url="https://github.com/o/r/issues/7")
        assert (
            r.returncode == 1
            and "unexpected PR url" in r.stdout
            and "ok" not in r.stdout.splitlines()
        ), (r.stdout, r.stderr)


def check_pr_missing_url_test() -> None:
    """A missing url field in gh pr view fails check-pr.py without an ok line."""
    with tempfile.TemporaryDirectory() as tmp:
        r = _run_pr(tmp, "7", ["src/a.py"], url=None)
        assert (
            r.returncode == 1
            and "unexpected PR url" in r.stdout
            and "ok" not in r.stdout.splitlines()
        ), (r.stdout, r.stderr)


def check_pr_invalid_json_test() -> None:
    """Invalid JSON from gh api fails check-pr.py without an ok line."""
    with tempfile.TemporaryDirectory() as tmp:
        r = _run_pr(tmp, "7", ["src/a.py"], api_stdout='[{"filename": "a.py"')
        assert (
            r.returncode == 1
            and "invalid JSON" in r.stdout
            and "ok" not in r.stdout.splitlines()
        ), (r.stdout, r.stderr)


def check_pr_truncated_second_page_test() -> None:
    """A good first page followed by a cut second page returns [] and fails."""
    with tempfile.TemporaryDirectory() as tmp:
        r = _run_pr(
            tmp,
            "7",
            ["web/page.tsx"],
            surfaces={"ui": ["^web/"]},
            api_stdout='[{"filename": "web/page.tsx"}][{"filename": "b.p',
        )
        assert (
            r.returncode == 1
            and "invalid JSON" in r.stdout
            and "ok" not in r.stdout.splitlines()
            and "changes ui files" not in r.stdout
        ), (r.stdout, r.stderr)


def check_pr_non_list_page_test() -> None:
    """A non-list JSON page from gh api fails check-pr.py without an ok line."""
    with tempfile.TemporaryDirectory() as tmp:
        r = _run_pr(tmp, "7", ["src/a.py"], api_stdout='{"filename": "a.py"}')
        assert (
            r.returncode == 1
            and "unexpected JSON" in r.stdout
            and "ok" not in r.stdout.splitlines()
        ), (r.stdout, r.stderr)


def check_pr_bad_item_filename_test() -> None:
    """An item without a string filename fails check-pr.py without an ok line."""
    with tempfile.TemporaryDirectory() as tmp:
        r = _run_pr(tmp, "7", ["src/a.py"], api_stdout='[{"filename": 123}]')
        assert (
            r.returncode == 1
            and "unexpected item" in r.stdout
            and "ok" not in r.stdout.splitlines()
        ), (r.stdout, r.stderr)


def check_pr_empty_api_output_test() -> None:
    """Empty stdout from gh api fails check-pr.py without an ok line."""
    with tempfile.TemporaryDirectory() as tmp:
        r = _run_pr(tmp, "7", ["src/a.py"], api_stdout="")
        assert (
            r.returncode == 1
            and "empty response" in r.stdout
            and "ok" not in r.stdout.splitlines()
        ), (r.stdout, r.stderr)


def check_pr_3000_files_exact_test() -> None:
    """A PR with exactly 3000 files passes when changedFiles is 3000."""
    with tempfile.TemporaryDirectory() as tmp:
        files = [f"src/f{i}.py" for i in range(3000)]
        r = _run_pr(tmp, "7", files, changed_files=3000)
        assert r.returncode == 0 and r.stdout.strip() == "ok", (r.stdout, r.stderr)


def check_pr_fewer_files_than_changed_files_test() -> None:
    """Fewer paths than changedFiles fails with [] and no ok line."""
    with tempfile.TemporaryDirectory() as tmp:
        files = ["web/page.tsx"] + [f"src/f{i}.py" for i in range(4)]
        r = _run_pr(tmp, "7", files, surfaces={"ui": ["^web/"]}, changed_files=10)
        assert (
            r.returncode == 1
            and "incomplete" in r.stdout
            and "ok" not in r.stdout.splitlines()
            and "changes ui files" not in r.stdout
        ), (r.stdout, r.stderr)


def check_pr_renamed_file_test() -> None:
    """A renamed file uses its new filename for user guide and surface checks."""
    with tempfile.TemporaryDirectory() as tmp:
        files = ["src/a.py", "docs/guide.md"]
        body = GOOD_PR.replace(
            "https://docs.example.com/reports, new section \"Export a report\".",
            "docs/guide.md, new section \"Export a report\".",
        )
        payload = json.dumps(
            [
                {"filename": "src/a.py"},
                {"filename": "docs/guide.md", "previous_filename": "web/old.tsx", "status": "renamed"},
            ]
        )
        r = _run_pr(
            tmp,
            "7",
            files,
            body=body,
            surfaces={"ui": ["^web/"]},
            api_stdout=payload,
            changed_files=2,
        )
        assert r.returncode == 0 and r.stdout.strip() == "ok", (r.stdout, r.stderr)


def check_pr_empty_files_test() -> None:
    """An empty PR ([] from gh api and changedFiles=0) passes."""
    with tempfile.TemporaryDirectory() as tmp:
        r = _run_pr(tmp, "7", [], changed_files=0)
        assert r.returncode == 0 and r.stdout.strip() == "ok", (r.stdout, r.stderr)


def product_engineer_and_max_setting_test() -> None:
    """product-engineer writes L3-equivalent headers and max_product_engineers takes precedence over max_epics/max_l3."""
    with tempfile.TemporaryDirectory() as tmp:
        repo = _adopted_repo(tmp)
        r = run("new-goal.py", "--slug", "pe", "--title", "PE", "--date", "2026-01-01",
                "--level", "product-engineer", "--parent", "lead", cwd=repo)
        assert r.returncode == 0, r.stderr
        with open(f"{repo}/docs/plans/2026-01-01-pe-master.md") as f:
            assert "Level: product-engineer. Parent: lead." in f.read()
        config = importlib.import_module("config")
        with open(f"{repo}/.claude/loopkit.json", "w") as f:
            json.dump({"max_product_engineers": 4, "max_epics": 2, "max_l3": 1}, f)
        cfg = config.load(repo)
        assert cfg["max_product_engineers"] == 4 and cfg["max_epics"] == 4
        with open(f"{repo}/.claude/loopkit.json", "w") as f:
            json.dump({"max_epics": 3}, f)
        cfg2 = config.load(repo)
        assert cfg2["max_product_engineers"] == 3 and cfg2["max_epics"] == 3


def check_goal_help_test() -> None:
    """check-goal.py -h and --help print the docstring and exit 0 before reading settings or goals."""
    with tempfile.TemporaryDirectory() as tmp:
        os.makedirs(f"{tmp}/.claude")
        with open(f"{tmp}/.claude/loopkit.json", "w") as f:
            f.write("{not json")
        for flag in ("-h", "--help"):
            r = run("check-goal.py", flag, cwd=tmp)
            assert r.returncode == 0, (flag, r.returncode, r.stderr)
            assert r.stdout == _modules["check-goal.py"].__doc__, (flag, r.stdout[:120])
            assert r.stderr == "", (flag, r.stderr)


def check_pr_help_test() -> None:
    """check-pr.py -h and --help print the docstring and exit 0 before reading settings."""
    with tempfile.TemporaryDirectory() as tmp:
        os.makedirs(f"{tmp}/.claude")
        with open(f"{tmp}/.claude/loopkit.json", "w") as f:
            f.write("{not json")
        for flag in ("-h", "--help"):
            r = run("check-pr.py", flag, cwd=tmp)
            assert r.returncode == 0, (flag, r.returncode, r.stderr)
            assert r.stdout == _modules["check-pr.py"].__doc__, (flag, r.stdout[:120])
            assert r.stderr == "", (flag, r.stderr)


TESTS = (
    new_goal_happy_test,
    check_goal_happy_test,
    check_pr_happy_test,
    product_engineer_and_max_setting_test,
    check_pr_guide_past_100_files_test,
    check_pr_surface_past_100_files_test,
    check_pr_api_failure_test,
    check_pr_3000_files_incomplete_test,
    check_pr_enterprise_host_test,
    check_pr_bad_hostname_test,
    check_pr_unexpected_url_test,
    check_pr_missing_url_test,
    check_pr_invalid_json_test,
    check_pr_truncated_second_page_test,
    check_pr_non_list_page_test,
    check_pr_bad_item_filename_test,
    check_pr_empty_api_output_test,
    check_pr_3000_files_exact_test,
    check_pr_fewer_files_than_changed_files_test,
    check_pr_renamed_file_test,
    check_pr_empty_files_test,
    check_goal_help_test,
    check_pr_help_test,
)


def quarantine_gate(names: list, root: str | None = None, today: datetime.date | None = None) -> dict:
    """The repo's quarantine (its git top, or `root`): held entries in force, failing on expired or malformed ones."""
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    q = importlib.import_module("quarantine")
    held, problems = q.in_force(root or q.top(), today)
    assert not problems, "the quarantine is not clean:\n" + "\n".join(problems)
    for name in held:
        if name not in names:
            print(f"quarantine: {name} is not a test of this suite, nothing skipped for it")
    return held


def set_zone() -> None:
    os.environ["TZ"] = "America/New_York"
    time.tzset()


def main() -> None:
    held = quarantine_gate([t.__name__ for t in TESTS])
    set_zone()
    for t in TESTS:
        if t.__name__ in held:
            print(f"quarantined: {t.__name__} ({held[t.__name__][0]}, until {held[t.__name__][1]})")
            continue
        t()
    print("goal kit ok")


if __name__ == "__main__":
    main()
