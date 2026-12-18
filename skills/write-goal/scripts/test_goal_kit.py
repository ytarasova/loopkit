"""Self-check for new-goal.py and check-goal.py: python3 test_goal_kit.py

In a throwaway git repo: new-goal refuses an unadopted template, then scaffolds an adopted one; the
checker fails it unfilled, passes it filled, and fails it over 4,000 characters, with an em-dash,
with a gate that has no baseline, and with a command that skips the runner; in production
mode it also fails a gate with no window and a rollback with no revision. check-pr passes a body with
evidence and a signal, and fails one missing either, with a link alone, with a local image, or with UI
changes and no screenshot.
"""

# A failed match or lookup raises in a test, which fails it: the Optional rules would only add asserts.
# pyright: reportOptionalMemberAccess=false
import contextlib
import datetime
import glob
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATES = os.path.join(os.path.dirname(HERE), "templates")


PLUGIN_MANIFEST = os.path.join(HERE, "..", "..", "..", ".claude-plugin", "plugin.json")
IN_PLUGIN = os.path.isfile(PLUGIN_MANIFEST)  # loopkit's own repo; a host repo's copy of the kit has no manifest


def beside(rel: str) -> str | None:
    """A file of the skill folder beside scripts/ (SKILL.md, a split file, agents/): its path. Absent in the plugin's
    own repo it fails; absent from a copy of scripts/ and templates/ alone it is None, with one line."""
    path = os.path.join(HERE, "..", rel)
    if os.path.exists(path):
        return path
    assert not IN_PLUGIN, f"{rel} is missing from the kit"
    print(f"skipped: {rel} not beside scripts/")
    return None


def skill_text() -> str | None:
    """SKILL.md plus the references/*.md beside it: where the rules a test looks for may live. None (one line) in a copy
    with no SKILL.md beside scripts/."""
    skill = beside("SKILL.md")
    if skill is None:
        return None
    paths = [skill] + sorted(glob.glob(os.path.join(os.path.dirname(skill), "references", "*.md")))
    return "\n".join(open(p).read() for p in paths)


def fill(m: re.Match) -> str:
    hint = m.group(1)
    if "tracking page" in hint:
        return "https://claude.ai/artifact/Y9izCC9Ru1TzoDgcAQK7PB"
    if "the run's finish" in hint:
        return "2999-01-01 09:00 " + __import__("time").strftime("%Z")
    if "the plan's finish" in hint:
        return "2999-01-01 09:00 " + __import__("time").strftime("%Z")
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


def run_cli(script: str, *args: str, cwd: str) -> subprocess.CompletedProcess:
    """A real process: the CLI path end to end (argv, exit code, streams, the cwd the script is started in)."""
    return subprocess.run(
        [sys.executable, os.path.join(HERE, script), *args], cwd=cwd, capture_output=True, text=True
    )


IN_PROCESS = ("check-goal.py", "check-pr.py", "progress.py", "new-goal.py")
_modules: dict = {}


def run(script: str, *args: str, cwd: str) -> subprocess.CompletedProcess:
    """Run a kit script's main() in this process: one import per script, then per call its own argv, cwd
    and streams, all restored after. Same (returncode, stdout, stderr) as run_cli. Module-level constants are
    compiled patterns and defaults that no case changes, so the scripts are not re-imported per call.
    A case that needs a different environment (TZ especially) uses run_cli: a real process reads it fresh."""
    if script not in IN_PROCESS:
        return run_cli(script, *args, cwd=cwd)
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
            except SystemExit as e:  # an int is the exit code; a message is printed to stderr and is 1
                code = e.code if isinstance(e.code, int) else 0 if e.code is None else 1
                if isinstance(e.code, str):
                    print(e.code, file=sys.stderr)
    finally:
        sys.argv = saved[0]
        os.chdir(saved[1])
        reset_git_facts()
    return subprocess.CompletedProcess([script, *args], code, out.getvalue(), err.getvalue())


def reset_git_facts() -> None:
    """check-goal reads its git facts once per cwd; every in-process call starts and ends with none cached."""
    if "check-goal.py" in _modules:
        _modules["check-goal.py"].reset_git_facts()


def risk_pr_test() -> None:
    """Risk levels: the Risk line, the repo's R2 paths and patterns (on the diff, whole functions), R0's size, evidence per level."""
    rest = GOOD.split("\n\n", 1)[1].replace("$ make lint\n0 errors\n", "")
    na = "- mutation: not-applicable, no logic"
    base = rest.replace("12 passed\n```\n\n## Evidence", f"12 passed\n```\n\n{na}\n\n## Evidence")
    quick = base.split("## Review")[0] + "## Review\n\nSimplify: nothing to cut\n\n## Release notes" + base.split("## Release notes")[1]
    with tempfile.TemporaryDirectory() as tmp:
        repo, bare = f"{tmp}/r", f"{tmp}/origin.git"
        os.makedirs(f"{repo}/src")
        os.makedirs(f"{repo}/.claude")

        def g(*a: str) -> str:
            return subprocess.run(["git", "-C", repo, *a], check=True, capture_output=True, text=True).stdout.strip()

        def put(name: str, text: str | bytes) -> None:
            with open(f"{repo}/{name}", "wb" if isinstance(text, bytes) else "w", **({} if isinstance(text, bytes) else {"newline": ""})) as f:  # pyright: ignore[reportCallIssue, reportArgumentType]  # the mode picks the kwargs: pyright cannot follow it
                f.write(text)
        subprocess.run(["git", "init", "-q", "--bare", bare], check=True)
        g("init", "-q", "-b", "main")
        g("config", "user.email", "t@example.com")
        g("config", "user.name", "t")
        py = "def close_session(s):\n    x = 1\n    return x\n\n\ndef other():\n    y = 1\n    return y\n"
        sh = "cmd_a() {\n  echo a\n}\ncmd_b() {\n  echo b\n}\n"
        put("src/a.py", py)
        put("src/ops.sh", sh)
        doc = "## Danger zone\n\n- one: a\n- two: b\n- three: c\n"
        put("src/d.md", doc)
        put("src/big.txt", "".join(f"{i}\n" for i in range(100)))
        g("add", "src")
        g("commit", "-qm", "base")
        g("remote", "add", "origin", bare)
        g("push", "-q", "origin", "main")
        g("fetch", "-q", "origin")

        def at(extra: dict | None = None, **files: str) -> str:  # the repo's HEAD: origin/main plus one commit changing these files
            g("checkout", "-q", "-B", "change", "origin/main")
            for name, text in {**{f"{k.replace('_', '.')}": v for k, v in files.items()}, **(extra or {})}.items():
                os.makedirs(os.path.dirname(f"{repo}/src/{name}"), exist_ok=True)
                put(f"src/{name}", text)
            g("add", "src")
            g("commit", "-qm", "change", "--allow-empty")
            return g("rev-parse", "HEAD")

        def chk(risk: str | None, text: str = base, cfg: dict | None = None, where: str = repo) -> str:
            if where == repo:
                # not_code "" matches every path: the older R0 checks below are not about which files R0 may touch; None leaves config.py's default
                # mutation_levels R2: the older checks below are not about mutation at R1; {"mutation_levels": None} leaves the default (R1, R2)
                conf = {"assurance": ["tests", "mutation"], "not_code": [""], "mutation_levels": ["R2"], **(cfg or {})}
                put(".claude/loopkit.json", json.dumps({k: v for k, v in conf.items() if v is not None}))
            body = text if risk is None else f"{risk}\n\n{text}"
            with open(f"{where}/body.md", "w") as f:
                f.write(body)
            return run("check-pr.py", "body.md", cwd=where).stdout

        at(a_py=py.replace("x = 1", "x = 2"))
        assert chk("Risk: R1 because it is a small fix").strip() == "ok", chk("Risk: R1 because it is a small fix")
        for spelled in ("**Risk:** r1 because **small**", "`Risk: R1 because small`", "- Risk: R1 because small"):
            assert chk(spelled).strip() == "ok", spelled
        assert 'no "Risk:' in chk(None) and 'no "Risk:' in chk("```\nRisk: R1 because x\n```")
        for line, want in (("Risk: R1", "no reason"), ("Risk: R1 because", "no reason"), ("Risk: R1 since small", "no reason"),
                           ("Risk: R3 because x", "not R0, R1 or R2"), ("Risk: because x", "not R0, R1 or R2")):
            assert want in chk(line), (line, chk(line))
        # R0: one Review line, no mutation result; over 50 changed lines it is refused, saying the count
        assert chk("Risk: R0 because a typo", quick.replace(na, "- mutation: ran fine")).strip() == "ok"
        assert 'no "## Review"' in chk("Risk: R0 because a typo", quick.replace("Simplify: nothing to cut", ""))
        assert "shows no mutation result" in chk("Risk: R1 because x", base.replace(na, "- mutation: ran fine"), {"mutation_levels": None})
        assert "Review has no line with its result" in chk("Risk: R0 because a typo", quick.replace("Simplify: nothing to cut", "ok"))  # one word is no result
        at(big_txt="".join(f"x{i}\n" for i in range(25)) + "".join(f"{i}\n" for i in range(25, 100)))
        assert chk("Risk: R0 because a typo", quick).strip() == "ok"  # exactly 50 changed lines
        at(big_txt="".join(f"x{i}\n" for i in range(25)) + "".join(f"{i}\n" for i in range(25, 100)) + "end\n")
        assert "R0 changes 51 lines" in chk("Risk: R0 because a typo", quick)
        at(big_txt="".join(f"x{i}\n" for i in range(30)) + "".join(f"{i}\n" for i in range(30, 100)))
        assert "R0 changes 60 lines" in chk("Risk: R0 because a typo", quick)
        # R0 is text and docs only: a changed file outside `not_code` (or the plans dir) is refused
        r0 = "Risk: R0 because docs"
        md = {"not_code": ["\\.md$"]}
        dflt = {"not_code": None}  # config.py's own default, no list written
        at(extra={"README.md": "docs\n"})
        assert chk(r0, quick, md).strip() == "ok" and chk(r0, quick, dflt).strip() == "ok"
        at(ops_sh=sh.replace("echo a", "echo A"))
        out = chk(r0, quick, md)
        assert "R0 is text and docs only (files matched by not_code): src/ops.sh is not; claim R1 or R2" in out, out
        at(a_py=py.replace("x = 1", "x = 2"), extra={"ops.sh": sh.replace("echo a", "echo A")})
        out = chk(r0, quick, md)
        assert "src/a.py is not; claim R1 or R2 and 1 more" in out, out
        at(extra={"x.json": "{}\n"})
        assert "src/x.json is not" in chk(r0, quick, md) and "src/x.json is not" in chk(r0, quick, dflt)
        assert chk(r0, quick, {"not_code": ["\\.md$", "\\.json$"]}).strip() == "ok"
        assert chk(r0, quick, {"not_code": ["\\.md$"], "plans_dir": "src"}).strip() == "ok"  # under plans_dir
        assert chk("Risk: R1 because x", base, md).strip() == "ok"  # only R0 is held to text and docs
        # mutation_levels: a level outside the list needs no mutation result; at one in it, "not-applicable" is for a diff with no code
        no_mut = base.replace(na, "- mutation: ran fine")
        r2only = {"mutation_levels": ["R2"], "not_code": ["\\.md$"]}
        at(a_py=py.replace("x = 1", "x = 2"))
        dflt_md = {"not_code": ["\\.md$"], "mutation_levels": None}
        assert "no mutation result" in chk("Risk: R1 because x", no_mut, dflt_md)  # the default: R1 still needs it
        assert chk("Risk: R1 because x", no_mut, r2only).strip() == "ok"
        assert "no mutation result" in chk("Risk: R2 because x", no_mut, r2only)
        for level in ("R1", "R2"):  # a code diff: not-applicable is refused where mutation is needed, by the default too
            out = chk(f"Risk: {level} because x", base, dflt_md)
            assert '"mutation: not-applicable" is refused' in out and "src/a.py" in out, (level, out)
        out = chk("Risk: R2 because x", base, r2only)
        assert '"mutation: not-applicable" is refused' in out, out  # seeded fault: fails if the code check is dropped
        assert "refused" not in chk("Risk: R1 because x", base, r2only)  # R1 is outside the list
        at(extra={"d.md": "docs\n"})  # a docs-only diff: not-applicable passes at R2 and at the default's R1
        for level in ("R1", "R2"):
            out = chk(f"Risk: {level} because x", base, r2only)
            assert "refused" not in out and "no mutation result" not in out, (level, out)
        assert "refused" not in chk("Risk: R1 because x", base, dflt_md)
        at(a_py=py.replace("x = 1", "x = 2"))
        assert chk("Risk: R1 because many numbers", quick.replace("Simplify: nothing to cut", "Simplify: x\n- Self-review, by a fresh opus context: x\n- Security review: x\n- Constitution: x")).strip() == "ok"
        # risk_r2 globs: R0 and R1 are refused naming the file and the glob; R2 passes
        at(ops_sh=sh.replace("echo a", "echo A"))
        r2 = {"risk_r2": ["src/*.sh"]}
        for level in ("R0", "R1"):
            out = chk(f"Risk: {level} because x", quick if level == "R0" else base, r2)
            assert 'changes src/ops.sh, which matches risk_r2 "src/*.sh"' in out, out
        assert chk("Risk: R2 because x", base, r2).strip() == "ok"
        assert chk("Risk: R1 because x", base, {"risk_r2": ["src/*.py"]}).strip() == "ok"
        # the repo's own settings file is R2 whatever risk_r2 says
        at()
        put(".claude/loopkit.json", "{}\n")
        g("add", ".claude/loopkit.json")
        g("commit", "-qm", "settings")
        out = chk("Risk: R1 because x", base)
        assert "changes .claude/loopkit.json, the repo's own settings: it is R2" in out, out
        assert "the repo's own settings" not in chk("Risk: R2 because x", base)
        # renamed away from it: the old path is in the names list, so still R2; no base at all: R1 without lists is ok
        settings_sha = g("rev-parse", "HEAD")
        g("mv", ".claude/loopkit.json", "src/moved.json")
        g("commit", "-qm", "move settings")
        with open(f"{repo}/body.md", "w") as f:
            f.write(f"Risk: R1 because x\n\n{base}")
        out = run("check-pr.py", "body.md", "--base", settings_sha, cwd=repo).stdout
        assert "changes .claude/loopkit.json, the repo's own settings" in out, out
        no_base = run("check-pr.py", "body.md", "--base", "no-such-ref", cwd=repo).stdout
        assert "cannot read the diff" not in no_base and "own settings" not in no_base, no_base
        g("checkout", "-q", "-f", "main")  # chk rewrites the tracked settings file: leave the branch
        os.makedirs(f"{repo}/.claude", exist_ok=True)
        # risk_r2_diff: every line of the hunk (git diff -W), so the enclosing function counts
        at(a_py=py.replace("x = 1", "x = 2"))
        mdc = {"not_code": ["\\.md$"]}  # chk's default not_code "" matches every file: a code file needs a real list
        out = chk("Risk: R1 because x", base, {"risk_r2_diff": ["close_session"], **mdc})
        assert 'changes src/a.py, whose hunk holds "def close_session(s):" matching risk_r2_diff "close_session"' in out, out
        at(a_py=py.replace("y = 1", "y = 2"))
        # a change in `other` only: the -W hunk header names close_session, but the hunk's own lines do not: not R2
        assert chk("Risk: R1 because x", base, {"risk_r2_diff": ["close_session"], **mdc}).strip() == "ok"  # the @@ header is never matched
        assert chk("Risk: R1 because x", base, {"risk_r2_diff": ["no_such_name"], **mdc}).strip() == "ok"
        at(a_py=py.replace("x = 1", "x = 2"))  # the def line is a context line, its prefix stripped: `^` anchors
        assert "matching risk_r2_diff" in chk("Risk: R1 because x", base, {"risk_r2_diff": ["^def close_session"], **mdc})
        at(a_py=py.replace("y = 1", "y = 2\n    DROP_TABLE(users)"))
        out = chk("Risk: R0 because x", quick, {"risk_r2_diff": ["DROP_TABLE"]})
        assert "src/a.py" in out and "DROP_TABLE(users)" in out and 'risk_r2_diff "DROP_TABLE"' in out, out
        at(ops_sh=sh.replace("echo a", "echo A").replace("echo b", "echo B"))  # one hunk over both functions
        out = chk("Risk: R1 because x", base, {"risk_r2_diff": [r"^cmd_b\(\)"], **mdc})
        assert "src/ops.sh" in out and "cmd_b() {" in out, out
        assert chk("Risk: R2 because x", base, {"risk_r2_diff": [r"^cmd_b\(\)"]}).strip() == "ok"
        # a docs (not_code) file reads only its changed lines: an unchanged matching heading is context, not the change
        dm = {"risk_r2_diff": ["Danger"], **mdc}
        at(d_md=doc.replace("b\n", "B\n"))
        assert chk("Risk: R1 because x", base, dm).strip() == "ok"
        at(d_md=doc.replace("b\n", "Danger B\n"))  # its own changed line matches: still R2
        assert "src/d.md" in chk("Risk: R1 because x", base, dm)
        at(d_md=doc.replace("b\n", "B\n"))  # the same docs edit in a repo where .md is code: context counts again
        assert "src/d.md" in chk("Risk: R1 because x", base, {"risk_r2_diff": ["Danger"], "not_code": ["\\.txt$"]})
        # a file under plans_dir is text too: its unchanged matching line is context only
        assert chk("Risk: R1 because x", base, {"risk_r2_diff": ["Danger"], "not_code": ["\\.txt$"], "plans_dir": "src"}).strip() == "ok"
        # a path git quotes (non-ASCII, tab, quote), one holding " b/", and a binary file are still read
        for name in ("0\u00e9.sh", 'q"t\tab.sh'):  # sorts before a.py: first in the diff
            at(a_py=py.replace("x = 1", "x = 2"), extra={name: "DROP_TABLE\n"})
            out = chk("Risk: R0 because x", quick, {"risk_r2": [f"src/{name}"]})
            assert f"changes src/{name}, which matches" in out, (name, out)
            out = chk("Risk: R0 because x", quick, {"risk_r2_diff": ["DROP_TABLE"]})
            assert f"changes src/{name}, whose hunk" in out, (name, out)
        at(extra={"x b/y.txt": "DROP_TABLE\n"})
        out = chk("Risk: R0 because x", quick, {"risk_r2_diff": ["DROP_TABLE"]})
        assert "changes src/x b/y.txt, whose hunk" in out, out
        at(extra={"bin.dat": "\0DROP_TABLE\n"})
        out = chk("Risk: R0 because x", quick, {"risk_r2_diff": ["DROP_TABLE"]})
        assert "changes src/bin.dat, whose hunk" in out, out
        at(extra={"bin.dat": "\0" + "x\n" * 60})
        assert "R0 changes 60 lines" in chk("Risk: R0 because x", quick), "a binary file counts its lines"
        assert "not R0, R1 or R2" in chk("Risk: R0-ish because x", quick)
        for two in ("Risk: R0/R1 because x", "Risk: R1 or R2 because x"):
            assert "names more than one level" in chk(two), two
        # raw bytes: a PNG is no traceback, a lone CR is no line break, a CRLF file still ends its lines
        at(extra={"pic.png": b"\x89PNG\r\n\x1a\n\0\xff\xfe" * 3})
        out = chk("Risk: R0 because x", quick)
        assert out.strip() == "ok" and "Traceback" not in out, out
        at(extra={"cr.txt": "safe\rDROP_TABLE\n"})
        assert "changes src/cr.txt, whose hunk" in chk("Risk: R0 because x", quick, {"risk_r2_diff": ["DROP_TABLE"]})
        at(extra={"cr.txt": "x\rdiff --git a/q b/q\n" * 80})
        out = chk("Risk: R0 because x", quick)
        assert "R0 changes 80 lines" in out, out
        at(extra={"crlf.txt": "DROP_TABLE\r\nok\r\n"})
        assert "changes src/crlf.txt" in chk("Risk: R0 because x", quick, {"risk_r2_diff": ["^DROP_TABLE$"]})
        at(extra={"a\rb.sh": "x\n"})
        assert "changes src/a\rb.sh, which matches" in chk("Risk: R0 because x", quick, {"risk_r2": ["src/a\rb.sh"]})
        # R2 names opus or fable in its Review
        assert "naming opus, fable or gemini-4-neon-xhigh" in chk("Risk: R2 because x", base.replace("opus", "sonnet"))
        assert chk("Risk: R2 because x", base.replace("opus", "fable")).strip() == "ok"
        # a PR: the head and its base are fetched and diffed; an unfetchable one fails, never passes
        head = at(ops_sh=sh.replace("echo a", "echo A"))
        g("push", "-q", "origin", "HEAD:refs/pull/7/head")
        os.makedirs(f"{tmp}/bin")

        def pr(level: str, base_ref: str = "main") -> str:
            put(".claude/loopkit.json", json.dumps({"assurance": ["tests", "mutation"], **r2}))
            payload = {"body": f"{level}\n\n{base}", "files": [], "headRefOid": head, "number": 7, "baseRefName": base_ref}
            with open(f"{tmp}/bin/pr.json", "w") as f:
                json.dump(payload, f)
            with open(f"{tmp}/bin/gh", "w") as f:
                f.write(f"#!/bin/sh\ncat '{tmp}/bin/pr.json'\n")
            os.chmod(f"{tmp}/bin/gh", 0o755)
            env = dict(os.environ, PATH=f"{tmp}/bin" + os.pathsep + os.environ["PATH"])
            return subprocess.run([sys.executable, os.path.join(HERE, "check-pr.py"), "7"], cwd=repo, env=env,
                                  capture_output=True, text=True).stdout
        assert 'changes src/ops.sh, which matches risk_r2 "src/*.sh"' in pr("Risk: R1 because x")
        assert "risk_r2" not in pr("Risk: R2 because x")
        assert "cannot read the diff" in pr("Risk: R1 because x", "nope")
        # CI fetches the head itself (a private repo needs its token): a local refs/remotes/pr/head at the PR's head is diffed
        g("update-ref", "refs/remotes/pr/head", head)
        g("remote", "set-url", "origin", f"{tmp}/gone.git")  # no fetch can work now
        assert 'changes src/ops.sh, which matches risk_r2 "src/*.sh"' in pr("Risk: R1 because x")
        g("update-ref", "refs/remotes/pr/head", g("rev-parse", "origin/main"))  # a stale ref is not the PR's head
        assert "cannot read the diff" in pr("Risk: R1 because x")
        # no git at all: R0 and R1 under rules fail rather than pass silently
        bare_dir = f"{tmp}/nogit"
        os.makedirs(bare_dir)
        env_less = chk("Risk: R0 because x", quick, where=bare_dir)
        assert "cannot read the diff" in env_less, env_less
        # config: a bad list or a bad regex is refused, named
        for cfg, want in (({"risk_r2": "src/*"}, "risk_r2 must be a list of strings"), ({"risk_r2": ["a", 1]}, "risk_r2 must be a list"),
                          ({"risk_r2_diff": "x"}, "risk_r2_diff must be a list"), ({"risk_r2_diff": ["ok", "("]}, "risk_r2_diff has '(', which is not a regex"),
                          ({"merge_label": ""}, "merge_label must be one non-empty"), ({"merge_label": 3}, "merge_label must be one non-empty"), ({"merge_label": "a,b"}, "merge_label must be one non-empty")):
            put(".claude/loopkit.json", json.dumps(cfg))
            assert want in run("check-pr.py", "body.md", cwd=repo).stderr, (cfg, want)
        put(".claude/loopkit.json", json.dumps({"risk_r2": ["a/*"], "risk_r2_diff": ["x+"]}))
        assert "must be" not in run("check-pr.py", "body.md", cwd=repo).stderr


def git_facts_test() -> None:
    """Two repos checked in one process each get their own branch and ignore state; a reset re-reads them."""
    with tempfile.TemporaryDirectory() as tmp:
        for name, branch, ignore in (("a", "feat-a", True), ("b", "feat-b", False)):
            subprocess.run(["git", "init", "-q", "-b", branch, f"{tmp}/{name}"], check=True)
        with open(f"{tmp}/a/.gitignore", "w") as f:
            f.write(".superpowers\n")
        run("check-goal.py", "t", cwd=tmp)  # loads the module
        mod, old, spawned = _modules["check-goal.py"], os.getcwd(), []
        real = mod.subprocess.run
        mod.subprocess.run = lambda *a, **k: spawned.append(a[0]) or real(*a, **k)
        try:
            got = {}
            for name in ("a", "b"):  # no reset between the two repos
                os.chdir(f"{tmp}/{name}")
                got[name] = [mod.git_fact(f) for f in ("top", "branch", "ignored")]
            assert [got[n][1:] for n in got] == [["feat-a", True], ["feat-b", False]], got
            assert os.path.realpath(got["a"][0]) != os.path.realpath(got["b"][0]), got
            n = len(spawned)
            assert n == 6, spawned
            os.chdir(f"{tmp}/a")
            real(["git", "checkout", "-q", "-b", "other"], check=True)  # the repo moves on ...
            assert mod.git_fact("branch") == "feat-a" and len(spawned) == n  # ... the cache is read, not git
            mod.reset_git_facts()
            assert mod.git_fact("branch") == "other"  # ... until a reset
        finally:
            mod.subprocess.run = real
            os.chdir(old)
            mod.reset_git_facts()


def git_fact_reset_test() -> None:
    """run() resets the git facts after each call: a branch switch and a new .gitignore rule both show on the next call."""
    with tempfile.TemporaryDirectory() as tmp:
        repo = f"{tmp}/c"
        subprocess.run(["git", "init", "-q", "-b", "feat-c", repo], check=True)
        os.mkdir(f"{repo}/.superpowers")
        run("check-goal.py", "t", cwd=repo)  # loads the module
        mod, old = _modules["check-goal.py"], os.getcwd()
        try:
            os.chdir(repo)
            mod.reset_git_facts()
            assert mod.git_fact("branch") == "feat-c" and mod.git_fact("ignored") is False  # no rule yet: cached
            with open(f"{repo}/.gitignore", "w") as f:
                f.write(".superpowers/\n")
            subprocess.run(["git", "switch", "-q", "-c", "feat-c2"], cwd=repo, check=True)
            assert mod.git_fact("branch") == "feat-c" and mod.git_fact("ignored") is False  # still the cache, not git
            run("check-goal.py", "t", cwd=repo)  # its finally resets the facts ...
            assert mod.git_fact("branch") == "feat-c2" and mod.git_fact("ignored") is True  # ... so both are re-read
        finally:
            os.chdir(old)
            mod.reset_git_facts()


FAKE_GH = r"""#!/usr/bin/env python3
import json, os, subprocess, sys
state_path = os.environ["FAKE_GH_STATE"]
st = json.load(open(state_path))
a = sys.argv[1:]
st.setdefault("calls", []).append(" ".join(a[:2]) + "".join(" " + f[2:] for f in ("--add-label", "--remove-label") if f in a))
def git(*c):
    return subprocess.run(["git", *c], cwd=st["clone"], capture_output=True, text=True, check=True).stdout
def mergecommit(p, n, head):  # a merge-commit train: the PR's own commits land on the base
    git("fetch", "-q", "origin"); git("switch", "-q", "-C", p["base"], "origin/" + p["base"])
    git("-c", "user.email=t@t", "-c", "user.name=t", "merge", "-q", "--no-ff", "-m", "merge " + n, "origin/" + p["head"]); git("push", "-q", "origin", p["base"])
    p["state"], p["merged_oid"] = "MERGED", head
def fastforward(p, n, head):  # a fast-forward train: the PR's own head becomes the base
    git("fetch", "-q", "origin"); git("switch", "-q", "-C", p["base"], "origin/" + p["base"])
    git("merge", "-q", "--ff-only", "origin/" + p["head"]); git("push", "-q", "origin", p["base"])
    p["state"], p["merged_oid"] = "MERGED", head
def squash(p, n, head):  # GitHub's squash of a PR into its own base
    git("fetch", "-q", "origin"); git("switch", "-q", "-C", p["base"], "origin/" + p["base"])
    git("merge", "-q", "--squash", "origin/" + p["head"])
    git("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "squash " + n); git("push", "-q", "origin", p["base"])
    p["state"], p["merged_oid"] = "MERGED", head
def fields(out):  # like gh: only what --json asked for
    want = a[a.index("--json") + 1].split(",")
    return {k: out[k] for k in want if k in out}
def tip(branch):  # read the bare origin directly: no fetch, no clone; an unreachable origin still fails
    return subprocess.run(["git", "--git-dir", st["bare"], "for-each-ref", "--format=%(objectname)", "refs/heads/" + branch],
                          capture_output=True, text=True, check=True).stdout.split()[:1]
if a[:2] == ["repo", "view"]:
    print(st["repo"])
elif a[:2] == ["pr", "view"]:
    p = st["prs"][a[2]]
    out = {"number": int(a[2]), "state": p["state"], "baseRefName": p["base"], "headRefName": p["head"],
           "isCrossRepository": p.get("fork", False), "statusCheckRollup": p.get("checks", []),
           "files": [{"path": f} for f in p["files"]], "body": p["body"], "labels": [{"name": l} for l in p.get("labels", [])]}
    out["headRefOid"] = p["merged_oid"] if p["state"] == "MERGED" else (tip(p["head"]) or [""])[0]
    print(json.dumps(fields(out)))
elif a[:2] == ["pr", "list"]:
    key = "base" if "--base" in a else "head"
    branch = a[a.index("--" + key) + 1]
    for k, q in st["prs"].items():  # a train that already had the label on merges it while land-stack checks
        if q.get("train") == "merge-on-list" and q["state"] == "OPEN":
            squash(q, k, tip(q["head"])[0])
    if st.get("delete_on_list") == branch and any(q["head"] == branch and q["state"] == "MERGED" for q in st["prs"].values()):
        # GitHub deletes a merged branch on its own, while land-stack checks it
        git("push", "-q", "origin", "--delete", branch); st.pop("delete_on_list")
    if st.get("push_on_list") == branch and any(q["head"] == branch and q["state"] == "MERGED" for q in st["prs"].values()):
        git("fetch", "-q", "origin"); git("switch", "-q", "-C", "late", "origin/" + branch)  # a push while it checks
        open(os.path.join(st["clone"], "later.txt"), "w").write("later\n"); git("add", "later.txt")
        git("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "later"); git("push", "-q", "origin", "late:" + branch)
        st.pop("push_on_list")
    print(json.dumps([{"number": int(k), "isCrossRepository": q.get("fork", False)}
                      for k, q in st["prs"].items() if q["state"] == "OPEN" and q[key] == branch]))
elif a[:2] == ["pr", "edit"] and "--remove-label" in a:
    p = st["prs"][a[2]]
    p["labels"] = [l for l in p.get("labels", []) if l != a[a.index("--remove-label") + 1]]
elif a[:2] == ["pr", "edit"] and "--add-label" in a:
    p = st["prs"][a[2]]
    if p.get("train") != "sendback":  # a train that sends it back takes the label off again
        p.setdefault("labels", []).append(a[a.index("--add-label") + 1])
    if p.get("train") in ("move", "move-merge", "move-mergecommit", "move-ff"):  # someone pushes after the checks, while the train has it
        git("fetch", "-q", "origin"); git("switch", "-q", "-C", "late", "origin/" + p["head"])
        late = "late-" + a[2] + ".txt"  # a name main does not hold yet
        open(os.path.join(st["clone"], late), "w").write("late\n"); git("add", late)
        git("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "late"); git("push", "-q", "origin", "late:" + p["head"])
    if p.get("train") in ("merge", "move-merge"):
        squash(p, a[2], tip(p["head"])[0])
    if p.get("train") == "move-mergecommit":
        mergecommit(p, a[2], tip(p["head"])[0])
    if p.get("train") == "move-ff":
        fastforward(p, a[2], tip(p["head"])[0])
    if p.get("train") == "close":
        p["state"] = "CLOSED"
elif a[:2] == ["pr", "edit"]:
    base = a[a.index("--base") + 1]
    if not tip(base):  # GitHub will not base a PR on a branch that is gone
        sys.exit(f"GraphQL: Proposed base branch {base} was not found (updatePullRequest)")
    st["prs"][a[2]]["base"] = base
elif a[:2] == ["pr", "merge"]:
    p = st["prs"][a[2]]
    if p.get("blocked"):
        sys.exit("X Pull request is not mergeable: the base branch policy prohibits the merge.")
    if p.get("push_before_merge"):  # someone pushes while the merge is on its way
        git("fetch", "-q", "origin"); git("switch", "-q", "-C", "late", "origin/" + p["head"])
        open(os.path.join(st["clone"], "late.txt"), "w").write("late\n"); git("add", "late.txt")
        git("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "late"); git("push", "-q", "origin", "late:" + p["head"])
        p.pop("push_before_merge"); json.dump(st, open(state_path, "w"))
    head = tip(p["head"])[0]
    if "--match-head-commit" in a and a[a.index("--match-head-commit") + 1] != head:
        sys.exit("X Head branch was modified. Review and try the merge again.")
    if not p.get("queue") and "--rebase" in a:  # as GitHub does: replay the PR's commits onto its base, or refuse
        git("fetch", "-q", "origin"); git("switch", "-q", "-C", "replay", "origin/" + p["head"])
        github = {**os.environ, "GIT_COMMITTER_NAME": "GitHub", "GIT_COMMITTER_EMAIL": "noreply@github.com"}  # new commits, always
        if subprocess.run(["git", "rebase", "-q", "--force-rebase", "--no-rebase-merges", "origin/" + p["base"]],
                          cwd=st["clone"], env=github, capture_output=True).returncode or git("rev-list", "--merges", "origin/" + p["base"] + "..origin/" + p["head"]):
            subprocess.run(["git", "rebase", "--abort"], cwd=st["clone"], capture_output=True)
            sys.exit("GraphQL: This branch can't be rebased (mergePullRequest)")
        git("push", "-q", "origin", "replay:" + p["base"])
        p["state"], p["merged_oid"] = "MERGED", head
        if p.get("delete_on_merge"):  # a repo that deletes a branch on merge
            git("push", "-q", "origin", "--delete", p["head"])
    elif not p.get("queue"):
        squash(p, a[2], head)
else:
    sys.exit("fake gh: " + " ".join(a))
json.dump(st, open(state_path, "w"))
"""


def land_stack_test() -> None:
    """land-stack.py lands one PR per run, never merges main up itself, and stops before it could close a PR or lose a commit."""
    with tempfile.TemporaryDirectory() as tmp:
        quiet = {"GIT_CONFIG_COUNT": "2", "GIT_CONFIG_KEY_0": "maintenance.auto", "GIT_CONFIG_VALUE_0": "false",  # no auto upkeep per commit
                 "GIT_CONFIG_KEY_1": "gc.auto", "GIT_CONFIG_VALUE_1": "0"}

        def git(*c, cwd=tmp):
            r = subprocess.run(["git", *c], cwd=cwd, capture_output=True, text=True, env={**os.environ, **quiet})
            assert r.returncode == 0, f"git {' '.join(c)}: {r.stderr}"
            return r.stdout
        ident = ["-c", "user.email=t@t", "-c", "user.name=t"]
        git("init", "-q", "--bare", "-b", "main", "origin.git")
        git("config", "receive.autogc", "false", cwd=os.path.join(tmp, "origin.git"))  # a push does not start upkeep in origin
        git("clone", "-q", "origin.git", "work"); w = os.path.join(tmp, "work")
        bare = os.path.join(tmp, "origin.git")

        def commit(branch, start, name, text):
            git("fetch", "-q", "origin", cwd=w)
            git("switch", "-qC", branch, "origin/" + start, cwd=w)
            open(os.path.join(w, name), "w").write(text)
            git("add", name, cwd=w); git(*ident, "commit", "-qm", name, cwd=w); git("push", "-q", "origin", branch, cwd=w)

        def merge_up(branch):  # what the agent does, by the printed steps
            git("fetch", "-q", "origin", cwd=w); git("switch", "-qC", branch, "origin/" + branch, cwd=w)
            git(*ident, "merge", "-q", "--no-edit", "origin/main", cwd=w); git("push", "-q", "origin", branch, cwd=w)

        open(os.path.join(w, "a.txt"), "w").write("base\n"); git("add", "a.txt", cwd=w); git(*ident, "commit", "-qm", "base", cwd=w)
        git("push", "-q", "origin", "HEAD:main", cwd=w)
        git("clone", "-q", "origin.git", "gh-clone")
        os.makedirs(os.path.join(w, ".claude"), exist_ok=True)
        with open(os.path.join(w, ".claude", "loopkit.json"), "w") as f:
            json.dump({"assurance": ["tests"]}, f)
        body = lambda sha: (
            f"Risk: R1 because a test fixture\n\n## Assurance\n\n- tests\n```\n$ make tests on {sha}\n1 passed\n```\n\n## Evidence\n\n### UC1 A user does x\n\n```\n$ x\nok\n```\n\n"
            "## Signal\n\nnot-applicable: a test fixture with no runtime\n\n## Review\n\n- Simplify: none\n- Self-review, by a fresh opus context: clean\n"
            "- Security review: clean\n- Constitution: clean\n\n## Release notes\n\nNo user-visible change.\n\n## User guide\n\n"
            "not-applicable, a test fixture\n")
        head = lambda b: git("rev-parse", b, cwd=bare).strip()
        state_file = os.path.join(tmp, "state.json")
        save = lambda st: json.dump(st, open(state_file, "w"))
        load = lambda: json.load(open(state_file))
        add = lambda base, branch, f: dict(state="OPEN", base=base, head=branch, files=[f], body=body(head(branch)))
        refresh = lambda n: (lambda st: (st["prs"][n].update(body=body(head(st["prs"][n]["head"]))), save(st)))(load())
        commit("b1", "main", "one.txt", "1\n"); commit("b2", "b1", "two.txt", "2\n"); commit("b3", "b2", "three.txt", "3\n")
        save({"clone": os.path.join(tmp, "gh-clone"), "bare": bare, "repo": os.path.basename(tmp) + "/origin",
              "prs": {"1": add("main", "b1", "one.txt"), "2": add("b1", "b2", "two.txt"), "3": add("b2", "b3", "three.txt")}})
        os.makedirs(os.path.join(tmp, "bin")); gh = os.path.join(tmp, "bin", "gh")
        open(gh, "w").write(FAKE_GH); os.chmod(gh, 0o755)
        env = {**os.environ, "PATH": os.path.join(tmp, "bin") + os.pathsep + os.environ["PATH"], "FAKE_GH_STATE": state_file,
               **quiet, "LAND_STACK_WAIT": "1", "LAND_STACK_POLL": "5",  # a train that has not merged by the first look ends the run: no case waits an hour
               "GIT_AUTHOR_NAME": "t","GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
        land = lambda *a: subprocess.run([sys.executable, os.path.join(HERE, "land-stack.py"), *a], cwd=w, env=env, capture_output=True, text=True)
        go = lambda *a: land(*a, "--run", "--allow-no-checks")
        gone = lambda b: not git("branch", "--list", b, cwd=bare).strip()

        planned = land("1", "2", "3")
        assert "merge main up into #2's branch" in planned.stdout and "plan only" in planned.stdout, planned.stdout
        assert load()["prs"]["1"]["state"] == "OPEN", "a plan changed something"
        unchecked = land("1", "2", "3", "--run")
        assert unchecked.returncode and "no checks registered yet" in unchecked.stderr, unchecked.stderr
        one = go("1", "2", "3")
        assert one.returncode == 0 and "merge main up into #2's branch" in one.stdout, one.stdout + one.stderr
        st = load()
        assert st["prs"]["1"]["state"] == "MERGED" and st["prs"]["2"]["base"] == "main" and gone("b1"), st
        early = go("1", "2", "3")  # the agent has not merged main up yet
        assert early.returncode and "does not hold main" in early.stderr, early.stderr
        merge_up("b2"); refresh("2")
        two = go("1", "2", "3")  # b3 lacks only b2's merge-up commit: that is not a lost commit
        assert two.returncode == 0 and "merge main up into #3's branch" in two.stdout, two.stdout + two.stderr
        merge_up("b3"); refresh("3")
        three = go("1", "2", "3")
        assert three.returncode == 0 and "stack landed" in three.stdout, three.stdout + three.stderr
        assert set(git("ls-tree", "--name-only", "main", cwd=bare).split()) == {"a.txt", "one.txt", "two.txt", "three.txt"}
        assert gone("b2") and gone("b3") and "every PR in the stack is merged" in go("1", "2", "3").stdout
        os.rename(bare, bare + ".away")  # origin unreachable: a failed read is not "no branch"
        unreadable = go("1", "2", "3")
        os.rename(bare + ".away", bare)
        assert unreadable.returncode and "every PR" not in unreadable.stdout and "already gone" not in unreadable.stdout, unreadable.stdout

        # Guards: each stop leaves everything as it was.
        commit("b5", "main", "five.txt", "5\n"); commit("b6", "b5", "six.txt", "6\n"); commit("b7", "b6", "seven.txt", "7\n")
        st = load(); st["prs"].update({"5": add("main", "b5", "five.txt"), "6": add("b5", "b6", "six.txt"),
                                       "7": add("b6", "b7", "seven.txt")}); save(st)
        skip = go("5", "7")
        assert skip.returncode and "#6 also targets b5" in skip.stderr, skip.stderr
        st = load(); st["prs"]["5"]["checks"] = [  # failed on the push, passed on the body edit after it: past the checks
            {"name": "check-pr", "status": "COMPLETED", "conclusion": "FAILURE", "startedAt": "2026-01-01T10:00:00Z"},
            {"name": "check-pr", "status": "COMPLETED", "conclusion": "SUCCESS", "startedAt": "2026-01-01T10:05:00Z"}]; save(st)
        rerun = land("5", "7", "--run")
        assert rerun.returncode and "#6 also targets b5" in rerun.stderr, rerun.stderr
        st = load(); st["prs"]["5"].pop("checks"); save(st)
        for key, value, words, flags in (("fork", True, "comes from a fork", ()), ("queue", True, "is not merged", ()),
                                         ("blocked", True, "base branch policy prohibits", ()),
                                         ("checks", [{"name": "ci", "status": "IN_PROGRESS"}], "checks still running", ("--run",)),
                                         ("checks", [{"context": "ci", "state": "FAILURE"}], "failed checks", ("--run",)),
                                         ("checks", [{"name": "ci", "status": "COMPLETED", "conclusion": "STALE"}], "failed checks", ("--run",)),
                                         ("checks", [{"name": "ci", "status": "COMPLETED", "conclusion": "SUCCESS", "startedAt": "2026-01-01T10:00:00Z"},
                                                     {"name": "ci", "status": "COMPLETED", "conclusion": "FAILURE", "startedAt": "2026-01-01T10:05:00Z"}],
                                          "failed checks", ("--run",)),
                                         ("checks", [{"name": "ci", "status": "COMPLETED", "conclusion": "SUCCESS", "startedAt": "2026-01-01T10:00:00Z"},
                                                     {"name": "ci", "status": "QUEUED"}], "checks still running", ("--run",))):
            st = load(); st["prs"]["5"][key] = value; save(st)
            stop = land("5", "6", *(flags or ("--run", "--allow-no-checks")))
            assert stop.returncode and words in stop.stderr, (key, stop.stderr)
            st = load()
            assert st["prs"]["5"]["state"] == "OPEN" and st["prs"]["6"]["base"] == "b5" and not gone("b5"), (key, "a stop changed something")
            st["prs"]["5"].pop(key); save(st)
        # A run on a body edit replaces the failed run on the push before it: the newest run of each check decides.
        spec = importlib.util.spec_from_file_location("land_stack", os.path.join(HERE, "land-stack.py"))
        ls = importlib.util.module_from_spec(spec); spec.loader.exec_module(ls)  # pyright: ignore[reportArgumentType]  # the file exists, so the spec does
        runs = [{"workflowName": "check-pr", "name": "check-pr", "conclusion": "FAILURE", "startedAt": "2026-01-01T10:00:00Z"},
                {"workflowName": "check-pr", "name": "check-pr", "conclusion": "SUCCESS", "startedAt": "2026-01-01T10:05:00Z"},
                {"workflowName": "ci", "name": "check-pr", "conclusion": "FAILURE", "startedAt": "2026-01-01T09:00:00Z"}]
        assert [c["conclusion"] for c in ls.latest(runs)] == ["SUCCESS", "FAILURE"], ls.latest(runs)  # another workflow's job of that name still counts
        assert [c["conclusion"] for c in ls.latest(runs[:2][::-1])] == ["SUCCESS"]
        st = load(); st["prs"]["5"]["push_before_merge"] = True; save(st)
        raced = go("5", "6")
        assert raced.returncode and "Head branch was modified" in raced.stderr and load()["prs"]["5"]["state"] == "OPEN", raced.stderr
        refresh("5")
        st = load(); st["repo"] = "someone/else"; save(st)
        git("remote", "set-url", "origin", "https://user:" + "ghp_" + "t" * 36 + "@example.invalid/x.git", cwd=w)
        tokened = go("5", "6")
        git("remote", "set-url", "origin", bare, cwd=w)
        assert tokened.returncode and "ghp_" not in tokened.stderr and "user:" not in tokened.stderr, tokened.stderr
        other = go("5", "6")
        assert other.returncode and "gh talks to someone/else" in other.stderr, other.stderr
        st = load(); st["repo"] = os.path.basename(tmp) + "/origin"; save(st)
        # A queue merges #5 later; the next run finishes its landing (retarget, delete) and says what comes next.
        # An open PR from a fork whose branch is also called b5 is not ours and does not block the delete.
        st = load(); st["prs"]["99"] = dict(state="OPEN", base="main", head="b5", files=["x"], body="", fork=True); save(st)
        subprocess.run([gh, "pr", "merge", "5", "--squash"], env=env, check=True)
        assert "then stop" in land("5", "6", "7").stdout, "the plan should stop after finishing"
        resumed = go("5", "6", "7")
        assert resumed.returncode == 0 and "b5 deleted" in resumed.stdout and "merge main up into #6's branch" in resumed.stdout, resumed.stdout + resumed.stderr
        assert load()["prs"]["6"]["base"] == "main" and gone("b5")
        # --method rebase: a merge-up would leave a merge commit GitHub cannot rebase, so it prints one rebase line per
        # branch; running exactly what it prints lands the stack with no merge commit on main and no commit lost.
        def printed(out):  # the printed block, one command as the agent pastes it
            return " ".join(line.strip() for line in out.splitlines() if line.startswith("  git "))
        def run_printed(out, ok=True):
            r = subprocess.run(printed(out), shell=True, cwd=w, env=env, capture_output=True, text=True)
            assert (r.returncode == 0) == ok, (printed(out), r.stderr)
            return r
        holds = lambda lower, upper: not subprocess.run(["git", "merge-base", "--is-ancestor", lower, upper], cwd=bare).returncode
        has = lambda branch, f: f in git("ls-tree", "--name-only", branch, cwd=bare).split()
        commit("b50", "main", "f50.txt", "50\n"); commit("b51", "b50", "f51.txt", "51\n"); commit("b52", "b51", "f52.txt", "52\n")
        commit("b51", "b51", "fix51.txt", "a fix made below, never merged up\n")
        st = load(); st["prs"].update({"50": add("main", "b50", "f50.txt"), "51": add("b50", "b51", "f51.txt"),
                                       "52": add("b51", "b52", "f52.txt")}); save(st)
        rebase = lambda *a: go("50", "51", "52", "--method", "rebase", *a)
        first = rebase()
        assert first.returncode == 0 and "#50 landed (rebase)" in first.stdout and "--force-with-lease=refs/heads/b51:" in first.stdout \
            and "--force-with-lease=refs/heads/b52:" in first.stdout and "--update-refs" not in first.stdout, first.stdout + first.stderr
        git("fetch", "-q", "origin", cwd=w); git("switch", "-qC", "b51", "origin/b51", cwd=w); git(*ident, "commit", "-q", "--allow-empty", "-m", "local, unpushed", cwd=w)
        local = git("rev-parse", "b51", cwd=w).strip()
        commit("main", "main", "f50.txt", "50, edited on main since\n")  # a plain rebase would replay f50 into this
        early = rebase()  # the lines not run: the stop carries them again, with the heads, never a merge-up
        assert early.returncode and printed(early.stderr) == printed(first.stdout) and "merge" not in early.stderr, early.stderr
        run_printed(early.stderr); refresh("51"); refresh("52")
        assert git("rev-parse", "b51", cwd=w).strip() == local, "a printed step moved a local branch"
        assert holds("main", "b51") and holds("b51", "b52") and has("b52", "fix51.txt"), "the fix made below is lost"
        second = rebase()
        assert second.returncode == 0 and "--force-with-lease=refs/heads/b52:" in second.stdout, second.stdout + second.stderr
        late = head("b52"); commit("b52", "b52", "late52.txt", "a teammate's push\n")  # after the lines were printed
        teammate = run_printed(second.stdout, ok=False)
        assert "stale info" in teammate.stderr and has("b52", "late52.txt"), teammate.stderr
        git("push", "-q", "-f", "origin", f"{late}:refs/heads/b52", cwd=w)
        run_printed(second.stdout); refresh("52")
        third = rebase()
        assert third.returncode == 0 and "stack landed" in third.stdout, third.stdout + third.stderr
        assert not git("rev-list", "--merges", "main", cwd=bare).strip()
        assert all(has("main", f) for f in ("f50.txt", "f51.txt", "fix51.txt", "f52.txt"))
        # Merged earlier by hand: #61 into b60 and then #60 onto main, and #63 into b62. Each open branch replays from its
        # own base: b62 onto main (through two merged branches), b64 onto the rebuilt b62.
        for n, base in (("60", "main"), ("61", "b60"), ("62", "b61"), ("63", "b62"), ("64", "b63")):
            commit(f"b{n}", base, f"f{n}.txt", n + "\n")
            st = load(); st["prs"][n] = add(base, f"b{n}", f"f{n}.txt"); save(st)
        for n in ("61", "60", "63"):
            subprocess.run([gh, "pr", "merge", n, "--rebase"], env=env, check=True)
        later = go("60", "61", "62", "63", "64", "--method", "rebase")
        assert later.returncode == 0 and "b60 deleted" in later.stdout and "b63 deleted" in later.stdout, later.stdout + later.stderr
        b62, b64 = head("b62"), head("b64"); commit("b62", "b62", "t62.txt", "a teammate's push\n")
        run_printed(later.stdout, ok=False)  # b62's lease refuses, and the block stops there: b64 is not touched
        assert head("b64") == b64, "a line ran after the one that failed"
        git("push", "-q", "-f", "origin", f"{b62}:refs/heads/b62", cwd=w)
        run_printed(later.stdout); refresh("62"); refresh("64")
        assert holds("main", "b62") and holds("b62", "b64") and has("b64", "f63.txt") and has("b62", "f61.txt"), later.stdout
        assert git("rev-list", "--count", "main..b64", cwd=bare).strip() == "3", "b64 replays only f62, f63 and f64"
        last = go("60", "61", "62", "63", "64", "--method", "rebase")
        assert last.returncode == 0 and "#62 landed" in last.stdout, last.stdout + last.stderr
        # #81 merged into b80, which is still open and holds main: b80 needs no line; b82 replays onto b80 from #81's head.
        for n, base in (("80", "main"), ("81", "b80"), ("82", "b81")):
            commit(f"b{n}", base, f"f{n}.txt", n + "\n")
            st = load(); st["prs"][n] = add(base, f"b{n}", f"f{n}.txt"); save(st)
        subprocess.run([gh, "pr", "merge", "81", "--rebase"], env=env, check=True)
        mid = go("80", "81", "82", "--method", "rebase")
        assert mid.returncode == 0 and "refs/heads/b80:" not in mid.stdout and "--onto origin/b80" in mid.stdout, mid.stdout + mid.stderr
        run_printed(mid.stdout); refresh("82")
        assert holds("b80", "b82") and git("rev-list", "--count", "b80..b82", cwd=bare).strip() == "1", mid.stdout
        commit("b90", "main", "f90.txt", "90\n"); commit("b91", "b90", "f91.txt", "91\n"); commit("b90", "b90", "g90.txt", "fix\n")
        st = load(); st["prs"].update({"90": add("main", "b90", "f90.txt"), "91": add("b90", "b91", "f91.txt")}); save(st)
        below = go("90", "91", "--method", "rebase")
        assert below.returncode and "rebase b91 onto b90 first" in below.stderr, below.stderr
        assert {"f50.txt", "f51.txt", "f52.txt"} <= set(git("ls-tree", "--name-only", "main", cwd=bare).split())
        # A PR merged mid-stack (into its own base, by hand): the one above goes onto that base, not main.
        commit("b30", "main", "t30.txt", "30\n"); commit("b31", "b30", "t31.txt", "31\n"); commit("b32", "b31", "t32.txt", "32\n")
        st = load(); st["prs"].update({"30": add("main", "b30", "t30.txt"), "31": add("b30", "b31", "t31.txt"),
                                       "32": add("b31", "b32", "t32.txt")}); save(st)
        subprocess.run([gh, "pr", "merge", "31", "--squash"], env=env, check=True)
        middle = go("30", "31", "32")
        assert middle.returncode == 0 and "b31 deleted" in middle.stdout and "run this again to land #30" in middle.stdout, middle.stdout + middle.stderr
        st = load()
        assert st["prs"]["32"]["base"] == "b30" and st["prs"]["30"]["base"] == "main", st["prs"]
        # The repo deletes a merged branch itself, between land-stack's read of it and its own delete: that is done, not a stop.
        commit("b45", "main", "f45.txt", "45\n")
        st = load(); st["prs"]["45"] = add("main", "b45", "f45.txt"); st["delete_on_list"] = "b45"; save(st)
        auto = go("45")
        assert auto.returncode == 0 and "b45 is already gone" in auto.stdout and "stack landed" in auto.stdout, auto.stdout + auto.stderr
        commit("b47", "main", "f47.txt", "47\n")  # deleted with the merge, before land-stack reads it
        st = load(); st["prs"]["47"] = dict(add("main", "b47", "f47.txt"), delete_on_merge=True); save(st)
        gone47 = go("47", "--method", "rebase")
        assert gone47.returncode == 0 and "b47 is already gone" in gone47.stdout, gone47.stdout + gone47.stderr
        commit("b46", "main", "f46.txt", "46\n")  # a push between the read and the delete: the lease refuses, and it stops
        st = load(); st["prs"]["46"] = add("main", "b46", "f46.txt"); st["push_on_list"] = "b46"; save(st)
        racing = go("46")
        assert racing.returncode and "git push --delete b46" in racing.stderr and not gone("b46"), racing.stdout + racing.stderr
        # A branch named like the tail of another (a/b40 beside b40) is told apart.
        commit("b40", "main", "f40.txt", "40\n"); commit("a/b40", "main", "g40.txt", "g\n")
        st = load(); st["prs"]["40"] = add("main", "b40", "f40.txt"); save(st)
        subprocess.run([gh, "pr", "merge", "40", "--squash"], env=env, check=True)
        tail = go("40")
        assert tail.returncode == 0 and "b40 deleted" in tail.stdout and not gone("a/b40") and gone("b40"), tail.stdout + tail.stderr
        # A merged branch that moved, or that an open PR still uses, is never deleted.
        commit("b20", "main", "twenty.txt", "20\n")
        st = load(); st["prs"]["20"] = add("main", "b20", "twenty.txt"); save(st)
        subprocess.run([gh, "pr", "merge", "20", "--squash"], env=env, check=True)
        commit("b20", "b20", "twenty.txt", "20, later\n")
        moved = go("20")
        assert moved.returncode and "b20 moved after #20 merged" in moved.stderr and not gone("b20"), moved.stderr
        commit("b21", "main", "x.txt", "x\n"); commit("b22", "b21", "y.txt", "y\n")
        st = load(); st["prs"].update({"21": add("main", "b21", "x.txt"), "22": add("b21", "b22", "y.txt")}); save(st)
        subprocess.run([gh, "pr", "merge", "21", "--squash"], env=env, check=True)
        used = go("21")  # #22 still targets b21, and the stack given leaves it out
        assert used.returncode and "#22 still uses b21" in used.stderr and not gone("b21"), used.stderr
        # Two PRs that are not a stack; a fix below never merged up; a branch behind main.
        commit("b10", "main", "ten.txt", "10\n"); commit("b11", "main", "eleven.txt", "11\n")
        st = load(); st["prs"].update({"10": add("main", "b10", "ten.txt"), "11": add("main", "b11", "eleven.txt")}); save(st)
        apart = go("10", "11")
        assert apart.returncode and "#11 is not based on #10's branch b10" in apart.stderr, apart.stderr
        commit("b8", "main", "eight.txt", "EIGHT\n"); commit("b9", "b8", "nine.txt", "9\n"); commit("b8", "b8", "eight.txt", "EIGHT-FIXED\n")
        st = load(); st["prs"].update({"8": add("main", "b8", "eight.txt"), "9": add("b8", "b9", "nine.txt")}); save(st)
        lost = go("8", "9")
        assert lost.returncode and "#9's branch lacks 1 commit(s) of #8's" in lost.stderr and load()["prs"]["8"]["state"] == "OPEN", lost.stderr
        commit("b14", "main", "fourteen.txt", "14\n")
        st = load(); st["prs"]["14"] = add("main", "b14", "fourteen.txt"); st["prs"]["14"]["body"] = body(head("b14")).replace("## Signal", "## Other"); save(st)
        gated = go("14")  # land-stack lands nothing check-pr refuses
        assert gated.returncode and "check-pr.py fails on #14" in gated.stderr and 'no "## Signal"' in gated.stderr, gated.stderr
        assert load()["prs"]["14"]["state"] == "OPEN"
        refresh("14"); commit("main", "main", "later.txt", "x\n")
        behind = go("14")
        assert behind.returncode and "does not hold main" in behind.stderr, behind.stderr
        # merge_label: the PR gets the label, `gh pr merge` never runs, the train's merge finishes it; a removed label stops it.
        with open(os.path.join(w, ".claude", "loopkit.json"), "w") as f:
            json.dump({"assurance": ["tests"], "merge_label": "ready-to-merge"}, f)
        commit("b200", "main", "t200.txt", "200\n")
        st = load(); st["calls"] = []; st["prs"]["200"] = add("main", "b200", "t200.txt"); st["prs"]["200"]["train"] = "merge"; save(st)
        planned = land("200"); assert "label #200 `ready-to-merge`" in planned.stdout and "never `gh pr merge`" in planned.stdout, planned.stdout
        trained = go("200")
        st = load()
        assert trained.returncode == 0 and "stack landed" in trained.stdout and st["prs"]["200"]["state"] == "MERGED", trained.stdout + trained.stderr
        assert st["prs"]["200"]["labels"] == ["ready-to-merge"] and "#200 landed\n" in trained.stdout and st["calls"].count("pr edit add-label") == 1 and "pr merge" not in st["calls"] and gone("b200"), st
        assert "t200.txt" in git("ls-tree", "--name-only", "main", cwd=bare)
        commit("b201", "main", "t201.txt", "201\n")  # main moved with #200: this one holds it
        st = load(); st["prs"]["201"] = add("main", "b201", "t201.txt"); st["prs"]["201"]["train"] = "sendback"; save(st)
        sent = go("201")
        assert sent.returncode and "lost the ready-to-merge label" in sent.stderr and "rerun to label it again" in sent.stderr, sent.stderr
        st = load()
        assert st["prs"]["201"]["state"] == "OPEN" and "labels" not in st["prs"]["201"] and "pr merge" not in st["calls"] and not gone("b201"), st
        # Each stop leaves the label as it is and finishes nothing (no retarget, no branch deleted); none is a traceback.
        quick = go
        for n, mode, words in (("202", "none", "still not merged after 1s"), ("203", "close", "it is closed, not merged"),
                               ("204", "move", "head moved after its checks")):
            commit("b" + n, "main", f"t{n}.txt", n + "\n")
            st = load(); st["prs"][n] = add("main", "b" + n, f"t{n}.txt"); st["prs"][n]["train"] = mode; save(st)
            stop = quick(n)
            assert stop.returncode and words in stop.stderr and "Traceback" not in stop.stderr, (mode, stop.stderr)
            st = load()
            moved = mode == "move"  # a moved head: the label comes off, so the train cannot land what was not checked
            assert st["prs"][n]["state"] != "MERGED" and ("ready-to-merge" in st["prs"][n]["labels"]) != moved and not gone("b" + n) and "pr merge" not in st["calls"], (mode, st["prs"][n])
            assert moved == ("pr edit remove-label" in st["calls"]) and (not moved or ("removed the ready-to-merge label so the train cannot merge a head that check-pr and the goal's checks never saw" in stop.stderr
                                                                                  and "run the checks on the new head, then rerun land-stack to label it again" in stop.stderr)), (mode, stop.stderr)
        # The label is already on (any case): no `pr edit`. A push the train merged unseen stops before finishing.
        commit("b205", "main", "t205.txt", "205\n")
        st = load(); st["calls"] = []; st["prs"]["205"] = add("main", "b205", "t205.txt"); st["prs"]["205"].update(train="merge-on-list", labels=["Ready-To-Merge"]); save(st)
        already = go("205")
        assert already.returncode == 0 and load()["calls"].count("pr edit add-label") == 0 and load()["prs"]["205"]["state"] == "MERGED", already.stdout + already.stderr
        commit("b206", "main", "t206.txt", "206\n")
        st = load(); st["prs"]["206"] = add("main", "b206", "t206.txt"); st["prs"]["206"]["train"] = "move-merge"; save(st)
        unseen = go("206")
        assert unseen.returncode and "the train merged " in unseen.stderr and ", not the checked " in unseen.stderr and not gone("b206"), unseen.stderr
        # A merge-commit or fast-forward train puts the late head on main itself: still a stop naming both shas, never a pass.
        for n, mode in (("207", "move-mergecommit"), ("208", "move-ff")):
            commit("b" + n, "main", f"t{n}.txt", n + "\n")
            st = load(); st["prs"][n] = add("main", "b" + n, f"t{n}.txt"); st["prs"][n]["train"] = mode; save(st)
            unseen = go(n)
            checked = git("rev-parse", "b" + n + "^", cwd=bare).strip()  # the pushed head's parent is the checked head
            assert unseen.returncode and f"the train merged {head('b' + n)[:9]}, not the checked {checked[:9]}" in unseen.stderr \
                and "check it by hand" in unseen.stderr and not gone("b" + n), (mode, unseen.stderr)
            # A rerun remembers what was checked: the merged PR is not finished until the owner has looked and cleared it.
            record = os.path.join(w, ".git", "land-stack", "checked-" + n)
            assert os.path.exists(record) and open(record).read().strip() == checked, (mode, "no record of the checked head")
            again = go(n)
            assert again.returncode and f"not the checked {checked[:9]}" in again.stderr and record in again.stderr and not gone("b" + n), (mode, again.stderr)
            os.remove(record)  # checked by hand
            cleared = go(n)
            assert cleared.returncode == 0 and gone("b" + n), (mode, cleared.stdout + cleared.stderr)
            assert not os.path.exists(record)


def assurance_carry_test() -> None:
    """A PR's assurance stands on an earlier commit while only Markdown or the goal's own files changed since."""
    with tempfile.TemporaryDirectory() as tmp:
        repo, bin_ = f"{tmp}/r", f"{tmp}/bin"
        os.makedirs(f"{repo}/.claude")
        os.makedirs(bin_)

        def g(*c: str) -> str:
            return subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", *c], cwd=repo, check=True,
                                  capture_output=True, text=True).stdout.strip()

        g("init", "-q")
        with open(f"{repo}/.claude/loopkit.json", "w") as f:
            f.write("{}")
        heads = []
        for name, text in (("app.py", "x = 1\n"), ("README.md", "docs\n"), ("app.py", "x = 2\n")):
            with open(f"{repo}/{name}", "w") as f:
                f.write(text)
            g("add", "-A")
            g("commit", "-qm", name)
            heads.append(g("rev-parse", "HEAD"))
        first, docs, code = heads

        def pr(head: str) -> str:
            payload = json.dumps({"body": f"## Assurance\n\nOn {first[:9]}.\n", "files": [], "headRefOid": head})
            with open(f"{bin_}/pr.json", "w") as f:
                f.write(payload)
            with open(f"{bin_}/gh", "w") as f:
                f.write(f"#!/bin/sh\ncat '{bin_}/pr.json'\n")
            os.chmod(f"{bin_}/gh", 0o755)
            env = dict(os.environ, PATH=bin_ + os.pathsep + os.environ["PATH"])
            return subprocess.run([sys.executable, os.path.join(HERE, "check-pr.py"), "7"], cwd=repo, env=env,
                                  capture_output=True, text=True).stdout

        assert "Assurance ran on" not in pr(docs), pr(docs)  # only Markdown changed since: the evidence stands
        assert "code changed since" in pr(code), pr(code)
        assert "code changed since" in pr("f" * 40)  # a head that is not fetched cannot be compared
        first = code  # the assurance now names the last code commit
        g("mv", "app.py", "docs.md")  # an exact rename: git would list only the new name
        g("commit", "-qm", "rename")
        assert "code changed since" in pr(g("rev-parse", "HEAD")), "a rename hides the code it removed"
        g("reset", "-q", "--hard", code)
        with open(f"{repo}/my notes.md", "w") as f:
            f.write("n\n")
        g("add", "-A")
        g("commit", "-qm", "notes")
        assert "Assurance ran on" not in pr(g("rev-parse", "HEAD")), "a path with a space is still one path"
        with open(f"{repo}/.claude/loopkit.json", "w") as f:
            f.write('{"not_code": ["^README\\\\.md$"]}')
        assert "code changed since" in pr(g("rev-parse", "HEAD")), "the repo's not_code is the list that counts"


def templates_test() -> None:
    """The brief a supervisor sends and the report the owner reads ask for what the owner asked for."""
    with open(f"{TEMPLATES}/brief.md") as f:
        brief = f.read()
    for needle in ("Tracking: <link> ETA:", "date +%Z", "running stack", "test-runner output", "Granted, in the owner's words",
                   "gh pr merge --squash --admin", "never to another", "--ready", "first argument",
                   "`/goal <the goal text>`", "sub-issues", "tracker.maintenance_parent"):
        assert needle in brief, needle
    with open(f"{TEMPLATES}/report.md") as f:
        report = f.read()
    order = [report.find(h) for h in ("two or three lines", "**Waiting on you.**", "**Blocked.**", "**In flight.**", "**Idle holders.**")]
    assert -1 not in order and order == sorted(order), order
    for needle in ("where it came from", "recommendation", "until you answer", "never asked twice", 'ABC-123 "', "No em-dashes"):
        assert needle in report, needle
    for name in os.listdir(TEMPLATES):
        with open(f"{TEMPLATES}/{name}") as f:
            assert "\N{EM DASH}" not in f.read(), name


LADDER_KIT = "0.14.5"
OWNER_READ = "- Owner read, by a fresh sonnet context: nothing the owner would object to\n"
LIVE_LINES = "\n## Live\n\nLive: abc1234\nSignal reading: 99.9% over 1 h\n"
GOOD = (
    "Risk: R1 because it adds one export path behind the existing report page.\n\n"
    "## Assurance\n\n```\n$ make tests\n12 passed\n$ make lint\n0 errors\n```\n\n"
    "## Evidence\n\n### UC1 An admin exports a report and gets a CSV\n\n```\n$ curl -s /export\n200 a,b\n```\n\n"
    "## Signal\n\n- Success: exports.ok above 99% for 1 h\n- Failure: exports.error above 1% in 10 min\n\n"
    "## Review\n\n- Simplify: 2 lines removed\n- Self-review, by a fresh opus context: clean\n- Security review: no input, auth or data exposure change; clean\n- Constitution: cross-checked, clean\n"
    "\n## Release notes\n\nAdmins can export any report as a CSV from the Reports page and open it in a spreadsheet.\n"
    "\n## User guide\n\n`docs/guide/reports.md`, new section \"Export a report\".\n"
)


def goal_fixture(tmp: str, **settings):
    """A throwaway adopted repo with a filled goal on kit 0.14.5: (repo, texts, check, tick), where check(**changed)
    writes the three files and returns check-goal's output, and tick(landed, evidence) ticks step 1 with its file."""
    repo = f"{tmp}/r"
    subprocess.run(["git", "init", "-q", repo], check=True)
    os.makedirs(f"{repo}/.claude/loopkit")
    with open(f"{repo}/.claude/loopkit.json", "w") as f:
        json.dump({"owner": "Sam", "runner": "make", "bypass": ["npx"], "assurance": ["tests", "lint"], **settings}, f)
    with open(f"{TEMPLATES}/goal-pr.md") as f:
        adopted = re.sub(r"\{\{PROJECT:[^}]*\}\}", "`make test`", f.read())
    with open(f"{repo}/.claude/loopkit/goal.md", "w") as f:
        f.write(adopted)
    made = run("new-goal.py", "--slug", "t", "--title", "T", "--date", "2026-01-01", "--parent", "lead", cwd=repo)
    assert made.returncode == 0, made.stderr
    base, texts = f"{repo}/docs/plans/2026-01-01-t", {}
    for kind in ("goal", "master", "progress"):
        with open(f"{base}-{kind}.md") as f:
            texts[kind] = re.sub(r"\{\{FILL:([^}]*)\}\}", fill, f.read())
    texts["master"] = re.sub(r"Kit: [\d.]+\.", f"Kit: {LADDER_KIT}.", texts["master"], count=1)

    def check(**changed: str) -> str:
        for kind, body in {**texts, **changed}.items():
            with open(f"{base}-{kind}.md", "w") as f:
                f.write(body)
        return run("check-goal.py", "t", cwd=repo).stdout

    def tick(landed: str, evidence: str = GOOD.split("\n## Release notes")[0] + OWNER_READ + LIVE_LINES, ruling: str = "", **changed: str) -> str:
        os.makedirs(f"{base}-evidence", exist_ok=True)
        with open(f"{base}-evidence/1.1.md", "w") as f:
            f.write(evidence)
        line = f"- [X] Plan 1 step 1: filled{', landed: ' + landed if landed else ''} (docs/plans/2026-01-01-t-evidence/1.1.md)"
        prog = texts["progress"].replace("- [ ] Plan 1 step 1: filled", line)
        return check(progress=prog.replace("- None yet.", ruling) if ruling else prog, **changed)

    return repo, texts, check, tick


def ladder_goal_test() -> None:
    """C1: a goal on kit 0.14.5 carries the delivery ladder; one before it may carry the old "stacked PRs" instead."""
    with tempfile.TemporaryDirectory() as tmp:
        repo, texts, check, tick = goal_fixture(tmp)
        goal = texts["goal"]
        assert check().strip().endswith("ok"), check()
        assert "ladder" in goal.lower() and "smallest unit main can hold" in goal, goal
        bare = re.sub("ladder", "path", goal, flags=re.I)
        assert "each step lands as the smallest unit main can hold" in check(goal=bare), check(goal=bare)
        stacked = re.sub("ladder", "stacked PRs", goal, flags=re.I)
        assert "each step lands as the smallest unit main can hold" in check(goal=stacked)  # 0.14.5 wants the ladder
        old = re.sub(r"Kit: [\d.]+\.", "Kit: 0.14.4.", texts["master"], count=1)
        assert "smallest unit" not in check(goal=stacked, master=old), check(goal=stacked, master=old)  # either needle
        assert "smallest unit" not in check(goal=goal, master=old)
        assert "smallest unit" in check(goal=bare, master=old)  # neither needle


def cli_test() -> None:
    """The other cases call main() in this process; these run each script as a real process: argv, exit code,
    streams, and a start from a folder below the repo's top."""
    with tempfile.TemporaryDirectory() as tmp:
        repo, texts, check, tick = goal_fixture(tmp)
        sub = f"{repo}/docs"
        # new-goal.py: argparse refuses a missing --title with 2; a made goal prints its files and exits 0
        r = run_cli("new-goal.py", "--slug", "x", cwd=repo)
        assert r.returncode == 2 and "--title" in r.stderr, (r.returncode, r.stderr)
        r = run_cli("new-goal.py", "--slug", "cli", "--title", "T", "--date", "2026-01-03", "--parent", "lead", cwd=sub)
        assert r.returncode == 0 and os.path.exists(f"{repo}/docs/plans/2026-01-03-cli-master.md"), (r.stdout, r.stderr)
        # check-goal.py: no slug is the usage and 1; a filled goal says ok and 0 even from a subfolder; an unfilled one fails with 1
        r = run_cli("check-goal.py", cwd=repo)
        assert r.returncode == 1 and r.stderr.strip(), (r.returncode, r.stderr)
        check()
        r = run_cli("check-goal.py", "t", cwd=sub)
        assert r.returncode == 0 and r.stdout.strip().endswith("ok"), (r.stdout, r.stderr)
        r = run_cli("check-goal.py", "cli", "2026-01-03", cwd=repo)
        assert r.returncode == 1 and "FAIL:" in r.stdout, (r.stdout, r.stderr)
        # check-pr.py: no argument is the usage and 1; a file with no evidence fails with 1
        r = run_cli("check-pr.py", cwd=repo)
        assert r.returncode == 1 and r.stderr.strip(), (r.returncode, r.stderr)
        with open(f"{repo}/body.md", "w") as f:
            f.write("nothing here\n")
        r = run_cli("check-pr.py", f"{repo}/body.md", cwd=repo)
        assert r.returncode == 1 and "FAIL " in r.stdout, (r.stdout, r.stderr)
        # progress.py: a bad verb is the usage and 1; a stamp from a subfolder lands in the file and exits 0
        r = run_cli("progress.py", "t", "bogus", cwd=repo)
        assert r.returncode == 1 and r.stderr.strip(), (r.returncode, r.stderr)
        r = run_cli("progress.py", "t", "2026-01-01", "log", "a cli line", cwd=sub)
        assert r.returncode == 0, (r.stdout, r.stderr)
        with open(f"{repo}/docs/plans/2026-01-01-t-progress.md") as f:
            assert "a cli line" in f.read()


def ladder_lands_test() -> None:
    """C2: each step of a master plan on kit 0.14.5 says where it lands, and a set or plan PR says why."""
    with tempfile.TemporaryDirectory() as tmp:
        repo, texts, check, tick = goal_fixture(tmp)
        m = texts["master"]
        assert "Lands: main." in m, m
        assert "has no landing" not in check()
        assert "has no landing" in check(master=m.replace("Lands: main.", ""))
        for ok in ("Lands: set shared-schema: the migration and its caller ship together.", "Lands: plan PR: one reviewer reads it whole."):
            assert "landing" not in check(master=m.replace("Lands: main.", ok)), ok
        for bad in ("Lands: set shared-schema.", "Lands: set shared-schema:", "Lands: plan PR", "Lands: plan PR:"):
            out = check(master=m.replace("Lands: main.", bad))
            assert "landing has no reason" in out and "has no landing" not in out, (bad, out)
        for bad in ("Lands: somewhere.", "Lands: set : why.", "Lands: stack: why."):
            assert "has no landing" in check(master=m.replace("Lands: main.", bad)), bad
        wrapped = m.replace("Proves UC1. Model:", "Proves UC1.\n   Lands: main.\n   Model:").replace(" Lands: main.", "", 1)
        assert "landing" not in check(master=wrapped), check(master=wrapped)  # a step may wrap
        old = re.sub(r"Kit: [\d.]+\.", "Kit: 0.14.4.", m, count=1)
        assert "landing" not in check(master=old.replace("Lands: main.", "")), "a goal before 0.14.5 is not held to it"


def ladder_landed_test() -> None:
    """C3: a ticked step names the landing it used; it never lands higher than planned, and lower only by a ruling."""
    with tempfile.TemporaryDirectory() as tmp:
        repo, texts, check, tick = goal_fixture(tmp)
        m = texts["master"]
        ruled = lambda text, landed, master: tick(landed, master=master, ruling=text)
        assert tick("main").strip().endswith("ok"), tick("main")
        assert "names no landing" in tick(""), tick("")
        for bad in ("elsewhere", "set", "stack"):
            assert "names no landing" in tick(bad), bad
        for good_ in ("main", "set shared-schema", "plan PR"):
            assert "names no landing" not in tick(good_), good_
        planned_set = m.replace("Lands: main.", "Lands: set s1: one migration.")
        up = tick("main", master=planned_set)
        assert "up the ladder" in up and "Plan 1 step 1" in up, up
        assert "up the ladder" in ruled("- Ruling: Plan 1 step 1 lands on main; it stands alone; none.", "main", planned_set)  # a ruling moves down only
        planned_plan = m.replace("Lands: main.", "Lands: plan PR: one reviewer reads it whole.")
        assert "up the ladder" in tick("set s1", master=planned_plan)
        assert "up the ladder" not in tick("set s1", master=planned_set) and "differs from the plan" not in tick("set s1", master=planned_set)
        assert "differs from the plan" not in tick("plan PR", master=planned_plan)
        down = tick("set s1")
        assert "landed on set s1 but the plan says main" in down and "Ruling:" in down, down
        assert "up the ladder" not in down
        assert "differs from the plan" not in ruled("- Ruling: Plan 1 step 1 landed in set s1; the PR conflicted; none.", "set s1", m)
        assert "differs from the plan" in ruled("- Ruling: Plan 1 step 10 landed in set s1; x; none.", "set s1", m)  # another step's
        assert "differs from the plan" in ruled("- Ruling: it landed in set s1; x; none.", "set s1", m)  # names no step
        assert "differs from the plan" in ruled("- Plan 1 step 1 landed in set s1.", "set s1", m)  # not a ruling line
        assert "differs from the plan" not in ruled("- Ruling: Plan 1 step 1 landed in plan PR; x; none.", "plan PR", m)
        old = re.sub(r"Kit: [\d.]+\.", "Kit: 0.14.4.", m, count=1)
        for landed in ("", "main", "plan PR"):
            out = tick(landed, master=old.replace("Lands: main.", "Lands: set s1: x."))
            assert "landed" not in out and "ladder" not in out, (landed, out)


def sized(tmp: str, ests: list[str], kit: str = "0.14.6", ready: tuple = (), shipped: tuple = (), twice: bool = False) -> str:
    """check-goal's output for a goal on `kit` whose plan has one step per entry of `ests` (its Estimate, "" for none).
    `ready` steps have finished evidence but are not ticked; `shipped` ones are ticked, with their Live and Signal lines.
    `twice` copies the plan as Plan 2."""
    repo, texts, check, tick = goal_fixture(tmp)
    base = f"{repo}/docs/plans/2026-01-01-t"
    step = "1. filled Proves UC1. Model: sonnet, a specified function. Budget: 1h. Risk: R1 because filled. Lands: main."
    master = re.sub(r"Kit: [\d.]+\.", f"Kit: {kit}.", texts["master"], count=1)
    assert step in master, master
    master = master.replace(step, "\n".join(
        f"{i}. filled Proves UC1. Model: sonnet, a specified function.{' Estimate: ' + e + '.' if e else ''} Lands: main."
        for i, e in enumerate(ests, 1)))
    if twice:
        plan = re.search(r"^## Plan 1:.*?(?=^## |\Z)", master, re.M | re.S).group(0)
        master = master.replace(plan, plan + plan.replace("Plan 1:", "Plan 2:"))
    plain = GOOD.split("\n## Release notes")[0] + OWNER_READ
    os.makedirs(f"{base}-evidence", exist_ok=True)
    rows = []
    for i in range(1, len(ests) + 1):
        path = f"docs/plans/2026-01-01-t-evidence/1.{i}.md"
        if i in ready or i in shipped:
            with open(f"{repo}/{path}", "w") as f:
                f.write(plain + (LIVE_LINES if i in shipped else ""))
        rows.append(f"- [X] Plan 1 step {i}: filled, landed: main ({path})" if i in shipped else f"- [ ] Plan 1 step {i}: filled")
    return check(master=master, progress=texts["progress"].replace("- [ ] Plan 1 step 1: filled", "\n".join(rows)))


def lands_1a_test() -> None:
    """F8: from the 1a kit, a step numbered `1a.` needs its Lands line like a plain step; a goal on an older kit prints what it did."""
    cpr = importlib.import_module("check-pr")
    gated = ".".join(map(str, cpr.LANDS_1A))
    with tempfile.TemporaryDirectory() as tmp:
        repo, texts, check, tick = goal_fixture(tmp)
        m = texts["master"]
        kit = lambda v, lands: re.sub(r"Kit: [\d.]+\.", f"Kit: {v}.", m.replace(" Lands: main.", f" Lands: main.\n1a. split Model: sonnet. Estimate: 1h.{lands}", 1), count=1)
        got = check(master=kit(gated, ""))
        assert re.search(r'"Plan 1:[^"]*" step 1a has no landing \("Lands: main", ', got), got
        assert "has no landing" not in check(master=kit(gated, " Lands: main."))
        assert "step 1a has no landing" not in check(master=kit(".".join(map(str, cpr.CLOSE)), ""))  # the kit before it
        assert check(master=kit("0.14.22", "")) == check(master=kit("0.14.22", " Lands: main.")), "an older kit's output is unchanged"


def risk_test() -> None:
    """From the risk kit, each open step carries `Risk: R0|R1|R2 because <reason>`; a ticked step and an older kit are not held to it."""
    cpr = importlib.import_module("check-pr")
    gated = ".".join(map(str, cpr.RISK_STEPS))
    older = "0.14.28"
    assert tuple(map(int, older.split("."))) < cpr.RISK_STEPS, "the older-kit fixture must sit below the gate"
    with tempfile.TemporaryDirectory() as tmp:
        repo, texts, check, tick = goal_fixture(tmp)
        m = texts["master"]
        step = "Budget: 1h. Risk: R1 because filled. Lands: main."
        assert step in m, m
        kit = lambda v, risk: re.sub(r"Kit: [\d.]+\.", f"Kit: {v}.", m.replace(step, f"Budget: 1h.{risk} Lands: main.", 1), count=1)
        assert '"Plan 1:' in check(master=kit(gated, "")) and "step 1 has no risk" in check(master=kit(gated, ""))
        assert 'has risk level "R3"' in check(master=kit(gated, " Risk: R3 because x."))
        assert "step 1 has no reason for R1" in check(master=kit(gated, " Risk: R1."))
        assert "Risk" not in check(master=kit(gated, " Risk: R1 because a small change to one helper."))
        assert "Risk" not in check(master=kit(gated, " Risk: R0 because docs only."))
        assert "no reason for R1" in check(master=kit(gated, " Risk: R1 because Lands: main."))  # the next field is not a reason
        assert "no reason for R1" in check(master=kit(gated, " Risk: R1 because\n   a reason on the next line."))
        assert "Risk" not in check(master=kit(gated, " **Risk:** R1 because x."))
        assert "Risk" not in check(master=kit(gated, " Risk: `R1` because x."))
        assert "no risk" not in check(master=kit(older, "")) and check(master=kit(older, "")) == check(master=kit(older, " Risk: R3."))
        done = texts["progress"].replace("- [ ] Plan 1 step 1: filled", "- [X] Plan 1 step 1: filled, landed: main (x.md)")
        assert "step 1 has no risk" not in check(master=kit(gated, ""), progress=done), "a ticked step is not checked"


def level_actual_test() -> None:
    """progress.py: `dispatch` stamps a step's Log, and `report finish --step` ends the line with its level, target and actual."""
    prog = importlib.import_module("progress")
    with tempfile.TemporaryDirectory() as tmp:
        repo, texts, check, tick = goal_fixture(tmp)
        m, risk = texts["master"], "Risk: R1 because filled."
        assert risk in m, m
        stamp = lambda ts: f"## Log\n\n- {ts} UTC: dispatched Plan 1 step 1\n"
        note = lambda level, log, at: prog.level_note(m.replace(risk, f"Risk: {level} because x.", 1), log, "1.1", at)
        assert note("R0", stamp("2026-01-01 10:00"), "2026-01-01 10:15") == "level R0, target 15m, actual 15m"  # at the target is within it
        assert note("R0", stamp("2026-01-01 10:00"), "2026-01-01 10:16") == "level R0, target 15m, actual 16m, over target"
        assert note("R1", stamp("2026-01-01 10:00"), "2026-01-01 10:44") == "level R1, target 45m, actual 44m"
        assert note("R1", stamp("2026-01-01 10:00"), "2026-01-01 10:46") == "level R1, target 45m, actual 46m, over target"
        assert note("R2", stamp("2026-01-01 10:00"), "2026-01-01 11:59") == "level R2, target 120m, actual 119m"
        assert note("R2", stamp("2026-01-01 10:00"), "2026-01-01 12:01") == "level R2, target 120m, actual 121m, over target"
        assert note("R1", "## Log\n\n- 2026-01-01 10:00 UTC: dispatched Plan 1 step 2\n", "2026-01-01 10:10") == \
            "level R1, target 45m, actual unknown (no dispatch stamp)"  # another step's stamp is not this step's
        assert note("R1", "- 2026-01-01 10:00 UTC: dispatched Plan 1 step 12\n", "2026-01-01 10:10").endswith("(no dispatch stamp)")  # 12 is not 1
        assert note("R1", stamp("2026-01-01 10:00") + stamp("2026-01-01 10:30"), "2026-01-01 10:40").endswith("actual 10m")  # the latest dispatch
        assert prog.level_note(m.replace(risk, "", 1), "", "1.1", "2026-01-01 10:00") == "level unknown (no risk line)"
        # the CLI: dispatch then finish within target, and a finish with no dispatch stamp
        check()
        ran = lambda *a: run("progress.py", "t", "2026-01-01", *a, cwd=repo)
        assert ran("dispatch", "1.1").returncode == 0 and ran("report", "finish", "5", "--step", "1.1", "merged").returncode == 0
        text = open(f"{repo}/docs/plans/2026-01-01-t-progress.md").read()
        assert re.search(r"UTC: dispatched Plan 1 step 1\n", text), text
        assert re.search(r"UTC: finish merged: #5: merged; level R1, target 45m, actual [01]m\n", text), text
        assert ran("report", "finish", "6", "--step", "1.2", "x").returncode == 0  # step 2 has no risk line here
        assert "finish merged: #6: x; level unknown" in open(f"{repo}/docs/plans/2026-01-01-t-progress.md").read()
        pf = f"{repo}/docs/plans/2026-01-01-t-progress.md"
        before = open(pf).read()
        for args in (("--step", "1.1", "report", "finish", "5", "x"), ("report", "--step", "1.1", "finish", "5", "x"),
                     ("report", "finish", "--step", "1.1", "5", "x")):  # the flag only after `report finish <n>`: the page gate reads that shape
            got = ran(*args)
            assert got.returncode == 2 and "usage:" in got.stderr and open(pf).read() == before, (args, got.returncode, got.stderr)
        mp = f"{repo}/docs/plans/2026-01-01-t-master.md"
        shutil.move(mp, f"{mp}.away")  # a missing master plan: one error line, no traceback, nothing written
        got = ran("report", "finish", "7", "--step", "1.1", "x")
        shutil.move(f"{mp}.away", mp)
        assert got.returncode == 1 and "no master plan at" in got.stderr and "Traceback" not in got.stderr and open(pf).read() == before, got
        for args in (("dispatch", "1"), ("report", "live", "5", "--step", "1.1", "x"), ("report", "finish", "5", "--step", "x", "y")):
            assert ran(*args).returncode != 0, args


def run_record_flags_test() -> None:
    """progress.py: `dispatch` accepts optional `--runner` and `--model`, and `report finish --step` carries them after the minutes."""
    prog = importlib.import_module("progress")
    with tempfile.TemporaryDirectory() as tmp:
        repo, texts, check, _ = goal_fixture(tmp)
        m, risk = texts["master"], "Risk: R1 because filled."
        note = lambda level, log, at: prog.level_note(m.replace(risk, f"Risk: {level} because x.", 1), log, "1.1", at)
        both = "## Log\n\n- 2026-01-01 10:00 UTC: dispatched Plan 1 step 1; runner agy, model strong-model-1.0\n"
        assert note("R1", both, "2026-01-01 10:15") == "level R1, target 45m, actual 15m, runner agy, model strong-model-1.0"
        assert note("R1", both, "2026-01-01 10:46") == "level R1, target 45m, actual 46m, over target, runner agy, model strong-model-1.0"
        assert note("R1", "- 2026-01-01 10:00 UTC: dispatched Plan 1 step 1; runner agy\n", "2026-01-01 10:10") == \
            "level R1, target 45m, actual 10m, runner agy"
        assert note("R1", "- 2026-01-01 10:00 UTC: dispatched Plan 1 step 1; model fast-model-1\n", "2026-01-01 10:10") == \
            "level R1, target 45m, actual 10m, model fast-model-1"
        assert note("R1", "- 2026-01-01 10:00 UTC: dispatched Plan 1 step 1\n", "2026-01-01 10:10") == \
            "level R1, target 45m, actual 10m"  # without flags, unchanged
        assert prog.level_note(m.replace(risk, "", 1), both, "1.1", "2026-01-01 10:15") == \
            "level unknown (no risk line), runner agy, model strong-model-1.0"
        assert note("R1", "- 2026-01-01 10:00 UTC: dispatched Plan 1 step 12; runner agy, model strong-model-1.0\n", "2026-01-01 10:10") \
            .endswith("(no dispatch stamp)")
        check()
        ran = lambda *a: run("progress.py", "t", "2026-01-01", *a, cwd=repo)
        pf = f"{repo}/docs/plans/2026-01-01-t-progress.md"
        # CLI with both flags (letters, digits, ., _, -)
        assert ran("dispatch", "1.1", "--runner", "agy_1", "--model", "strong-model-1.0").returncode == 0
        assert ran("report", "finish", "5", "--step", "1.1", "merged").returncode == 0
        text = open(pf).read()
        assert re.search(r"UTC: dispatched Plan 1 step 1; runner agy_1, model strong-model-1\.0\n", text), text
        assert re.search(r"UTC: finish merged: #5: merged; level R1, target 45m, actual [01]m, runner agy_1, model strong-model-1\.0\n", text), text
        # --model before --runner still writes runner then model; single flags work too
        assert ran("dispatch", "1.2", "--model", "fast-model-1", "--runner", "claude").returncode == 0
        assert re.search(r"UTC: dispatched Plan 1 step 2; runner claude, model fast-model-1\n", open(pf).read())
        assert ran("dispatch", "1.3", "--runner", "agy").returncode == 0
        assert re.search(r"UTC: dispatched Plan 1 step 3; runner agy\n", open(pf).read())
        assert ran("dispatch", "1.5", "--model", "fast-model-1").returncode == 0
        assert re.search(r"UTC: dispatched Plan 1 step 5; model fast-model-1\n", open(pf).read())
        # without flags: exact same line as before
        assert ran("dispatch", "1.4").returncode == 0
        assert re.search(r"UTC: dispatched Plan 1 step 4\n", open(pf).read())
        # lettered step id 1.2a: flags round-trip and 1.2 never matches 1.2a or vice versa
        m_letter = m.replace(
            " Lands: main.",
            " Lands: main.\n2. second Proves UC1. Model: sonnet, a specified function. Estimate: 1h. Risk: R1 because filled. Lands: main."
            "\n2a. split Proves UC1. Model: sonnet, a specified function. Estimate: 1h. Risk: R0 because split. Lands: main.",
            1,
        )
        assert prog.level_note(m_letter, "- 2026-01-01 10:00 UTC: dispatched Plan 1 step 2; runner claude, model fast-model-1\n", "1.2a", "2026-01-01 10:10") == \
            "level R0, target 15m, actual unknown (no dispatch stamp)"
        assert prog.level_note(m_letter, "- 2026-01-01 10:00 UTC: dispatched Plan 1 step 2a; runner agy, model strong-model-1.0\n", "1.2", "2026-01-01 10:10") == \
            "level R1, target 45m, actual unknown (no dispatch stamp)"
        check(master=m_letter)
        assert ran("dispatch", "1.2a", "--runner", "agy", "--model", "strong-model-1.0").returncode == 0
        assert ran("report", "finish", "7", "--step", "1.2", "other").returncode == 0
        assert ran("report", "finish", "8", "--step", "1.2a", "merged").returncode == 0
        text = open(pf).read()
        assert re.search(r"UTC: finish merged: #7: other; level R1, target 45m, actual unknown \(no dispatch stamp\)\n", text), text
        assert re.search(r"UTC: finish merged: #8: merged; level R0, target 15m, actual [01]m, runner agy, model strong-model-1\.0\n", text), text
        check(master=m_letter)
        assert ran("dispatch", "1.2", "--runner", "claude", "--model", "fast-model-1").returncode == 0
        assert ran("report", "finish", "9", "--step", "1.2a", "other").returncode == 0
        assert re.search(r"UTC: finish merged: #9: other; level R0, target 15m, actual unknown \(no dispatch stamp\)\n", open(pf).read())
        # usage mentions the flags and token rule
        usage = ran("dispatch")
        assert usage.returncode != 0 and "--runner" in usage.stderr and "--model" in usage.stderr and "may not start with -" in usage.stderr, usage.stderr


def run_record_bad_token_test() -> None:
    """progress.py: `dispatch` refuses bad `--runner`/`--model` tokens and malformed flags with one refusal line, without touching the progress file."""
    with tempfile.TemporaryDirectory() as tmp:
        repo, _, check, _ = goal_fixture(tmp)
        check()
        ran = lambda *a: run("progress.py", "t", "2026-01-01", *a, cwd=repo)
        pf = f"{repo}/docs/plans/2026-01-01-t-progress.md"
        before = open(pf).read()
        bad_tokens = (
            ("dispatch", "1.1", "--runner", "agy 1"),
            ("dispatch", "1.1", "--model", "fast model"),
            ("dispatch", "1.1", "--runner", "agy,claude"),
            ("dispatch", "1.1", "--model", "fast/1"),
            ("dispatch", "1.1", "--model", "a;b"),
            ("dispatch", "1.1", "--runner", ""),
            ("dispatch", "1.1", "--model", "a\nb"),
            ("dispatch", "1.1", "--model", "fast-model-1\n"),
            ("dispatch", "1.1", "--runner"),
            ("dispatch", "1.1", "--model"),
            ("dispatch", "1.1", "--runner", "-h"),
            ("dispatch", "1.1", "--runner", "--model", "strong-model-1.0"),
            ("dispatch", "1.1", "--runner", "--help"),
            ("dispatch", "1.1", "--model", "--runner", "agy"),
        )
        for args in bad_tokens:
            got = ran(*args)
            lines = got.stderr.strip().splitlines()
            assert got.returncode != 0 and len(lines) == 1 and args[2] in lines[0] and "one token" in lines[0] and "may not start with -" in lines[0] and open(pf).read() == before, \
                (args, got.returncode, got.stderr)
        for args in (
            ("dispatch", "1.1", "--runner", "agy", "--runner", "claude"),
            ("dispatch", "1.1", "--model", "fast-model-1", "--model", "strong-model-1.0"),
            ("dispatch", "1.1", "--other", "x"),
            ("dispatch", "1.1", "extra"),
        ):
            got = ran(*args)
            lines = got.stderr.strip().splitlines()
            assert got.returncode != 0 and len(lines) == 1 and "Traceback" not in lines[0] and open(pf).read() == before, \
                (args, got.returncode, got.stderr)


def run_record_latest_dispatch_test() -> None:
    """progress.py: when a step is dispatched twice, `report finish --step` takes time, runner and model from the latest dispatch."""
    prog = importlib.import_module("progress")
    with tempfile.TemporaryDirectory() as tmp:
        repo, texts, check, _ = goal_fixture(tmp)
        m = texts["master"]
        log = (
            "## Log\n\n"
            "- 2026-01-01 10:00 UTC: dispatched Plan 1 step 1; runner agy, model strong-model-1.0\n"
            "- 2026-01-01 10:30 UTC: dispatched Plan 1 step 1; runner claude, model fast-model-1\n"
        )
        assert prog.level_note(m, log, "1.1", "2026-01-01 10:40") == "level R1, target 45m, actual 10m, runner claude, model fast-model-1"
        plain_second = (
            "## Log\n\n"
            "- 2026-01-01 10:00 UTC: dispatched Plan 1 step 1; runner agy, model strong-model-1.0\n"
            "- 2026-01-01 10:30 UTC: dispatched Plan 1 step 1\n"
        )
        assert prog.level_note(m, plain_second, "1.1", "2026-01-01 10:40") == "level R1, target 45m, actual 10m"
        # non-dispatch tails or notes after the step are ignored: earlier real dispatch time and metadata remain
        for tail in (
            " (retry)",
            "; retry note",
            "; checked, still running",
            "; switched, model changed",
            "; model fast-model-1, extra",
            "; runner -foo",
            "; model fast-model-1, runner agy",
            "; runner agy, runner claude",
        ):
            stamped_then_note = (
                "## Log\n\n"
                "- 2026-01-01 10:00 UTC: dispatched Plan 1 step 1; runner agy, model strong-model-1.0\n"
                f"- 2026-01-01 10:30 UTC: dispatched Plan 1 step 1{tail}\n"
            )
            assert prog.level_note(m, stamped_then_note, "1.1", "2026-01-01 10:40") == \
                "level R1, target 45m, actual 40m, runner agy, model strong-model-1.0", tail
            plain_then_note = (
                "## Log\n\n"
                "- 2026-01-01 10:00 UTC: dispatched Plan 1 step 1\n"
                f"- 2026-01-01 10:30 UTC: dispatched Plan 1 step 1{tail}\n"
            )
            assert prog.level_note(m, plain_then_note, "1.1", "2026-01-01 10:40") == \
                "level R1, target 45m, actual 40m", tail
            assert prog.level_note(m, f"- 2026-01-01 10:30 UTC: dispatched Plan 1 step 1{tail}\n", "1.1", "2026-01-01 10:40") \
                .endswith("(no dispatch stamp)"), tail
        check()
        ran = lambda *a: run("progress.py", "t", "2026-01-01", *a, cwd=repo)
        pf = f"{repo}/docs/plans/2026-01-01-t-progress.md"
        assert ran("dispatch", "1.1", "--runner", "agy", "--model", "strong-model-1.0").returncode == 0
        assert ran("dispatch", "1.1", "--runner", "claude", "--model", "fast-model-1").returncode == 0
        assert ran("report", "finish", "5", "--step", "1.1", "merged").returncode == 0
        text = open(pf).read()
        assert re.search(r"UTC: finish merged: #5: merged; level R1, target 45m, actual [01]m, runner claude, model fast-model-1\n", text), text
        # a later dispatch without flags clears runner/model for a subsequent finish
        assert ran("dispatch", "1.1").returncode == 0
        assert ran("report", "finish", "6", "--step", "1.1", "again").returncode == 0
        text = open(pf).read()
        assert re.search(r"UTC: finish merged: #6: again; level R1, target 45m, actual [01]m\n", text), text


def step_model_1a_test() -> None:
    """F8: from the 1a kit, a `1a.` step with no model fails like a plain step; an older kit prints what it did."""
    cpr = importlib.import_module("check-pr")
    gated = ".".join(map(str, cpr.LANDS_1A))
    with tempfile.TemporaryDirectory() as tmp:
        repo, texts, check, tick = goal_fixture(tmp)
        m = texts["master"]
        kit = lambda v: re.sub(r"Kit: [\d.]+\.", f"Kit: {v}.", m.replace(" Lands: main.", " Lands: main.\n1a. split Estimate: 1h. Lands: main.", 1), count=1)
        assert 'names no model ("Model: haiku, sonnet, opus or one of the five gemini names in models.md"): 1a. split' in check(master=kit(gated)), check(master=kit(gated))
        assert "1a. split" not in check(master=kit("0.14.22")), "an older kit's output is unchanged"


def gemini_models_test() -> None:
    """A step's Model line accepts the five confirmed gemini names as whole tokens, and no other gemini name."""
    with tempfile.TemporaryDirectory() as tmp:
        repo, texts, check, tick = goal_fixture(tmp)
        m = texts["master"]
        said = "step names no model"
        on = lambda name: check(master=m.replace("Model: sonnet, a specified function.", f"Model: {name}, a specified function."))
        for name in ("gemini-pro-orchestrator-neon", "gemini-4-neon-high", "gemini-4-neon-xhigh", "gemini-4-hydrogen-high", "gemini-4-hydrogen-low"):
            assert said not in on(name), name
        # a full stop ends a sentence, so a name followed by `. ` or `.` at the line end is accepted
        assert said not in check(master=m.replace("Model: sonnet, a specified function.", "Model: gemini-4-neon-high. a specified function."))
        assert said not in check(master=m.replace("Model: sonnet, a specified function.", "Model: gemini-4-neon-high.\na specified function."))
        for name in ("gemini-cli", "gemini", "gemini-4-neon-low", "gemini-4-hydrogen-xhigh", "gemini-4-neon-xhigh-low", "gemini-4-neon-high/x",
                     "gemini-4-neon-high:low", "gemini-4-neon-high.5", "gemini-4-neon-higher", "gemini-pro-orchestrator-neon-x"):
            assert said in on(name), name


def step_block_1a_test() -> None:
    """F8: from the 1a kit, a plan's steps end at a line starting with `**`, so a trailing bold paragraph is not part of the last step."""
    cpr = importlib.import_module("check-pr")
    gated = ".".join(map(str, cpr.LANDS_1A))
    with tempfile.TemporaryDirectory() as tmp:
        repo, texts, check, tick = goal_fixture(tmp)
        m = texts["master"].replace(" Lands: main.", "\n**Failures.** Lands: main.", 1)
        kit = lambda v: re.sub(r"Kit: [\d.]+\.", f"Kit: {v}.", m, count=1)
        for v in (gated, "0.14.22"):
            assert "has no landing" in check(master=kit(v)), (v, check(master=kit(v)))


def estimates_test() -> None:
    """0.14.6: each step of a plan on kit 0.14.6 carries its Estimate: 1h or less is the aim, 4h the maximum."""
    with tempfile.TemporaryDirectory() as tmp:
        n = iter(range(100))
        out = lambda *a, **k: sized(f"{tmp}/{next(n)}", *a, **k)
        for fine in ("45m", "1h", "1 h"):
            got = out([fine])
            assert got.strip() == "ok", (fine, got)
        for warned, shown in (("1.5h", "1h 30m"), ("90m", "1h 30m"), ("2h 30m", "2h 30m"), ("2h30m", "2h 30m"), ("4h", "4h")):
            got = out([warned])
            assert f'step 1 is estimated at {shown}: split it if it splits. The owner: "ideal size is 1h or less!"' in got, (warned, got)
            assert got.splitlines()[0].startswith("warn:") and got.strip().endswith("ok") and "FAIL" not in got, (warned, got)
        for over in ("4.5h", "4h 30m", "270m", "4h 1m"):
            got = out([over])
            assert re.search(r'^FAIL: "Plan 1:.*" step 1 is estimated at 4h \d+m, over the 4h maximum: split it into pieces of 1h or less where '
                             r'it splits\. The owner: "if we cannot deliver something in 4h it is too big!"$', got, re.M), (over, got)
            assert "warn:" not in got, (over, got)
        got = out([""])
        assert 'step 1 has no estimate: add "Estimate: 1h" (aim for 1h or less, at most 4h).' in got and "FAIL" in got, got
        got = out(["1h", "", "5h"])
        assert "step 2 has no estimate" in got and "step 1 has no estimate" not in got and "step 3 is estimated at 5h, over" in got, got


def plan_total_test() -> None:
    """0.14.6: a plan (a task) totals at most 16h; the master plan as a whole (the epic) has no cap."""
    with tempfile.TemporaryDirectory() as tmp:
        n = iter(range(100))
        out = lambda *a, **k: sized(f"{tmp}/{next(n)}", *a, **k)
        got = out(["4h", "4h", "4h", "4h"])
        assert "totals" not in got, got  # 16h is the limit, not over it
        got = out(["4h", "4h", "4h", "4h", "1h"])
        assert re.search(r'^FAIL: "Plan 1:.*" totals 17h, over a task\'s 2 days of build \(16h\): split it into more plans \(tasks\) before it starts\. '
                         r'The owner: "the item should not take more than 1-2d to build total"$', got, re.M), got
        assert "totals 16h 30m" in out(["4h", "4h", "4h", "4h", "30m"]), "minutes count"
        assert "totals" not in out(["4h", "4h", "4h", "", "1h"]), "a step with no estimate adds nothing"
        got = out(["4h", "4h", "2h"], twice=True)
        assert "totals" not in got, got  # two plans of 10h: the epic has no cap
        assert "totals 10h" not in out(["4h", "4h", "2h"]) and "totals 20h" in out(["4h"] * 5), "a plan over 16h on its own"


def shipping_test() -> None:
    """0.14.6: a finished, unshipped step is named first and must ship before any new piece; two never wait together."""
    with tempfile.TemporaryDirectory() as tmp:
        n = iter(range(100))
        out = lambda *a, **k: sized(f"{tmp}/{next(n)}", *a, **k)
        say = '. The owner: "always keep shipping!"'
        got = out(["1h", "1h", "1h"], ready=(2,), shipped=(1,))
        assert got.splitlines()[0] == ("next: ship Plan 1 step 2: its evidence is in; merge it, read it live and tick it (landed:, Live:) "
                                       'before any new piece. The owner: "always keep shipping!"'), got
        assert "finished but not shipped" not in got and "FAIL" not in got, got
        warned = out(["2h", "1h", "1h"], ready=(2,), shipped=(1,))
        assert warned.splitlines()[0].startswith("next: ship Plan 1 step 2") and warned.splitlines()[1].startswith("warn:"), warned  # first, before warns
        assert "next:" not in out(["1h", "1h", "1h"], shipped=(1, 2)), "a ticked step is shipped"
        assert "next:" not in out(["1h", "1h"]), "no evidence is not finished"
        sized(f"{tmp}/p", ["1h", "1h", "1h"], ready=(2,), shipped=(1,))  # progress.py reprints the next: line after a stamp, before the fails
        stamped = run("progress.py", "t", "watch", cwd=f"{tmp}/p/r").stdout.splitlines()
        assert stamped[1].startswith("next: ship Plan 1 step 2:") and stamped[2] == "check-goal: ok", stamped
        with open(f"{tmp}/p/r/docs/plans/2026-01-01-t-evidence/1.2.md", "w") as f:
            f.write("## Assurance\n\nnothing run yet\n")  # evidence that does not pass check-pr is not a finished step
        assert "next:" not in run("check-goal.py", "t", cwd=f"{tmp}/p/r").stdout
        sized(f"{tmp}/q", ["1h", "1h", "1h"], ready=(2, 3))
        stamped = run("progress.py", "t", "watch", cwd=f"{tmp}/q/r").stdout.splitlines()
        assert stamped[1].startswith("next: ship Plan 1 step 2:") and stamped[2].startswith("FAIL: Plan 1 step 2 and Plan 1 step 3"), stamped
        got = out(["1h", "1h", "1h"], ready=(2, 3))
        assert got.splitlines()[0].startswith("next: ship Plan 1 step 2:"), got
        assert f"FAIL: Plan 1 step 2 and Plan 1 step 3 are finished but not shipped: ship each as its evidence is in, never batched{say}" in got, got
        got = out(["1h", "1h", "1h", "1h"], ready=(1, 2, 3))
        assert "Plan 1 step 1, Plan 1 step 2 and Plan 1 step 3 are finished but not shipped" in got, got
        got = out(["1h"], ready=(1,))  # nothing else left: the close
        assert got.splitlines()[0].startswith("next: ship Plan 1 step 1")
        assert f"FAIL: Plan 1 step 1 is finished but not shipped: ship each as its evidence is in, never batched{say}" in got, got
        got = out(["1h", "1h"], ready=(2,))  # step 1 is still to build, so this is no close
        assert "finished but not shipped" not in got and got.splitlines()[0].startswith("next: ship Plan 1 step 2"), got


def gate_test() -> None:
    """0.14.6: a goal on kit 0.14.5 or 0.14.4 is checked as before: no estimates, no totals, no shipping lines."""
    with tempfile.TemporaryDirectory() as tmp:
        n = iter(range(100))
        out = lambda *a, **k: sized(f"{tmp}/{next(n)}", *a, **k)
        for kit in ("0.14.5", "0.14.4"):
            plain = out(["", "", "", ""], kit=kit)  # no budgets, no finished step: warns on missing budget, never fails
            busy = out(["5h", "5h", "5h", "5h"], kit=kit, ready=(1, 2))  # 20h, two finished and unshipped
            assert "FAIL" not in plain and "FAIL" not in busy, (kit, plain, busy)
            assert "warn:" in plain and "has no time budget" in plain, (kit, plain)
            assert busy.strip() == "ok" and not re.search(r"estimate|totals|finished but not shipped|^next:|time budget", busy, re.M | re.I), (kit, busy)
        assert "no estimate" in out([""], kit="0.14.6"), "and the same goal on 0.14.6 is held to it"


def levels_test() -> None:
    """Levels 1: a master plan on the levels kit names its level and parent; a goal on an earlier kit prints what it did before."""
    cpr = importlib.import_module("check-pr")
    gated = ".".join(map(str, cpr.LEVELS))  # the fixture's Kit line comes from the gate, so a version bump changes one constant
    head = "Level: L3. Parent: lead."
    with tempfile.TemporaryDirectory() as tmp:
        repo, texts, check, tick = goal_fixture(tmp)
        assert head in texts["master"], texts["master"][:300]

        def out(header: str, kit: str = gated) -> str:
            m = re.sub(r"Kit: [\d.]+\.", f"Kit: {kit}.", texts["master"], count=1)
            return check(master=m.replace(head, header)).strip()

        assert out(head) == "ok", out(head)
        no_level = 'master plan names no level: add "Level: L3. Parent: <session>." to its header (L1 reports to the owner, its parent L0; L3 to its L2, or to the L1 in a repo with no L2).'
        for header in ("", "Level: L4. Parent: lead.", "Level: 3. Parent: lead.", "Parent: lead."):
            assert f"FAIL: {no_level}" in out(header), (header, out(header))
        no_parent = 'master plan names no parent: add "Parent: <session>." after its level (L1 reports to the owner, its parent L0; L3 to its L2, or to the L1 in a repo with no L2).'
        for header in ("Level: L3.", "Level: L2. Parent: .", "Level: L1. Parent: none.", "Level: L3. Parent: none (L0 reports to the owner)."):
            assert f"FAIL: {no_parent}" in out(header), (header, out(header))
        bad = 'master plan\'s parent "{}" is not one session name (letters, digits, ".", "_" and "-")'
        for header, token in (("Level: L3. Parent: lead session.", "lead session"), ("Level: L3. Parent: a/b.", "a/b")):
            assert bad.format(token) in out(header), (header, out(header))
        for ok in ("Level: L3. Parent: l2-api.v2_x.", "Level: L1. Parent: loopkit-orchestrator.", "Level: L2. Parent: L1."):
            assert out(ok) == "ok", (ok, out(ok))
        owner = 'an L0 reports to the owner: write "Parent: none (L0 reports to the owner)."'
        assert out("Level: L0. Parent: none (L0 reports to the owner).") == "ok"
        assert out("Level: L0. Parent: none.") == "ok"
        for header in ("Level: L0. Parent: lead.", "Level: L0.", "Level: L0. Parent: ."):
            assert f"FAIL: {owner}" in out(header), (header, out(header))
        assert "names no parent" not in out("Level: L0. Parent: none (L0 reports to the owner).")
        # Level and Parent read from one line; two Level lines fail; "none" is a whole value; only one closing period goes
        assert f"FAIL: {no_parent}" in out("Level: L3.\nParent: lead.")
        two = "the master plan's header has two Level lines: keep one."
        assert f"FAIL: {two}" in out("Level: L3. Parent: lead.\nLevel: L2. Parent: lead."), out("Level: L3. Parent: lead.\nLevel: L2. Parent: lead.")
        assert out("Level: L3. Parent: none-bot.") == "ok", out("Level: L3. Parent: none-bot.")
        assert f"FAIL: {owner}" in out("Level: L0. Parent: none-bot.")
        assert bad.format("foo.") in out("Level: L3. Parent: foo.."), out("Level: L3. Parent: foo..")
        assert bad.format("foo  ") in out("Level: L3. Parent: foo  ."), out("Level: L3. Parent: foo  .")  # no space before the closing period
        # a master plan on Kit 0.14.6 prints exactly what it printed before, with the lines good, bad or absent
        before = out(head, kit="0.14.6")
        assert before == "ok", before
        for header in ("", "Level: L3.", "Level: L4. Parent: lead session.", "Level: L0. Parent: lead."):
            assert out(header, kit="0.14.6") == before, (header, out(header, kit="0.14.6"))
        assert "names no level" in out("", kit=gated), "and the same plan on the levels kit is held to it"


def new_goal_levels_test() -> None:
    """Levels 1: new-goal.py --level and --parent fill the two header lines, and refuse what check-goal would fail."""
    with tempfile.TemporaryDirectory() as tmp:
        repo, texts, check, tick = goal_fixture(tmp)
        n = iter(range(2, 90))

        def make(*flags: str) -> tuple[subprocess.CompletedProcess, str]:
            slug = f"s{next(n)}"
            got = run("new-goal.py", "--slug", slug, "--title", "T", "--date", "2026-01-02", *flags, cwd=repo)
            path = f"{repo}/docs/plans/2026-01-02-{slug}-master.md"
            if not os.path.exists(path):
                return got, ""
            with open(path) as f:
                return got, f.read()

        got, master = make("--level", "L3", "--parent", "x")
        assert got.returncode == 0 and "Level: L3. Parent: x." in master, (got.stderr, master[:300])
        got, master = make("--parent", "x")  # L3 is the default
        assert got.returncode == 0 and "Level: L3. Parent: x." in master, (got.stderr, master[:300])
        got, master = make("--level", "L2", "--parent", "l1-lead")
        assert got.returncode == 0 and "Level: L2. Parent: l1-lead." in master, got.stderr
        got, master = make("--level", "L0")
        assert got.returncode == 0 and "Level: L0. Parent: none (L0 reports to the owner)." in master, (got.stderr, master[:300])
        got, master = make("--level", "L0", "--parent", "x")
        assert got.returncode != 0 and master == "" and "--parent" in got.stderr and "L0" in got.stderr, got
        got, master = make("--level", "L3")
        assert got.returncode != 0 and master == "" and "--parent" in got.stderr, got
        got, master = make()
        assert got.returncode != 0 and master == "" and "--parent" in got.stderr, got
        got, master = make("--level", "L4", "--parent", "x")
        assert got.returncode != 0 and master == "", got
        got, master = make("--parent", "two words")
        assert got.returncode != 0 and master == "" and "--parent" in got.stderr, got
        for parent in ("foo.", ".", "..", "none"):  # what check-goal.py would fail
            got, master = make("--parent", parent)
            assert got.returncode != 0 and master == "" and "--parent" in got.stderr, (parent, got)
    # every new-goal.py example in the docs passes --parent (or --level L0), or it fails when copied
    root = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
    docs_top = os.path.join(root, "skills") if IN_PLUGIN else os.path.dirname(HERE)  # a host's other skills are not the kit's
    docs = [os.path.join(d, f) for d, _, fs in os.walk(docs_top) for f in fs if f.endswith(".md")]
    for path in docs + [os.path.join(root, "README.md")]:
        if os.path.exists(path):
            with open(path) as f:
                for line in f.read().splitlines():
                    if "new-goal.py --slug" in line:
                        assert "--parent" in line or "--level L0" in line, (path, line)
    if os.path.exists(os.path.join(root, "CHANGELOG.md")):  # loopkit's own repo; a repo's copy of the kit has none
        with open(os.path.join(root, "CHANGELOG.md")) as f:
            levels = next(s for s in f.read().split("\n## ") if s.startswith("0.14.10\n"))
        assert "--parent <session>" in levels and "below L0" in levels, levels[:200]


def reports_test() -> None:
    """Levels 2: progress.py report writes one stamped line per report at the end of ## Reports, and refuses the rest."""
    cpr = importlib.import_module("check-pr")
    gated = ".".join(map(str, cpr.REPORTS))
    with tempfile.TemporaryDirectory() as tmp:
        repo, texts, check, tick = goal_fixture(tmp)
        check()
        prog = f"{repo}/docs/plans/2026-01-01-t-progress.md"
        read = lambda: open(prog).read()
        rep = lambda *a: run("progress.py", "t", "2026-01-01", "report", *a, cwd=repo)
        stamp = r"- (\d{4}-\d\d-\d\d \d\d:\d\d) UTC: "

        def lines() -> list[str]:
            return [m.group(0) for m in re.finditer(rf"^{stamp}.*$", read().split("## Reports", 1)[1].split("\n## ", 1)[0], re.M)]

        before = read()
        assert rep("finish", "12", "PR #12 merged at 3f2a9c1").returncode == 0
        assert rep("blocker", "the deploy is red").returncode == 0
        assert rep("decision", "7", "ship it as two PRs").returncode == 0
        assert rep("live", "12", "--none", "docs only").returncode == 0
        assert rep("signal", "12", "--none", "no signal", "a note").returncode == 0
        want = ["finish merged: #12: PR #12 merged at 3f2a9c1", "blocker: the deploy is red", "decision merged: #7: ship it as two PRs",
                "live merged: #12 none: docs only", "signal merged: #12 none: no signal: a note"]
        got = lines()
        assert [re.sub(rf"^{stamp}", "", g) for g in got] == want, got
        now = datetime.datetime.now(datetime.timezone.utc)
        for g in got:  # the stamp is the clock's
            at = datetime.datetime.strptime(re.match(stamp, g).group(1), "%Y-%m-%d %H:%M").replace(tzinfo=datetime.timezone.utc)
            assert abs((now - at).total_seconds()) < 300, g
        # no ## Reports (a goal begun before it): the section is made right after ## Owner corrections
        bare = re.sub(r"## Reports\n.*?(?=## Rulings)", "", before, flags=re.S)
        assert "## Reports" not in bare
        check(progress=bare)
        assert rep("blocker", "first").returncode == 0
        assert re.search(rf"## Owner corrections\n.*?\n\n## Reports\n\n{stamp}blocker: first\n\n## Rulings", read(), re.S), read()
        assert rep("finish", "3", "next").returncode == 0 and len(lines()) == 2 and lines()[-1].endswith("finish merged: #3: next")
        # refusals: a clear message, the file unchanged
        check(progress=before)
        for args, said in ((("nope", "x"), "unknown report kind"), (("finish", "x y"), "needs a merge number"), (("live", "12"), "needs a merge number"),
                           (("signal", "--none", "why"), "needs a merge number"), (("finish", "12", "--none", "why"), "--none"),
                           (("blocker", "--none", "why"), "--none"), (("decision", "7", "--none", "why"), "--none"),
                           (("live", "12", "--none", ""), "reason"), (("signal", "12", "--none", "   "), "reason"), (("live", "12", "--none"), "reason"),
                           (("finish", "12", "a\nb"), "one line"), (("live", "12", "--none", "a\nb"), "one line"),
                           (("finish", "abc", "text"), "digits"), (("decision", "x7", "text"), "digits"), (("finish", "#12", "text"), "digits"),
                           (("blocker", ""), "needs text"), (("decision", "  "), "needs text"), (("finish", "12", " "), "needs text"),
                           (("blocker", "7", "text"), "one text"), (("finish", "12", "a", "b"), "one text"), (("blocker",), "needs text")):
            got = rep(*args)
            assert got.returncode != 0 and said in got.stderr and read() == before, (args, got.stderr, got.stdout)
        # the stamp check: a Reports stamp over 5 minutes ahead of the clock fails a goal on the reports kit, not one on an earlier kit
        kit = lambda v: re.sub(r"Kit: [\d.]+\.", f"Kit: {v}.", texts["master"], count=1)
        ahead = lambda v: check(master=kit(v), progress=before.replace("\n## Rulings", "\n- 2999-01-01 09:00 UTC: blocker: made up\n\n## Rulings", 1))
        assert "progress file has a stamp ahead of the clock: 2999-01-01 09:00 UTC" in ahead(gated), ahead(gated)
        assert "ahead of the clock" not in ahead("0.14.6"), ahead("0.14.6")
        last = "0.14.14"  # the kit before report lines: its goal prints what it printed then
        assert ahead(last) == check(master=kit(last), progress=before), (ahead(last), check(master=kit(last), progress=before))


def plan_eta_test() -> None:
    """From the plan-ETA kit, each open plan carries "- Plan N ETA: <date> <zone>" under What is left, as the goal's ETA is read."""
    cpr = importlib.import_module("check-pr")
    gated = ".".join(map(str, cpr.PLAN_ETA))
    zone = __import__("time").strftime("%Z")
    with tempfile.TemporaryDirectory() as tmp:
        repo, texts, check, tick = goal_fixture(tmp)
        kit = lambda v: re.sub(r"Kit: [\d.]+\.", f"Kit: {v}.", texts["master"], count=1)
        new = lambda **c: check(master=kit(gated), **c)
        pp, line = texts["progress"], f"- Plan 1 ETA: 2999-01-01 09:00 {zone}"
        assert line in pp, pp  # the template's blank, filled
        bare, step = pp.replace(line + "\n", ""), "- [ ] Plan 1 step 1: filled"
        assert line not in bare and step in bare
        no_eta = ('Plan 1 is open and has no ETA: add "- Plan 1 ETA: YYYY-MM-DD HH:MM <zone>" under ## What is left, '
                  "from measured durations, in the owner's local time")
        assert no_eta in new(progress=bare), new(progress=bare)
        assert no_eta in new(progress=bare.replace(step + "\n", ""))  # no step line at all: still open
        assert "ETA" not in new(), new()
        with_line = lambda text: pp.replace(line, f"- Plan 1 ETA: {text}")
        assert "has no ETA" in new(progress=with_line("soon"))
        assert "ETA" not in new(progress=with_line(f"2999-01-01 09:00 {zone}"))
        utc = new(progress=with_line("2999-01-01 09:00 UTC"))
        assert "Plan 1's ETA is in UTC (2999-01-01 09:00 UTC): the owner reads it in their local time, labelled with its zone as date +%Z prints it on their machine" in utc, utc
        past = new(progress=with_line(f"2020-01-01 09:00 {zone}"))
        assert f"Plan 1's ETA (2020-01-01 09:00 {zone}) is before the Now line (" in past and "restate it from measured durations" in past, past
        assert "before the Now line" not in new(progress=with_line("2020-01-01 09:00 XYZ"))  # not this machine's zone: not comparable
        done = bare.replace(step, step.replace("[ ]", "[x]"))
        assert "has no ETA" not in new(progress=done), new(progress=done)  # a finished plan needs none
        assert "ETA" not in new(progress=pp.replace(step, step.replace("[ ]", "[x]")))  # and may keep one
        m = texts["master"]
        plan = re.search(r"^## Plan 1:.*?(?=^## |\Z)", m, re.M | re.S).group(0)
        two = check(master=kit(gated).replace(plan, plan + plan.replace("Plan 1:", "Plan 2:")), progress=done)
        assert "Plan 2 is open and has no ETA" in two and "Plan 1 is open" not in two, two
        also = lambda n, text: f"\n- Plan {n} ETA: {text}"  # another ETA line, right after plan 1's
        dup = "Plan 1 has 2 ETA lines under ## What is left: keep one."
        for text in (f"2999-01-01 09:00 {zone}", "2999-01-01 09:00 UTC", f"2020-01-01 09:00 {zone}"):
            twice = new(progress=pp.replace(line, line + also(1, text)))
            assert dup in twice and twice.count("ETA lines") == 1, twice  # the second line is no longer read past
        assert "ETA lines" not in new(progress=pp), new()
        dups = new(progress=pp.replace(line, line + also(1, f"2999-01-02 09:00 {zone}") + also(1, f"2999-01-03 09:00 {zone}")))
        assert "Plan 1 has 3 ETA lines under ## What is left: keep one." in dups and dups.count("ETA lines") == 1, dups
        both = check(master=kit(gated).replace(plan, plan + plan.replace("Plan 1:", "Plan 2:")),
                     progress=pp.replace(line, line + also(2, f"2999-01-01 09:00 {zone}")))
        assert "ETA" not in both, both  # two plans, one line each
        old = f"0.14.{cpr.PLAN_ETA[2] - 1}"  # the kit before: what it printed, it prints
        # The ETA may sit anywhere after the Tracking URL or a plan's "ETA:": a word before, text after the zone (a false red fixed on every kit).
        track = lambda tail: re.sub(r"^(Tracking: \S+).*$", lambda m: m.group(1) + tail, pp, count=1, flags=re.M)
        for v in (old, gated):
            run = lambda p: check(master=kit(v), progress=p)
            assert "ETA" not in run(track(f" Goal ETA: 2999-01-01 09:00 {zone}, then the review")), run(track(f" Goal ETA: 2999-01-01 09:00 {zone}, then the review"))
            assert "ETA" not in run(track(f" ETA: 2999-01-01 09:00 {zone}")), v  # the old end-of-line form
            assert "ETA is in UTC (2999-01-01 09:00 UTC)" in run(track(" Goal ETA: 2999-01-01 09:00 UTC, then the review")), v
            assert f"ETA (2020-01-01 09:00 {zone}) is before the Now line" in run(track(f" Goal ETA: 2020-01-01 09:00 {zone}, then")), v
            assert "Tracking line has no ETA" in run(track(" Goal ETA soon")), v
            assert "Tracking line has no ETA" in run(track("")), v
        two_eta = track(f" ETA: 2999-01-01 09:00 {zone}, then ETA: 2999-01-02 09:00 {zone}")
        assert "the Tracking line has 2 ETAs: keep one." in check(master=kit(gated), progress=two_eta), check(master=kit(gated), progress=two_eta)
        assert "ETAs: keep one" not in check(master=kit(old), progress=two_eta)
        assert "ETA" not in new(progress=with_line(f"2999-01-01 09:00 {zone}, after the review")), new(progress=with_line(f"2999-01-01 09:00 {zone}, after the review"))
        assert "Plan 1's ETA is in UTC (2999-01-01 09:00 UTC)" in new(progress=with_line("2999-01-01 09:00 UTC, after the review"))
        assert f"Plan 1's ETA (2020-01-01 09:00 {zone}) is before" in new(progress=with_line(f"2020-01-01 09:00 {zone}, after"))
        same = with_line(f"2999-01-01 09:00 {zone}, or ETA: 2999-01-02 09:00 {zone}")
        assert dup in new(progress=same), new(progress=same)
        assert "ETA lines" not in check(master=kit(old), progress=same)
        # Plan lines count ETAs as the Tracking line does: valid stamps, ETA as a word.
        loose = with_line(f"2999-01-01 09:00 {zone}, review ETA: tomorrow")
        assert "ETA" not in new(progress=loose), new(progress=loose)
        beta = with_line(f"2999-01-01 09:00 {zone}, BETA: 2999-01-02 09:00 {zone}")
        assert "ETA" not in new(progress=beta), new(progress=beta)
        assert dup in new(progress=pp.replace(line, line + also(1, f"2999-01-02 09:00 {zone}"))), "two valid lines still fail"
        # A Tracking line below the first section is named, on every kit; none anywhere keeps the old message.
        head = re.search(r"^Tracking: [^\n]*\n", pp, re.M).group(0)
        gone = pp.replace(head, "", 1)
        moved = gone.replace("## What is left\n", "## What is left\n" + head, 1)
        assert moved != gone
        for v in (old, gated):
            below, none = check(master=kit(v), progress=moved), check(master=kit(v), progress=gone)
            assert "the Tracking line is under ## What is left: move it above the first section" in below and "no tracking page" not in below, below
            assert "no tracking page" in none and "is under ##" not in none, none
        assert "ETA lines" not in check(master=kit(old), progress=pp.replace(line, line + also(1, "x"))), "gated"
        for text in (bare, with_line("2999-01-01 09:00 UTC"), with_line(f"2020-01-01 09:00 {zone}")):
            assert "ETA" not in check(master=kit(old), progress=text), check(master=kit(old), progress=text)


def close_test() -> None:
    """Levels 3: from the close kit, a ticked step names its merge, and each merge has a live and a signal report line."""
    cpr = importlib.import_module("check-pr")
    gated = ".".join(map(str, cpr.CLOSE))
    with tempfile.TemporaryDirectory() as tmp:
        repo, texts, check, tick = goal_fixture(tmp)
        tick("main")  # writes the step's evidence file
        kit = lambda v: re.sub(r"Kit: [\d.]+\.", f"Kit: {v}.", texts["master"], count=1)
        stamp = "- 2026-01-01 09:00 UTC: "

        def run_with(merge: str, reports: str = "", v: str = gated, extra: str = "") -> str:
            """Step 1 ticked with `merge` on its line, `reports` under ## Reports, the master on Kit v."""
            line = f"- [X] Plan 1 step 1: filled, landed: main{', ' + merge if merge else ''} (docs/plans/2026-01-01-t-evidence/1.1.md)"
            prog = texts["progress"].replace("- [ ] Plan 1 step 1: filled", line + extra)
            if reports:
                prog = prog.replace("\n## Rulings", "\n" + reports + "\n\n## Rulings", 1)
            return check(master=kit(v), progress=prog)

        both = f"{stamp}live merged: #12: v1 at 3f2a9c1\n{stamp}signal merged: #12: Success: 0 5xx over 1 h"
        passes = lambda out: not [ln for ln in out.splitlines() if "Plan 1 step 1" in ln or "merged: #" in ln]  # no close-check line (TZ may add others)
        assert passes(run_with("merged: #12", both)), run_with("merged: #12", both)
        assert passes(run_with("merged: none: landed in the set merged later"))
        none = f"{stamp}live merged: #12 none: docs only\n{stamp}signal merged: #12 none: no signal"
        assert passes(run_with("merged: #12", none)), run_with("merged: #12", none)
        at = "Plan 1 step 1"
        assert f'{at} names no merge: add "merged: #<n>" (or "merged: none: <reason>") to its line.' in run_with("", both)
        for empty in ("merged: none:", "merged: none: "):
            out = run_with(empty)
            assert f'{at} has "merged: none" with no reason: say why nothing merged.' in out, out
        want_live = f'{at} (merge #12) has no live report: run progress.py report live 12 "<where it runs>", or report live 12 --none "<why it is never live>".'
        want_sig = f'{at} (merge #12) has no signal report: run progress.py report signal 12 "<the reading>", or report signal 12 --none "<why it has no signal>".'
        live_only, sig_only = both.split("\n")[0], both.split("\n")[1]
        out = run_with("merged: #12", sig_only)
        assert want_live in out and want_sig not in out, out
        out = run_with("merged: #12", live_only)
        assert want_sig in out and want_live not in out, out
        out = run_with("merged: #12")
        assert want_live in out and want_sig in out, out
        out = run_with("merged: #12", f"{stamp}signal merged: #12: Success: ok\n{stamp}finish merged: #12: done")  # a finish line does not stand in for a live one
        assert want_live in out and want_sig not in out, out
        out = run_with("merged: #12", f"{stamp}live merged: #13: other\n{stamp}signal merged: #13: other")  # another merge's lines do not count
        assert want_live in out and want_sig in out, out
        # a report line with an empty none reason fails like progress.py's --none refusal
        for empty in ("none:", "none: "):
            out = run_with("merged: #12", f"{stamp}live merged: #12 {empty}\n{stamp}signal merged: #12: ok")
            assert 'live merged: #12 has "none" with no reason: say why.' in out, out
        # an unticked step is untouched
        assert "names no merge" not in check(master=kit(gated)), check(master=kit(gated))
        # an earlier kit prints exactly what it printed before: the same with or without the merge and report lines
        for last in ("0.14.15", "0.14.16"):  # 0.14.16 is the kit just before the close check
            assert run_with("", v=last) == run_with("merged: #12", both, v=last) == run_with("merged: #12", v=last)
            assert passes(run_with("", v=last)) and "merge" not in run_with("", v=last), run_with("", v=last)
        # every #n after "merged:" on the step line needs its live and signal lines
        two = f"{stamp}live merged: #12: a\n{stamp}signal merged: #12: 0 5xx\n"
        for sep in ("#12, #13", "#12 #13", "#12 and #13"):
            out = run_with(f"merged: {sep}", two)
            assert "(merge #13) has no live report" in out and "(merge #13) has no signal report" in out, (sep, out)
            assert "(merge #12)" not in out, (sep, out)
        both13 = two + f"{stamp}live merged: #13: b\n{stamp}signal merged: #13: 0 5xx"
        assert passes(run_with("merged: #12, #13", both13)), run_with("merged: #12, #13", both13)
        # numbers compare as integers
        assert passes(run_with("merged: #012", both)), run_with("merged: #012", both)
        zero = both.replace("#12", "#012")
        assert passes(run_with("merged: #12", zero)), run_with("merged: #12", zero)
        # a reason in parentheses is a reason; only nothing at all is empty
        assert passes(run_with("merged: none: (landed in the set merged later)"))
        # both a none and a merge on one line: the merge is checked too
        out = run_with("merged: none: split, merged: #12")
        assert want_live in out and want_sig in out, out
        assert passes(run_with("merged: none: split, merged: #12", both)), run_with("merged: none: split, merged: #12", both)


def page_test() -> None:
    """Pages 1: page.py writes a goal's page as static HTML from its master plan and progress file: the header, the own
    section, escaped text, the three marks, the Now stamp as its As-of, the default path, and a repo's own template."""
    with tempfile.TemporaryDirectory() as tmp:
        repo, texts, check, tick = goal_fixture(tmp)
        tick("main")  # step 1 ticked, landed: main
        prog = f"{repo}/docs/plans/2026-01-01-t-progress.md"
        with open(prog) as f:
            text = f.read()
        text = re.sub(r"^\*\*Now \([^)]*\):\*\* .*$", "**Now (2026-01-01 08:00 UTC):** <b>x</b> is running", text, count=1, flags=re.M)
        withreports = text.replace("\n## Rulings", "\n- 2026-01-01 09:00 UTC: finish merged: #5: shipped <u>it</u>\n\n## Rulings", 1)
        assert withreports != text
        with open(prog, "w") as f:
            f.write(withreports)
        mark = lambda html, name: re.search(rf'<[a-z]+ [^>]*\bdata-loopkit="{name}"', html) is not None
        want = f"{repo}/docs/plans/2026-01-01-t-page.html"

        got = run("page.py", "t", "2026-01-01", cwd=repo)  # the default path, printed
        assert got.returncode == 0, got.stderr
        assert os.path.realpath(got.stdout.strip()) == os.path.realpath(want) and os.path.isfile(want), (got.stdout, want)
        with open(want) as f:
            html = f.read()
        words = re.sub(r"\s+", " ", re.sub(r"<[^>]*>", " ", html))
        assert "Level L3" in words and "Parent lead" in words, words[:400]  # the master plan's header line
        assert "As of 2026-01-01 08:00 UTC" in words, words[:400]  # the Now stamp, not the clock
        assert "Plan 1 step 1" in words and "landed: main" in words, words  # a step with its tick and where it landed
        assert "shipped" in words and "finish merged: #5" in words, words  # the Reports lines
        assert "https://claude.ai/artifact/" in html  # the Tracking line's link
        # a goal's own words never become markup
        assert "&lt;b&gt;x&lt;/b&gt; is running" in html and "<b>x</b>" not in html and "<u>" not in html, html
        # the three marks are attributes of elements, and the children section reads "No children." until the roll-up
        for name in ("header", "own", "children"):
            assert mark(html, name), name
        assert "No children." in words
        assert len(html.encode()) < 200_000 and "<script" not in html
        # no date: the one goal's; --out: where it says; a goal with no ## Reports still builds, with no reports in it
        out = f"{tmp}/elsewhere.html"
        nor = re.sub(r"## Reports\n.*?(?=## Rulings)", "", withreports, flags=re.S)
        assert "## Reports" not in nor
        with open(prog, "w") as f:
            f.write(nor)
        got = run("page.py", "t", "--session", "lead", "--out", out, cwd=repo)  # --session is accepted and ignored for now
        assert got.returncode == 0 and got.stdout.strip() == out, (got.stdout, got.stderr)
        with open(out) as f:
            bare = f.read()
        assert "As of 2026-01-01 08:00 UTC" in re.sub(r"\s+", " ", re.sub(r"<[^>]*>", " ", bare)) and "shipped" not in bare and mark(bare, "own"), bare
        # the As-of is the progress file's stamp whatever the clock says
        with open(prog, "w") as f:
            f.write(nor.replace("Now (2026-01-01 08:00 UTC)", "Now (2031-05-06 07:08 UTC)"))
        assert run("page.py", "t", "2026-01-01", "--out", out, cwd=repo).returncode == 0
        with open(out) as f:
            assert "<dd>2031-05-06 07:08 UTC</dd>" in f.read()
        # a repo's own copy of the template wins over the kit's
        with open(f"{repo}/.claude/loopkit/page.html", "w") as f:
            f.write('<html><body data-loopkit="header">OWN COPY {{TITLE}} {{LEVEL}}</body></html>')
        assert run("page.py", "t", "2026-01-01", "--out", out, cwd=repo).returncode == 0
        with open(out) as f:
            assert "OWN COPY T L3" in f.read()
        # a missing goal or progress Now is refused, with nothing written
        os.remove(f"{repo}/.claude/loopkit/page.html")
        gone = f"{tmp}/gone.html"
        assert run("page.py", "nope", "--out", gone, cwd=repo).returncode != 0 and not os.path.exists(gone)
        # --out into a missing directory is one line naming the path, not a traceback
        bad = f"{tmp}/nodir/x.html"
        got = run("page.py", "t", "2026-01-01", "--out", bad, cwd=repo)
        assert got.returncode != 0 and "Traceback" not in got.stderr and bad in got.stderr and len(got.stderr.strip().splitlines()) == 1, got.stderr
        # a master with no Level or Parent shows "none"
        master = f"{repo}/docs/plans/2026-01-01-t-master.md"
        with open(master) as f:
            mtext = f.read()
        with open(master, "w") as f:
            f.write(re.sub(r"^Level:.*\n", "", mtext, flags=re.M))
        assert run("page.py", "t", "2026-01-01", "--out", out, cwd=repo).returncode == 0
        with open(out) as f:
            words = re.sub(r"\s+", " ", re.sub(r"<[^>]*>", " ", f.read()))
        assert "Level none" in words and "Parent none" in words, words[:400]
        with open(master, "w") as f:
            f.write(mtext)
        # no Tracking line: no link. A Tracking URL with a quote stays escaped inside the href
        with open(prog) as f:
            ptext = f.read()
        link = lambda url: re.sub(r"^((?:\*\*)?Tracking:(?:\*\*)? )https://\S+", lambda m: m.group(1) + url, ptext, count=1, flags=re.M)
        assert link("https://x/y") != ptext
        with open(prog, "w") as f:
            f.write(re.sub(r"^(?:\*\*)?Tracking:.*\n", "", ptext, flags=re.M))
        assert run("page.py", "t", "2026-01-01", "--out", out, cwd=repo).returncode == 0
        with open(out) as f:
            assert "href=" not in f.read()
        with open(prog, "w") as f:
            f.write(link('https://x/"onmouseover="a'))
        assert run("page.py", "t", "2026-01-01", "--out", out, cwd=repo).returncode == 0
        with open(out) as f:
            quoted = f.read()
        assert 'href="https://x/&quot;onmouseover=&quot;a"' in quoted and '"onmouseover="' not in quoted, quoted
        # a malformed Now is one clear line and exit 1, with no traceback
        with open(prog, "w") as f:
            f.write(re.sub(r"^\*\*Now \(", "**Now [", ptext, count=1, flags=re.M))
        got = run("page.py", "t", "2026-01-01", "--out", out, cwd=repo)
        assert got.returncode == 1 and "Traceback" not in got.stderr and "Now" in got.stderr and len(got.stderr.strip().splitlines()) == 1, got.stderr
        # step text is escaped like every other word of the goal
        stepped = re.sub(r"^(- \[[ xX]\] )", r"\1<b>x</b> ", ptext, count=1, flags=re.M)
        assert stepped != ptext
        with open(prog, "w") as f:
            f.write(stepped)
        assert run("page.py", "t", "2026-01-01", "--out", out, cwd=repo).returncode == 0
        with open(out) as f:
            escaped = f.read()
        assert "&lt;b&gt;x&lt;/b&gt;" in escaped and "<b>x</b>" not in escaped, escaped
        # a Tracking link is https only: http: and javascript: give no link
        for url in ("http://x", "javascript:alert(1)"):
            with open(prog, "w") as f:
                f.write(link(url))
            assert run("page.py", "t", "2026-01-01", "--out", out, cwd=repo).returncode == 0
            with open(out) as f:
                assert "href=" not in f.read(), url
        # a page that would pass 200 KB is refused: exit 1, one line, nothing written
        huge = "|" + "|".join(["a" * 300] * 700) + "|\n|x|\n"
        assert "## What is left\n" in ptext
        with open(prog, "w") as f:
            f.write(ptext.replace("## What is left\n", "## What is left\n\n" + huge, 1))
        big = f"{tmp}/big.html"
        got = run("page.py", "t", "2026-01-01", "--out", big, cwd=repo)
        assert got.returncode == 1 and "200000" in got.stderr and len(got.stderr.strip().splitlines()) == 1 and not os.path.exists(big), got.stderr

        # Pages 2: --session <name> rolls up the goals whose master plan says "Parent: <name>", one row each
        with open(prog, "w") as f:
            f.write(ptext)
        plans = f"{repo}/docs/plans"
        def kid(slug: str, parent: str, progress: str | None, date: str = "2026-01-02") -> None:
            with open(f"{plans}/{date}-{slug}-master.md", "w") as f:
                f.write(f"# {slug.title()} work: master plan\n\nLevel: L3. Parent: {parent}.\n")
            if progress is not None:
                with open(f"{plans}/{date}-{slug}-progress.md", "w") as f:
                    f.write(progress)
        def prog_of(now: str, steps: list[str], reports: list[str]) -> str:
            return f"**Now (2026-01-02 10:00 UTC):** {now}\n\n## Steps\n\n" + "\n".join(steps) + "\n\n## Reports\n\n" + "\n".join(reports) + "\n\n## Log\n"
        long = "word " * 50  # 250 characters: over 160, under the per-line 300
        kid("alpha", "boss", prog_of("<b>x</b> " + long, ["- [x] one", "- [ ] two", "- [x] three"], ["- first <i>report</i>", "- last report"]))
        kid("beta", "boss", prog_of("beta runs", ["- [ ] only"], ["- beta only"]))
        kid("gamma", "elsewhere", prog_of("gamma runs", ["- [x] g"], ["- gamma report"]))
        with open(f"{plans}/2026-01-02-alpha-page.html", "w") as f:
            f.write("x")  # alpha has a page; beta has none
        def kids(*a: str) -> str:
            got = run("page.py", "t", "2026-01-01", "--out", out, *a, cwd=repo)
            assert got.returncode == 0 and "Traceback" not in got.stderr, got.stderr
            with open(out) as f:
                return re.search(r'data-loopkit="children".*', f.read(), re.S).group(0)
        rows = kids("--session", "boss")
        assert rows.count("<tr>") == 3 and "alpha" in rows and "beta" in rows and "gamma" not in rows and "No children." not in rows, rows  # head + 2
        flat = re.sub(r"\s+", " ", re.sub(r"<[^>]*>", " ", rows))
        assert "2 of 3" in flat and "0 of 1" in flat, flat  # steps ticked of total
        assert "last report" in flat and "first" not in flat and "beta only" in flat, flat  # the last Reports line
        assert "beta runs" in flat, flat  # the row's Now text
        assert "&lt;b&gt;x&lt;/b&gt;" in rows and "<b>x" not in rows, rows  # a child's words are escaped
        assert "2026-01-02 10:00" in flat and "word" in flat and flat.count("word") < 40, flat  # its stamp; its Now cut to 160
        assert "2026-01-02-alpha-page.html" in rows and "2026-01-02-beta-page.html" not in rows, rows  # a page only if it exists
        for a in ((), ("--session", "nobody")):
            assert "No children." in kids(*a) and "alpha" not in kids(*a)
        # a child that cannot be read gets one row saying so, never a traceback
        kid("delta", "boss", None)
        kid("eps", "boss", "no now here\n")
        rows = kids("--session", "boss")
        assert rows.count("<tr>") == 5 and rows.count("could not be read") == 2 and "delta" in rows and "eps" in rows and "alpha" in rows, rows
        # a slug with several dated goals: one row, the newest date, the date in the goal cell
        kid("zeta", "multi", prog_of("old zeta", ["- [ ] a"], []), date="2026-01-02")
        kid("zeta", "multi", prog_of("new zeta", ["- [ ] a"], []), date="2026-01-09")
        kid("zeta", "multi", prog_of("mid zeta", ["- [ ] a"], []), date="2026-01-05")
        rows = kids("--session", "multi")
        assert rows.count("<tr>") == 2 and "new zeta" in rows and "old zeta" not in rows and "mid zeta" not in rows and "2026-01-09" in rows, rows
        # the parent matches whole: `lead` is not `lea`, `lead-2` or `Lead`
        kid("one", "lead", prog_of("one runs", ["- [ ] a"], []))
        for other in ("lea", "lead-2", "Lead"):
            assert "No children." in kids("--session", other), other
        assert "one runs" in kids("--session", "lead")
        # the page's own goal is never its own child
        kid("t", "self", ptext, date="2026-01-01")
        kid("sib", "self", prog_of("sib runs", ["- [ ] a"], []))
        kid("t", "self", prog_of("older t", ["- [ ] a"], []), date="2025-12-31")  # an older date of the page's own slug is not a child either
        rows = kids("--session", "self")
        assert rows.count("<tr>") == 2 and "sib" in rows and "2026-01-01" not in rows and "older t" not in rows, rows
        # the cap: 101 children give 100 rows and a last row saying how many were dropped
        for i in range(101):
            kid(f"k{i:03}", "many", prog_of("runs", ["- [ ] a"], []))
        rows = kids("--session", "many")
        assert rows.count("<tr>") == 102 and "k099" in rows and "k100" not in rows and "and 1 more" in rows, rows.count("<tr>")


def page_check_test() -> None:
    """Pages 3: check-page.py judges a goal's page: it renders (marks are attributes, JSON parses, scripts parse under node,
    comments are ignored) and it is as current as the progress file's Now; progress.py reprints its failures after a stamp."""
    with tempfile.TemporaryDirectory() as tmp:
        repo, texts, check, tick = goal_fixture(tmp)
        tick("main")
        prog, out = f"{repo}/docs/plans/2026-01-01-t-progress.md", f"{repo}/docs/plans/2026-01-01-t-page.html"

        def now(stamp: str) -> None:
            with open(prog) as f:
                text = f.read()
            with open(prog, "w") as f:
                f.write(re.sub(r"^\*\*Now \([^)]*\)", f"**Now ({stamp} UTC)", text, count=1, flags=re.M))

        def cp(*args: str, path: str = "") -> subprocess.CompletedProcess:
            env = {**os.environ, "PATH": path} if path else None
            return subprocess.run([sys.executable, os.path.join(HERE, "check-page.py"), *args], cwd=repo, capture_output=True, text=True, env=env)

        def page(extra: str = "", edit=lambda h: h) -> str:  # a built page with scripts added, written to a file; its path
            with open(out) as f:
                built = f.read()
            path = f"{tmp}/p.html"
            with open(path, "w") as f:
                f.write(edit(built).replace("</body>", extra + "</body>"))
            return path

        has_node = shutil.which("node") is not None
        now("2026-01-01 08:00")
        assert run("page.py", "t", "2026-01-01", cwd=repo).returncode == 0
        # a page built by page.py passes: the default path, the one line "ok"
        got = cp("t", "2026-01-01")
        assert got.returncode == 0 and got.stdout == "ok\n", (got.stdout, got.stderr)
        assert cp("t").stdout == "ok\n"  # no date: the one goal's
        # a broken data array (a comma removed) fails, naming the script by its number and id
        good = '<script>var a = 1;</script>\n<script type="application/json" id="data">[{"a":1},{"b":2}]</script>\n'
        assert cp("t", "--html", page(good)).stdout == "ok\n"
        got = cp("t", "--html", page(good.replace('},{', '}{')))
        assert got.returncode == 1 and got.stdout.startswith('page "t" does not render: its script 2 ("data") does not parse: Expecting'), got.stdout
        assert len(got.stdout.strip().splitlines()) == 1, got.stdout
        # an importmap is JSON too
        assert cp("t", "--html", page('<script type="importmap">{"imports": {}}</script>')).stdout == "ok\n"
        assert 'script 1 ("importmap") does not parse' in cp("t", "--html", page('<script type="importmap">{"imports" {}}</script>')).stdout
        assert cp("t", "--html", page('<script type="application/json" src="data.json"></script>')).stdout == "ok\n"  # external: nothing inline to parse
        # a commented-out broken script is not checked
        assert cp("t", "--html", page("<!-- <script>let x = ;</script>\n<script type=\"application/json\">[1 2]</script> -->")).stdout == "ok\n"
        # a classic script with a syntax error fails under node; without node it is a note on stderr and the page still passes
        broken = page("<script>let x = ;</script>")
        if has_node:
            got = cp("t", "--html", broken)
            assert got.returncode == 1 and 'its script 1 ("classic") does not parse: SyntaxError' in got.stdout, got.stdout
            assert cp("t", "--html", page("<script type=\"text/javascript\">let x = ;</script>")).returncode == 1  # a JavaScript type is classic
            assert cp("t", "--html", page("<script>let x = 1;</script>")).stdout == "ok\n"
            # a module is checked as a module
            assert cp("t", "--html", page("<script type=\"module\">export const a = 1;</script>")).stdout == "ok\n"
            got = cp("t", "--html", page("<script type=\"module\">import x from ;</script>"))
            assert got.returncode == 1 and 'script 1 ("module") does not parse' in got.stdout, got.stdout
        empty = f"{tmp}/empty-path"
        os.mkdir(empty)
        os.symlink(shutil.which("git"), f"{empty}/git")  # pyright: ignore[reportArgumentType]  # the suite needs git, so it is found  # a PATH with git and no node
        got = cp("t", "--html", broken, path=empty)
        assert got.returncode == 0 and got.stdout == "ok\n" and "script 1 not checked (no node)" in got.stderr, (got.stdout, got.stderr)
        # another type gets a note, not a failure
        got = cp("t", "--html", page('<script type="text/template">{{</script>'))
        assert got.returncode == 0 and "script 1 not checked" in got.stderr, got.stderr
        # script bodies are never touched: comment markers inside a string do not hide a syntax error
        if has_node:
            got = cp("t", "--html", page('<script>var s="<!--"; let =; var t="-->";</script>'))
            assert got.returncode == 1 and 'its script 1 ("classic") does not parse' in got.stdout, got.stdout
            assert cp("t", "--html", page("<!-- <script>let =;</script> -->")).stdout == "ok\n"
        # node runs under a cap: 50 scripts are checked (counted by a fake node on PATH), the 51st is a note
        fake = f"{tmp}/fake"
        os.mkdir(fake)
        os.symlink(shutil.which("git"), f"{fake}/git")  # pyright: ignore[reportArgumentType]  # the suite needs git, so it is found
        with open(f"{fake}/node", "w") as f:
            f.write(f'#!/bin/sh\necho x >> "{tmp}/calls"\n')
        os.chmod(f"{fake}/node", 0o755)
        got = cp("t", "--html", page("<script>var a;</script>\n" * 53), path=fake)
        with open(f"{tmp}/calls") as f:
            calls = len(f.read().split())
        assert calls == 50 and got.returncode == 0 and "scripts beyond the first 50 (or 1 MB) not checked" in got.stderr, (calls, got.stderr)
        assert got.stderr.count("beyond") == 1, got.stderr  # one note, however many scripts are past the cap
        os.remove(f"{tmp}/calls")
        got = cp("t", "--html", page("<script>var a;</script>\n" * 50), path=fake)
        assert "beyond" not in got.stderr, got.stderr
        # the size cap: a second 600 KB script is past 1 MB in all
        os.remove(f"{tmp}/calls")
        got = cp("t", "--html", page(("<script>var a;" + "/*" + "x" * 600000 + "*/</script>\n") * 2), path=fake)
        with open(f"{tmp}/calls") as f:
            assert len(f.read().split()) == 1 and "not checked" in got.stderr, got.stderr
        # a node that does not finish within NODE_TIMEOUT is a failure line, not a hang
        with open(f"{fake}/node", "w") as f:
            f.write(f"#!/bin/sh\nexec {shutil.which('sleep')} 20\n")
        sys.path.insert(0, HERE)
        spec = importlib.util.spec_from_file_location("check_page", os.path.join(HERE, "check-page.py"))
        mod = importlib.util.module_from_spec(spec)  # pyright: ignore[reportArgumentType]  # the file exists, so the spec does
        spec.loader.exec_module(mod)
        assert mod.NODE_TIMEOUT == 10
        mod.NODE_TIMEOUT = 0.5  # pyright: ignore[reportAttributeAccessIssue]  # a module loaded by path: its attributes are unknown
        was = os.environ["PATH"]
        os.environ["PATH"] = fake
        try:
            fails = mod.render("t", '<p data-loopkit="header"></p><p data-loopkit="own"></p><p data-loopkit="children"></p><script id="s">var a;</script>', [])
        finally:
            os.environ["PATH"] = was
        assert fails == ['page "t" does not render: its script 1 ("s") did not finish checking in 0.5 s.'], fails
        # the As-of search ignores comments, even one holding a ">"
        stamp = "<!-- a > b: As of 2026-01-01 08:00 UTC -->"
        got = cp("t", "2026-01-01", "--html", page(stamp, edit=lambda h: h.replace("<dt>As of</dt>", "<dt>Was</dt>")))
        assert got.returncode == 1 and 'is out of date: it has no "As of' in got.stdout, got.stdout
        # nor does one inside a script body
        got = cp("t", "2026-01-01", "--html", page('<script type="text/template">As of 2026-01-01 08:00 UTC</script>', edit=lambda h: h.replace("<dt>As of</dt>", "<dt>Was</dt>")))
        assert got.returncode == 1 and 'is out of date: it has no "As of' in got.stdout, got.stdout
        # a missing mark fails; a mark only in text, or only in a comment, is not a mark
        for mark in ("header", "own", "children"):
            want = f'page "t" does not render: it has no data-loopkit="{mark}" element.'
            gone = cp("t", "--html", page(edit=lambda h: h.replace(f'data-loopkit="{mark}"', 'class="x"')))
            assert gone.returncode == 1 and gone.stdout.strip() == want, (mark, gone.stdout)
            text = cp("t", "--html", page(f'<p>data-loopkit="{mark}"</p>', edit=lambda h: h.replace(f'data-loopkit="{mark}"', 'class="x"')))
            assert text.stdout.strip() == want, (mark, text.stdout)
            note = cp("t", "--html", page(f'<!-- <p data-loopkit="{mark}"></p> -->', edit=lambda h: h.replace(f'data-loopkit="{mark}"', 'class="x"')))
            assert note.stdout.strip() == want, (mark, note.stdout)
        # --html names a file even when it is "-": no such file fails, one that is there is read
        got = cp("t", "--html", "-")
        assert got.returncode == 1 and got.stdout.strip() == 'page "t" has no HTML at -.', got.stdout
        shutil.copy(page(), f"{repo}/-")
        assert cp("t", "--html", "-").stdout == "ok\n"
        os.remove(f"{repo}/-")
        # a missing, an empty and a blank file fail
        gone = f"{tmp}/gone.html"
        assert cp("t", "--html", gone).stdout.strip() == f'page "t" has no HTML at {gone}.'
        assert cp("t", "2026-01-01", "--html", gone).returncode == 1
        for body in ("", " \n\t\n"):
            with open(f"{tmp}/e.html", "w") as f:
                f.write(body)
            got = cp("t", "--html", f"{tmp}/e.html")
            assert got.returncode == 1 and got.stdout.strip() == 'page "t" has an empty HTML.', got.stdout
        # a page older than the progress file's Now fails, naming both stamps; a rebuilt page passes
        now("2026-01-01 09:30")
        want = 'page "t" is out of date: as of 2026-01-01 08:00, the progress file at 2026-01-01 09:30; rebuild it with page.py t.'
        got = cp("t", "2026-01-01")
        assert got.returncode == 1 and got.stdout.strip() == want, got.stdout
        assert cp("t", "--html", out).stdout.strip() == want  # --html with a slug: the same currency check
        assert cp("--html", out).stdout == "ok\n"  # --html with no slug: the render check only
        assert run("page.py", "t", "2026-01-01", cwd=repo).returncode == 0
        assert cp("t", "2026-01-01").stdout == "ok\n"
        # a page newer than the Now is fine
        now("2026-01-01 07:00")
        assert cp("t", "2026-01-01").stdout == "ok\n"
        # no slug and no --html is a usage error, and the help says the shape
        assert cp().returncode != 0 and "--html" in cp("--help").stdout
        # progress.py reprints the failure after a stamp when the goal's page is stale, and says nothing of pages when there is none
        now("2026-01-01 08:00")
        assert run("page.py", "t", "2026-01-01", cwd=repo).returncode == 0
        stamped = run("progress.py", "t", "2026-01-01", "now", "still going", cwd=repo)
        assert stamped.returncode == 0 and "is out of date: as of 2026-01-01 08:00, the progress file at " in stamped.stdout, stamped.stdout
        lines = stamped.stdout.splitlines()
        assert lines.index(next(l for l in lines if l.startswith("check-goal:"))) < lines.index(next(l for l in lines if "is out of date" in l)), lines
        os.remove(out)
        assert 'page "t"' not in run("progress.py", "t", "2026-01-01", "now", "again", cwd=repo).stdout


def person_words_test() -> None:
    """The kit's skills never name its people; a commit author that is no person (a spike's `fixture`, a bot) is not one."""
    assert person_words("Jane Doe\nfixture\ndependabot[bot]\nA. Smith\n") == {"Jane", "Doe", "Smith"}, person_words("Jane Doe\nfixture\ndependabot[bot]\nA. Smith\n")
    assert person_words("fixture\nbuilder[bot]\n") == set()
    assert person_words("Sam Lee\nSam Lee\n") == {"Sam", "Lee"}
    assert person_words("jsmith\n") == {"jsmith"}, person_words("jsmith\n")


def person_words(names: str) -> set[str]:
    """The words of the authors' names, leaving out the non-person authors `fixture` and any name ending in [bot]."""
    people = [n for n in names.splitlines() if n.strip() != "fixture" and not n.strip().endswith("[bot]")]
    return {w for w in " ".join(people).split() if w.isalpha()}


CI_SHAPE = {  # the "pr_body" setting for a repo whose CI reads evidence under one Proof heading and bold lines
    "verification": "Proof", "review": "Checks", "signal_bold": True, "docs_line": True, "ui_optout": True,
    "review_lines": {"simplify": r"simplif\w*", "an outside review": r"outside[ -]review\w*",
                     "a security review": r"security\w*", "the final pass": r"final pass\w*"},
    "own_review": r"outside[ -]review\w*", "quiet": [r"no (?:user|customer)[- ]facing change"], "notes_h3": True}
CI_BODY = (  # synthetic: neutral names only
    "Risk: R1 because it adds one export path behind the existing widget page.\n\n"
    "**Class** feature\n\n**Docs** updated, `docs/guide/widgets.md`\n\n"
    "**Signal** widget export rollout\nSuccess: widgets.export.ok above 99% for 1 h\n"
    "Failure: widgets.export.error above 1% within 15 min of the deploy\n\n"
    "**UI** not-applicable, no rendered surface: a command line tool\n\n"
    "## Release notes\n\nAdmins can export any widget list as a CSV from the Widgets page and open it in a spreadsheet.\n\n"
    "## Proof\n\n### Assurance\n\n```\n$ make tests\n12 passed\n$ make lint\n0 errors\n```\n\n"
    "### UC1 An admin exports widgets and gets a CSV\n\n```\n$ curl -s /export\n200 a,b\n```\n\n"
    "## Checks\n\n- simplify: 2 lines removed\n- outside review, by a fresh opus context: clean\n"
    "- security: no input, auth or data exposure change; clean\n- final pass: cross-checked, clean\n"
)


def pr_body_ci_shape_test() -> None:
    """The `pr_body` setting: a PR body of the CI shape (a proof heading, a Signal line, a Docs line, a checks heading)
    passes with it and fails without it; each key has a failing case; config refuses a malformed one."""
    cpr = importlib.import_module("check-pr")
    lay = {**cpr.PR_BODY, **CI_SHAPE}
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["git", "init", "-q", tmp], check=True)
        os.makedirs(f"{tmp}/.claude")

        def pr(body: str, **pb) -> str:  # the shape's setting, each key overridable; pb={"_": 0} drops the setting
            cfg = {"assurance": ["tests", "lint"], **({} if pb.get("_") == 0 else {"pr_body": {**CI_SHAPE, **pb}})}
            with open(f"{tmp}/.claude/loopkit.json", "w") as f:
                json.dump(cfg, f)
            with open(f"{tmp}/body.md", "w") as f:
                f.write(body)
            return run("check-pr.py", "body.md", cwd=tmp).stdout
        assert pr(CI_BODY).strip() == "ok", pr(CI_BODY)
        without = pr(CI_BODY, _=0)
        assert 'no "## Assurance"' in without and 'no "## Signal" section' in without and "## User guide" in without and "## Review" in without, without
        # Signal: a bold line with its Success and Failure lines
        sig = CI_BODY[CI_BODY.index("**Signal**"):CI_BODY.index("**UI**")]
        assert 'no "**Signal**" line' in pr(CI_BODY.replace(sig, ""))
        assert "Signal has no \"Failure:" in pr(CI_BODY.replace("Failure: widgets.export.error above 1% within 15 min of the deploy\n", ""))
        assert "needs a threshold and a window" in pr(CI_BODY.replace("above 99% for 1 h", "high"))
        # Docs: a line, updated with a guide, or not-applicable with a reason beside a quiet change
        docs = "**Docs** updated, `docs/guide/widgets.md`"
        assert 'no "**Docs**" line' in pr(CI_BODY.replace(docs, ""))
        assert "Docs names no guide" in pr(CI_BODY.replace(docs, "**Docs** updated"))
        assert "Docs is not-applicable, but the Release notes describe a change" in pr(CI_BODY.replace(docs, "**Docs** not-applicable, internal"))
        # Review: its heading, each required line, the model on the code review, and R2 naming opus or fable
        assert 'no "## Checks"' in pr(CI_BODY.replace("## Checks", "## Review"))
        assert 'no "## Checks"' in pr(CI_BODY.replace("## Checks", "## checks"))  # a configured heading is matched as written
        assert 'no "## Checks"' in pr(CI_BODY.replace("## Checks", "## Checks:"))
        assert "Checks has no line for the final pass" in pr(CI_BODY.replace("- final pass: cross-checked, clean\n", ""))
        assert "Checks has no line for an outside review" in pr(CI_BODY.replace("- outside review, by a fresh opus context: clean\n", ""))
        assert "the Outside review line names no model" in pr(CI_BODY.replace("by a fresh opus context", "by a fresh context"))
        assert "needs a Checks line naming opus, fable or gemini-4-neon-xhigh" in pr(CI_BODY.replace("Risk: R1", "Risk: R2").replace("opus", "sonnet"))
        assert pr(CI_BODY.replace("Risk: R1", "Risk: R2")).strip() == "ok"
        one = CI_BODY.split("## Checks")[0] + "## Checks\n\n- simplify: nothing to cut here\n"
        assert cpr.problems(one, [], {}, ["tests", "lint"], risk="R0", lay=lay) == [], cpr.problems(one, [], {}, ["tests", "lint"], risk="R0", lay=lay)
        assert any("no line for" in x for x in cpr.problems(one, [], {}, ["tests", "lint"], risk="R1", lay=lay))
        # Release notes: a "###" heading, and the quiet spellings the repo's gate takes
        assert pr(CI_BODY.replace("## Release notes", "### Release notes")).strip() == "ok"
        assert 'no "## Release notes"' in pr(CI_BODY.replace("## Release notes", "### Release notes"), notes_h3=False)
        text = "Admins can export any widget list as a CSV from the Widgets page and open it in a spreadsheet."
        for spelling in ("No customer-facing change.", "No user-facing change."):
            quiet = CI_BODY.replace(text, spelling)
            assert pr(quiet.replace(docs, "**Docs** not-applicable, internal tooling")).strip() == "ok", spelling
        # `quiet` replaces the built-in spellings, and the plural is no spelling of the singular-only gate
        for spelling in ("No user-visible change.", "No user-facing changes."):
            assert "too short" in pr(CI_BODY.replace(text, spelling)), spelling
        assert "too short" in pr(CI_BODY.replace(text, "No customer-facing change."), quiet=[])  # empty: the built-in spellings only
        # the verification heading is the configured one
        assert 'no "## Verification"' in pr(CI_BODY, verification="Verification")
        assert pr(CI_BODY.replace("## Proof", "## Verification"), verification="Verification").strip() == "ok"
        # the default shape is unchanged: its own wording
        plain = cpr.problems(GOOD.replace("by a fresh opus context", "by a fresh context").replace("Self-review,", "Self-reviewed,"), [], {}, ["tests", "lint"])
        assert any(x.startswith("the Self-review line names no model") and '("Self-review, by a fresh opus' in x for x in plain), plain
        # UI opt-out: a "**UI:** not-applicable, <why>" line excludes the changed UI files; a UI use case still owes its flow
        ui = {"ui": ["^web/"]}
        files = ["web/widgets.tsx"]
        assert cpr.problems(CI_BODY, files, ui, ["tests", "lint"], lay=lay) == []
        assert any("changes ui files" in x for x in cpr.problems(CI_BODY.replace("**UI** not-applicable", "**UI** applicable"), files, ui, ["tests", "lint"], lay=lay))
        assert any("changes ui files" in x for x in cpr.problems(CI_BODY, files, ui, ["tests", "lint"], lay={**lay, "ui_optout": False}))
        said = cpr.problems(CI_BODY, files, ui, ["tests", "lint"], {"UC1": "ui"}, lay=lay)  # a master plan's UI use case: the opt-out does not excuse it
        assert any("UC1 (ui) is not proven" in x for x in said) and any("changes ui files" in x for x in said), said
        # check-goal reads a step's evidence file in the same shape (its Evidence section is the configured one)
        step = CI_BODY.split("\n\n", 1)[1].replace(CI_BODY[CI_BODY.index("## Release notes"):CI_BODY.index("## Proof")], "")
        step += "- Owner read, by a fresh sonnet context: nothing the owner would object to\n" + LIVE_LINES
        for kw, want in ((CI_SHAPE, True), ({}, False)):
            with tempfile.TemporaryDirectory() as g:
                repo, texts, check, tick = goal_fixture(g, **({"pr_body": kw} if kw else {}))
                said = tick("main", step)
                assert (("1.1.md" not in said) == want), (kw, said)
        # config refuses a malformed pr_body
        for bad in ([], {"nope": 1}, {"signal_bold": "yes"}, {"review": ""}, {"quiet": [1]}, {"quiet": ["("]}, {"review_lines": {}},
                    {"review_lines": {"x": "("}}, {"review_lines": {"x": 1}}, {"own_review": "["}, {"verification": 3},
                    {"verification": ""}, {"own_review": ""}, {"review_lines": {"x": ""}}, {"review_lines": {"": "x"}}, {"quiet": [""]}):
            with open(f"{tmp}/.claude/loopkit.json", "w") as f:
                json.dump({"pr_body": bad}, f)
            said = run("check-pr.py", "body.md", cwd=tmp)
            assert said.returncode != 0 and "pr_body must be" in said.stderr, (bad, said.stderr)


def gemini_reviewer_test() -> None:
    """gemini-4-neon-xhigh, and no other gemini, can review (Review, Self-review, Owner read) at every risk; R2 needs an opus, a fable or it."""
    cpr = importlib.import_module("check-pr")
    lay = {**cpr.PR_BODY, **CI_SHAPE}

    def probs(body: str, **kw) -> list[str]:
        return cpr.problems(body, [], {}, ["tests", "lint"], lay=lay, **kw)
    low, high = "gemini-4-neon-low", "gemini-4-neon-xhigh"
    # R1 (R0 takes the same own-review path; its body has no Review section here): exactly gemini-4-neon-xhigh, nothing else
    for risk in ("R1", "R2"):
        assert probs(CI_BODY.replace("opus", high), risk=risk) == [], risk
        for bad in ("gemini", "gemini-cli", "gemini-4-hydrogen-xhigh", "gemini-4-neon", "gemini-4-neon-low", "gemini-4-neon-medium",
                    "gemini-4-neon-high", "gemini-4-neon-xhigh-low", "gemini-4-neon-xhigh/low", "gemini-4-neon-xhigh:low"):
            assert any("names no model" in x for x in probs(CI_BODY.replace("opus", bad), risk=risk)), (risk, bad)
    # a full stop right after the name ends the sentence and is accepted
    for risk in ("R1", "R2"):
        assert probs(CI_BODY.replace("by a fresh opus context", "by gemini-4-neon-xhigh."), risk=risk) == [], risk
    # R2: opus, fable and gemini-4-neon-xhigh pass; sonnet, other levels and any other gemini do not
    for ok in ("opus", "fable", high):
        assert probs(CI_BODY.replace("opus", ok), risk="R2") == [], ok
    for bad in ("sonnet", low, "gemini-4-neon-high", "gemini-4-neon-xhigh-x", "gemini-4-neon-xhigh/low", "gemini-4-neon-xhigh:low", "gemini-4-neon-xhigh.5", "gemini-4-hydrogen-xhigh"):
        assert any("naming opus, fable or gemini-4-neon-xhigh" in x for x in probs(CI_BODY.replace("opus", bad), risk="R2")), bad
    # a step's Owner read line accepts a gemini model; none is still refused
    step = CI_BODY.split("\n\n", 1)[1].replace(CI_BODY[CI_BODY.index("## Release notes"):CI_BODY.index("## Proof")], "")
    read = "- Owner read, by a fresh {} context: nothing the owner would object to\n" + LIVE_LINES
    assert not any("Owner read" in x for x in probs(step + read.format(high), step=True))
    assert any("Owner read line names no model" in x for x in probs(step + read.format(low), step=True))
    assert any("Owner read line names no model" in x for x in probs(step + read.format("gemini"), step=True))


def closed_test() -> None:
    """C4: check-pr --closed wants the deployed sha and the signal's reading; check-goal asks it of every ticked step."""
    importlib.import_module("check-pr")
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["git", "init", "-q", tmp], check=True)
        os.makedirs(f"{tmp}/.claude")
        with open(f"{tmp}/.claude/loopkit.json", "w") as f:
            json.dump({"assurance": ["tests", "lint"]}, f)

        def shut(extra: str, body: str = GOOD) -> str:
            with open(f"{tmp}/e.md", "w") as f:
                f.write(body + extra)
            return run("check-pr.py", f"{tmp}/e.md", "--closed", cwd=tmp).stdout
        assert shut("\nLive: abc1234\nSignal reading: 99.9% over 1 h\n").strip() == "ok"
        assert "Live:" not in shut("\nLive: abc1234\nSignal reading: 0 5xx within 15 min\n")
        with open(f"{tmp}/e.md", "w") as f:
            f.write(GOOD)
        assert run("check-pr.py", f"{tmp}/e.md", cwd=tmp).stdout.strip() == "ok"  # only a closed step needs them
        assert 'no "Live: <sha>" line' in shut("\nSignal reading: 99.9% over 1 h\n")
        assert 'no "Signal reading: <reading>" line' in shut("\nLive: abc1234\n")
        for sha in ("abc123", "abcdefg", "a" * 41, "HEAD", ""):
            assert 'no "Live: <sha>" line' in shut(f"\nLive: {sha}\nSignal reading: 99.9% over 1 h\n"), sha
        for sha in ("abc1234", "a" * 40, "0123456789abcdef0123", "ABC1234"):
            assert 'no "Live: <sha>"' not in shut(f"\nLive: {sha}\nSignal reading: 99.9% over 1 h\n"), sha
        assert "holds no number" in shut("\nLive: abc1234\nSignal reading: looked fine\n")
        assert "holds no number" not in shut("\nLive: abc1234\nSignal reading: 0 errors\n")
        na = shut("\nLive: abc1234\nSignal reading: not-applicable: a docs change, nothing deploys\n")
        assert na.splitlines() == ["note: Signal reading not-applicable: a docs change, nothing deploys", "ok"], na
        for empty in ("not-applicable", "not-applicable:", "not-applicable: "):
            out = shut(f"\nLive: abc1234\nSignal reading: {empty}\n")
            assert "not-applicable with no reason" in out, (empty, out)
        hidden = shut("\n<!--\nLive: abc1234\nSignal reading: 1 ok\n-->\n")
        assert 'no "Live: <sha>" line' in hidden and 'no "Signal reading' in hidden, hidden  # GitHub hides a comment
        # check-goal asks it of every ticked step, from kit 0.14.5
        os.makedirs(f"{tmp}/g")
        repo, texts, check, tick = goal_fixture(f"{tmp}/g")
        plain = GOOD.split("\n## Release notes")[0] + OWNER_READ
        out = tick("main", evidence=plain)
        assert "1.1.md: not closed: no \"Live: <sha>\" line" in out and "1.1.md: not closed: no \"Signal reading" in out, out
        assert tick("main").strip().endswith("ok"), tick("main")
        out = tick("main", evidence=plain + "\n## Live\n\nLive: abc1234\nSignal reading: not-applicable: no deploy\n")
        assert re.search(r"^warn: \S*1\.1\.md: Signal reading not-applicable: no deploy$", out, re.M), out
        old = re.sub(r"Kit: [\d.]+\.", "Kit: 0.14.4.", texts["master"], count=1)
        assert "not closed" not in tick("", evidence=plain, master=old), "a goal before 0.14.5 is not held to it"


def runs_test() -> None:
    """C5 to C7: what counts as a test run, and what counts as a screenshot."""
    cpr = importlib.import_module("check-pr")
    fence = lambda *lines: "```\n" + "\n".join(lines) + "\n```"
    # C5: a runner chained with anything else is a live run; only a line of runners alone is a test run
    for chained in ("make test && curl -s /export", "pytest; ./bin/export --report 7",
                    "make test || ./bin/x", "npm test && ./bin/x | head"):
        assert not cpr.test_run(fence(f"$ {chained}", "200 a,b", "12 passed")), chained
    for alone in ("make test", "pytest -q tests/", "make test && npm test", "pytest; go test ./...", "npm run test:ci | pytest",
                  "pytest -q | tee out.log", "cd web && npm test"):
        assert cpr.test_run(fence(f"$ {alone}", "12 passed")), alone
    # the chained line is proof of a live run, and the fence is no test-runner output for the failure
    for kind in ("service", "cli", ""):
        text = "## Evidence\n\n### UC1 x\n\n" + fence("$ make test && curl -s /export", "12 passed", "200 a,b") + "\n"
        said = cpr.problems(GOOD.replace(GOOD[GOOD.index("## Evidence"):GOOD.index("## Signal")], text + "\n"), [], {}, ["tests", "lint"],
                            {"UC1": kind} if kind else {})
        assert not [x for x in said if "test-runner" in x], (kind, said)
        if kind in ("service", "cli", ""):
            assert not [x for x in said if "UC1" in x], (kind, said)
    only = GOOD.replace("$ curl -s /export\n200 a,b", "$ make test\n12 passed")
    assert any("only by test-runner output" in x for x in cpr.problems(only, [], {}, ["tests", "lint"], {"UC1": "service"}))
    # C6: a block with no "$ " line is a test run when its first line is a runner, whatever it prints after
    for block in (("pytest -q", "3 passed"), ("pytest -q", ".......                  [100%]"), ("npm test", "> app@1 test", "All suites green"),
                  ("", "make test", "ok"), ("go test ./...", "ok  \texport\t0.3s")):
        assert cpr.test_run(fence(*block)), block
    for block in (("curl -s /export", "200 a,b"), ("GET /export", "200 a,b"), ("curl -s /export", "pytest"), ("make test && curl -s /export", "200"),
                  ("make test-db-seed", "seeded 3 reports"), ("wrote report-7.csv",)):
        assert not cpr.test_run(fence(*block)), block
    unprefixed = GOOD.replace("$ curl -s /export\n200 a,b", "pytest -q\n.......   [100%]")
    assert any("only by test-runner output" in x for x in cpr.problems(unprefixed, [], {}, ["tests", "lint"], {"UC1": "cli"}))
    # C7: a link or a bare https URL ending in an image extension is a screenshot, counted once
    shots = lambda t: len(cpr.images(t))
    assert shots("[landing](https://x.y/1.png) and [done](https://x.y/2.jpg)") == 2
    assert shots("see https://x.y/1.png, then https://x.y/2.jpeg.") == 2
    assert shots("https://github.com/o/r/blob/evidence/s/a.png?raw=true\nhttps://x.y/b.webp#top\nhttps://x.y/c.GIF") == 3
    assert shots("![a](https://x.y/1.png)") == 1 and shots('<img src="https://x.y/1.png" alt="a">') == 1
    assert shots("![a](https://x.y/1.png) [b](https://x.y/2.png)") == 2
    assert shots("[a](./1.png) [b](/tmp/2.png) [c](http://x.y/3.png) [d](https://x.y/page) https://x.y/a.png.txt https://x.y/png") == 0
    assert shots("`https://x.y/1.png`\n```\nhttps://x.y/2.png\n```") == 0
    assert shots("https://x.y/1.png,https://x.y/2.png") == 2
    for one_url in ("https://pbs.twimg.com/media/X.jpg:large", "https://x.y/a.png!thumb", "https://x.y/a.png;v=1", "HTTPS://x.y/a.png",
                    "https://x.y/a.png?raw=1"):
        assert shots(one_url) == 1, one_url
    assert shots("https://x.y/a.png...") == 0 and shots("https://x.y/page.html") == 0
    assert shots("a.png https://x.y/page") == 0 and shots("https://x.y/page b.png") == 0  # only what follows an https://, from its start
    flow = "[lands](https://x.y/1.png)\n[done](https://x.y/2.png)"
    ui = GOOD.replace("```\n$ curl -s /export\n200 a,b\n```", flow)
    assert not [x for x in cpr.problems(ui, [], {}, ["tests", "lint"], {"UC1": "ui"}) if "not proven" in x]
    one = GOOD.replace("```\n$ curl -s /export\n200 a,b\n```", "![lands](https://x.y/1.png)")
    assert any("not proven" in x for x in cpr.problems(one, [], {}, ["tests", "lint"], {"UC1": "ui"}))  # one image is not a flow


def opus_build_test() -> None:
    """C8, main's rule (src/core/plan.ts): a step on opus or fable is a build step unless its title starts with design, review,
    diagnose or orchestrate and carries no second, build verb; the cases are main's test/core/plan.test.ts."""
    with tempfile.TemporaryDirectory() as tmp:
        repo, texts, check, tick = goal_fixture(tmp)
        m, said = texts["master"], "no design, review, diagnosis or orchestration"
        whole = lambda text, master=m: check(master=master.replace("filled Proves UC1. Model: sonnet, a specified function.", text))
        for fine in ("Build it. Model: sonnet.", "Rename. Model: haiku.", "Design the data model. Model: opus.", "Fresh-context review of the diff. Model: opus.",
                     "Diagnose the failed gate. Model: fable.", "Built earlier. Built on: opus (before the rule).",
                     "Fresh-context review of the branch. Model: opus.", "Design the hook API. Model: opus.", "Whole-tree review. Model: fable.",
                     "Diagnosis of the red gate. Model: opus.", "Review of the diff. Model: opus.", "Diagnose the failing build. Model: opus.",
                     "Design the build pipeline. Model: opus.", "Review the fix. Model: opus.", "Design the port for pages. Model: opus.",
                     "Orchestrate the lead. Model: opus.", "Security review of the login. Model: opus.", "UX review. Model: fable.",
                     "Final review. Model: opus.", "Review the diff. Model: gemini-4-neon-xhigh.", "Build it. Model: gemini-4-neon-high."):
            assert said not in whole(fine), fine
        assert said in whole("Build it. Model: gemini-4-neon-xhigh.")
        for built in ("Core: the parser. Model: opus.", "Adapter and CLI,\n   wired in. Model: opus.", "Docs. Model: fable.",
                      "Implement the review module per the design doc. Model: opus.", "Build it. Model: **opus**.", "Build it. Model: `opus`.",
                      "Build it. Model: claude-opus-5-5.", "Build it. Model: claude-fable-5-2.", "Build it. Model: Opus 5.5.",
                      "Review fixes: build the adapter. Model: opus.", "Design and implement the hook. Model: opus.",
                      "Review and port the check. Model: opus.", "Design and build the adapter. Model: opus.", "Review, then fix the findings. Model: opus.",
                      "Design; implement it. Model: opus.", "Design; build the adapter. Model: opus.", "Review, then port the check. Model: opus."):
            assert said in whole(built), built
        # every input of main's test/core/plan.test.ts (48bc006, "plan --check reads the whole step"), with main's count of findings;
        # a step's text goes after "1. ", later steps and bold lines are on their own lines
        for steps, want in (
                ("Core: the parser. Model: sonnet.\n2. Adapter and CLI,\n   wired in. Model: opus.\n3a. Docs. Model: fable.", 2),
                ("Build it.\n**Model:** opus", 1),
                ("Design and implement the hook. Model: opus.\n2. Review and port the check. Model: opus.\n3. Review of the diff. Model: opus.", 2),
                ("Review: build the adapter. Model: opus.", 1),
                ("Review of the diff. Then implement the fixes. Model: opus.", 1),
                ("Review and approve the PR. Model: opus.\n2. Review the diff, then sign off. Model: opus.", 0),
                ("Diagnose and report the flake. Model: opus.", 0),
                ("Build X. Model: sonnet.\n**Gates:**\n2. Build Y. Model: opus.", 0),
                ("Build X.\n**Model: opus**\n**Gates:**", 1),
                ("Build X.\n**Model: opus**", 1),
                ("Build X. Model: sonnet.\n**Note**\n2. Build Y. Model: opus.", 0),
                ("Review the parser. Then fix it. Model: opus.", 1),
                ("Review the parser: then fix it. Model: opus.", 1),
                ("Review the diff. Fix the findings. Model: opus.", 1),  # each separator alone: period, comma, then
                ("Review the diff, fix the findings. Model: opus.", 1),
                ("Review the diff then fix the findings. Model: opus.", 1),
                ("Review the diff. model: opus. Then fix it.", 0),  # the model line is found without regard to case
                ("Build X.\n**model: opus**\n**Gates:**", 1)):
            got = sum(said in ln for ln in whole(steps).splitlines())
            assert got == want, (steps, got, want)
        old = re.sub(r"Kit: [\d.]+\.", "Kit: 0.14.4.", m, count=1)
        assert said not in whole("Build it. Model: opus.", old), "before 0.14.5"
        assert said not in check(), check()


def issue_test() -> None:
    """C9: in a repo with a tracker, a master plan on kit 0.14.5 names the parent issue the goal tracks, with its title;
    a repo with no tracker has no Issue line. And the tracker's settings."""
    with tempfile.TemporaryDirectory() as tmp:
        os.makedirs(f"{tmp}/none")
        repo, texts, check, tick = goal_fixture(f"{tmp}/none")
        said = 'no "Issue: ABC-12: <title>" line'
        assert "Issue:" not in texts["master"] and said not in check() and check().strip().endswith("ok"), check()  # no tracker
        os.makedirs(f"{tmp}/with")
        repo, texts, check, tick = goal_fixture(f"{tmp}/with", tracker={})
        m = texts["master"]
        line = re.search(r"^Issue: [^\n]*$", m, re.M)
        assert line and re.match(r"Issue: [A-Z]+-\d+\b", line.group(0)), m[:400]
        assert said not in check() and "without its title" not in check() and check().strip().endswith("ok"), check()
        assert said in check(master=m.replace(line.group(0), ""))
        out = check(master=m.replace(line.group(0), "Issue: ABC-12: Queue parser"))  # the documented form passes C9 and the title rule
        assert said not in out and "without its title" not in out, out
        for name, doc in (("master.md", open(f"{TEMPLATES}/master.md").read()), ("SKILL.md", skill_text())):
            if doc is None:
                continue
            assert "ABC-12: <title>" in doc, name
        for bad in ("Issue: the parent", "Issue: ABC-57", "Issue: ABC-57:", "Issue: abc-57 Parent", "Issue: A-57 Parent", "Issue:ABC-57 Parent"):
            assert said in check(master=m.replace(line.group(0), bad)), bad
        for good_ in ('Issue: ABC-57 "Security work"', "Issue: ABC-57: Security work", "Issue: ABC-57 (Security work)", "Issue: K8S2-5 Upgrade"):
            out = check(master=m.replace(line.group(0), good_))
            assert said not in out, (good_, out)
        old = re.sub(r"Kit: [\d.]+\.", "Kit: 0.14.4.", m, count=1)
        assert said not in check(master=old.replace(line.group(0), "")), "before 0.14.5"
    # the settings: a tracker's parents by kind, its current period (the optional `week_label` key: a sprint name or a week label, none required) and its hand-off, merged over the defaults
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["git", "init", "-q", tmp], check=True)
        os.makedirs(f"{tmp}/.claude")
        cfg = lambda text: (open(f"{tmp}/.claude/loopkit.json", "w").write(text), run("check-goal.py", "t", cwd=tmp))[1]
        assert "tracker must be" in cfg('{"tracker": "ABC"}').stdout + cfg('{"tracker": "ABC"}').stderr
        for bad in ('{"tracker": {"parents": []}}', '{"tracker": {"parents": {"security": 57}}}', '{"tracker": {"week_label": 3}}', '{"tracker": {"handoff": []}}', '{"tracker": {"maintenance_track": 3}}', '{"tracker": {"maintenance_parent": ["ABC-9"]}}',
                    '{"tracker": {"unknown": 1}}'):
            out = cfg(bad)
            assert "tracker" in out.stdout + out.stderr and "no single goal" not in out.stderr, (bad, out.stderr)
        for fine in ('{}', '{"tracker": {"parents": {"security": "ABC-57"}, "week_label": "Week 51", "handoff": "message the tracker session", "maintenance_track": "Tooling", "maintenance_parent": "ABC-9"}}', '{"tracker": {"week_label": "w"}}', '{"tracker": {"week_label": "Sprint 12"}}', '{"tracker": {"handoff": "message the tracker session"}}'):
            assert "tracker" not in cfg(fine).stderr, fine
        sys.path.insert(0, HERE)
        import config
        assert "tracker" not in config.DEFAULTS  # no tracker key, no tracker


def file_edit_test() -> None:
    """C10: a goal on kit 0.14.5 carries the file-edit rule: files change only with the Read, Edit and Write tools."""
    with tempfile.TemporaryDirectory() as tmp:
        repo, texts, check, tick = goal_fixture(tmp)
        goal, said = texts["goal"], "file-edit rule"
        assert "Read, Edit and Write" in goal and said not in check() and check().strip().endswith("ok"), check()
        bare = goal.replace("Read, Edit and Write", "editing")
        assert said in check(goal=bare), check(goal=bare)
        assert said in check(goal=goal.replace("Read, Edit and Write", "read, edit and write"))  # as written
        old = re.sub(r"Kit: [\d.]+\.", "Kit: 0.14.4.", texts["master"], count=1)
        assert said not in check(goal=bare, master=old), "a goal before 0.14.5 is not held to it"
        for name in ("goal-pr.md", "goal-production.md", "brief.md"):  # the templates carry it
            with open(f"{TEMPLATES}/{name}") as f:
                assert "Read, Edit and Write" in f.read(), name


def template_rules_test() -> None:
    """Both goal templates keep their three rules: a late people-or-data choice is a ruling under Waiting on, a ticked step is
    never redone, and the state branch is never main or a plan branch."""
    for name in ("goal-pr.md", "goal-production.md"):
        with open(f"{TEMPLATES}/{name}") as f:
            text = f.read()
        for rule in ("as a ruling under Waiting on ({{CLAUSE:people_data}})","never redo a ticked step", "in its own worktree, never main or a plan branch"):
            assert rule in text, (name, rule)
    with open(f"{TEMPLATES}/goal-production.md") as f:
        assert "reads true, before against after, from every source named" in f.read()  # the 0.14.4 wording
    text = skill_text()
    if text:
        with open(f"{TEMPLATES}/goal-pr.md") as f:
            assert "write-goal, The tracker" in f.read() and "**The tracker**" in text  # the goal points; SKILL.md holds the rule


def skill_split_test() -> None:
    """SKILL.md stays under 500 lines, each references/*.md too, and SKILL.md names every reference file."""
    path = beside("SKILL.md")
    if path is None:
        return
    with open(path) as f:
        skill = f.read()
    assert skill.count("\n") < 500, "SKILL.md is over 500 lines"
    refs = sorted(glob.glob(os.path.join(os.path.dirname(path), "references", "*.md")))
    assert refs, "no references/*.md"
    for p in refs:
        with open(p) as f:
            assert f.read().count("\n") < 500, f"{p} is over 500 lines"
        assert f"references/{os.path.basename(p)}" in skill, f"SKILL.md does not name {p}"


def clause_map_test() -> None:
    """The `clauses` setting: a repo's own clause numbers reach the goal new-goal.py writes and the words check-goal.py
    requires; without it nothing changes; a malformed map is refused."""
    mapped = {"people_data": "§IX.4", "owner_correction": "§VII.10"}
    with tempfile.TemporaryDirectory() as repo:
        subprocess.run(["git", "init", "-q", repo], check=True)
        os.makedirs(f"{repo}/.claude/loopkit")

        def setting(cfg: dict) -> None:
            with open(f"{repo}/.claude/loopkit.json", "w") as f:
                json.dump({"runner": "make", **cfg}, f)

        with open(f"{TEMPLATES}/goal-pr.md") as f:
            adopted = re.sub(r"\{\{PROJECT:[^}]*\}\}", "`make test`", f.read())
        with open(f"{repo}/.claude/loopkit/goal.md", "w") as f:
            f.write(adopted)

        def made(cfg: dict, slug: str) -> dict:
            setting(cfg)
            assert run("new-goal.py", "--slug", slug, "--title", "T", "--date", "2026-01-01", "--parent", "lead", cwd=repo).returncode == 0
            out = {}
            for kind in ("goal", "master", "progress"):
                with open(f"{repo}/docs/plans/2026-01-01-{slug}-{kind}.md") as f:
                    out[kind] = re.sub(r"\{\{FILL:([^}]*)\}\}", fill, f.read())
            return out

        def check(slug: str, texts: dict) -> str:
            for kind, body in texts.items():
                with open(f"{repo}/docs/plans/2026-01-01-{slug}-{kind}.md", "w") as f:
                    f.write(body)
            return run("check-goal.py", slug, cwd=repo).stdout

        # the map: the goal cites the mapped clause, not the default, and the checker requires the mapped one
        m = made({"clauses": mapped}, "m")
        assert "(§IX.4)" in m["goal"] and "§VIII.4" not in m["goal"] and "{{CLAUSE" not in m["goal"], m["goal"]
        assert "§VII.10" in m["progress"] and "§VI.10" not in m["progress"] and "§II.4 to §II.9" in m["goal"]  # a partial map keeps the rest
        assert check("m", m).strip().endswith("ok"), check("m", m)
        assert "is asked, not ruled" in check("m", {**m, "goal": m["goal"].replace("§IX.4", "§VIII.4")})  # the default number is no longer the rule
        # no setting: today's numbers, written and required
        d = made({}, "d")
        assert "(§VIII.4)" in d["goal"] and "§VI.10" in d["progress"] and "{{CLAUSE" not in d["goal"] + d["progress"]
        assert check("d", d).strip().endswith("ok"), check("d", d)
        assert "is asked, not ruled" in check("d", {**d, "goal": d["goal"].replace("§VIII.4", "§IX.4")})
        # a malformed map is refused, named
        for bad in ("§IX.4", None, ["§IX.4"], {"people_data": 9}, {"people_data": "IX.4"}, {"people_data": "§"}, {"people_data": "§x"},
                    {"people_data": "§IX."}, {"no_such_rule": "§IX.4"}):
            setting({"clauses": bad})
            r = run("check-goal.py", "d", cwd=repo)
            assert r.returncode == 1 and "clauses must be" in r.stderr and "Traceback" not in r.stderr, (bad, r.stderr)


def mutation_box_test() -> None:
    """A run the time box cut: "N of M killed, K not run (time box)", lived = M - N - K, a `Not run:` line per cut mutant, a run
    that cut every mutant is refused, an R1 above r1_lines warns; the `evidence` setting is validated."""
    pr = __import__("importlib").import_module("check-pr")

    def mut(line: str, extra: str = "", risk: str = "R2", **kw) -> list:
        got = pr.problems(f"## Assurance\n- mutation\n```\n{line}\n```\n{extra}\n## Evidence\n", [], {}, ["mutation"], risk=risk, **kw)
        return [x for x in got if re.search(r"mutation|mutant|survived|not run", x)]

    nr = "Not run: a\nNot run: b\n"
    assert mut("6 of 8 killed, 2 not run (time box)", nr) == []  # cut mutants are no survivors, the rest all killed
    assert mut("6 of 8 killed; 2 not run (time box)", nr) == [] and mut("6 of 8 killed (2 not run (time box))", nr) == []
    assert any("2 mutant(s) not run" in x and "0 named" in x for x in mut("6 of 8 killed, 2 not run (time box)"))
    assert any("1 named" in x for x in mut("6 of 8 killed, 2 not run (time box)", "Not run: a\n"))
    assert any("1 mutant(s) survived" in x for x in mut("5 of 8 killed, 2 not run (time box)", nr))  # M - N - K lived
    assert mut("5 of 8 killed, 2 not run (time box)", nr + "Survivor: c, equivalent\n") == []
    assert any("no mutation result" in x for x in mut("0 of 8 killed, 8 not run (time box)", "".join(f"Not run: m{i}\n" for i in range(8))))
    assert any("no mutation result" in x for x in mut("0 of 0 killed, 0 not run (time box)"))
    for over in ("9 of 8 killed, 2 not run (time box)", "7 of 8 killed, 2 not run (time box)"):  # N above M - K is no count a run prints
        assert any("no mutation result" in x for x in mut(over, nr)), over
    assert mut("8 of 8 killed") == [] and mut("8 of 8 killed, 0 not run (time box)") == []  # the old form, and a box that cut nothing
    # a count reads its own "not run" only: the 7 belong to the second run, and 1,202 is not 202
    two = "3 of 10 killed; 7 of 7 killed, 7 not run (time box)"
    assert any("7 mutant(s) survived" in x for x in mut(two, "".join(f"Not run: m{i}\n" for i in range(7)))), mut(two)
    assert any("1202 mutant(s) not run" in x and "0 named" in x for x in mut("1 of 1500 killed, 1,202 not run (time box)"))
    assert mut("6 of 8 killed,2 not run (time box)", nr) == []  # no space after the comma
    assert mut("6 of 8 killed, 2 not run (time box); 5 of 5 killed", nr) == []  # the first count's, before the next count
    assert any("1 mutant(s) not run" in x for x in mut("2 of 3 killed, 1 not run (time box)", "Not run: none\n"))  # "none" names no mutant
    assert mut("1 of 1 killed") == [] and len(mut("0 of 0 killed")) == 1  # one mutant is a run; nothing ran is one failure, not two
    assert any("3 mutant(s) survived" in x for x in mut("4 of 8 killed, 1 not run (time box)", "Not run: a\n"))  # M - N - K
    assert mut("7 of 8 killed, 1 not run (time box)", "Not run: a\nNot run: b\n") == []  # more named than cut is no failure
    for risk in ("R1", "R2"):  # no cap on the mutants: an R1 with 40 shows no warning
        assert mut("40 of 40 killed", risk=risk) == [] and pr.WARNINGS == [], (risk, pr.WARNINGS)
    # an R1 diff above about 200 lines is a warning, never a failure; 200 and R2 are not; the changelog and not_code files do not count
    cfg = __import__("importlib").import_module("config")
    conf = {"risk_r2": [], "risk_r2_diff": [], "not_code": ["\\.md$"], "plans_dir": "docs/plans", "evidence": cfg.DEFAULTS["evidence"]}
    for level, files, warns in (("R1", {"a.py": 200, "b.py": 1}, True), ("R1", {"a.py": 199, "b.py": 1}, False), ("R2", {"a.py": 900}, False),
                                ("R1", {"a.py": 150, "CHANGELOG.md": 400, "docs/x.md": 90}, False), ("R1", {"a.py": 150, "test_a.py": 51}, True),
                                ("R1", {"A.py": 201}, True), ("R1", {"CHANGELOG.md": 900}, False)):
        pr.WARNINGS.clear()
        assert pr.risk_problems(level, (files, []), conf) == [], level
        assert bool(pr.WARNINGS) == warns and (not warns or "R1 changes 201 lines" in pr.WARNINGS[0]), (level, files, pr.WARNINGS)
    pr.WARNINGS.clear()
    assert pr.risk_problems("R0", ({"a.py": 900}, []), conf) and pr.WARNINGS == []  # R0 over 50 fails; the size warning is R1's
    # the CLI end to end: a scratch repo whose last commit adds 250 lines, an R1 body checked against the commit before
    with tempfile.TemporaryDirectory() as repo:
        def git(*a: str) -> None:
            subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=repo, check=True, capture_output=True)
        git("init", "-q")
        with open(f"{repo}/a.py", "w") as f:
            f.write("x = 0\n")
        git("add", "."), git("commit", "-qm", "base")  # pyright: ignore[reportUnusedExpression]  # two git calls, run in order
        with open(f"{repo}/a.py", "w") as f:
            f.write("x = 0\n" + "y = 1\n" * 250)
        git("add", "."), git("commit", "-qm", "big")  # pyright: ignore[reportUnusedExpression]  # two git calls, run in order
        with open(f"{repo}/body.md", "w") as f:
            f.write("Risk: R1 because a demo\n\n## Assurance\n\n- mutation\n```\n3 of 3 killed\n```\n")
        r = run("check-pr.py", f"{repo}/body.md", "--base", "HEAD~1", cwd=repo)
        assert "warning: R1 changes 250 lines" in r.stdout and "FAIL no \"## Release notes\"" in r.stdout and "Traceback" not in r.stderr, r
        assert r.stdout.index("warning:") < r.stdout.index("FAIL") and r.returncode == 1, r.stdout  # warnings first, failures count
    # the `mutation` setting: "required" (default) asks for a mutation result, "none" asks for none and says so, anything else is refused
    assert cfg.DEFAULTS["mutation"] == "required"
    with tempfile.TemporaryDirectory() as repo:
        subprocess.run(["git", "init", "-q", repo], check=True)
        os.makedirs(f"{repo}/.claude")
        with open(f"{repo}/body.md", "w") as f:
            f.write("Risk: R2 because a demo\n\n## Assurance\n\n- tests\n```\n3 passed\n```\n")  # no mutation line

        def check(setting) -> subprocess.CompletedProcess:
            with open(f"{repo}/.claude/loopkit.json", "w") as f:
                json.dump({"assurance": ["tests", "mutation"], **setting}, f)
            return run("check-pr.py", f"{repo}/body.md", cwd=repo)
        assert "Assurance does not show mutation" in check({}).stdout and "note: mutation" not in check({}).stdout
        none = check({"mutation": "none"})
        assert "Assurance does not show mutation" not in none.stdout and none.stdout.count('note: mutation not checked') == 1, none.stdout
        assert "mutation is 'sometimes'" in check({"mutation": "sometimes"}).stderr or "mutation is 'sometimes'" in check({"mutation": "sometimes"}).stdout
        assert cfg.DEFAULTS["mutation_levels"] == ["R1", "R2"]
        for bad in (["R3"], "R2", [2], ["r2"]):  # a list of R0, R1 or R2 only
            out = check({"mutation_levels": bad})
            assert "mutation_levels is" in out.stderr + out.stdout, (bad, out)
        assert "mutation_levels" not in (check({"mutation_levels": []}).stderr + check({"mutation_levels": ["R0", "R2"]}).stderr)
    # the evidence setting: a positive whole number, a bad one (or a key it has not) is refused and named
    assert cfg.DEFAULTS["evidence"] == {"r1_lines": 200}
    with tempfile.TemporaryDirectory() as repo:
        subprocess.run(["git", "init", "-q", repo], check=True)
        os.makedirs(f"{repo}/.claude")

        def load(setting) -> subprocess.CompletedProcess:
            with open(f"{repo}/.claude/loopkit.json", "w") as f:
                json.dump({"evidence": setting}, f)
            return subprocess.run([sys.executable, "-c", "import config, json; print(json.dumps(config.load()['evidence']))"],
                                  capture_output=True, text=True, cwd=repo, env={**os.environ, "PYTHONPATH": HERE})
        r = load({"r1_lines": 300})
        assert r.returncode == 0 and json.loads(r.stdout) == {"r1_lines": 300}, (r.stdout, r.stderr)
        r = load({"r1_lines": 1})
        assert r.returncode == 0 and json.loads(r.stdout) == {"r1_lines": 1}, (r.stdout, r.stderr)  # the smallest positive number
        r = load({})
        assert r.returncode == 0 and json.loads(r.stdout) == {"r1_lines": 200}, (r.stdout, r.stderr)  # a key left out keeps its default
        for bad in (5, None, [1], {"r1_lines": 0}, {"r1_lines": -1}, {"r1_lines": "200"}, {"r1_lines": 1.5}, {"r1_lines": True}, {"r1_mutants": 5}):
            r = load(bad)
            assert r.returncode == 1 and "evidence must be" in r.stderr and '"r1_lines": 200' in r.stderr and "Traceback" not in r.stderr, (bad, r.stderr)


def parse_and_warning_test() -> None:
    """C8 reads steps as main's planCheck does (1a. and - are steps, continuation lines join, only a heading or a bold label
    without a colon ends Steps); no script passes a positional count to re.split or re.sub (a DeprecationWarning on 3.13)."""
    import ast
    with tempfile.TemporaryDirectory() as tmp:
        repo, texts, check, tick = goal_fixture(tmp)
        m, said = texts["master"], "no design, review, diagnosis or orchestration"
        whole = lambda text, master=m: check(master=master.replace("filled Proves UC1. Model: sonnet, a specified function.", text))
        assert said in whole("Design the core. Model: sonnet. Lands: main.\n1a. Docs. Model: opus."), "1a. is its own step"
        assert said not in whole("Build X. Model: sonnet. Lands: main.\n**Steps**\nmore. Model: opus."), "a heading closes the step"
        assert said in whole("Core. Model: sonnet. Lands: main.\n- Build it. Model: Opus 5.5."), "a bullet is its own step"
        assert said not in whole("Build X. Model: sonnet. Lands: main.\n- Fresh-context review. Model: opus.")
        assert said in whole("Build it.\n**Model:** opus"), "a bold Model: line belongs to the step above"
        assert said in whole("Build it.\n**Model: opus**\nLands: main."),"a bold line with a colon belongs to the step above"
        assert said in whole("Adapter and CLI,\n   wired in. Model: opus."), "continuation lines join"
        assert said not in whole("Build X. Model: sonnet. Lands: main.\n**Note**\n2. Build Y. Model: opus."), "a bold label ends Steps"
        assert said in check(master=m.replace("**Steps**", "### Steps").replace("filled Proves UC1. Model: sonnet, a specified function.", "Build it. Model: opus."))
        assert said in whole("Core. Model: sonnet. Lands: main.\n3a. Docs. Model: fable.")
        assert said not in whole("Build X. Model: sonnet. Lands: main.\n**Gates:**\n2. Build Y. Model: opus."), "a bold line with a colon but no Model: ends Steps"
        build = "filled Proves UC1. Model: sonnet, a specified function."
        for head, opens in (("**Steps:**", True), ("**STEPS**", True), ("### Steps:", True), ("**Steps for later**", False), ("**Steps and gates**", False)):
            out = check(master=m.replace("**Steps**", head).replace(build, "Build it. Model: opus."))
            assert (said in out) == opens, (head, opens)
        # only the text before `Model:` is read for a second build verb, and the prefix is stripped from it
        assert said not in whole("Review the diff. Model: opus. Then fix the findings. Lands: main."), "after Model: is not read"
        assert said in whole("Security review fixes. Model: opus."), "a prefix word before the exempt word"
    for name in os.listdir(HERE):
        if name.endswith(".py"):
            with open(f"{HERE}/{name}") as f:
                for call in (n for n in ast.walk(ast.parse(f.read())) if isinstance(n, ast.Call)):
                    fn = call.func
                    if isinstance(fn, ast.Attribute) and isinstance(fn.value, ast.Name) and fn.value.id == "re":
                        limit = {"split": 2, "sub": 3, "subn": 3}.get(fn.attr)
                        assert limit is None or len(call.args) <= limit, (name, call.lineno, f"re.{fn.attr} count/maxsplit as keyword")


def goal_size_test() -> None:
    """A filled goal fits /goal's 4,000 characters: both templates, every free-text blank (title, FILL, PROJECT, assurance) at
    80 characters, the spec and Granted blanks at 100, the short ones (owner, slug, date, dir, model, count, runner) at a
    realistic length."""
    short = {"OWNER": "Sam", "SLUG": "checkout-v2", "DATE": "2026-12-16", "PLANS_DIR": "docs/plans", "ORCHESTRATOR": "Opus 5.5",
             "MAX_PARALLEL": "3", "RUNNER": "make"}
    for name in ("goal-pr.md", "goal-production.md"):
        with open(f"{TEMPLATES}/{name}") as f:
            text = f.read().rstrip("\n")
        # the spec and the Granted line run long: 100 characters each
        long_ = re.sub(r"\{\{(\w+)([^}]*)\}\}", lambda m: importlib.import_module("config").CLAUSES[m.group(2)[1:]] if m.group(1) == "CLAUSE" else short.get(m.group(1), "x" * (100 if re.search(r"permission|the spec", m.group(2)) else 80)), text)
        assert len(long_) <= 4000, (name, len(long_))
        assert "(overriding its one-implementer rule)" in text, name  # superpowers:subagent-driven-development runs one at a time without it


def goal_warn_test() -> None:
    """The length advice is 3,800 characters, a goal's room for a revision (the fixed text alone is over 3,000)."""
    with tempfile.TemporaryDirectory() as tmp:
        repo, texts, check, tick = goal_fixture(tmp)
        goal = texts["goal"]
        pad = lambda n: goal + " " + "x" * (n - len(goal) - 1)
        assert "keep it under" not in check(goal=pad(3700)), "3,700 is within the advice"
        assert "keep it under 3,800" in check(goal=pad(3900))


def runner_plumbing_test() -> None:
    """C5: only a runner chained with a live program is a live run; plumbing around a runner (cd, tee, tail, ...) is not."""
    cpr = importlib.import_module("check-pr")
    fence = lambda *lines: "```\n" + "\n".join(lines) + "\n```"
    for plumbed in ("cd api && pytest tests/test_login.py", "pytest -q 2>&1 | tail -3", "make test | tee out.log", "pytest -q | tee out.log",
                    "export CI=1 && make test", "CI=1 pytest -q", "pytest | grep -c passed", "make test | head -20", "pytest && echo done",
                    "CI=1; make test", "true && make test", "cat in.txt | pytest", "source .venv/bin/activate && pytest",
                    ". .venv/bin/activate && pytest -q", "pytest | sort", "pytest | wc -l", "pytest | sed -n 1,5p"):
        assert cpr.test_run(fence(f"$ {plumbed}", "3 passed")), plumbed
    # a substitution runs a program: the segment is live whatever its first word
    for sub in ("echo $(curl -s localhost/x) && make test", "make test && echo `./bin/x`", "pytest | cat <(./bin/x)", "cd $(./bin/where) && pytest"):
        assert not cpr.test_run(fence(f"$ {sub}", "3 passed")), sub
    for none in ("cd api", "echo hi", "CI=1", "cat out.log | tail -3"):  # plumbing alone runs no test
        assert not cpr.test_run(fence(f"$ {none}", "3 passed")), none
    for live in ("make test && curl -s /export", "cd api && pytest && ./bin/export", "pytest | tee out.log && curl -s /x",
                 "pytest | ./bin/export --report 7"):
        assert not cpr.test_run(fence(f"$ {live}", "3 passed")), live
    for c in ("cd api && pytest tests/test_login.py", "pytest -q 2>&1 | tail -3", "make test | tee out"):
        only = GOOD.replace("$ curl -s /export\n200 a,b", f"$ {c}\n3 passed")
        assert any("only by test-runner output" in x for x in cpr.problems(only, [], {}, ["tests", "lint"], {"UC1": "service"})), c


def test_commands_setting_test() -> None:
    """`test_commands` adds a repo's own test runners to the built-in ones; empty by default, and a chain with a live program stays live."""
    def shown(cmd: str) -> str:
        return GOOD.replace("$ curl -s /export\n200 a,b", f"$ {cmd}\n3 passed")
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["git", "init", "-q", tmp], check=True)
        os.makedirs(f"{tmp}/.claude")

        def check(cmd: str, **settings) -> str:
            with open(f"{tmp}/.claude/loopkit.json", "w") as f:
                json.dump({"assurance": ["tests", "lint"], **settings}, f)
            with open(f"{tmp}/body.md", "w") as f:
                f.write(shown(cmd))
            r = run("check-pr.py", "body.md", cwd=tmp)
            return r.stdout + r.stderr
        extra = {"test_commands": ["make test-db", "make scenarios"]}
        assert "only by test-runner output" not in check("make test-db"), "off by default"
        for cmd in ("make test-db", "make scenarios", "cd api && make test-db", "make test-db | tee out.log"):
            assert "UC1 is proven only by test-runner output" in check(cmd, **extra), cmd
        assert "only by test-runner output" in check("pytest -q", **extra)  # the built-ins stay
        assert "only by test-runner output" not in check("make test-db && curl -s /export", **extra)  # C5: a live program in the chain
        assert "only by test-runner output" not in check("make seed", **extra)
        bounded = {"test_commands": ["make test-db\\b"]}  # a pattern matches anywhere: bound it to leave make test-dbx out
        assert "UC1 is proven only by test-runner output" in check("make test-db", **bounded)
        assert "only by test-runner output" not in check("make test-dbx", **bounded)
        for cfg, want in (({"test_commands": "make x"}, "test_commands must be a list"), ({"test_commands": ["ok", 1]}, "test_commands must be a list"),
                          ({"test_commands": ["ok", "("]}, "test_commands has '(', which is not a regex")):
            out = check("make test-db", **cfg)
            assert want in out and "Traceback" not in out, (cfg, out)
        assert check("make test-db", test_commands=["ok", 1]).count("test_commands") == 1  # reported once


def push_state_test() -> None:
    """`push_state` (default true) words the line after a stamp: push the state branch, or commit and keep it local; a non-bool is refused."""
    with tempfile.TemporaryDirectory() as tmp:
        repo, texts, check, tick = goal_fixture(tmp)
        check()  # writes the filled goal files
        stamp = lambda: run("progress.py", "t", "2026-01-01", "now", "x", cwd=repo)
        pushed = "then commit and push your state branch; rebuild the page locally with page.py t 2026-01-01"  # the date given is repeated
        local = "then commit (state stays local); rebuild the page locally with page.py t 2026-01-01"
        cfg = f"{repo}/.claude/loopkit.json"
        with open(cfg) as f:
            base = json.load(f)

        def with_key(**extra) -> subprocess.CompletedProcess:
            with open(cfg, "w") as f:
                json.dump({**base, **extra}, f)
            return stamp()
        for extra, want, other in (({}, pushed, local), ({"push_state": True}, pushed, local), ({"push_state": False}, local, pushed)):
            r = with_key(**extra)
            assert r.returncode == 0 and want in r.stdout.splitlines() and other not in r.stdout and "https://" not in r.stdout.split("check-goal:")[-1], (extra, r.stdout)
        with open(cfg, "w") as f:
            json.dump(base, f)
        undated = run("progress.py", "t", "now", "x", cwd=repo)  # no date given: none is printed
        assert undated.returncode == 0 and pushed.replace(" 2026-01-01", "") in undated.stdout.splitlines(), undated.stdout
        for bad in ("false", 0, None, ["no"]):
            r = with_key(push_state=bad)
            assert r.returncode != 0 and "push_state must be true or false" in r.stderr + r.stdout and "Traceback" not in r.stderr, (bad, r)


def tracking_wording_test() -> None:
    """check-goal's Tracking messages say the page is built locally with page.py; none tells the run to publish or republish it."""
    with tempfile.TemporaryDirectory() as tmp:
        repo, texts, check, tick = goal_fixture(tmp)
        pp = texts["progress"]
        none = check(progress=re.sub(r"^Tracking: [^\n]*\n", "", pp, flags=re.M))
        assert "no tracking page" in none and "built locally with page.py" in none and "publish" not in none, none
        no_eta = check(progress=re.sub(r" ETA: [^\n]*", "", pp, count=1))
        assert "Tracking line has no ETA" in no_eta and "restated whenever it changes" in no_eta and "republish" not in no_eta, no_eta


def closed_markdown_test() -> None:
    """C4: bold, backticks and letter case around the Live and Signal reading lines still close a step."""
    cpr = importlib.import_module("check-pr")
    for body in ("Live: `abc1234`\nSignal reading: 99.9% over 1 h", "**Live:** abc1234\n**Signal reading:** 99.9% over 1 h",
                 "Live: ABC1234\nSignal reading: 0 errors", "- **Live:** `abc1234`\n- **Signal reading:** `99.9%`",
                 "Live: abc1234\n**Signal reading:** not-applicable: no deploy",
                 "Live: abc1234\nSignal reading: Not-applicable: docs only"):
        assert cpr.closed(body)[0] == [], (body, cpr.closed(body))
    assert cpr.closed("Live: abc1234\n**Signal reading:** not-applicable: no deploy")[1] == ["Signal reading not-applicable: no deploy"]
    assert cpr.closed("Live: abc1234\nSignal reading: Not-applicable: docs only")[1] == ["Signal reading not-applicable: docs only"]
    assert cpr.closed("Live: abc1234\n**Signal reading: not-applicable: no deploy**")[1] == ["Signal reading not-applicable: no deploy"]
    assert any("no reason" in x for x in cpr.closed("Live: abc1234\n**Signal reading: not-applicable:**")[0])
    for empty in ("**Signal reading:** not-applicable","Signal reading: Not-Applicable:", "Signal reading: `not-applicable`"):
        assert any("no reason" in x for x in cpr.closed("Live: abc1234\n" + empty)[0]), empty
    assert cpr.closed("**Live:** `zzz1234`\nSignal reading: 1 ok")[0]  # still hex
    assert cpr.closed("Live: abc123\nSignal reading: 1 ok")[0]


def test_run_anchor_test() -> None:
    """C6: a runner counts only at the start of a fence's first line; and from kit 0.14.4's goals, not at all (unchanged)."""
    cpr = importlib.import_module("check-pr")
    fence = lambda *lines: "```\n" + "\n".join(lines) + "\n```"
    for block in (("src/login.test.ts:3 unused import",), ("Running go test for pkg", "done"), ("see pytest output", "ok"),
                  ("lint warning in test_login.py line 3",)):
        assert not cpr.test_run(fence(*block)), block
    for block in (("  pytest -q", "3 passed"), ("make test", "ok"), ("\tgo test ./...", "ok  \texport\t0.3s")):
        assert cpr.test_run(fence(*block)), block
    # a goal before 0.14.5 is not held to the first-line rule
    assert not cpr.test_run(fence("pytest -q", ".......  [100%]"), ladder=False)
    assert cpr.test_run(fence("pytest -q", "3 passed"), ladder=False)  # what runners print still counts
    unprefixed = GOOD.replace("$ curl -s /export\n200 a,b", "pytest -q\n.......   [100%]")
    assert any("only by test-runner output" in x for x in cpr.problems(unprefixed, [], {}, ["tests", "lint"], {"UC1": "cli"}))
    assert not [x for x in cpr.problems(unprefixed, [], {}, ["tests", "lint"], {}, ladder=False) if "UC1" in x]
    assert [x for x in cpr.problems(unprefixed, [], {}, ["tests", "lint"], {}) if "UC1" in x]  # held to it from 0.14.5
    said = cpr.problems(unprefixed, [], {}, ["tests", "lint"], {"UC1": "service"}, ladder=False)  # no curl: not proven, and no test run
    assert any("UC1 (service) is not proven" in x for x in said), said
    # end to end: check-goal holds a 0.14.5 goal to it and a 0.14.4 goal not
    with tempfile.TemporaryDirectory() as tmp:
        repo, texts, check, tick = goal_fixture(tmp)
        ev = unprefixed.split("\n## Release notes")[0] + OWNER_READ + LIVE_LINES
        old = re.sub(r"Kit: [\d.]+\.", "Kit: 0.14.4.", texts["master"], count=1)
        assert "only by test-runner output" in tick("main", evidence=ev), tick("main", evidence=ev)
        before = tick("", evidence=ev, master=old)
        assert "1.1.md: UC1" not in before, "a goal before 0.14.5 is not held to it: " + before
        open(f"{repo}/docs/plans/2026-01-01-t-evidence/1.1.md", "w").write(ev)
        gate = run("check-pr.py", f"{repo}/docs/plans/2026-01-01-t-evidence/1.1.md", cwd=repo).stdout  # check-pr alone, beside its master
        assert "only by test-runner output" not in gate, gate  # the master on disk is 0.14.4


def opus_whole_line_test() -> None:
    """C8: the step's title decides, not a design word later in its line: a step on opus or fable that does not start with
    design, review, diagnose or orchestrate is a build, and so is one that names a second, build verb."""
    with tempfile.TemporaryDirectory() as tmp:
        repo, texts, check, tick = goal_fixture(tmp)
        m, said = texts["master"], "no design, review, diagnosis or orchestration"
        whole = lambda text: check(master=m.replace("filled Proves UC1. Model: sonnet, a specified function.", text))
        for built in ("Write the parser. Model: opus.", "Write the parser. Model: opus, design is settled. Lands: main.",
                      "Write the migration (design in 1.1). Model: opus. Lands: main.", "Fix the reviewer's findings in the parser. Model: opus. Lands: main.",
                      "Write the design doc. Model: opus.", "Review fixes and merge. Model: opus.", "Design and implement the queue. Model: opus."):
            assert said in whole(built), built
        for fine in ("Design the queue. Model: opus 5.5, the concurrency is subtle.", "Review the parser. Model: opus.",
                     "Fresh-context review of step 2. Model: opus.", "Diagnose the failed gate. Model: fable.", "Implement the parser. Model: sonnet."):
            assert said not in whole(fine), fine
        assert said not in whole("Review the branch, then add notes. Model: opus."), "add is not a build verb of the rule"
        for titled in ("Review the parser. Then fix it. Model: opus.", "Review the parser: then fix it. Model: opus."):
            assert said in whole(titled), titled  # the build verb is read in the whole step before Model:, as on main
        assert said in whole("Write a doc. Model: opus. Lands: set x: review of the whole set."), "the Lands reason is no design"


def issue_github_test() -> None:
    """C9: a GitHub Issues tracker's "#42" is an issue id."""
    with tempfile.TemporaryDirectory() as tmp:
        repo, texts, check, tick = goal_fixture(tmp, tracker={})
        m = texts["master"]
        line = re.search(r"^Issue: [^\n]*$", m, re.M).group(0)
        said = 'no "Issue: ABC-12: <title>" line'
        for good_ in ("Issue: #42 Checkout v2", "Issue: #7: Checkout v2", 'Issue: #42 "Checkout v2"'):
            assert said not in check(master=m.replace(line, good_)), good_
        for bad in ("Issue: #42", "Issue: #x Checkout", "Issue: 42 Checkout", "Issue:#42 Checkout"):
            assert said in check(master=m.replace(line, bad)), bad


def plugin_version_check(kit: str) -> None:
    """config.KIT names the plugin's version; the check is for loopkit's own repo, a repo's copy of the kit has no plugin.json."""
    path = os.path.join(HERE, "..", "..", "..", ".claude-plugin", "plugin.json")
    if os.path.exists(path):
        with open(path) as f:
            assert json.load(f)["version"] == kit, "config.KIT and plugin.json name different versions"


def copy_without_plugin_test() -> None:
    """A repo's copy of the kit (its folder, any name, with no .claude-plugin three levels above scripts/) runs the version check without crashing."""
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copytree(os.path.dirname(HERE), f"{tmp}/skills/kit", ignore=shutil.ignore_patterns("__pycache__"))
        assert not os.path.exists(f"{tmp}/.claude-plugin")
        code = "import sys; sys.path.insert(0, sys.argv[1]); import config, test_goal_kit as k; k.plugin_version_check(config.KIT); print('ok')"
        out = subprocess.run([sys.executable, "-c", code, f"{tmp}/skills/kit/scripts"], capture_output=True, text=True)
        assert out.stdout.strip() == "ok", out.stderr[-400:]


def quarantine_test() -> None:
    """quarantine.py: add stamps today and refuses bad fields, a past or non-date until, a duplicate; list names the tests in
    force; an entry is good through its until day and expired the day after; a malformed line fails check, never skips."""
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    q = importlib.import_module("quarantine")
    today = datetime.date.today()
    later = (today + datetime.timedelta(days=9)).isoformat()
    with tempfile.TemporaryDirectory() as repo:
        subprocess.run(["git", "init", "-q", repo], check=True)
        path = f"{repo}/.claude/loopkit/quarantine.txt"
        ok = ("check",)
        assert run_cli("quarantine.py", *ok, cwd=repo).returncode == 0, "no file is fine"
        assert run_cli("quarantine.py", "list", cwd=repo).stdout == "", "no file lists nothing"

        def add(test: str, owner: str = "ci", issue: str = "BUG-1", until: str | None = later) -> subprocess.CompletedProcess:
            more = () if until is None else ("--until", until)
            return run_cli("quarantine.py", "add", test, "--owner", owner, "--issue", issue, *more, cwd=repo)

        week = (today + datetime.timedelta(days=7)).isoformat()
        assert add("weekly", until=None).returncode == 0, "until is optional"
        with open(path) as f:
            assert f.read() == f"weekly | ci | BUG-1 | {today.isoformat()} | {week}\n", "default: the day added plus 7"
        os.remove(path)

        assert add("flaky_test").returncode == 0, "adds, and creates the folder"
        with open(path) as f:
            assert f.read() == f"flaky_test | ci | BUG-1 | {today.isoformat()} | {later}\n"
        assert run_cli("quarantine.py", "list", cwd=repo).stdout == "flaky_test\n"
        for bad in (add("t2", owner=" "), add("", issue="x"), add("t2", issue="a|b"), add("t2", owner="a\nb"), add("t2", until=""),
                    add("t2", until="soon"), add("t2", until="2026-02-30"), add("t2", until="20991231"),
                    add("t2", until=(today - datetime.timedelta(days=1)).isoformat()), add("flaky_test"), add("# note"), add(" #x")):
            assert bad.returncode == 1 and "refused" in bad.stderr, bad.stderr
        with open(path) as f:
            assert len(f.readlines()) == 1, "a refusal writes nothing"
        force, problems = q.in_force(repo, datetime.date.fromisoformat(later))
        assert force == {"flaky_test": ("BUG-1", later)} and not problems, "good through its until day"
        force, problems = q.in_force(repo, datetime.date.fromisoformat(later) + datetime.timedelta(days=1))
        assert not force and "flaky_test expired on" in problems[0], problems
        # the suite's gate: a listed name that is no test is said out loud, never failed; an expired one fails the run
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            held = quarantine_gate(["a_test"], repo)
        assert held == {"flaky_test": ("BUG-1", later)}, held
        assert out.getvalue() == "quarantine: flaky_test is not a test of this suite, nothing skipped for it\n", out.getvalue()
        try:
            quarantine_gate(["flaky_test"], repo, datetime.date.fromisoformat(later) + datetime.timedelta(days=1))
            raise SystemExit("an expired entry did not fail the gate")
        except AssertionError as e:
            assert "flaky_test expired" in str(e), e
        with open(path, "a") as f:
            f.write("# a comment\n\nno_issue | ci | | 2026-01-01 | 2999-01-01\nbad_date | ci | B-2 | 2026-01-01 | next week\n")
        out = run_cli("quarantine.py", "check", cwd=repo)
        assert out.returncode == 1 and out.stdout.count("malformed") == 2 and "no_issue" in out.stdout, out.stdout
        assert run_cli("quarantine.py", "list", cwd=repo).stdout == "flaky_test\n", "a malformed line is never in force"


def test_hook_paths_test() -> None:
    """Every hook command in hooks/hooks.json (and in plugin.json, if it lists hooks) runs a file that exists, and every
    module hooks.json lists does too; a wrong path fails here, not on the owner's machine at the first tool call."""
    if not IN_PLUGIN:
        print("skipped: no plugin manifest, so no hooks to check")
        return
    root = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
    found = []

    def walk(node, base: str) -> None:
        if isinstance(node, dict):
            for key, val in node.items():
                if key == "command" and isinstance(val, str):
                    paths = re.findall(r"\$\{CLAUDE_PLUGIN_ROOT\}/([^\"'\s]+)", val)
                    assert paths, f"cannot check hook command: {val}"  # a new form is seen, not skipped
                    found.extend(os.path.join(root, p) for p in paths)
                elif key == "modules" and isinstance(val, list):
                    found.extend(os.path.join(base, m) for m in val)
                else:
                    walk(val, base)
        elif isinstance(node, list):
            for item in node:
                walk(item, base)
    for rel in ("hooks/hooks.json", ".claude-plugin/plugin.json"):
        if rel != "hooks/hooks.json" and not os.path.exists(os.path.join(root, rel)):
            continue
        with open(os.path.join(root, rel)) as f:
            walk(json.load(f), os.path.join(root, os.path.dirname(rel)))
        if rel == "hooks/hooks.json":
            assert found, "hooks.json names no hook file: the path read is broken"
    missing = [os.path.relpath(p, root) for p in found if not os.path.isfile(p)]
    assert not missing, f"a hook names a file that does not exist: {missing}"


def subagent_settings_test() -> None:
    """The `subagents` and `subagent_models` settings: defaults, explicit repo path, valid forms, and refusal of bad values."""
    cfg = __import__("importlib").import_module("config")
    assert cfg.DEFAULTS["subagents"] == "claude"
    assert cfg.DEFAULTS["subagent_models"] == {}

    def run_load(repo: str, arg: str = "") -> subprocess.CompletedProcess:
        code = "import config, json, sys; print(json.dumps(config.load(sys.argv[1]) if sys.argv[1] else config.load()))"
        return subprocess.run([sys.executable, "-c", code, arg], capture_output=True, text=True, cwd=repo,
                              env={**os.environ, "PYTHONPATH": HERE})

    def run_subagent_models(repo: str, arg: str = "") -> subprocess.CompletedProcess:
        code = ("import config, json, sys; "
                "print(json.dumps(config.load_subagent_models(sys.argv[1]) if sys.argv[1] else config.load_subagent_models()))")
        return subprocess.run([sys.executable, "-c", code, arg], capture_output=True, text=True, cwd=repo,
                              env={**os.environ, "PYTHONPATH": HERE})

    with tempfile.TemporaryDirectory() as repo:
        os.makedirs(f"{repo}/.claude")
        # Missing .claude/loopkit.json loads defaults.
        r = run_load(repo)
        assert r.returncode == 0 and json.loads(r.stdout)["subagents"] == "claude" and json.loads(r.stdout)["subagent_models"] == {}, r.stderr
        r = run_subagent_models(repo)
        assert r.returncode == 0 and json.loads(r.stdout) == {}, r.stderr

        # config.load(repo) and config.load_subagent_models(repo) read from explicit repo path without changing cwd.
        with open(f"{repo}/.claude/loopkit.json", "w", encoding="utf-8") as f:
            json.dump({"subagents": "agy", "subagent_models": {"build": "model-fast"}}, f)
        r = run_load(tempfile.gettempdir(), repo)
        assert r.returncode == 0, r.stderr
        loaded = json.loads(r.stdout)
        assert loaded["subagents"] == "agy" and loaded["subagent_models"] == {"build": "model-fast"}, loaded
        r = run_subagent_models(tempfile.gettempdir(), repo)
        assert r.returncode == 0 and json.loads(r.stdout) == {"build": "model-fast"}, r.stderr

        def write_raw(raw: str) -> None:
            with open(f"{repo}/.claude/loopkit.json", "w", encoding="utf-8") as f:
                f.write(raw)

        for ok in (
            {"subagents": "claude"},
            {"subagents": "agy"},
            {"subagent_models": {}},
            {"subagent_models": {"build": "model-fast"}},
            {"subagent_models": {"build": "model-fast.1_2:3@4/5"}},
            {"subagent_models": {"build": "m"}},
            {"subagent_models": {"build": {"R0": "model-fast", "R1": "model-fast", "R2": "model-strong"}}},
        ):
            write_raw(json.dumps(ok))
            r = run_load(repo)
            assert r.returncode == 0, (ok, r.stderr)

        for bad in ("", "other", "AGY", None, True, 1, ["agy"], {}):
            write_raw(json.dumps({"subagents": bad}))
            r = run_load(repo)
            assert r.returncode == 1 and "subagents" in r.stderr and "Traceback" not in r.stderr, (bad, r.stderr)

        bad_models = (
            "model-fast",
            None,
            [],
            1,
            {"review": "model-strong"},
            {"probe": "model-fast"},
            {"build": "model-fast", "review": "model-strong"},
            {"build": ""},
            {"build": "-model-fast"},
            {"build": ".model-fast"},
            {"build": "model fast"},
            {"build": "model-fast\n"},
            {"build": "model;fast"},
            {"build": None},
            {"build": 1},
            {"build": []},
            {"build": {}},
            {"build": {"R0": "model-fast", "R1": "model-fast"}},
            {"build": {"R0": "model-fast", "R1": "model-fast", "R2": "model-strong", "R3": "model-strong"}},
            {"build": {"r0": "model-fast", "r1": "model-fast", "r2": "model-strong"}},
            {"build": {"R0": "-bad", "R1": "model-fast", "R2": "model-strong"}},
            {"build": {"R0": "model-fast", "R1": 42, "R2": "model-strong"}},
        )
        for bad in bad_models:
            write_raw(json.dumps({"subagent_models": bad}))
            r = run_load(repo)
            assert r.returncode == 1 and "subagent_models" in r.stderr and "Traceback" not in r.stderr, (bad, r.stderr)

        for non_obj in ("[]", '"hi"', "null"):
            write_raw(non_obj)
            for fn in (run_load, run_subagent_models):
                r = fn(repo)
                assert r.returncode == 1 and "Traceback" not in r.stderr, (non_obj, fn, r.stderr)

        cfg_path = f"{repo}/.claude/loopkit.json"
        with open(cfg_path, "wb") as f:
            f.write(b"\xff\xfe")
        for fn in (run_load, run_subagent_models):
            r = fn(repo)
            assert r.returncode == 1 and "Traceback" not in r.stderr, ("invalid-utf8", fn, r.stderr)

        os.unlink(cfg_path)
        os.symlink(f"{repo}/.claude/missing.json", cfg_path)
        for fn in (run_load, run_subagent_models):
            r = fn(repo)
            assert r.returncode == 1 and "Traceback" not in r.stderr, ("dangling-symlink", fn, r.stderr)
        os.unlink(cfg_path)

        # load_subagent_models ignores unrelated bad keys and validates only subagent_models.
        for unrelated_bad, expected_sm in (
            ({"ends_at": "staging"}, {}),
            ({"subagents": "bogus"}, {}),
            ({"rollback_pattern": 123}, {}),
            ({"ends_at": "staging", "subagent_models": {"build": "model-fast"}}, {"build": "model-fast"}),
        ):
            write_raw(json.dumps(unrelated_bad))
            r = run_subagent_models(repo)
            assert r.returncode == 0 and json.loads(r.stdout) == expected_sm, (unrelated_bad, r.stderr)

        for bad_sm in (None, {"build": "-evil"}, {"review": "model-strong"}):
            write_raw(json.dumps({"subagent_models": bad_sm}))
            r = run_subagent_models(repo)
            assert r.returncode == 1 and "subagent_models" in r.stderr and "Traceback" not in r.stderr, (bad_sm, r.stderr)


def rollback_pattern_test() -> None:
    """config.load() refuses non-string and invalid-regex rollback_pattern cleanly without a Traceback."""
    def run_load(repo: str) -> subprocess.CompletedProcess:
        code = "import config, json; print(json.dumps(config.load()))"
        return subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=repo,
                              env={**os.environ, "PYTHONPATH": HERE})

    with tempfile.TemporaryDirectory() as repo:
        os.makedirs(f"{repo}/.claude")
        for bad in (123, None, "["):
            with open(f"{repo}/.claude/loopkit.json", "w", encoding="utf-8") as f:
                json.dump({"rollback_pattern": bad}, f)
            r = run_load(repo)
            assert r.returncode == 1 and "rollback_pattern" in r.stderr and "Traceback" not in r.stderr, (bad, r.stderr)


TESTS = (test_hook_paths_test, skill_split_test, assurance_carry_test,land_stack_test, risk_pr_test, pr_body_ci_shape_test, copy_without_plugin_test, cli_test, git_facts_test, git_fact_reset_test, ladder_goal_test,ladder_lands_test, ladder_landed_test, closed_test, runs_test, opus_build_test, issue_test, file_edit_test,
         goal_size_test, goal_warn_test, runner_plumbing_test, test_commands_setting_test, push_state_test, tracking_wording_test, closed_markdown_test, test_run_anchor_test, opus_whole_line_test, issue_github_test,
         template_rules_test, clause_map_test, mutation_box_test, subagent_settings_test, rollback_pattern_test, parse_and_warning_test, estimates_test, plan_total_test, shipping_test, gate_test, levels_test, new_goal_levels_test, reports_test, close_test, plan_eta_test, lands_1a_test, risk_test, level_actual_test, run_record_flags_test, run_record_bad_token_test, run_record_latest_dispatch_test, step_model_1a_test, gemini_models_test, step_block_1a_test, page_test, page_check_test, person_words_test, quarantine_test)


def quarantine_gate(names: list, root: str | None = None, today: datetime.date | None = None) -> dict:
    """The repo's quarantine (its git top, or `root`): the entries in force, a failure on an expired or malformed one, and a
    line for each listed name that is no test of this suite (the file covers all of a repo's tests, so that is no failure)."""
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
    os.environ["TZ"] = "America/New_York"  # the owner's zone, wherever the suite runs: a UTC runner is a UTC owner
    __import__("time").tzset()


def kit_flow_test() -> None:
    """The long walk: the templates, then new-goal, check-goal, progress and check-pr through one scaffolded goal."""
    templates_test()
    with tempfile.TemporaryDirectory() as repo:
        subprocess.run(["git", "init", "-q", repo], check=True)
        new = ("new-goal.py", "--slug", "t", "--title", "T", "--date", "2026-01-01", "--parent", "lead")

        raw = run(*new, cwd=repo)
        assert raw.returncode == 1 and "adopt" in raw.stderr, raw.stderr

        os.makedirs(f"{repo}/.claude/loopkit")
        with open(f"{repo}/.claude/loopkit.json", "w") as f:
            json.dump({"owner": "Sam", "runner": "make", "bypass": ["npx"]}, f)
        with open(f"{TEMPLATES}/goal-pr.md") as f:
            adopted = re.sub(r"\{\{PROJECT:[^}]*\}\}", "`make test`", f.read())
        with open(f"{repo}/.claude/loopkit/goal.md", "w") as f:
            f.write(adopted)

        made = run(*new, cwd=repo)
        assert made.returncode == 0, made.stderr
        base = f"{repo}/docs/plans/2026-01-01-t"

        fresh = run("check-goal.py", "t", cwd=repo)
        assert fresh.returncode == 1 and "unfilled" in fresh.stdout, fresh.stdout

        texts = {}
        for kind in ("goal", "master", "progress"):
            with open(f"{base}-{kind}.md") as f:
                body = f.read()
            texts[kind] = re.sub(r"\{\{FILL:([^}]*)\}\}", fill, body)
        assert "Sam" in texts["goal"] and "up to 5 at once" in texts["goal"], texts["goal"]
        assert "{{" not in texts["goal"] and "the model its step names" in texts["goal"], texts["goal"]

        def check(**changed: str) -> str:
            for kind, body in {**texts, **changed}.items():
                with open(f"{base}-{kind}.md", "w") as f:
                    f.write(body)
            return run("check-goal.py", "t", cwd=repo).stdout

        assert check().strip().endswith("ok"), check()
        assert "refuses over 4,000" in check(goal=texts["goal"] + "x" * 4001)
        assert "em-dash" in check(goal=texts["goal"] + "\N{EM DASH}")
        m = texts["master"]
        kit = importlib.import_module("config").KIT
        assert re.search(rf"^Written .* Kit: {re.escape(kit)}\.", m, re.M), m[:300]
        plugin_version_check(kit)
        old_kit = m.replace(f" Kit: {kit}.", "", 1)  # a goal started before 0.14: no Kit line
        assert "Kit:" not in old_kit
        assert "G1 has no baseline" in check(master=m.replace("Baseline: 404 at 09:10", "Baseline: unknown"))
        assert "missing or empty" in check(progress="")
        assert "In flight" in check(goal=texts["goal"].replace("In flight", "in flight"))
        assert "smallest unit main can hold" in check(goal=re.sub("ladder", "path", texts["goal"], flags=re.I))
        assert "complete evidence" in check(goal=texts["goal"].replace("check-pr.py", "a check"))
        for needle, rule in (("§VIII.4", "is asked, not ruled"), ("progress.py", "come from the clock"), ("after a compaction", "re-read after a compaction")):
            assert rule in check(goal=texts["goal"].replace(needle, "x")), needle
        assert "write-goal sequence" in check(goal=texts["goal"].replace("nothing skipped", "mostly"))
        assert "In flight" in check(progress=texts["progress"].replace("## In flight", "## Later"))
        pp = texts["progress"]
        # The tracking page: its link on a line of its own above the first section, or the run has skipped it.
        assert re.search(r"^Tracking: https://\S+ ETA: ", pp.split("\n## ", 1)[0], re.M), pp[:400]
        untracked = re.sub(r"^Tracking: [^\n]*\n", "", pp, flags=re.M)
        assert "no tracking page" in check(progress=untracked), check(progress=untracked)
        assert "no tracking page" in check(progress=pp.replace("Tracking: https://", "Tracking: see chat ", 1))
        assert "the Tracking line is under ## Log: move it above the first section" in check(progress=untracked.replace("## Log\n", "## Log\n\nTracking: https://claude.ai/artifact/x\n", 1))
        assert "no tracking page" not in check(), check()
        assert "no tracking page" not in check(progress=pp.replace("Tracking: ", "**Tracking:** ", 1))  # bold, as Markdown shows it
        # The ETA rides on the Tracking line in the owner's local time, labelled with its zone, restated at each
        # republish: none, one in UTC, or one already passed, fails.
        zone = __import__("time").strftime("%Z")
        eta = re.search(r"^Tracking: \S+ ETA: (\S+ \S+ \S+)$", pp, re.M)
        assert eta and eta.group(1) == f"2999-01-01 09:00 {zone}", pp[:300]
        assert "Tracking line has no ETA" in check(progress=pp.replace(f" ETA: 2999-01-01 09:00 {zone}", "", 1))
        assert "Tracking line has no ETA" in check(progress=pp.replace(f"09:00 {zone}", "09:00", 1))
        for utc in ("UTC", "GMT", "Z"):
            assert "ETA is in UTC" in check(progress=pp.replace(f"09:00 {zone}", f"09:00 {utc}", 1)), utc
        on = lambda tz: subprocess.run([sys.executable, os.path.join(HERE, "check-goal.py"), "t"], cwd=repo, capture_output=True,
                                       text=True, env={**os.environ, "TZ": tz}).stdout
        check(progress=pp.replace(f"09:00 {zone}", "09:00 UTC", 1))
        assert "ETA is in UTC" in on("UTC"), on("UTC")  # a cloud session's clock is not the owner's zone
        check(progress=pp.replace(f"09:00 {zone}", "09:00 GMT", 1))
        assert "ETA is in UTC" not in on("Europe/London"), on("Europe/London")  # an owner in London in winter
        assert f"ETA (2020-01-01 09:00 {zone}) is before the Now line" in check(progress=pp.replace("ETA: 2999-01-01", "ETA: 2020-01-01", 1))
        assert "before the Now line" not in check(progress=pp.replace(f"ETA: 2999-01-01 09:00 {zone}", "ETA: 2020-01-01 09:00 XYZ", 1))
        for offset in ("-03", "+04", "+0530"):  # what date +%Z prints in Sao Paulo, Dubai, a custom zone
            assert "ETA" not in check(progress=pp.replace(f"09:00 {zone}", f"09:00 {offset}", 1)), offset
        assert "ETA" not in check(), check()
        # Kit 0.14.4 rules, for goals started on it: a ticket id carries its title, evidence has no em-dash,
        # no file grows forever, a merge grant names its command.
        assert "ABC-123 is named without its title" in check(progress=pp.replace("- Nothing yet.", "- ABC-123 needs a ruling"))
        for titled in ('ABC-123 "Tracking pages"', "ABC-123 (Tracking pages)", "ABC-123: Tracking pages",
                       "https://linear.app/x/issue/ABC-123/tracking-pages", "SHA-256 and UTF-8"):
            assert "without its title" not in check(progress=pp.replace("- Nothing yet.", f"- {titled}" + (", then ABC-123 again" if "ABC" in titled else ""))), titled
        assert "without its title" not in check(master=old_kit, progress=pp.replace("- Nothing yet.", "- ABC-123 needs a ruling"))
        for not_ticket in ("ES-2015, PR-12, K8S-1, AES-256, P95-500, H2-2, MD5-1, COVID-19, ARM64-8, US-1 and SHA-256",
                           "`ABC-9` in code", "output:\n\n```\nABC-9 in output\n```", "see https://x.atlassian.net/browse/ABC-9 now"):
            said = check(progress=pp.replace("- Nothing yet.", f"- {not_ticket}"))
            assert "without its title" not in said, (not_ticket, said)
        for titled in ('**ABC-123** "Tracking pages"', "[ABC-123](https://linear.app/x/issue/ABC-123) (Tracking pages)"):
            assert "without its title" not in check(progress=pp.replace("- Nothing yet.", f"- {titled}")), titled
        assert "ABC-123 is named without" in check(progress=pp.replace("- Nothing yet.", '- `ABC-123` in code, then ABC-123 bare'))
        big = pp.replace("## Log\n", "## Log\n" + "- 2026-01-01 09:00 UTC: an old line of history\n" * 2000, 1)
        assert "FAIL: progress file is" in check(progress=big) and "keeps current state" in check(progress=big)
        assert "FAIL: progress file is" not in check(master=old_kit, progress=big)  # a warning on an older kit
        with open(f"{repo}/.claude/loopkit/lessons.md", "w") as f:
            f.write("- an old lesson\n" * 6000)
        assert "FAIL: .claude/loopkit/lessons.md is 96 KB" in check(), check()
        assert "FAIL: .claude/loopkit/lessons.md" not in check(master=old_kit)  # a warning on an older kit
        os.remove(f"{repo}/.claude/loopkit/lessons.md")
        grant = texts["goal"].replace("Granted: filled", "Granted: merging each PR once its checks pass")
        assert "a merge grant names its command" in check(goal=grant), check(goal=grant)
        assert "merge grant" not in check(goal=grant.replace("once its checks", "with `gh pr merge --squash --admin` once its checks"))
        assert "merge grant" not in check(goal=texts["goal"].replace("Granted: filled", "Granted: none, Sam merges"))
        assert "merge grant" not in check(goal=grant, master=old_kit)
        for not_a_merge in ("Granted: push and resolve merge conflicts; never merge.", "Granted: no merging, opening PRs only."):
            assert "merge grant" not in check(goal=texts["goal"].replace("Granted: filled.", not_a_merge)), not_a_merge
        eg = texts["goal"].replace("Granted: filled.", "Granted: merge, e.g. `gh pr merge --squash` once green.")
        assert "merge grant" not in check(goal=eg), check(goal=eg)
        flight = lambda item: check(progress=pp.replace("- Nothing.", item))
        assert "does not end with its time left" in flight("- Plan 1 step 1, sonnet, wt-1")
        assert "does not end with its time left" in flight("- Plan 1 step 1, branch feat/2d-chart, sonnet")
        for ok_item in ("- Plan 1 step 1, sonnet, wt-1, 40m", "- None.", "- nothing running", "- step, 1d 5h", "- step, 1h20m",
                        "- step, 90 min.", "- step, 2 hours", "- step, 45 minutes", "- step, 30 mins", "- step, 1 day"):
            assert "does not end with its time left" not in flight(ok_item), ok_item
        assert "does not end with its time left" in check(progress=pp.replace("## In flight", "## In flight (1)").replace("- Nothing.", "- step, sonnet"))
        assert "row has no time left" in check(progress=pp.replace("| 2h 30m |", "| soon |"))
        assert "row has no time left" in check(progress=pp.replace("| filled | nothing | 2h 30m |", "| deploy the 2d view | nothing | soon |"))
        assert "row has no time left" not in check(progress=pp.replace("| --- | --- | --- |", "| :--- | --- | ---: |"))
        assert "row has no time left" not in check(progress=pp.replace("| filled | nothing | 2h 30m |", "| filled | nothing | 2h 30m |\n\n```\n| a | b |\n```"))
        second = pp.replace("| filled | nothing | 2h 30m |", "| filled | nothing | 2h 30m |\n\nLater:\n\n| Step | Time left |\n| --- | --- |\n| report | 1h |")
        assert "row has no time left" not in check(progress=second), check(progress=second)
        assert '"## What is left"' in check(progress=re.sub(r"## What is left.*?(?=## Steps)", "", pp, flags=re.S))
        old_now = re.sub(r"\*\*Now \([^)]*\)", "**Now (2026-01-01 09:00 UTC)", pp)
        assert "older than the last Log entry" in check(progress=old_now + "\n- 2026-01-01 10:00 UTC: later\n")
        assert "ahead of the clock: 2999-01-01 09:00 UTC" in check(progress=pp + "\n- 2999-01-01 09:00 UTC: done\n")
        assert "ahead of the clock" not in check(progress=pp.replace("- Nothing yet.", "- Deploy: the freeze lifts 2999-01-01 09:00 UTC"))
        assert ".superpowers/ is not git-ignored" in (os.makedirs(f"{repo}/.superpowers", exist_ok=True) or check())
        with open(f"{repo}/.gitignore", "a") as f:
            f.write(".superpowers/\n")
        assert ".superpowers/" not in check()
        fixed = pp.replace("| --- | --- | --- |\n\n## Reports", "| --- | --- | --- |\n| 09:00 | one question at a time | later |\n\n## Reports")
        assert "owner correction with no kit change" in check(progress=fixed), check(progress=fixed)
        assert "owner correction with no kit change" not in check(progress=fixed.replace("| later |", "| abc1234 |"))
        assert "owner correction with no kit change" not in check(progress=fixed.replace("| later |", "| #12 |"))
        assert "owner correction with no kit change" not in check(progress=fixed.replace("| later |", "| ABC-123 |"))
        assert "owner correction with no kit change" in check(progress=fixed.replace("| later |", "| ticket to follow |"))
        assert "owner correction with no kit change" in check(progress=fixed.replace("| later |", "| UTF-8 |"))
        assert "runs `npx`" in check(master=m + "\n`npx vitest run`\n")
        assert "runs `npx`" in check(master=m + "\n`cd web && npx`\n")
        assert "runs `npx`" in check(master=m + "\n```sh\nmake setup\ncd web && npx tsc\n```\n")
        assert "runs `npx`" in check(master=m + '\n`sh -c "npx x"`\n')
        assert "runs `npx`" not in check(master=m + "\n`make test` and never npx or `make lint`\n")
        assert "runs `npx`" not in check(master=m + "\n`make npxlike`\n")
        assert "Rollback is empty" in check(master=re.sub(r"\*\*Rollback\.\*\*[^\n]*", "**Rollback.**", m))
        nowindow = m.replace("within 10 min of the deploy", "over 5")
        assert "no window" not in check(master=nowindow)
        with open(f"{repo}/.claude/loopkit.json", "w") as f:
            json.dump({"runner": "make", "ends_at": "production", "rollback_pattern": r"app:\d+"}, f)
        prod = check(master=nowindow)
        assert "G1 has no window" not in prod and "Rollback does not match" in prod, prod  # this goal says it ends at a PR
        prod = check(master=nowindow.replace("Ends at: pr.", "Ends at: production."))
        assert "G1 has no window" in prod, prod
        assert "G1 has no window" in check(master=nowindow.replace("Ends at: pr. ", ""))  # no line: the repo's ending
        with open(f"{repo}/.claude/loopkit.json", "w") as f:
            f.write('{"ends_at": "prod"}')
        assert "ends_at" in run("check-goal.py", "t", cwd=repo).stderr
        with open(f"{repo}/.claude/loopkit.json", "w") as f:
            f.write('{"not_code": ".md"}')
        assert "not_code must be a list" in run("check-goal.py", "t", cwd=repo).stderr
        assert "slug" in run("new-goal.py", "--slug", "a/b", "--title", "T", "--parent", "lead", cwd=repo).stderr
        with open(f"{repo}/.claude/loopkit.json", "w") as f:
            json.dump({"owner": "Sam", "runner": "make"}, f)
        ship = ("new-goal.py", "--slug", "s", "--title", "S", "--date", "2026-01-02", "--ends-at", "production", "--parent", "lead")
        assert "run the loopkit adopt skill first" in run(*ship, cwd=repo).stderr  # goal.md is the repo's pr ending, not this one
        with open(f"{TEMPLATES}/goal-production.md") as f:
            prod_tpl = re.sub(r"\{\{PROJECT:[^}]*\}\}", "`make test`", f.read())
        with open(f"{repo}/.claude/loopkit/goal-production.md", "w") as f:
            f.write(prod_tpl)
        assert run(*ship, cwd=repo).returncode == 0
        with open(f"{repo}/docs/plans/2026-01-02-s-goal.md") as f:
            assert "phase by phase" in f.read()
        assert run("new-goal.py", "--slug", "x", "--title", "X", "--ends-at", "staging", cwd=repo).returncode != 0
        assert "G1 has no window" in run("check-goal.py", "s", cwd=repo).stdout  # the goal's own ending, not the repo's
        with open(f"{repo}/.claude/loopkit/goal-pr.md", "w") as f:
            f.write(adopted.replace("Facts:", "Own pr template. Facts:", 1))
        assert run("new-goal.py", "--slug", "y", "--title", "Y", "--date", "2026-01-03", "--ends-at", "pr", "--parent", "lead", cwd=repo).returncode == 0
        with open(f"{repo}/docs/plans/2026-01-03-y-goal.md") as f:
            assert "Own pr template." in f.read()  # goal-<ending>.md wins over goal.md
        os.remove(f"{repo}/.claude/loopkit/goal-pr.md")

        with open(f"{repo}/.claude/loopkit.json", "w") as f:
            json.dump({"assurance": ["tests", "lint"], "surfaces": {"ui": ["^web/"]}}, f)

        def pr(body: str) -> str:
            with open(f"{repo}/body.md", "w") as f:
                f.write(body)
            return run("check-pr.py", "body.md", cwd=repo).stdout

        good = GOOD
        assert pr(good).strip() == "ok", pr(good)
        # Before a PR is marked ready, or put to the owner for review: no conflict, no open change request at its head.
        cpr = importlib.import_module("check-pr")
        rv = lambda who, state, oid="h2": {"author": {"login": who}, "state": state, "commit": {"oid": oid}, "submittedAt": f"2026-01-0{len(who)}T00:00:00Z"}
        assert cpr.ready({"mergeable": "MERGEABLE", "headRefOid": "h2", "reviews": [rv("a", "APPROVED")]}) == []
        assert any("conflicts with its base" in x for x in cpr.ready({"mergeable": "CONFLICTING", "headRefOid": "h2", "reviews": []}))
        assert any("open change request by bob" in x for x in cpr.ready({"mergeable": "MERGEABLE", "headRefOid": "h2",
                                                                          "reviews": [rv("bob", "CHANGES_REQUESTED", "h1")]}))
        assert cpr.ready({"mergeable": "MERGEABLE", "headRefOid": "h2",
                          "reviews": [rv("bob", "CHANGES_REQUESTED", "h1"), dict(rv("bob", "APPROVED"), submittedAt="2026-01-09T00:00:00Z")]}) == []
        assert any("open change request" in x for x in cpr.ready({"mergeable": "UNKNOWN", "headRefOid": "h2", "reviewDecision": "CHANGES_REQUESTED", "reviews": []}))
        assert "--ready needs a PR" in run("check-pr.py", "body.md", "--ready", cwd=repo).stderr
        # A use case is proven on a running stack; a test run is Assurance, never its proof.
        live = "```\n$ curl -s /export\n200 a,b\n```"
        cpr = importlib.import_module("check-pr")
        for run_ in ("$ make tests\n12 passed", "$ pytest -q tests/test_export.py\n3 passed in 0.4s",
                     "$ bun test web/export.test.ts\n 4 pass\n 0 fail", "$ go test ./export/...\nok  \texport\t0.3s",
                     "$ python3 -m unittest\nRan 4 tests in 0.1s\nOK", "Ran 4 tests in 0.1s\n\nOK", "=== 12 passed in 1.2s ===",
                     "$ npx playwright test export.spec.ts\n  2 passed (3s)", "$ cargo test export\ntest result: ok. 3 passed",
                     "$ npm run test:ci\n3 passed", "$ pnpm test:watch\n3 passed", "$ yarn test:coverage\n3 passed",
                     "$ npm run test-unit\n3 passed"):
            only = pr(good.replace(live, "```\n" + run_ + "\n```"))
            assert "UC1 is proven only by test-runner output" in only, (run_, only)
            for kind in ("cli", "service", "ui", ""):
                said = cpr.problems(good.replace(live, "```\n" + run_ + "\n```"), [], {}, ["tests", "lint"], {"UC1": kind} if kind else {})
                assert any("only by test-runner output" in x for x in said), (kind, run_, said)
        for real in (live, "```\n$ ark export --report 7\nwrote report-7.csv (3 rows)\n```",
                     "```\n$ make test-db-seed\nseeded 3 reports\n$ just test-api\nGET /export 200\n```",
                     "```\n$ pnpm run test:live\nGET /export 200 a,b\n```",
                     "```\n$ make tests\n12 passed\n$ ./bin/export --report 7\nwrote report-7.csv\n```"):
            assert pr(good.replace(live, real)).strip() == "ok", (real, pr(good.replace(live, real)))
        shots = "![lands](https://x.y/1.png)\n![exported](https://x.y/2.png)"
        said = cpr.problems(good.replace(live, shots), [], {}, ["tests", "lint"], {"UC1": "ui"})
        assert not [x for x in said if "proven" in x], said  # screenshots are a live run
        plumbing = good.replace(live, live + "\n\n### Supports UC1 the CSV writer\n\n```\n$ make tests\n4 passed\n```")
        assert pr(plumbing).strip() == "ok", pr(plumbing)  # plumbing shows its tests beside a proven use case
        tested = good.replace(live, "```\n$ make tests\n12 passed\n```")
        assert not [x for x in cpr.problems(tested, [], {}, ["tests", "lint"], live=False) if "test-runner" in x]  # a goal on an older kit
        # A deliverable tells its users what changed and where the guide is; a step's evidence file is a piece of one.
        notes = "Admins can export any report as a CSV from the Reports page and open it in a spreadsheet."
        guide = '`docs/guide/reports.md`, new section "Export a report".'
        quiet, na = "No user-visible change.", "not-applicable, an internal refactor"
        assert 'no "## Release notes"' in pr(good.replace("## Release notes", "## Notes"))
        assert 'no "## User guide"' in pr(good.replace("## User guide", "## Guide"))
        assert "too short" in pr(good.replace(notes, "Exports work."))
        assert "too short" in pr(good.replace(notes, "```\n" + notes + "\n```"))  # output is not the users' words
        for cite in ("Fixed in #42, " + notes, notes + " See https://github.com/o/r/pull/42 for more."):
            assert "PR or issue number" in pr(good.replace(notes, cite)), cite
        assert "PR or issue number" not in pr(good.replace(notes, notes + " Its columns match the page&#39;s, in C#2 too."))
        assert "describe a change" not in pr(good.replace("## Release notes", "## Notes").replace(guide, na))  # one failure
        assert "describe a change" in pr(good.replace(notes, notes + " Imports show no user-visible change.").replace(guide, na))
        for loud in ("No user-visible change, except admins can now export any report as a CSV from Reports.",
                     notes + "\nNo user-visible change for API clients.", quiet + "\n\n" + notes):
            assert "describe a change" in pr(good.replace(notes, loud).replace(guide, na)), loud  # quiet means the whole section
        for spelling in ("No user-visible changes.", "_No user-visible change._", "No user visible change"):
            assert pr(good.replace(notes, spelling).replace(guide, na)).strip() == "ok", spelling
        assert pr(good.replace("## Release notes", "## Release Notes:").replace("## User guide", "## User Guide")).strip() == "ok"
        ru = "Администраторы теперь могут выгрузить любой отчёт в CSV со страницы отчётов и открыть его в таблице прямо сейчас."
        assert pr(good.replace(notes, ru)).strip() == "ok"  # words in any script
        for cite in ("https://github.com/o/r/issues/42", "`#12`"):
            assert ("PR or issue number" in pr(good.replace(notes, notes + " See " + cite))) == cite.startswith("https"), cite
        for not_a_guide in ("See https://github.com/o/r/pull/41.", "![shot](https://x.y/1.png)", "```\ndocs/guide.md\n```"):
            assert "names no guide" in pr(good.replace(guide, not_a_guide)), not_a_guide
        assert pr(good.replace(guide, guide + "\nnot-applicable for the API reference, which has no export")).strip() == "ok"
        deliver = lambda body, changed: __import__("importlib").import_module("check-pr").problems(body, changed, {}, ["tests", "lint"], deliverable=True)
        assert deliver(good, ["docs/guide/reports.md", "api/x.py"]) == [], deliver(good, ["docs/guide/reports.md"])
        assert any("which this PR does not change" in x for x in deliver(good, ["api/x.py"]))
        assert deliver(good.replace(guide, guide + " Published at https://docs.example.com/reports."), ["api/x.py"]) == []
        assert pr(good.replace(notes, quiet).replace(guide, na)).strip() == "ok"
        assert pr(good.replace(notes, quiet)).strip() == "ok"  # a guide named anyway is fine
        assert "describe a change" in pr(good.replace(guide, na))
        assert "names no guide" in pr(good.replace(guide, "Updated the guide."))
        assert "names no guide" in pr(good.replace(notes, quiet).replace(guide, "not-applicable"))  # a reason is required
        for named in ("[Reports](https://docs.example.com/reports#export)", "README.md, the Export section", "docs/guide.mdx"):
            assert pr(good.replace(guide, named)).strip() == "ok", named
        os.makedirs(f"{repo}/docs/x-evidence", exist_ok=True)
        piece = good.split("\n## Release notes")[0] + "- Owner read, by a fresh sonnet context: clean\n"  # a step's file carries it
        os.makedirs(f"{repo}/docs/x-evidence/sub", exist_ok=True)
        for name, want in (("1.1.md", "ok"), ("fix-a.md", "ok"), ("sub/1.1.md", "ok"), ("goal.md", 'no "## Release notes"'),
                           ("GOAL.md", 'no "## Release notes"')):
            with open(f"{repo}/docs/x-evidence/{name}", "w") as f:
                f.write(piece)
            assert want in run("check-pr.py", f"docs/x-evidence/{name}", cwd=repo).stdout, name
        assert 'no "## Release notes"' in pr(piece)  # a body file is a PR's body
        os.makedirs(f"{repo}/docs/y-evidence", exist_ok=True)  # a step file beside a master plan from before 0.14
        with open(f"{repo}/docs/y-master.md", "w") as f:
            f.write("# Y: master plan\n\nWritten 2026-01-01 09:00 UTC. Ends at: pr.\n")
        with open(f"{repo}/docs/y-evidence/1.1.md", "w") as f:
            f.write(good.split("\n## Release notes")[0])
        assert run("check-pr.py", "docs/y-evidence/1.1.md", cwd=repo).stdout.strip() == "ok"
        with open(f"{repo}/docs/y-master.md", "a") as f:
            f.write("Kit: 0.14.2.\n")
        assert 'needs an "Owner read' in run("check-pr.py", "docs/y-evidence/1.1.md", cwd=repo).stdout
        assert 'needs an "Owner read' in run("check-pr.py", "docs/y-evidence/1.1.md", "--master", "docs/y-master.md", cwd=repo).stdout
        with open(f"{repo}/docs/y-evidence/1.2.md", "w") as f:  # a step proven only by its tests
            f.write(piece.replace(live, "```\n$ make tests\n12 passed\n```"))
        assert "only by test-runner output" not in run("check-pr.py", "docs/y-evidence/1.2.md", cwd=repo).stdout  # Kit: 0.14.2
        with open(f"{repo}/docs/y-master.md", "a") as f:
            f.write("Kit: 0.14.4.\n")  # the last Kit line is not read: the first one is
        with open(f"{repo}/docs/y-master.md") as f:
            text = f.read()
        with open(f"{repo}/docs/y-master.md", "w") as f:
            f.write(text.replace("Kit: 0.14.2.\n", ""))
        assert "only by test-runner output" in run("check-pr.py", "docs/y-evidence/1.2.md", cwd=repo).stdout
        for name, cut in (("Assurance", "## Assurance"), ("Evidence", "## Evidence"), ("Signal", "## Signal"), ("Review", "## Review")):
            assert f'no "## {name}"' in pr(good.replace(cut, "## Other")), name
        assert "does not show lint" in pr(good.replace("make lint\n0 errors", "x"))
        assert "not told by use case" in pr(good.replace("### UC1", "### Export"))
        assert "a link alone" in pr(good.replace("```\n$ curl -s /export\n200 a,b\n```", "[report](https://x.y/r)"))
        assert '"Failure: <metric' in pr(good.replace("- Failure", "- Watch"))
        assert '"Failure: <metric' in pr(good.replace("- Failure: exports.error above 1% in 10 min", "- Failure"))
        assert "Success" not in pr(good.replace("- Success", "Success"))
        signals = "- Success: exports.ok above 99% for 1 h\n- Failure: exports.error above 1% in 10 min"
        assert pr(good.replace(signals, "not-applicable: a docs change")).strip() == "ok"
        assert "no \"not-applicable\" with a reason" in pr(good.replace(signals, "not-applicable"))
        assert '"Failure: <metric' in pr(good.replace(signals, "- Success: a\nnot-applicable here really"))
        # GitHub does not render an HTML comment, so nothing inside one counts: a PR template's guidance proves nothing.
        assert 'no "## Signal"' in pr(good.replace(signals, "<!-- Or not-applicable, and why. -->"))
        assert "line for simplify" in pr(good.replace("- Simplify: 2 lines removed", "<!--\n- Simplify: 2 lines removed\n-->"))
        hidden = pr(good.replace("## Review", "<!-- unclosed\n## Review"))  # hides the rest, as on GitHub
        assert 'no "## Review"' in hidden and "an unclosed <!-- at line 26" in hidden, hidden
        assert pr(good.replace("200 a,b", "<!-- a,b")).strip() == "ok"  # inside a fence it is output, not a comment
        assert pr(good.replace("## Review", "<!-- a note -->\n\n## Review")).strip() == "ok"
        assert "credential" in pr(good.replace("## Review", "<!-- api_key=" + "a1b2c3d4e5f6 -->\n## Review"))
        spans = good.replace("## Signal", "Strips `<!--`.\n\n## Signal").replace("cross-checked, clean", "cross-checked, clean; to `-->`")
        assert pr(spans).strip() == "ok"  # inline code is output, never a comment's ends
        for opener in ("> <!-- a quote", "- <!-- a list item", "<div>`a`<!-- an HTML line", "a <!-- mid-line"):
            assert "an unclosed <!--" in pr(good.replace("## Review", opener + "\n## Review")), opener  # fails closed
        assert pr(good.replace("cross-checked, clean", "cross-checked, clean; `a <!-- b`")).strip() == "ok"  # in code
        assert pr(good.replace("## Review", "<!-->\n\n## Review")).strip() == "ok"  # an empty comment closes itself
        assert __import__("importlib").import_module("check-pr").problems(good.replace("\n", "\r\n"), [], {}, ["tests", "lint"]) == []  # a body edited in the browser, as gh returns it
        # Mutation: coverage shows a line ran, not that a test checks it. "N of M killed" in the output, every survivor named.
        mut = lambda body: __import__("importlib").import_module("check-pr").problems(body, [], {}, ["tests", "mutation"])
        ran = lambda line: good.replace("12 passed\n", f"12 passed\n```\n\n- mutation\n```\n{line}\n")
        for honest in ("8 of 8 killed", "8/8 killed", "killed 8 of 8", "8 out of 8 mutants killed", "8 of the 8 mutants were killed",
                       "1,024 of 1,024 killed"):
            assert mut(ran(honest)) == [], (honest, mut(ran(honest)))
        for empty in ("ran", "0 of 0 killed", "9 of 8 killed"):
            assert any("no mutation result" in x for x in mut(ran(empty))), empty  # nothing ran, or a count no run prints
        prose = good.replace("12 passed\n", "12 passed\n```\n\n- mutation: 8 of 8 killed\n\n```\nn/a\n")
        assert any("no mutation result" in x for x in mut(prose)), "a count outside the output is a claim"
        lived = ran("6 of 8 killed")
        one = "- Survivor: start + 4 for start + 2, equivalent\n"
        two = one + "1. Survivor: a guard removed, the test after it now kills it\n"
        assert any("2 mutant(s) survived and 0 named" in x for x in mut(lived)), mut(lived)
        assert any("and 1 named" in x for x in mut(lived.replace("## Evidence", one + "\n## Evidence")))
        assert mut(lived.replace("## Evidence", two + "\n## Evidence")) == [], mut(lived.replace("## Evidence", two + "\n## Evidence"))
        for weak in ("- Survivors: none, all killed\n- Survivor: n/a, nothing lived\n", "- Survivor: x+2\n- Survivor: y\n"):
            assert any("survived" in x for x in mut(lived.replace("## Evidence", weak + "\n## Evidence"))), weak  # no reason given
        fenced = lived.replace("6 of 8 killed", "6 of 8 killed\nSurvivor: a, b\nSurvivor: c, d")
        assert any("survived" in x for x in mut(fenced)), "a fence is output, not a reason"
        twice = ran("6 of 8 killed\n7 of 8 killed")  # the same mutants across runs: the most that lived in one run
        assert mut(twice.replace("## Evidence", two + "\n## Evidence")) == [], mut(twice.replace("## Evidence", two + "\n## Evidence"))
        rerun = ran("7 of 8 killed\n8 of 8 killed")  # a mutant that lived, then a test added: name it once
        assert any("1 mutant(s) survived" in x for x in mut(rerun)) and mut(rerun.replace("## Evidence", one + "\n## Evidence")) == []
        exempt = good.replace("12 passed\n", "12 passed\n```\n\n- mutation: not-applicable, docs\n\n```\n")
        assert mut(exempt) == [], mut(exempt)
        assert any("no mutation result" in x for x in mut(exempt.replace(", docs", "")))
        missing = mut(good)  # not named at all: one failure, not two
        assert sum("mutation" in x for x in missing) == 1, missing
        assert __import__("importlib").import_module("config").DEFAULTS["assurance"].count("mutation") == 1
        top = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, cwd=HERE).stdout.strip()
        if os.path.exists(f"{top}/.github/pull_request_template.md"):  # the repo's own template, wherever its kit lives
            with open(f"{top}/.github/pull_request_template.md") as f:
                raw = f.read()
                template = pr(raw)
            for name in ("Assurance", "Evidence", "Signal", "Review", "Release notes", "User guide"):
                assert f"## {name}" in raw and name in template, template  # the unfilled template fails every section
        assert "line for simplify" in pr(good.replace("- Simplify: 2 lines removed\n", ""))
        assert "line for simplify" in pr(good.replace("- Simplify: 2 lines removed", "- Simplify"))
        assert "a self-review" in pr(good.replace("- Self-review", "- Read"))
        assert "constitution" in pr(good.replace("- Constitution: cross-checked, clean", "- no constitution read"))
        assert "names no model" in pr(good.replace("by a fresh opus context", "by a fresh context"))
        assert "needs a threshold and a window" in pr(good.replace("exports.error above 1% in 10 min", "exports.error goes up"))
        assert "needs a threshold and a window" in pr(good.replace("exports.ok above 99% for 1 h", "exports.ok above 99%"))
        assert "needs a threshold and a window" not in pr(good.replace("exports.error above 1% in 10 min", "0 error logs within 15 minutes"))
        for ok_line in ("error rate under 1% over the first hour", "0 5xx within 15 minutes of the deploy", "p95 under 300 ms for the next 2 hours",
                        "no more than 3 errors in any 5-minute window", "error rate under 1% for one hour", "error rate under 1%\n  over the first day",
                        "0 errors for five minutes", "5xx under 1% for 10 consecutive minutes", "p99 < 200ms, 1h window", "5 errors / 10 min",
                        "error rate above 1% in 10 min", "0 errors over the next 24 hours", "under 1% in the first 30 minutes",
                        "below 1% errors, 1-hour rolling window", "5 errors in 5 minutes", "0 errors in the 30 min after the deploy"):
            assert "needs a threshold and a window" not in pr(good.replace("exports.error above 1% in 10 min", ok_line)), ok_line
        borrowed = good.replace("- Failure: exports.error above 1% in 10 min", "- Failure: exports.error goes up\n- Note: within 15 minutes")
        assert "Failure line needs a threshold and a window" in pr(borrowed), pr(borrowed)  # no window from the next bullet
        for bad_line in ("any 500 after deploy", "HTTP 200 per request", "errors go down", "p99 latency over 2 s",
                         "checkout responds in 1 s", "p99 for the API under 2s", "errors go down for an hour",
                         "99% of requests in 1 s", "more than 1% of requests over 2 s", "page loads in 2 s for 95% of users", "build over 20 minutes",
                         "p99 latency over the 2 s SLO", "99% of requests in the 1 s bucket", "checkout p99 in the 3 s budget"):
            assert "needs a threshold and a window" in pr(good.replace("exports.error above 1% in 10 min", bad_line)), bad_line
        assert "names no model" in pr(good.replace("- Self-review, by a fresh opus context", "- Self-reviewed by a fresh context"))
        stale = __import__("importlib").import_module("check-pr").stale
        head = "0123456789abcdef0123456789abcdef01234567"
        assert "names no commit" in stale(good, head)[0]
        assert stale(good.replace("12 passed", "12 passed on 0123456789"), head) == []
        assert "not the PR head 012345678" in stale(good.replace("12 passed", "12 passed on fedcba987"), head)[0]
        earlier = good.replace("12 passed", "12 passed on fedcba987")
        docs_only = lambda a, b: ["docs/plans/2026-01-01-t-progress.md", "docs/plans/2026-01-01-t-evidence/1.png", "README.md"]
        assert stale(earlier, head, docs_only) == []  # evidence is written once; a docs commit does not stale it
        assert stale(earlier, head, docs_only, "plans") != []  # outside plans_dir, a non-Markdown file is code
        assert "code changed since" in stale(earlier, head, lambda a, b: ["README.md", "src/app.py"])[0]
        assert "not fetched" in stale(earlier, head, lambda a, b: None)[0]
        assert stale(earlier, head, lambda a, b: [] if a == "fedcba987" else None) == []
        assert stale(earlier, head, docs_only, "./docs/plans/") == []  # the setting's spelling does not matter
        assert stale(earlier, head, lambda a, b: ["skills/x/SKILL.md"], "docs/plans", (r"^README\.md$",)) != []  # Markdown that runs
        assert "a security review" in pr(good.replace("- Security review: no input, auth or data exposure change; clean\n", ""))
        for leak in ("AKIA" + "ABCDEFGHIJKLMNOP", "ghp_" + "a" * 36, "sk-ant-" + "api03-" + "b" * 30, "xoxb-" + "1234567890-abc",
                     "-----BEGIN " + "RSA PRIVATE KEY-----", "eyJ" + "a" * 12 + ".eyJ" + "b" * 12 + "." + "c" * 12,
                     "Authorization: Bearer " + "d" * 30, "password=" + "hunter2hunter2"):
            assert "looks like a credential" in pr(good.replace("200 a,b", "200 a,b\n" + leak)), leak
        # Built from parts so this file never holds a credential-shaped string whole.
        for leak in ("AWS_SECRET_ACCESS_KEY=" + "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEZ", "AIza" + "S" * 35, "sk_" + "live_" + "4eC39HqLyjWDarjtT1zdp7dc",
                     "npm_" + "a1" * 18, "postgres://app:" + "s3cretP4ss@db.internal:5432/app", "-----BEGIN PGP " + "PRIVATE KEY BLOCK-----",
                     "sk-svcacct-" + "abc_DEF-1234567890abcdefgh", "glpat-" + "abcdefghij1234567890", "xapp-" + "1-A0123-abcdef",
                     "hooks.slack.com/services/" + "T0001/B0002/abcdef", "Authorization: Basic " + "YWRtaW46c2VjcmV0MTIz", "curl -u admin:" + "SuperSecret123 x",
                     '"token": "' + "abcdef0123456789abcdef" + '"', "password=" + "xK9mPq2vL8nR4tWz", "Authorization: Bearer " + "xyzABC123def456ghi789jkl",
                     "password=" + "redactedButReal12345", "password=" + "hunter2abc", "password=" + "Tr0ub4dor&3-horse!",
                     "https://s.blob.core.windows.net/c/f?sv=2020&" + "sig=abcdefghijklmnopqrstuv%3D",
                     "https://b.s3.amazonaws.com/k?X-Amz-Date=20260101&" + "X-Amz-Signature=" + "a1" * 32,
                     "token=x1" + "a" * 70 + "example", "DB_PASSWORD=" + "s3cretP4ssw0rd", "export API_TOKEN=" + "abc123def456ghi"):  # past the placeholder's 64-character look, a real value
            assert "looks like a credential" in pr(good.replace("200 a,b", "200 a,b\n" + leak)), leak
        echo = pr(good.replace("```\n$ curl", "![s](http://admin:" + "s3cretP4ss9@host/a.png?sig=abc)\n\n```\n$ curl"))
        assert "s3cret" not in echo and "sig=" not in echo and "(not an https URL): http://host/a.png" in echo, echo
        keyed = pr(good.replace("```\n$ curl", "![s](./shots/token=" + "abc123def456ghi.png)\n\n```\n$ curl"))
        assert "abc123def456" not in keyed and "(not an https URL)" in keyed, keyed  # a path that is itself a credential is not named
        # 10 s CPU: these timing bounds are a stopgap for shared CI runners (3 s flaked at 3.03 and 3.34 s); a ratio test replaces them
        import time
        scan =__import__("importlib").import_module("check-pr").SECRET
        for adversarial in ("pwd=" * 250_000, "a." * 500_000, "AKIA" * 250_000 + "EXAMPLE", "a" * 1_000_000 + "://",
                            "eyJ" * 333_333, "token=<" * 142_857, " -u a:<" * 142_857):
            began = time.process_time(); list(scan.finditer(adversarial))  # finditer, as check-pr does: every start, not the first match
            assert time.process_time() - began < 10, f"the scan is slow on {adversarial[:8]}..."
        images = __import__("importlib").import_module("check-pr").images
        for adversarial in ("<img " * 100_000, "![" * 200_000, "https://" * 125_000, "https://a.png " * 70_000):
            began = time.process_time(); images(adversarial)
            assert time.process_time() - began < 10, f"the image scan is slow on {adversarial[:6]}..."
        uncommented = __import__("importlib").import_module("check-pr").uncommented
        for adversarial in ("x<!--" * 200_000, "<!--\n" * 200_000, "`<!--` " * 140_000, "<!-- x -->" * 100_000):
            began = time.process_time(); uncommented(adversarial)
            assert time.process_time() - began < 10, f"the comment scan is slow on {adversarial[:6]}..."
        problems = __import__("importlib").import_module("check-pr").problems
        for inside in ("- " + "mutation " * 110_000, "```\n" + "1" * 1_000_000 + "\n```", "```\n" + "1 of " * 200_000 + "\n```",
                       "```\n1 of 2 killed\n```\n" + "Survivor: " * 100_000, "```\n" + "1,000 " * 160_000 + "\n```",
                       "```\n" + "1 of 2 killed, " * 70_000 + "\n```", "```\n1 of 2 killed," + " " * 500_000 + "1 not run\n```"):
            adversarial = "## Assurance\n\n- mutation\n" + inside + "\n"
            began = time.process_time(); problems(adversarial, [], {}, ["mutation"])
            assert time.process_time() - began < 10, f"the mutation rule is slow on {adversarial[:8]}..."
        for inside in ("a" * 1_000_000, "a." * 500_000, "#1" * 500_000, "no user-visible change " * 43_000,
                       "https://" * 125_000, "![" * 500_000, "`a.md` " * 140_000):
            adversarial = f"## Release notes\n\n{inside}\n\n## User guide\n\n{inside}\n"
            began = time.process_time(); problems(adversarial, [], {}, [], deliverable=True)
            assert time.process_time() - began < 10, f"the release notes rule is slow on {inside[:6]}..."
        leaked = pr(good.replace("200 a,b", "200 a,b\npassword=" + "hunter2hunter2"))
        assert "hunter2" not in leaked and re.search(r"line \d+ carries", leaked), leaked  # never echo the secret
        for safe in ("Authorization: Bearer <token>", "Authorization: Bearer " + "x" * 30, "Authorization: Bearer ***",
                     "token=<redacted>", "password: " + "x" * 16, "api_key=" + "." * 20,
                     "token=dummy-token-for-tests", "api_key=YOUR_API_KEY_HERE", "secret: app-db-credentials-prod",
                     "token = make_test_token()", "token = build_token_v2()", "token: refresh_rejects_expired_tokens PASSED", "AKIA" + "IOSFODNN7EXAMPLE",
                     "0123456789abcdef0123456789abcdef01234567", "123e4567-e89b-12d3-a456-426614174000", "${{ secrets.TOKEN }}",
                     "password=$DB_PASSWORD", "token=example-" + "abc123def456"):
            assert "looks like a credential" not in pr(good.replace("200 a,b", "200 a,b\n" + safe)), safe
        assert "does not show lint" in pr(good.replace("$ make lint\n0 errors", "x").replace("```\n\n## Evidence", "```\nlint was fine\n\n## Evidence"))
        fenced = good.replace("12 passed\n", "12 passed\n$ git status -sb\n## main...origin/main\n### UC9 not a heading\n")
        assert pr(fenced).strip() == "ok", pr(fenced)
        assert pr(good.replace("```\n$ curl", "![s]( https://x.y/s.png)\n\n```\n$ curl")).strip() == "ok"
        assert "no such file" in run("check-pr.py", "nofile", cwd=repo).stderr
        os.makedirs(f"{repo}/bin")
        os.symlink(shutil.which("git"), f"{repo}/bin/git")  # pyright: ignore[reportArgumentType]  # the suite needs git, so it is found
        nogh = subprocess.run([sys.executable, os.path.join(HERE, "check-pr.py"), "12"], cwd=repo,
                              capture_output=True, text=True, env={"PATH": f"{repo}/bin"})
        assert "gh not found" in nogh.stderr, nogh.stderr
        shot = good.replace("```\n$ curl", "![step 1](/private/tmp/s/j1.jpg)\n\n```\n$ curl")
        assert "(not an https URL): /private/tmp/s/j1.jpg" in pr(shot), pr(shot)
        assert pr(shot.replace("/private/tmp/s/j1.jpg", "https://github.com/o/r/blob/evidence/t/j1.jpg?raw=true")).strip() == "ok"
        assert pr(good.replace("200 a,b", "200 a,b\n`![x](/tmp/a.png)`")).strip() == "ok"
        coded = good.replace("```\n$ curl -s /export\n200 a,b\n```", "`![x](https://x.y/a.png)`")
        assert "UC1 is not proven: it needs output or a screenshot" in pr(coded), pr(coded)
        sys.path.insert(0, HERE)
        problems = __import__("importlib").import_module("check-pr").problems
        support = good.replace("### UC1 An admin exports a report and gets a CSV", "### Supports UC1 A fake export service")
        assert problems(support, [], {}, ["tests"], {"UC1": "ui"}) == [], problems(support, [], {}, ["tests"], {"UC1": "ui"})
        kinds = {"ui": [r"^web/"], "service": [r"^api/"], "cli": [r"^cli/"]}
        assert problems(good, ["api/x.py"], kinds, ["tests"]) == []
        assert any(x.startswith("changes ui files, so Evidence needs the flow") for x in problems(good, ["web/a.tsx"], kinds, ["tests"]))
        assert any("curl" in x for x in problems(good.replace("curl -s /export", "GET /export"), ["api/x.py"], kinds, ["tests"]))
        assert any("changes cli files" in x for x in problems(good.replace("$ curl", "curl"), ["cli/main.go"], kinds, ["tests"]))
        ui_fail = problems(good, [], {}, ["tests"], {"UC1": "ui"})
        assert any(x.startswith("UC1 (ui) is not proven: it needs the flow") for x in ui_fail) and any("UX review" in x for x in ui_fail), ui_fail
        shot1 = "![land](https://x.y/1.png)\n\n```\n$ curl"
        flow = good.replace("```\n$ curl", shot1.replace("\n\n```", "\n![done](https://x.y/2.png)\n\n```"))
        assert any("needs the flow" in x for x in problems(good.replace("```\n$ curl", shot1), [], {}, ["tests"], {"UC1": "ui"}))
        assert ["a UI" in x for x in problems(flow, [], {}, ["tests"], {"UC1": "ui"})] == [True], problems(flow, [], {}, ["tests"], {"UC1": "ui"})
        assert problems(flow.replace("\n\n## Release notes", "\n- UX review, walked from the home page: clean\n\n## Release notes"), [], {}, ["tests"], {"UC1": "ui"}) == []
        assert any("UX review" in x for x in problems(flow, ["web/a.tsx"], kinds, ["tests"]))
        assert problems(good, [], {}, ["tests"], {"UC1": "service"}) == []
        assert any("UC1 (cli)" in x for x in problems(good.replace("$ curl", "curl"), [], {}, ["tests"], {"UC1": "cli"}))

        ev = f"{repo}/docs/plans/2026-01-01-t-evidence"
        os.makedirs(ev)
        with open(f"{repo}/.claude/loopkit.json", "w") as f:
            json.dump({"owner": "Sam", "runner": "make", "bypass": ["npx"], "assurance": ["tests", "lint"]}, f)
        unapproved = texts["progress"]
        assert check().strip().endswith("ok"), check()
        assert "never approved" not in check(progress=unapproved.replace("- [ ] Plan 1 step 1", "- [x] Plan 1 step 1"))  # the run does not wait
        p = unapproved.replace("## Waiting on", 'Approved by Sam 2026-01-01 08:00 UTC: "yes, run it"\n\n## Waiting on', 1)
        ticked = p.replace("- [ ] Plan 1 step 1: filled", "- [X] Plan 1 step 1: filled, landed: main, merged: none: nothing merges in this fixture (docs/plans/2026-01-01-t-evidence/1.1.md)")
        assert "evidence file does not exist" in check(progress=ticked)
        with open(f"{ev}/1.1.md", "w") as f:
            f.write(good.split("\n## Release notes")[0].replace("## Review", "## Other"))
        assert '1.1.md: no "## Review"' in check(progress=ticked)
        with open(f"{ev}/1.1.md", "w") as f:
            f.write(good.split("\n## Release notes")[0])  # a step's evidence needs no release notes
        assert 'needs an "Owner read' in check(progress=ticked), check(progress=ticked)  # but it needs its Owner read
        owner = "- Owner read, by a fresh sonnet context: nothing the owner would object to\n"
        with open(f"{ev}/1.1.md", "w") as f:
            f.write(good.split("\n## Release notes")[0] + owner + LIVE_LINES)
        assert check(progress=ticked).strip().endswith("ok"), check(progress=ticked)
        with open(f"{ev}/1.1.md", "w") as f:  # evidence is read by people too: no em-dash, from kit 0.14.4
            f.write(good.split("\n## Release notes")[0] + owner.replace("nothing the owner", "\N{EM DASH} nothing the owner"))
        assert "1.1.md has 1 em-dash(es)" in check(progress=ticked), check(progress=ticked)
        assert "em-dash" not in check(master=old_kit, progress=ticked)
        with open(f"{ev}/1.1.md", "w") as f:
            f.write(good.split("\n## Release notes")[0] + owner.replace(" sonnet", ""))
        assert "Owner read line names no model" in check(progress=ticked), check(progress=ticked)
        with open(f"{ev}/1.1.md", "w") as f:  # a goal started before 0.14 is held to its own kit's rules
            f.write(good.split("\n## Release notes")[0])
        older = check(master=old_kit, progress=ticked)
        assert "Owner read" not in older.replace("the Owner read and the watch are not checked", ""), older
        assert "the Owner read and the watch are not checked" in older, older
        assert "the watch has not started" not in check(master=old_kit, progress=ticked.replace("- Nothing.", "- step 2, sonnet, 40m", 1))
        assert "the watch has not started" in check(progress=ticked.replace("- Nothing.", "- step 2, sonnet, 40m", 1))
        with open(f"{ev}/1.1.md", "w") as f:
            f.write(good.split("\n## Release notes")[0] + owner + LIVE_LINES)
        assert "does not name its evidence file" in check(progress=p.replace("- [ ] Plan 1 step 1", "- [x] Plan 1 step 1"))
        assert "does not name its evidence file" in check(progress=ticked.replace("evidence/1.1.md", "evidence/2.1.md"))
        assert "is not \"Plan N step M\"" in check(progress=ticked.replace("Plan 1 step 1", "Plan 1 task 1"))
        with open(f"{ev}/1.1.md", "w") as f:
            f.write(good.replace("### UC1", "### Supports UC1"))
        assert 'has no "### UC1": Plan 1 step 1 proves it' in check(progress=ticked)
        wrapped = m.replace(" Proves UC1. Model: sonnet, a specified function.", " Model: sonnet, a specified function.\n   Proves UC1.")
        assert 'has no "### UC1": Plan 1 step 1 proves it' in check(master=wrapped, progress=ticked), check(master=wrapped, progress=ticked)
        enables = m.replace("Proves UC1.", "Proves UC1. Supports UC2 through the fake.").replace("| UC1 |", "| UC2 | x | cli |\n| UC1 |")
        assert "UC2 is proven by no plan step" in check(master=enables, progress=ticked)
        assert 'has no "### UC2"' not in check(master=enables, progress=ticked)  # "Supports" is not part of the Proves sentence
        comma = enables.replace("Proves UC1. Supports UC2 through the fake.", "Proves UC1, supports UC2 through the fake.")
        assert "UC2 is proven by no plan step" in check(master=comma, progress=ticked)
        oxford = enables.replace("Proves UC1. Supports UC2 through the fake.", "Proves UC1, UC2, and UC3.").replace("| UC1 |", "| UC3 | x | cli |\n| UC1 |")
        assert "UC3 is proven by no plan step" not in check(master=oxford, progress=ticked)
        both = enables.replace("Proves UC1. Supports UC2 through the fake.", "Proves UC1 and UC2.")
        assert "UC2 is proven by no plan step" not in check(master=both, progress=ticked)
        assert 'has no "### UC2": Plan 1 step 1 proves it' in check(master=both, progress=ticked)
        with open(f"{ev}/1.1.md", "w") as f:
            f.write(good.replace("- Constitution: cross-checked, clean\n", "- Constitution: cross-checked, clean\n" + owner) + LIVE_LINES)
        assert "UC1 is proven by no plan step" in check(master=m.replace("Proves UC1.", ""))
        asks = lambda row: check(master=m.replace('| A1 | "filled" | UC1 |', row))
        assert "A1 maps to no use case" in asks('| A1 | "filled" | later |')
        assert "A1 maps to no use case" not in asks('| A1 | "filled" | dropped by Sam 2026-01-01 |')
        assert "A1 maps to no use case" in asks('| A1 | "filled" | dropped by the agent |')
        assert "A2 maps to no use case" in asks('| A1 | "filled" | UC1 |\n| A2 | "make UC9 faster" | |')
        assert "A1 names UC77, which the Use cases table does not define" in asks('| A1 | "filled" | UC77 |')
        assert "Asks row is not" in asks('| A1 | "filled" | UC1 |\n| A2 | x | later')
        assert "Asks row is not" in asks('| A1 | "filled" | UC1 |\nA2 | x | later |')
        assert '"## Asks" has no' in check(master=m.replace('| A1 | "filled" | UC1 |', ""))
        assert "step names no model" in check(master=m.replace("Model: sonnet, a specified function.", ""))
        assert "step names no model" not in check(master=m.replace("Model: sonnet, a specified function.", "Model: haiku, a rename."))
        assert "names no orchestrator" in check(master=re.sub(r"Orchestrator: [^\n]*", "Orchestrator: someone", m))
        fable = re.sub(r"Orchestrator: \S+", "Orchestrator: Fable 5.2,", m)
        assert "the goal does not name it" in check(master=fable), check(master=fable)
        assert "the goal does not name it" not in check(master=fable, goal=texts["goal"].replace("Opus 5.5", "Fable 5.2"))
        sonnet = re.sub(r"Orchestrator: \S+", "Orchestrator: Sonnet", m)
        assert "names no orchestrator" not in check(master=sonnet), check(master=sonnet)  # m is an L3
        assert "names no orchestrator" in check(master=sonnet.replace("Level: L3.", "Level: L2."))
        assert "each subagent runs on the model" in check(goal=texts["goal"].replace("the model its step names", "a model"))
        assert "UC1 is proven by no plan step" in check(master=m.replace("Proves UC1.", "Does not cover UC1."))
        ui = m.replace("| UC1 | filled | filled |", "| UC1 | filled | ui |")
        assert "1.1.md: UC1 (ui) is not proven: it needs the flow" in check(master=ui, progress=ticked), check(master=ui, progress=ticked)
        done = re.sub(r"^- \[ \] ", "- [x] ", ticked, flags=re.M)
        assert "the whole has no evidence" in check(progress=done), check(progress=done)
        two = m.replace("| UC1 |", "| UC2 | x | cli |\n| UC1 |").replace("Proves UC1.", "Proves UC1 and UC2.")
        with open(f"{ev}/goal.md", "w") as f:
            f.write(good)
        assert "goal.md does not prove UC2" in check(master=two, progress=done)
        assert check(progress=done).strip().endswith("ok"), check(progress=done)
        with open(f"{ev}/goal.md", "w") as f:
            f.write(good.replace("## Signal", "## Other"))
        assert 'goal.md: no "## Signal"' in check(progress=done)
        with open(f"{ev}/goal.md", "w") as f:
            f.write(good.split("\n## Release notes")[0])
        assert 'goal.md: no "## Release notes"' in check(progress=done)  # the goal's whole is a deliverable
        assert '"## Use cases"' in check(master=m.replace("## Use cases", "## Cases"))
        # A kit fix made on a feature branch is caught, so it ships off main instead.
        git = lambda *a: subprocess.run(["git", *a], cwd=repo, capture_output=True, text=True)
        git("add", "-A"); git("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "base")
        git("update-ref", "refs/remotes/origin/main", "HEAD"); git("switch", "-qc", "state/t")
        assert "kit files changed" not in check()
        with open(f"{repo}/.claude/loopkit/goal.md", "a") as f:
            f.write("\n")
        git("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qam", "kit edit")
        assert "kit files changed on state/t (.claude/loopkit/goal.md)" in check()
        assert "kit files changed" not in check(master=m + "\nTouches `.claude/loopkit/goal.md`.\n")
        assert "kit files changed" in check(master=m + "\nKeeps to .claude/loopkit/goal.md as written.\n")  # mentioned, not named
        git("switch", "-q", "-")
        # The lessons file is a setting, and a row on a run's branch only is caught like a kit file.
        back = git("branch", "--show-current").stdout.strip()
        assert git("switch", "-qfc", "state/u", "origin/main").returncode == 0  # -f: the test's own scratch edits
        cfg0 = open(f"{repo}/.claude/loopkit.json").read()
        with open(f"{repo}/.claude/loopkit.json", "w") as f:
            json.dump({**json.loads(cfg0), "lessons": "docs/feedback.md"}, f)
        with open(f"{repo}/docs/feedback.md", "a") as f:
            f.write("| 1 | a lesson |\n")
        git("add", "docs/feedback.md"); git("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "lesson")
        assert "kit files changed on state/u (docs/feedback.md)" in check(), check()
        with open(f"{repo}/.claude/loopkit.json", "w") as f:
            json.dump({**json.loads(cfg0), "lessons": ""}, f)
        bad = run("check-goal.py", "t", cwd=repo)
        assert bad.returncode != 0 and "lessons must be a path" in bad.stdout + bad.stderr, bad.stdout + bad.stderr
        for outside in ("../feedback.md", "/tmp/feedback.md"):  # git would refuse it, and the whole branch check with it
            with open(f"{repo}/.claude/loopkit.json", "w") as f:
                json.dump({**json.loads(cfg0), "lessons": outside}, f)
            bad = run("check-goal.py", "t", cwd=repo)
            assert bad.returncode != 0 and "inside the repo" in bad.stdout + bad.stderr, (outside, bad.stdout + bad.stderr)
        with open(f"{repo}/.claude/loopkit.json", "w") as f:
            f.write(cfg0)
        assert "kit files changed" not in check(), check()  # without the setting, a file outside .claude/ is not kit
        assert git("switch", "-qf", back).returncode == 0
        # progress.py stamps from the clock; check-goal holds the live view to the Now line.
        check()  # every file back to its passing text
        prog = f"{base}-progress.md"
        os.chmod(prog, 0o644)
        read = lambda: open(prog).read()
        stamp = lambda *a: run("progress.py", "t", *a, cwd=repo)
        assert stamp("now", "plan 1 started").returncode == 0
        assert stamp("2026-01-01", "log", "plan 1 started").returncode == 0  # the date form
        body = read()
        assert re.search(r"^\*\*Now \(\d{4}-\d\d-\d\d \d\d:\d\d UTC\):\*\* plan 1 started$", body, re.M), body[:300]
        log = body.split("## Log", 1)[1]
        assert re.search(r"^- \d{4}-\d\d-\d\d \d\d:\d\d UTC: plan 1 started$", log, re.M)
        assert os.stat(prog).st_mode & 0o777 == 0o644, "the stamp changed the file's mode"
        for refused in (("view",), ("now", "two\nlines"), ("approve", "")):
            assert stamp(*refused).returncode != 0, refused
            assert read() == body, f"a refused stamp changed the progress file: {refused}"
        with open(prog, "w") as f:  # a two-line Now paragraph, and a section after the Log
            f.write(body.replace("plan 1 started\n\nTimes", "plan 1 started\nsecond line\n\nTimes", 1) + "\n## Notes\n\n- a note\n")
        stamp("now", "plan 2 started")
        stamp("log", "plan 2 started")
        body = read()
        assert "second line" not in body and "plan 2 started" in body.split("## Notes")[0].split("## Log")[1]
        with open(prog, "w") as f:
            f.write(re.sub(r"\*\*Now \([^)]*\)", "**Now (2026-01-01 09:00 UTC)", body, count=1))
        stamp("log", "plan 2 checked")
        body = read()
        now_t = re.search(r"\*\*Now \(([^)]*)\)", body).group(1)
        assert now_t == re.findall(r"^- (\S+ \S+ UTC): plan 2 checked$", body, re.M)[0], "log must move the Now time"
        assert "Pending" not in run("check-goal.py", "t", cwd=repo).stdout
        with open(prog, "w") as f:  # a heading and an approval right under the Now line survive a rewrite
            f.write(re.sub(r"(\*\*Now \([^\n]*)", lambda mm: mm.group(1) + '\nApproved by Sam 2026-01-01 08:00 UTC: "yes"', body, count=1))
        stamp("now", "plan 3 started")
        assert 'Approved by Sam 2026-01-01 08:00 UTC: "yes"' in read()
        with open(prog, "w") as f:
            f.write(body)
        assert "no progress file at" in stamp("2025-01-01", "now", "x").stderr
        assert stamp("approve", "   ").returncode != 0 and read() == body
        assert stamp("approve", '"yes"').returncode == 0 and re.search(r'^Approved by Sam \S+ \S+ UTC: "yes"$', read(), re.M)
        with open(prog, "w") as f:
            f.write(body.replace("**Now (", "**Now: (", 1))
        assert stamp("now", "x").returncode != 0 and "**Now: (" in read()
        with open(prog, "w") as f:
            f.write(body)
        with open(f"{repo}/.claude/loopkit.json", "w") as f:
            json.dump({"owner": "Sam", "runner": "make", "bypass": ["npx"], "assurance": ["tests", "lint"], "view": "Claude Doc"}, f)
        lag = run("check-goal.py", "t", cwd=repo)
        assert "Claude Doc lags" in lag.stdout, lag.stdout + lag.stderr
        said = stamp("now", "plan 3 checked")  # each stamp runs check-goal and says what lags
        assert said.returncode == 0 and "FAIL: " in said.stdout and "Claude Doc lags" in said.stdout, said.stdout
        assert "failing; fix each before the next step" in said.stdout, said.stdout
        said = stamp("view")
        assert "check-goal: " in said.stdout and "Claude Doc lags" not in said.stdout, said.stdout
        assert "Claude Doc lags" not in run("check-goal.py", "t", cwd=repo).stdout
        fake = tempfile.mkdtemp()  # a check-goal that stops before judging is reported, not read as ok
        for f in ("progress.py", "config.py"):
            shutil.copy(os.path.join(HERE, f), fake)
        with open(os.path.join(fake, "check-goal.py"), "w") as f:
            f.write("import sys\nsys.exit('no single goal')\n")
        said = subprocess.run([sys.executable, os.path.join(fake, "progress.py"), "t", "now", "x"], cwd=repo, capture_output=True, text=True)
        assert "FAIL: check-goal did not finish: no single goal" in said.stdout and "check-goal: ok" not in said.stdout, said.stdout
        # The watch: a pass at least every 30 minutes while work is in flight, stamped by progress.py.
        assert stamp("watch").returncode == 0 and re.search(r"^Watched: \S+ \S+ UTC$", read(), re.M), read()[:400]
        assert "the watch is" not in run("check-goal.py", "t", cwd=repo).stdout
        assert stamp("watch").returncode == 0 and len(re.findall(r"^Watched: ", read(), re.M)) == 1  # rewritten, not added
        flying = read().replace("- Nothing.", "- step 2, sonnet, 40m", 1)
        assert "step 2, sonnet, 40m" in flying
        with open(prog, "w") as f:  # an old watch while work is in flight
            f.write(re.sub(r"^Watched: .*$", "Watched: 2026-01-01 08:00 UTC", flying, flags=re.M))
        out = run("check-goal.py", "t", cwd=repo).stdout
        assert "the watch is" in out and "progress.py watch" in out, out
        with open(prog, "w") as f:  # no watch yet: the age counts from the run's first Log entry
            f.write(re.sub(r"^Watched: .*\n\n?", "", flying, flags=re.M))
        out = run("check-goal.py", "t", cwd=repo).stdout  # however recent the Log: the first dispatch starts the watch
        assert "the watch has not started" in out and "progress.py watch" in out and "Watched" not in read(), out
        with open(prog, "w") as f:  # nothing in flight: nothing to watch
            f.write(re.sub(r"^Watched: .*$", "Watched: 2026-01-01 08:00 UTC", flying.replace("- step 2, sonnet, 40m", "- Nothing.", 1), flags=re.M))
        assert "the watch is" not in run("check-goal.py", "t", cwd=repo).stdout
        with open(prog, "w") as f:
            f.write(re.sub(r"^Watched: .*$", "Watched: 2999-01-01 09:00 UTC", flying, flags=re.M))
        assert "ahead of the clock: 2999-01-01 09:00 UTC" in run("check-goal.py", "t", cwd=repo).stdout
    # The walker reaches the product only through its screens: tools named one by one, none that runs code in the
    # page, reads the repo or reaches past the screens.
    walker = beside("agents/walker.md")
    if walker:
        with open(walker) as f:
            tools = re.search(r"^tools: (.*)$", f.read(), re.M).group(1).split(", ")
        assert not [x for x in tools if re.search(r"\*|evaluate|run_code|network|^(Read|Bash|Edit|Glob|Grep)$", x)], tools
        assert "Write" in tools and any(x.endswith("browser_handle_dialog") for x in tools), tools
    # The kit is public: the skills never name the people who build or run it. Their names come from git config and
    # the commit authors at test time, so they are never written into the repo, not even here.
    names = subprocess.run(["git", "config", "user.name"], capture_output=True, text=True, cwd=HERE).stdout
    names += subprocess.run(["git", "log", "--format=%an"], capture_output=True, text=True, cwd=HERE).stdout
    me = person_words(names)  # a spike's author `fixture` or a bot is no person
    # Only in the plugin's own repo, over its skills/ tree. A copy in a host repo would read the host's authors, not the kit's.
    scan = []
    if IN_PLUGIN:
        scan = [os.path.dirname(os.path.dirname(HERE))]  # the plugin's skills/ tree, as before; its manifests name the repo owner
    else:
        print("skipped: the kit's-user scan reads this repo's authors, not the kit's (no plugin manifest)")
    for top in scan:
        for root, _, files in os.walk(top):
            for name in files:
                if name.endswith((".md", ".py", ".json")):
                    with open(os.path.join(root, name)) as f:
                        text = f.read()
                    for word in (w for w in me if len(w) > 2):
                        assert not re.search(rf"\b{re.escape(word)}\b", text, re.I), f"{name} names the kit's user ({word})"


def token_spend_test() -> None:
    """token-spend.py: a fixture project with a human turn (an agy call in it), a tool result, a wake turn and a subagent file,
    run with --merged 2: the class counts, one dollar figure worked by hand, the agy count and the per-PR Signal."""
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    def user(content, **extra) -> dict:
        return {"type": "user", "timestamp": now, "message": {"content": content}, **extra}

    def asst(model, usage, *blocks, mid=None) -> dict:
        return {"type": "assistant", "timestamp": now, "message": {"id": mid, "model": model, "usage": usage, "content": list(blocks)}}

    sonnet = {"input_tokens": 1000, "cache_creation_input_tokens": 2000, "cache_read_input_tokens": 10000, "output_tokens": 500,
              "cache_creation": {"ephemeral_5m_input_tokens": 1000, "ephemeral_1h_input_tokens": 1000}}
    main_rows = [
        user("do it", origin={"kind": "human"}),
        # one response over two rows: the usage counts once (the larger), the second row's agy call still counts
        asst("claude-sonnet-5-5", {**sonnet, "output_tokens": 1}, mid="m1"),
        asst("claude-sonnet-5-5", sonnet, {"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "agy run x"}}, mid="m1"),
        user([{"type": "tool_result", "content": "ok"}]),
        user("summary", isCompactSummary=True),
        user("<local-command-stdout>x</local-command-stdout>"),
        user("meta", isMeta=True),
        asst("<synthetic>", {"input_tokens": 9}),
        asst("claude-sonnet-5-5", {"input_tokens": 0, "output_tokens": 0}),
        asst("claude-sonnet-5-5", {"input_tokens": 1000}),  # still the human task: none of the three rows above started one
        user("<cross-session-message from=a>hi</cross-session-message>"),
        asst("claude-opus-5-5", {"input_tokens": 100, "output_tokens": 100}),
        user("run the check", isMeta=True, promptSource="system"),  # a scheduled prompt: its own task
        asst("claude-sonnet-5-5", {"input_tokens": 1000}),
    ]
    with tempfile.TemporaryDirectory() as tmp:
        sub = os.path.join(tmp, "-x-loopkit", "s1", "subagents")
        os.makedirs(sub)
        with open(os.path.join(tmp, "-x-loopkit", "s1.jsonl"), "w") as f:
            f.write("\n".join(json.dumps(r) for r in main_rows) + "\nnot json\n")
        with open(os.path.join(tmp, "-x-loopkit", "s2.jsonl"), "w") as f:  # a resumed session's copy adds nothing
            f.write("\n".join(json.dumps(r) for r in main_rows[:3]) + "\n")
        with open(os.path.join(sub, "a.jsonl"), "w") as f:
            f.write(json.dumps(asst("claude-sonnet-5-5", {"input_tokens": 1000, "output_tokens": 0})) + "\n")
        r = run_cli("token-spend.py", "--projects-dir", tmp, "--match", "loopkit", "--merged", "2", "--json", cwd=tmp)
        assert r.returncode == 0, r.stderr
        out = json.loads(r.stdout)
        counts = {c: v["tasks"] for c, v in out["classes"].items()}
        assert counts == {"human": 1, "wake": 1, "notification": 0, "other": 1, "subagent": 1}, counts
        # sonnet $2 in / $10 out, cache read 5%: 1000*2 + 1000*2*1.25 + 1000*2*2 + 10000*2*0.05 + 500*10 = 14,500
        # millionths, plus 1000*2 for the last row = 16,500
        assert abs(out["classes"]["human"]["usd"] - 0.0165) < 1e-9, out["classes"]["human"]
        assert out["agy"]["calls"] == 1 and abs(out["agy"]["usd"] - 0.0165) < 1e-9, out["agy"]
        assert out["skipped_lines"] == 1
        assert abs(out["total_usd"] - 0.0229) < 1e-9 and abs(out["usd_per_merged_pr"] - 0.01145) < 1e-9, out
        text = run_cli("token-spend.py", "--projects-dir", tmp, "--match", "loopkit", "--merged", "2", cwd=tmp).stdout
        assert "Claude $ per merged PR: 0.01 (window 7 days, 2 PRs)" in text, text


def effort_test() -> None:
    """Effort rules: a new goal enforces quoted asks and step time budgets (no size cap); an older goal only warns."""
    cg = importlib.import_module("check-goal")
    gated = ".".join(map(str, cg.EFFORT))
    older = f"0.14.{cg.EFFORT[2] - 1}"
    assert tuple(map(int, older.split("."))) < cg.EFFORT, (older, cg.EFFORT)
    with tempfile.TemporaryDirectory() as tmp:
        repo, texts, check, tick = goal_fixture(tmp)
        m = texts["master"]
        ask = '| A1 | "filled" | UC1 |'
        step = "1. filled Proves UC1. Model: sonnet, a specified function. Budget: 1h. Risk: R1 because filled. Lands: main."
        assert ask in m and step in m, m
        kit = lambda v, text=m: re.sub(r"Kit: [\d.]+\.", f"Kit: {v}.", text, count=1)

        # New goal passing: straight quotes, curly quotes, Estimate:, bold Budget:, large step (6h) and 24h plan (no size cap).
        assert check(master=kit(gated)).strip() == "ok"
        assert check(master=kit(gated, m.replace(ask, "| A1 | \u201cbuild the feature\u201d | UC1 |"))).strip() == "ok"
        assert check(master=kit(gated, m.replace(ask, '| A1 | "" "build the feature" | UC1 |'))).strip() == "ok"
        assert check(master=kit(gated, m.replace("Budget: 1h.", "Estimate: 1h."))).strip() == "ok"
        assert check(master=kit(gated, m.replace("Budget: 1h.", "**Budget:** 45m."))).strip() == "ok"
        big = "\n".join(
            f"{i}. filled Proves UC1. Model: sonnet, a specified function. Budget: 6h. Risk: R1 because filled. Lands: main."
            for i in range(1, 5)
        )
        assert check(master=kit(gated, m.replace(step, big))).strip() == "ok"

        # New goal failing each check.
        for bad_ask in (
            "| A1 | build the feature | UC1 |",
            '| A1 | "" | UC1 |',
            '| A1 | """ | UC1 |',
            '| A1 | "" "" | UC1 |',
            '| A1 | "" unquoted "" | UC1 |',
            '| A1 | "   " | UC1 |',
            "| A1 | \u201c\u201c\u201d | UC1 |",
        ):
            out = check(master=kit(gated, m.replace(ask, bad_ask)))
            assert "FAIL: A1 does not quote the ask" in out, (bad_ask, out)
        t0 = time.monotonic()
        out = check(master=kit(gated, m.replace(ask, f'| A1 | "{"a" * 20000} | UC1 |')))
        elapsed = time.monotonic() - t0
        assert "FAIL: A1 does not quote the ask" in out and elapsed < 1.0, (elapsed, out)
        for bad_step in (
            "1. filled Proves UC1. Model: sonnet, a specified function. Risk: R1 because filled. Lands: main.",
            "1. filled Proves UC1. Model: sonnet, a specified function. Budget: 0m. Risk: R1 because filled. Lands: main.",
            "1. filled Proves UC1. Model: sonnet, a specified function. Budget: 0h. Risk: R1 because filled. Lands: main.",
        ):
            out = check(master=kit(gated, m.replace(step, bad_step)))
            assert 'FAIL: "Plan 1:' in out and "has no time budget" in out, (bad_step, out)
        # Seeded faults in existing gates are still caught on an effort goal.
        for drop, needle in (
            (" Risk: R1 because filled.", "has no risk"),
            (" Lands: main.", "has no landing"),
            (" Proves UC1.", "UC1 is proven by no plan step"),
        ):
            out = check(master=kit(gated, m.replace(drop, "")))
            assert "FAIL:" in out and needle in out, (drop, out)

        # Old goal warning (never fails): unquoted ask and missing budget only warn before EFFORT.
        no_budget = m.replace(ask, "| A1 | unquoted ask | UC1 |").replace(" Budget: 1h.", "")
        for old_m in (kit("0.14.5", no_budget), re.sub(r"Kit: [\d.]+\.", "", no_budget, count=1)):
            out = check(master=old_m)
            assert "FAIL" not in out and out.strip().endswith("ok"), out
            assert "warn: A1 does not quote the ask" in out, out
            assert 'warn: "Plan 1:' in out and "has no time budget" in out, out
        old_unquoted = kit(older, m.replace(ask, "| A1 | unquoted ask | UC1 |"))
        out = check(master=old_unquoted)
        assert "FAIL" not in out and out.strip().endswith("ok"), out
        assert "warn: A1 does not quote the ask" in out, out


TESTS += (token_spend_test, effort_test)


def main() -> None:
    """The suite as a script (the kit-in-a-repo job runs it so): every test one after the other, `goal kit ok` last.
    pytest collects the same tests one by one (see conftest.py)."""
    tests = (kit_flow_test, *TESTS)
    held = quarantine_gate([t.__name__ for t in tests])  # first, in the machine's zone like the CLI, before anything can fail
    set_zone()
    for t in tests:
        if t.__name__ in held:
            print(f"quarantined: {t.__name__} ({held[t.__name__][0]}, until {held[t.__name__][1]})")
            continue
        t()
    print("goal kit ok")


if __name__ == "__main__":
    main()
