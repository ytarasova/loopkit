#!/usr/bin/env python3
"""loopkit shell guard: a PreToolUse hook (Bash) with two refusals.

Reads the hook JSON on stdin. Refuses (exit 0 + a deny JSON on stdout) when
  (a) a `git push` carries --force, -f (also in `-fu`), --force-with-lease[=..], --force-if-includes or a `+refspec`.
      In every session and subagent: it needs no level. `git push origin :old` (a delete) and `--dry-run` pass.
  (b) the session is a level session (L0-L3, see level.py) and the command writes a file through the shell: `sed -i`,
      `perl -i`, a `>` or `>>` redirection into a file, `tee FILE`, `python -c` or `node -e` code that writes a file.
      `/dev/null`, `/dev/stderr`, `/dev/stdout` and fd dups (`2>&1`) are not files.
Anything else, and any internal error, is allowed (exit 0, one line on stderr). Never writes a file. The command is read with
heavy_guard's reader (imported): quotes, comments and heredoc bodies are data; `$( )`, backticks, `bash -c`, `env`,
`cd X &&` and the like are read through. When both refusals hit, (a) is the reason.
"""

import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from heavy_guard import SHELLS, base, entries, extract, loose, prep, strip, unquoted, walk  # noqa: E402
from level import level  # noqa: E402

FORCE = "never force-push without Yana: push a new branch instead, or ask"
WRITE = ("loopkit: files change through the Read, Edit and Write tools, never the shell (the owner: \"this is SOP! not a "
         "one off ask\"). A program's own output file (a test report, a build artifact, a tool's -o) is fine.")
GIT_VALUE = ("-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env")  # git's own options that take a value
NOT_FILES = ("/dev/null", "/dev/stderr", "/dev/stdout")
QUOTED_DEV = re.compile(r"""(['"])/dev/(?:null|stderr|stdout)\1""")
PY_WRITES = re.compile(r"""open\([^)]*['"][wax]\+?b?['"]|\bwrite_text\(|\bwrite_bytes\(""")
NODE_WRITES = re.compile(r"\b(?:writeFile|appendFile|createWriteStream)(?:Sync)?\(")


def force_push(w):
    """Whether w is `git [options] push` with a force flag or a `+refspec`."""
    if base(w[0]) != "git":
        return False
    i = 1
    while i < len(w) and w[i].startswith("-"):
        i += 2 if w[i] in GIT_VALUE else 1
    if w[i:i + 1] != ["push"]:
        return False
    flags = True
    for a in w[i + 1:]:
        if flags and a == "--":
            flags = False
        elif flags and a.startswith("-"):
            if a.startswith("--force") or (not a.startswith("--") and "f" in a):
                return True
        elif a.startswith("+"):
            return True
    return False


def shell_strings(text):
    """The code strings of `bash -c '...'` (and sh, zsh) among the commands of text."""
    try:
        cmds = entries(text)
    except ValueError:
        cmds = loose(text)
    for w in cmds:
        try:
            w = strip(w) if w not in ("(", ")") else None
        except ValueError:
            continue
        if w and base(w[0]) in SHELLS:
            c = next((i for i, x in enumerate(w) if re.fullmatch(r"-[a-zA-Z]*c[a-zA-Z]*", x)), None)
            if c is not None and c + 1 < len(w):
                yield w[c + 1]


def redirects(cmd):
    """Whether cmd has a `>` or `>>` into a file, outside quotes, comments and heredoc bodies; reads `$( )` and `bash -c` too."""
    text, bodies = extract(prep(cmd))
    bare = re.sub(r"\d*>&(?:\d+|-)", " ", unquoted(QUOTED_DEV.sub("/dev/null", text)))
    for m in re.finditer(r"(?<![<>=-])>>?\|?\s*(\S*)", bare):
        target = m.group(1).rstrip(";&|)")
        if target not in NOT_FILES and target[:1] not in ("(", ">"):  # `>(cmd)` is a process substitution
            return True
    return any(redirects(b) for b in bodies) or any(redirects(s) for s in shell_strings(text))


def writes(cmd, cwd):
    """Whether cmd writes a file through the shell."""
    if redirects(cmd):
        return True
    for w, _ in walk(cmd, cwd):
        b, args = base(w[0]), w[1:]
        if b == "sed" and any(re.fullmatch(r"-[nErsuz]*i.*|--in-place.*", a) for a in args):
            return True
        if b == "perl" and any(re.fullmatch(r"-[0-9plnaswWtTuUCDXx]*i.*", a) for a in args):
            return True
        if b == "tee" and any(a and not a.startswith("-") and a not in NOT_FILES for a in args):
            return True
        if re.fullmatch(r"python[\d.]*", b) and "-c" in args and PY_WRITES.search(" ".join(args)):
            return True
        if b == "node" and ("-e" in args or "--eval" in args) and NODE_WRITES.search(" ".join(args)):
            return True
    return False


def judge(cmd, cwd):
    """The refusal reason for cmd, or None."""
    if any(force_push(w) for w, _ in walk(cmd, cwd)):
        return FORCE
    if writes(cmd, cwd) and level(cwd):
        return WRITE
    return None


def main():
    try:
        data = json.load(sys.stdin)
        if data.get("tool_name") != "Bash":
            return
        reason = judge(data["tool_input"]["command"], data.get("cwd") or os.getcwd())
    except Exception as e:  # fail open
        print(f"shell_guard: {type(e).__name__}: {e}; allowing", file=sys.stderr)
        return
    if reason:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                 "permissionDecisionReason": reason}}))


if __name__ == "__main__":
    main()
