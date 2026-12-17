#!/usr/bin/env python3
"""loopkit heavy guard: a PreToolUse hook (Bash) that refuses heavy checks run outside `heavy`.

Reads the hook JSON on stdin. Refuses (exit 0 + a deny JSON on stdout) when
  (a) a simple command starts with a line of <HEAVY_LOCK>.checks whose [repo <path>] section is the repo of its folder, or
  (b) it is a full-history `gitleaks detect` / `gitleaks git` (no --log-opts, --staged, --pre-commit or --no-git).
Anything else, and any internal error, is allowed (exit 0, no output). Never writes a file. It keys on nothing about the
session: no LOOPKIT_LEVEL, LOOPKIT_SESSION or LOOPKIT_PARENT, no agent_id; every session and subagent is judged alike.
"""

import json
import os
import re
import shlex
import subprocess
import sys

SEP = re.compile(r"[;&|()\n]")  # a punctuation token holding one of these ends a simple command
KEYWORDS = {"then", "do", "else", "elif", "if", "while", "until", "!", "{", "}"}
SHELLS = {"bash", "sh", "zsh"}
HISTORY = re.compile(r"(?<![\w-])gitleaks\s+(?:\S+\s+)*?(?:detect|git)\b")
NOT_HISTORY = ("--log-opts", "--staged", "--pre-commit", "--no-git")


def words_of(cmd):
    """The shell words of cmd split into simple commands; raises ValueError when cmd does not parse."""
    lex = shlex.shlex(cmd.replace("`", ";"), posix=True, punctuation_chars=";&|()<>\n")
    lex.whitespace, lex.whitespace_split, lex.commenters = " \t\r", True, ""
    out, cur = [], []
    for tok in lex:
        if SEP.search(tok) and set(tok) <= set(";&|()\n<>"):
            out.append(cur)
            cur = []
        else:
            cur.append(tok)
    return [c for c in out + [cur] if c]


def base(w):
    return w.rsplit("/", 1)[-1]


def strip(w):
    """w without its leading assignments and wrappers; None when it runs under heavy."""
    while w:
        h = base(w[0])
        if w[0] in KEYWORDS or re.match(r"[A-Za-z_]\w*=", w[0]):
            w = w[1:]
        elif h == "heavy" or w[:2] == ["loopkit", "heavy"]:
            return None
        elif h == "env":
            i, pre = 1, []
            while i < len(w) and (w[i].startswith("-") or re.match(r"[A-Za-z_]\w*=", w[i])):
                if w[i] == "-S" and i + 1 < len(w):
                    pre = shlex.split(w[i + 1])
                i += 2 if w[i] in ("-u", "-C", "-S") else 1
            w = pre + w[i:]
        elif h == "nice":
            i = 1
            if i < len(w) and w[i] == "-n":
                i = 3
            elif i < len(w) and w[i].startswith("-"):
                i = 2
            w = w[i:]
        elif h == "timeout":
            i = 1
            while i < len(w) and w[i].startswith("-"):
                i += 2 if w[i] in ("-k", "-s") else 1
            w = w[i + 1:]
        elif h in ("time", "command", "exec"):
            i = 1
            while i < len(w) and w[i].startswith("-"):
                i += 1
            w = w[i:]
        else:
            return w
    return w


def walk(cmd, cwd):
    """Yield (words, folder) for every effective simple command in cmd; recurse into `sh -c '...'`."""
    for w in words_of(cmd):
        w = strip(w)
        if not w:
            continue
        if w[0] == "cd":
            d = os.path.expandvars(os.path.expanduser(w[1])) if len(w) > 1 and w[1] != "-" else None
            if len(w) == 1:
                d = os.path.expanduser("~")
            if d:
                cwd = os.path.normpath(os.path.join(cwd, d))
        elif base(w[0]) in SHELLS:
            i = 1
            while i < len(w) and w[i].startswith("-") and not re.fullmatch(r"-[a-zA-Z]*c[a-zA-Z]*", w[i]):
                i += 2 if w[i] == "-o" else 1
            if i + 1 < len(w) and w[i].startswith("-"):
                yield from walk(w[i + 1], cwd)
                continue
        yield w, cwd


def forms(w):
    """w as written, and with its program found: `node /x/.bin/tsc -p a`, `bunx tsc`, `bun x tsc`, `bun /x/a.ts` read as
    `tsc -p a` / `tsc` / `tsc` / `a.ts`; `bun run build` has no other form."""
    if not w:
        return [w]
    h, i = base(w[0]), 1
    if h == "bun":
        if w[1:2] == ["x"]:
            i = 2
        elif w[1:2] and ("/" in w[1] or w[1].endswith((".js", ".ts", ".mjs", ".cjs"))):
            i = 1
        else:
            return [w]
    elif h in ("node", "bunx", "npx"):
        while i < len(w) and w[i].startswith("-"):
            i += 1
    else:
        return [[h] + w[1:]] if h != w[0] else [w]
    return [w] + ([[base(w[i])] + w[i + 1:]] if i < len(w) else [])


def hit(w, lw):
    """Whether w starts with the line's words; a line ending in ` $` also needs every later word to be an option.
    ponytail: an option's separate value (`--timeout 5000`) counts as an argument, so that form is not matched."""
    exact = lw[-1] == "$"
    lw = lw[:-1] if exact else lw
    return bool(lw) and any(a[:len(b)] == b and (not exact or all(x.startswith("-") for x in a[len(b):]))
                            for a in forms(w) for b in forms(lw))


def checks_list(path):
    """[(repo realpath, line words, line text)] from the checks file; a bad header drops its lines."""
    try:
        text = open(path, encoding="utf-8").read()
    except OSError:
        return []
    out, repo = [], None
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("["):
            m = re.fullmatch(r"\[repo\s+(\S.*?)\]", line)
            p = os.path.expanduser(m.group(1)) if m else ""
            repo = os.path.realpath(p) if os.path.isabs(p) else None
        elif repo:
            try:
                out.append((repo, shlex.split(line), line))
            except ValueError:
                out.append((repo, line.split(), line))
    return out


_git = {}


def repo_of(folder):
    """(main folder of the repo, its worktree's top folder) for folder, or (None, None)."""
    while folder and not os.path.isdir(folder) and folder != os.path.dirname(folder):
        folder = os.path.dirname(folder)
    if folder not in _git:
        try:
            r = subprocess.run(["git", "-C", folder, "rev-parse", "--path-format=absolute", "--git-common-dir",
                                "--show-toplevel"], capture_output=True, text=True, timeout=5)
            common, top = r.stdout.splitlines()[:2]
            _git[folder] = (os.path.realpath(os.path.dirname(common)), top)
        except Exception:
            _git[folder] = (None, None)
    return _git[folder]


def judge(cmd, cwd):
    """The refusal reason for cmd, or None."""
    lines = checks_list(os.path.expanduser(os.environ.get("HEAVY_LOCK", "~/.local/state/ark-heavy.lock")) + ".checks")
    try:
        simple = list(walk(cmd, cwd))
    except ValueError:  # does not parse: fail open, but a full-history gitleaks is still refused
        if HISTORY.search(cmd) and not any(f in cmd for f in NOT_HISTORY):
            return gitleaks_reason()
        return None
    for w, folder in simple:
        if base(w[0]) == "gitleaks" and any(x in ("detect", "git") for x in w[1:]) and not any(
                x.split("=")[0] in NOT_HISTORY for x in w[1:]):
            return gitleaks_reason()
        for repo, lw, text in lines:
            if lw and hit(w, lw) and repo_of(folder)[0] == repo:
                who = os.path.basename(repo_of(folder)[1])
                return (f"`{text}` is a heavy check in {repo}: run it as `heavy {who} {shlex.join(w)}` "
                        f"(or `loopkit heavy {who} ...`), so one runs at a time.")
    return None


def gitleaks_reason():
    return ("a full-history gitleaks scan burns every core; scan the branch only: "
            "`/opt/homebrew/bin/gitleaks detect --no-banner --redact --log-opts origin/main..HEAD`, "
            "and in ark under `heavy <who> ...`.")


def main():
    try:
        data = json.load(sys.stdin)
        if data.get("tool_name") != "Bash":
            return
        reason = judge(data["tool_input"]["command"], data.get("cwd") or os.getcwd())
    except Exception as e:  # fail open
        print(f"heavy_guard: {type(e).__name__}: {e}; allowing", file=sys.stderr)
        return
    if reason:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                 "permissionDecisionReason": "heavy guard: " + reason}}))


if __name__ == "__main__":
    main()
