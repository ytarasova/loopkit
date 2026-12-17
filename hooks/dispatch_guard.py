#!/usr/bin/env python3
"""loopkit dispatch guard: a PreToolUse hook (Agent, and Task on older builds): a build step names sonnet or haiku.

Reads the hook JSON on stdin. In a level session (L0-L3, see level.py; main thread or subagent) it refuses (exit 0 + a deny
JSON on stdout) an Agent call that is a build step and does not name sonnet or haiku:
  not a build step  a `subagent_type` of Explore, Plan, claude-code-guide, web-fetch or statusline-setup, or a prompt whose
                    OPENING (leading punctuation, then optional "short", "fresh-context", "final", "code", "delta" or
                    "read-only" words, an optional "re-") is review, design, diagnose, investigate, research, explore, audit,
                    plan, debug, root-cause, verify, triage, analyse or "find out". Anything else is a build.
  named             `tool_input.model` holds sonnet or haiku (case ignored). When it is empty, the agent definition's
                    frontmatter `model:` does, read from the first file found of `<repo>/.claude/agents/<type>.md`,
                    `~/.claude/agents/<type>.md`, and for `plugin:name` the newest
                    `~/.claude/plugins/cache/*/<plugin>/*/agents/<name>.md`. No file, `inherit` or opus: not named.
  fork              `subagent_type: "fork"` runs on the session's model whatever it names: refused when that is opus or
                    fable, read from the last real (not `<synthetic>`) assistant model in the tail of `transcript_path`
                    (200 KB, doubled up to 4 MB while it holds none). Unknown: allowed.
A session with no level, and any error (one line on stderr), is allowed. Writes nothing, not even a .pyc.
"""

import sys

sys.dont_write_bytecode = True  # before the imports below: a hook writes no file, not even a .pyc

import glob  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import re  # noqa: E402
import subprocess  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from level import GIT_SECONDS, level  # noqa: E402

EXEMPT = ("Explore", "Plan", "claude-code-guide", "web-fetch", "statusline-setup")
NOT_BUILD = re.compile(r"^\W*(?:(?:short|fresh-context|final|code|delta|read-only)[\s-]+)*(?:re-?)?"
                       r"(review|design|diagnose|investigate|research|explore|audit|plan|debug|root-cause|verify|triage"
                       r"|analy[sz]e|find out)\b", re.I)
NAMED = re.compile(r"sonnet|haiku", re.I)
OPUSLIKE = re.compile(r"opus|fable", re.I)
TAIL, CAP = 200_000, 4_000_000
OWNER = ("The owner: \"can we make sure we don't use opus models for actual buildin\" and \"that should be part of "
         "loopkit\".")
DENY = ("loopkit: a build step must name its model: add model: \"sonnet\" (or \"haiku\" when mechanical) to this Agent call "
        "(or pin it in the agent's definition). Opus and fable are for design, diagnosis and review. " + OWNER)
FORK = ("loopkit: a fork runs on the session's model, which is opus or fable here, whatever model it names: use a sonnet "
        "subagent, not a fork (an Agent call with model: \"sonnet\", or \"haiku\" when mechanical). Opus is for design, "
        "diagnosis and review.")


def session_model(path):
    """The last real assistant message's model in the tail of the JSONL transcript at path, or None."""
    size = TAIL
    while True:
        try:
            with open(path, "rb") as f:
                total = f.seek(0, 2)
                f.seek(max(0, total - size))
                lines = f.read().decode("utf-8", "replace").splitlines()
        except (OSError, TypeError):
            return None
        for line in reversed(lines):  # the first line may be cut: it does not parse and is skipped
            try:
                d = json.loads(line)
                m = d["message"].get("model") if d.get("type") == "assistant" else None
            except (ValueError, AttributeError, KeyError, TypeError):
                continue
            if m and not m.startswith("<"):  # `<synthetic>` is no model
                return m
        if size >= min(total, CAP):
            return None
        size = min(size * 2, CAP)


def pinned(type_, cwd):
    """The `model:` line of the frontmatter of the first agent definition found for type_, or ""."""
    name = type_.split(":")[-1]
    if not re.fullmatch(r"[\w.-]+", name) or (":" in type_ and not re.fullmatch(r"[\w.-]+:[\w.-]+", type_)):
        return ""
    if ":" in type_:
        files = sorted(glob.glob(os.path.join(os.path.expanduser("~"), ".claude", "plugins", "cache", "*",
                                              type_.split(":")[0], "*", "agents", name + ".md")),
                       key=lambda p: os.path.getmtime(os.path.dirname(os.path.dirname(p))), reverse=True)
    else:
        try:
            top = subprocess.run(["git", "-C", cwd, "rev-parse", "--show-toplevel"], capture_output=True, text=True,
                                 timeout=GIT_SECONDS).stdout.strip() or cwd
        except (OSError, subprocess.SubprocessError):
            top = cwd
        files = [os.path.join(top, ".claude", "agents", name + ".md"),
                 os.path.join(os.path.expanduser("~"), ".claude", "agents", name + ".md")]
    for path in files:
        try:
            with open(path, encoding="utf-8") as f:
                if f.readline().strip() != "---":
                    return ""
                for line in f:
                    if line.strip() == "---":
                        return ""
                    m = re.match(r"model:\s*['\"]?([^'\"\s]*)", line)
                    if m:
                        return m.group(1)
                return ""
        except OSError:
            continue
    return ""


def judge(data):
    """The refusal reason for an Agent call, or None."""
    ti = data["tool_input"]
    kind = ti.get("subagent_type") or ""
    if kind in EXEMPT or NOT_BUILD.search(ti.get("prompt") or "") or not level(data.get("cwd") or os.getcwd()):
        return None
    if kind == "fork":  # runs on the session's model, whatever tool_input.model says
        return FORK if OPUSLIKE.search(session_model(data.get("transcript_path")) or "") else None
    cwd = data.get("cwd") or os.getcwd()
    return None if NAMED.search(ti.get("model") or pinned(kind, cwd)) else DENY


def main():
    try:
        data = json.load(sys.stdin)
        reason = judge(data) if data.get("tool_name") in ("Agent", "Task") else None
    except Exception as e:  # fail open
        print(f"dispatch_guard: {type(e).__name__}: {e}; allowing", file=sys.stderr)
        return
    if reason:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                 "permissionDecisionReason": reason}}))


if __name__ == "__main__":
    main()
