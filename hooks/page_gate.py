#!/usr/bin/env python3
"""loopkit page gate: a PreToolUse hook (Bash). In an L2 or L3 session (main thread or subagent), refuses (exit 0 + a deny
JSON on stdout) a command that runs `progress.py <slug> [<date>] report <kind> ...` with kind finish, merged, live or
signal while `check-page.py <slug>` fails: the report is not recorded until the goal's page is rebuilt. `ade send` and
every other command are never gated. The command is read with heavy_guard's reader (imported), as the shell guard does.
check-page.py runs as `python3 <path> <slug> [<date>]` in the repo top of the command's folder, in its own process group, with one 20 s deadline for the whole command (LOOPKIT_PAGE_GATE_SECONDS overrides it, for tests;
a timeout kills the group, children included); it is
found at <top>/skills/write-goal/scripts, <top>/.claude/skills/write-goal/scripts, else ${CLAUDE_PLUGIN_ROOT}/skills/....
Fails open (exit 0, one line on stderr) with no slug, no check-page.py, no page yet (exit 1 with "has no HTML at").
Fails closed (the deny JSON) at L2 and L3 on an internal error of the gate itself when the command text holds both
`progress.py` and `report` (any other command, and an unreadable level, stay open), and
when check-page.py (the reason names the exit code or the timeout)
times out, exits other than 0 or 1, or exits 1 with nothing on stdout (a crash: a traceback leaves exit 1 and no verdict). L0, L1 and no level are untouched. Writes nothing, not even a .pyc.
"""

import sys

sys.dont_write_bytecode = True  # before the imports below: a hook writes no file, not even a .pyc

import json  # noqa: E402
import math  # noqa: E402
import os  # noqa: E402
import re  # noqa: E402
import signal  # noqa: E402
import subprocess  # noqa: E402
import time  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from heavy_guard import TOO_LONG, base, too_long, walk  # noqa: E402
from level import level  # noqa: E402

GATED = ("finish", "merged", "live", "signal")
SECONDS = 20
CHECK = os.path.join("skills", "write-goal", "scripts", "check-page.py")


def script_args(w):
    """The words after `progress.py` when w runs it (directly or through python with its flags; the reader reads past `uv run`), else None."""
    if base(w[0]) == "progress.py":
        return w[1:]
    if re.fullmatch(r"(python|pypy)[\d.]*t?", base(w[0])):
        i = 1
        while i < len(w) and w[i].startswith("-"):
            if re.fullmatch(r"-[A-Za-z]*[cm]", w[i]):  # -c and -m run code or a module, not a script
                return None
            i += 2 if w[i] in ("-W", "-X") else 1
        if i < len(w) and base(w[i]) == "progress.py":
            return w[i + 1:]
    return None


def reports(cmd, cwd):
    """(slug, date, folder) for each gated `progress.py <slug> [<date>] report <kind>` in cmd."""
    for w, folder in walk(cmd, cwd, True):
        args = script_args(w)
        if args is None:
            continue
        date = args.pop(1) if len(args) > 2 and re.fullmatch(r"\d{4}-\d\d-\d\d", args[1]) else ""
        if len(args) > 2 and args[1] == "report" and args[2] in GATED:
            yield args[0], date, folder


def judge(cmd, cwd):
    """The refusal reason for cmd, or None (and a stderr note when it fails open)."""
    if too_long(cmd):
        lv = level(cwd)
        return TOO_LONG if lv and lv["level"] in ("L2", "L3") else None
    found = list(reports(cmd, cwd))
    if not found:  # nothing to gate: no level lookup (its git calls) for every Bash command
        return None
    lv = level(cwd)
    if not lv or lv["level"] not in ("L2", "L3"):
        return None
    try:  # the env is for tests: at least 1 s, at most SECONDS; anything else is SECONDS
        v = float(os.environ.get("LOOPKIT_PAGE_GATE_SECONDS") or SECONDS)
    except ValueError:
        v = SECONDS
    deadline = time.monotonic() + (max(1.0, min(v, SECONDS)) if math.isfinite(v) else SECONDS)
    for slug, date, folder in found:
        folder = folder if os.path.isdir(folder) else cwd  # a `cd` the reader cannot resolve ($VAR, $( )) is the session's folder
        top = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, cwd=folder,
                             timeout=10).stdout.strip()
        root = os.environ.get("CLAUDE_PLUGIN_ROOT", "")
        roots = [(top, ""), (top, ".claude"), (root, "")]
        found = next((p for r, d in roots if r for p in [os.path.join(r, d, CHECK)] if os.path.isfile(p)), None)
        if not found:
            print("page_gate: no check-page.py; allowing", file=sys.stderr)
            continue
        p = subprocess.Popen([sys.executable, found, slug, *([date] if date else [])], stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, text=True, cwd=top or folder,
                             start_new_session=True)  # its own group: a timeout kills node children too
        try:
            out, err = p.communicate(timeout=max(deadline - time.monotonic(), 0.01))
        except subprocess.TimeoutExpired:
            os.killpg(p.pid, signal.SIGKILL)
            p.communicate(timeout=2)
            return ("loopkit: check-page.py did not finish within its deadline, so the page has no verdict "
                    "and this report is not recorded yet. Fix check-page.py or the page, then report again.")
        finally:
            if p.returncode is None:  # any other way out (an error, a second timeout): no check-page left running
                os.killpg(p.pid, signal.SIGKILL)
        lines = out.strip().splitlines()
        if p.returncode == 0:
            continue
        if p.returncode == 1 and any("has no HTML at" in l for l in lines):
            print(f"page_gate: no page yet for {slug}; allowing", file=sys.stderr)
            continue
        if p.returncode != 1 or not lines:  # a crash (a traceback is exit 1 with nothing on stdout), exit 2, a signal: no verdict
            tail = (err.strip().splitlines() or [""])[-1][:200]
            return (f"loopkit: check-page.py exited {p.returncode} with no verdict on the page, so this report is not recorded yet"
                    + (f" ({tail})" if tail else "") + ". Fix check-page.py or the page, then report again.")
        here = any(os.path.isfile(os.path.join(top, d, "skills", "write-goal", "scripts", "page.py")) for d in ("", ".claude"))
        page = "page.py" if here else 'python3 "$CLAUDE_PLUGIN_ROOT/skills/write-goal/scripts/page.py"'  # literal, not expanded
        return ("loopkit: the goal's page is stale or broken, so this report is not recorded yet:\n" + "\n".join(lines[:10])
                + f"\nrebuild it locally with {page} {slug}, then report again. Do not publish: pages stay local.")
    return None


def main():
    data = {}
    try:
        data = json.load(sys.stdin)
        if data.get("tool_name") != "Bash":
            return
        reason = judge(data["tool_input"]["command"], data.get("cwd") or os.getcwd())
    except Exception as e:  # fail closed at L2 and L3 (the level itself unreadable: open), open elsewhere
        try:
            lv = level(data.get("cwd") or os.getcwd())
        except Exception:
            lv = None
        cmd = (data.get("tool_input") or {}).get("command")
        could_report = isinstance(cmd, str) and "progress.py" in cmd and "report" in cmd  # only such a command is refused
        if not could_report or not lv or lv["level"] not in ("L2", "L3"):
            print(f"page_gate: {type(e).__name__}: {e}; allowing", file=sys.stderr)
            return
        reason = f"loopkit: the page gate failed ({type(e).__name__}: {e}), so this command is refused at {lv['level']}. Fix the gate (hooks/page_gate.py), then rerun."
    if reason:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                 "permissionDecisionReason": reason}}))


if __name__ == "__main__":
    main()
