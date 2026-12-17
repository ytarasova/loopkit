#!/usr/bin/env python3
"""loopkit dispatch guard: a PreToolUse hook (Agent, and Task on older builds): an opus session names its subagents' models.

Reads the hook JSON on stdin. In an L2 or L3 session (see level.py; main thread or subagent) whose own model is opus or
fable, it refuses (exit 0 + a deny JSON on stdout) an Agent call that names no model, so a dispatch never inherits opus by
default. The prompt is never read.
  session model    the last real (not `<synthetic>`) assistant `message.model` in the tail of `transcript_path` (200 KB,
                   doubled up to 4 MB while it holds none). Unknown or not opus or fable: allowed.
  named            `tool_input.model` is set (any model: a deliberate choice), or, when it is empty, the agent definition's
                   frontmatter `model:` is set and is not `inherit`, read from the first file found of
                   `<repo>/.claude/agents/<type>.md`, `~/.claude/agents/<type>.md`, and for `plugin:name` the newest
                   `~/.claude/plugins/cache/*/<plugin>/*/agents/<name>.md`.
  exempt types     Explore, Plan, claude-code-guide, web-fetch and statusline-setup run on their own model: allowed.
  fork             `subagent_type: "fork"` runs on the session's model whatever it names: every fork is refused.
L0, L1, no level, and any error (one line on stderr) are allowed. Writes nothing, not even a .pyc.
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
OPUSLIKE = re.compile(r"opus|fable", re.I)
TAIL, CAP = 200_000, 4_000_000
DENY = "name the model: model: \"sonnet\" for a build, \"opus\" for review, design or diagnosis"
FORK = ("a fork runs on this session's opus model: dispatch a named agent instead (model: \"sonnet\" for a build, "
        "\"opus\" for review)")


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
    kind, cwd = ti.get("subagent_type") or "", data.get("cwd") or os.getcwd()
    if kind in EXEMPT or (ti.get("model") and kind != "fork"):  # a fork ignores its model: it is judged below
        return None
    lv = level(cwd)
    if not lv or lv["level"] not in ("L2", "L3") or not OPUSLIKE.search(session_model(data.get("transcript_path")) or ""):
        return None
    if kind == "fork":
        return FORK
    return None if pinned(kind, cwd) not in ("", "inherit") else DENY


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
