#!/usr/bin/env python3
"""loopkit dispatch guard: a PreToolUse hook (Agent, and Task on older builds): a build step does not run on opus or fable.

Reads the hook JSON on stdin. Refuses (exit 0 + a deny JSON on stdout) when, in a level session (L0-L3, see level.py; main
thread or subagent), an Agent call's model matches /opus|fable/i and the call is a build step: a `subagent_type` other than
Explore or Plan whose prompt's first 400 characters name no review, design, diagnosis or the like. The model is
`tool_input.model`, else the session's: the last assistant message's `message.model` in the last 200 KB of `transcript_path`.
No model known, no level, or any error: allowed (an error leaves one line on stderr). Writes nothing, not even a .pyc.
"""

import sys

sys.dont_write_bytecode = True  # before the imports below: a hook writes no file, not even a .pyc

import json  # noqa: E402
import os  # noqa: E402
import re  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from level import level  # noqa: E402

OPUSLIKE = re.compile(r"opus|fable", re.I)
NOT_BUILD = re.compile(r"\b(review|design|diagnose|investigate|research|explore|audit|plan)", re.I)
TAIL = 200_000
DENY = ("loopkit: a build step does not run on opus or fable. The owner: \"can we make sure we don't use opus models for "
        "actual buildin\" and \"that should be part of loopkit\". Dispatch it with model: \"sonnet\" (or \"haiku\" when "
        "mechanical); opus is for design, diagnosis and review.")


def session_model(path):
    """The last assistant message's model in the last TAIL bytes of the JSONL transcript at path, or None."""
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - TAIL))
            lines = f.read().decode("utf-8", "replace").splitlines()
    except (OSError, TypeError):
        return None
    for line in reversed(lines):  # the first line may be cut: it does not parse and is skipped
        try:
            d = json.loads(line)
            if d.get("type") == "assistant" and d["message"].get("model"):
                return d["message"]["model"]
        except (ValueError, AttributeError, KeyError):
            continue
    return None


def main():
    try:
        data = json.load(sys.stdin)
        ti = data["tool_input"]
        if data.get("tool_name") not in ("Agent", "Task") or ti.get("subagent_type") in ("Explore", "Plan") \
                or NOT_BUILD.search((ti.get("prompt") or "")[:400]):
            return
        if not OPUSLIKE.search(ti.get("model") or session_model(data.get("transcript_path")) or "") \
                or not level(data.get("cwd") or os.getcwd()):
            return
    except Exception as e:  # fail open
        print(f"dispatch_guard: {type(e).__name__}: {e}; allowing", file=sys.stderr)
        return
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                             "permissionDecisionReason": DENY}}))


if __name__ == "__main__":
    main()
