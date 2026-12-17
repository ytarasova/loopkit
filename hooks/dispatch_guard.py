#!/usr/bin/env python3
"""loopkit dispatch guard: a PreToolUse hook (Agent, and Task on older builds): an opus session names its subagents' models,
and a dispatch on opus says what it is for.

Reads the hook JSON on stdin. In an L2 or L3 session (see level.py; main thread or subagent) whose own model is opus or
fable, it refuses (exit 0 + a deny JSON on stdout) an Agent call that names no model, so a dispatch never inherits opus by
default. Whatever the session's model, a dispatch ON OPUS or fable (an explicit `tool_input.model` of opus or fable, an
unnamed one whose type's agent file pins opus or fable, or a fork in an opus or fable session) is refused unless its
`tool_input.description` starts with review, design, diagnose, research, audit or verify (first word, case-insensitive,
leading punctuation stripped). The prompt is never read.
  session model    the last real (not `<synthetic>`) assistant `message.model` in the tail of `transcript_path` (200 KB,
                   doubled up to 4 MB while it holds none); for a subagent's call (`agent_id`), its own transcript
                   `<transcript_path without .jsonl>/subagents/agent-<id>.jsonl` when that file exists. Unknown or not
                   opus or fable: allowed.
  named            `tool_input.model` is set (any model: a deliberate choice), or, when it is empty, the agent definition's
                   frontmatter `model:` is set and is not `inherit`, read by FILE name (`<type>.md`, not the frontmatter
                   `name:`) from the first file found of `<repo>/.claude/agents/`, `~/.claude/agents/`, and for
                   `plugin:name` the newest `~/.claude/plugins/cache/*/<plugin>/*/agents/<name>.md`; or the type has no
                   pin and `CLAUDE_CODE_SUBAGENT_MODEL` is set to something other than `inherit`, opus or fable; or
                   `CLAUDE_CODE_SUBAGENT_MODEL_FORCE=1` with that variable naming sonnet or haiku (any non-fork call).
                   An `inherit` pin wins over the variable, unless it is forced.
  exempt types     Explore, Plan, claude-code-guide, web-fetch and statusline-setup are allowed by design (read-only
                   helpers; Plan and Explore may run on opus).
  fork             `subagent_type: "fork"` runs on the session's model whatever it names: in an opus or fable session it
                   is on opus, so it needs a description of the six words; in any other session it is allowed.
L0, L1, no level, and any error (one line on stderr) are allowed. Writes nothing, not even a .pyc.
"""

import sys

sys.dont_write_bytecode = True  # before the imports below: a hook writes no file, not even a .pyc

import glob  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import re  # noqa: E402
import stat  # noqa: E402
import subprocess  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from level import GIT_SECONDS, level  # noqa: E402

EXEMPT = ("explore", "plan", "claude-code-guide", "web-fetch", "statusline-setup")  # compared in lower case
OPUSLIKE = re.compile(r"opus|fable", re.I)
TAIL, CAP = 200_000, 4_000_000
DENY = "name the model: model: \"sonnet\" for a build, \"opus\" for review, design or diagnosis"
OPUS_WORDS = ("review", "design", "diagnose", "diagnosis", "research", "audit", "verify")
DESC = ("start the description with review/design/diagnose/research/audit/verify, or use model: \"sonnet\" for a build "
        "(e.g. \"Review: owner read of <goal>\", \"Verify: UX walk of <flow>\")")


def session_model(path):
    """The last real assistant message's model in the tail of the JSONL transcript at path, or None."""
    size = TAIL
    while True:
        try:
            fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)  # a FIFO swapped in after a stat would block a plain open
            with os.fdopen(fd, "rb") as f:  # closes fd on every path from here
                if not stat.S_ISREG(os.fstat(fd).st_mode):  # /dev/zero or a FIFO: seek says 0, read never ends
                    return None
                total = f.seek(0, 2)
                f.seek(max(0, total - size))
                lines = f.read(size).decode("utf-8", "replace").splitlines()
        except (OSError, TypeError, ValueError):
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


def judge(data):
    """The refusal reason for an Agent call, or None."""
    ti = data["tool_input"]
    kind, cwd = str(ti.get("subagent_type") or ""), data.get("cwd") or os.getcwd()
    fork, model = kind.lower() == "fork", ti.get("model")
    if kind.lower() in EXEMPT:
        return None
    lv = level(cwd)
    if not lv or lv["level"] not in ("L2", "L3"):
        return None
    env_var = os.environ.get("CLAUDE_CODE_SUBAGENT_MODEL", "")
    forced = not fork and os.environ.get("CLAUDE_CODE_SUBAGENT_MODEL_FORCE") == "1" and bool(OPUSLIKE.search(env_var))
    if model and isinstance(model, str) and not fork:  # a fork ignores its model; any other value counts as none
        return DESC if (forced or OPUSLIKE.search(model)) and not described(ti) else None
    path, aid = data.get("transcript_path"), str(data.get("agent_id") or "")
    if re.fullmatch(r"[\w-]+", aid) and isinstance(path, str):  # a subagent: its own transcript beside the parent's
        own = os.path.join(os.path.splitext(path)[0], "subagents", f"agent-{aid}.jsonl")
        path = own if os.path.exists(own) else path
    opus = bool(OPUSLIKE.search(session_model(path) or ""))
    if fork:  # runs on the session's model
        return DESC if opus and not described(ti) else None
    env, pin = env_var, pinned(kind, cwd)
    if os.environ.get("CLAUDE_CODE_SUBAGENT_MODEL_FORCE") == "1" and re.search(r"sonnet|haiku", env, re.I):
        return None  # the variable forces every subagent's model
    if pin not in ("", "inherit"):  # a pin wins over the variable, and `inherit` is a pin
        return DESC if (forced or OPUSLIKE.search(pin)) and not described(ti) else None
    if not opus and (forced or (pin == "" and OPUSLIKE.search(env))):  # the variable puts it on opus; an opus session
        return None if described(ti) else DESC  # is judged by the no-model rule below
    if not opus or (pin == "" and env.lower() not in ("", "inherit") and not OPUSLIKE.search(env)):
        return None
    return DENY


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
