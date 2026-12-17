#!/usr/bin/env python3
"""loopkit dispatch guard: a PreToolUse hook (Agent, and Task on older builds): in a level session every dispatch names its
model, the model is opus, sonnet or haiku, and a dispatch on opus says what it is for.

Reads the hook JSON on stdin. In a level session (L0 to L3, see level.py; main thread or subagent), whatever the session's
model, it refuses (exit 0 + a deny JSON on stdout):
  1. an Agent call that names no model, of any type (Explore, Plan, claude-code-guide, web-fetch, statusline-setup and
     general-purpose included): pick sonnet or haiku for reads and builds, opus only for real design or review;
  2. an effective model that is not opus, sonnet or haiku: "the owner allows opus, sonnet and haiku only; name one of them";
  3. a dispatch on opus without a `tool_input.description` that starts with review, design, diagnose, research, audit or
     verify (first word, case-insensitive, leading punctuation stripped). The prompt is never read.
  effective model  the first of: `CLAUDE_CODE_SUBAGENT_MODEL` when `CLAUDE_CODE_SUBAGENT_MODEL_FORCE=1` (any non-fork call);
                   `tool_input.model`; the agent definition's frontmatter `model:` (not `inherit`), read by FILE name
                   (`<type>.md`, not the frontmatter `name:`) from the first file found of `<repo>/.claude/agents/`,
                   `~/.claude/agents/`, and for `plugin:name` the newest `~/.claude/plugins/cache/*/<plugin>/*/agents/<name>.md`;
                   `CLAUDE_CODE_SUBAGENT_MODEL` (not `inherit`; an `inherit` pin wins over it). Each of these counts as
                   naming the model. A model is allowed when it is an alias (opus, sonnet, haiku) or claude-(opus|sonnet|haiku)-...,
                   a dated id included, in any case.
  fork             `subagent_type: "fork"` names nothing and runs on the session's model: that model is the effective one.
                   The last real (not `<synthetic>`) assistant `message.model` in the tail of `transcript_path` (200 KB,
                   doubled up to 4 MB while it holds none); for a subagent's call (`agent_id`), its own transcript
                   `<transcript_path without .jsonl>/subagents/agent-<id>.jsonl` when that file exists. Unknown: allowed,
                   with one line on stderr.
No level (the owner's own sessions) and any error (one line on stderr) are allowed. Writes nothing, not even a .pyc.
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

MODEL = r"(?:opus|sonnet|haiku|claude-(?:opus|sonnet|haiku)-[\w.-]+)(?:\[\w+\])?"  # an alias, or a full id (dated too)
ALLOWED = re.compile(MODEL, re.I)
OPUS = re.compile(r"(?:claude-)?opus\b", re.I)
TAIL, CAP = 200_000, 4_000_000
DENY = ("name the model: model: \"sonnet\" or \"haiku\" for a build or a read, \"opus\" only for real design or review "
        "(every dispatch names its model, whatever its type)")
NOT_ALLOWED = "the owner allows opus, sonnet and haiku only; name one of them"
OPUS_WORDS = ("review", "design", "diagnose", "diagnosis", "research", "audit", "verify")
DESC = ("start the description with review/design/diagnose/research/audit/verify, or use model: \"sonnet\" for a build "
        "(e.g. \"Review: owner read of <goal>\", \"Verify: UX walk of <flow>\")")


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
    part = r"[\w-][\w.-]*"  # no leading dot: `..` is no name
    if not re.fullmatch(part, name) or (":" in type_ and not re.fullmatch(f"{part}:{part}", type_)):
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
                if f.readline().lstrip("\ufeff").strip() != "---":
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


def described(ti):
    """True when the description's first word (leading punctuation stripped) is one of OPUS_WORDS."""
    d = ti.get("description")
    m = re.match(r"\W*(\w+)", d) if isinstance(d, str) else None
    return bool(m) and m.group(1).lower() in OPUS_WORDS


def own_session_model(data):
    """The session's model: a subagent's own transcript beside the parent's when it exists, else the parent's tail."""
    path, aid = data.get("transcript_path"), str(data.get("agent_id") or "")
    if re.fullmatch(r"[\w-]+", aid) and isinstance(path, str):
        own = os.path.join(os.path.splitext(path)[0], "subagents", f"agent-{aid}.jsonl")
        path = own if os.path.exists(own) else path
    return session_model(path)


def effective(data, kind, cwd, fork):
    """The model the call runs on, and whether the call names one: explicit, agent pin, env var; a fork runs on the session's.
    CLAUDE_CODE_SUBAGENT_MODEL_FORCE=1 puts any non-fork call on the env var. (None, False) = a call that names none."""
    model = data["tool_input"].get("model")
    env = os.environ.get("CLAUDE_CODE_SUBAGENT_MODEL", "")
    if fork:
        return own_session_model(data), True
    pin = pinned(kind, cwd)
    if os.environ.get("CLAUDE_CODE_SUBAGENT_MODEL_FORCE") == "1" and env.lower() not in ("", "inherit"):
        return env, True
    if model and isinstance(model, str):  # any other value counts as none
        return model, True
    if pin not in ("", "inherit"):
        return pin, True
    if pin == "" and env.lower() not in ("", "inherit"):  # an `inherit` pin wins over the variable
        return env, True
    return None, False


def judge(data):
    """The refusal reason for an Agent call, or None."""
    ti = data["tool_input"]
    kind, cwd = str(ti.get("subagent_type") or ""), data.get("cwd") or os.getcwd()
    fork = kind.lower() == "fork"
    if not level(cwd):  # L0 to L3 are judged alike; no level (the owner's own sessions) is untouched
        return None
    eff, named = effective(data, kind, cwd, fork)
    if not named:
        return DENY
    if eff is None:  # only a fork in a session whose model the transcript does not show
        print("dispatch_guard: the session's model is unknown; allowing the fork", file=sys.stderr)
        return None
    if not ALLOWED.fullmatch(eff.strip()):
        return NOT_ALLOWED
    return DESC if OPUS.match(eff.strip()) and not described(ti) else None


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
