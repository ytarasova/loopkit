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

PUNCT = ";&|()<>\n"  # shlex splits these out of words; a token made only of them ends a command or is a redirection
KEYWORDS = {"then", "do", "else", "elif", "if", "while", "until", "!", "{", "}"}
SHELLS = {"bash", "sh", "zsh"}
BUN = {"test", "x", "run", "build", "install", "add", "remove", "pm", "link", "create", "init", "upgrade", "exec",
       "repl", "update", "outdated", "publish", "patch", "why", "audit", "info"}  # `bun <anything else>` runs a script
HEREDOC = re.compile(r"<<(?!<)-?\s*['\"]?(\w+)['\"]?")
# the unparseable-text fallback: one line, gitleaks in command position
HISTORY = re.compile(r"(?m)(?:^|[;&|(])[ \t]*(?:\w+=\S*[ \t]+)*(?:\S*/)?gitleaks[ \t]+(?:-\S+[ \t]+)*(?:detect|git)\b")
NOT_HISTORY = ("--log-opts", "--staged", "--pre-commit", "--no-git")


def prep(cmd):
    """cmd with line continuations joined, heredoc bodies cut (when their terminator is there) and `x` read as $(x)."""
    lines, out, i = cmd.replace("\\\n", " ").split("\n"), [], 0
    while i < len(lines):
        out.append(lines[i])
        m = HEREDOC.search(lines[i])
        if m:
            end = next((j for j in range(i + 1, len(lines)) if lines[j].strip() == m.group(1)), None)
            i = i if end is None else end
        i += 1
    return re.sub(r"`([^`]*)`", r"$(\1)", "\n".join(out))


def entries(cmd):
    """cmd as a list of simple commands (word lists), with "(" and ")" between them; raises ValueError when it does
    not parse. A redirection is dropped with its target and its file-descriptor digit (`2>&1`)."""
    lex = shlex.shlex(prep(cmd).replace("\n", "\n;"), posix=True, punctuation_chars=PUNCT)  # ";" survives a comment
    lex.whitespace, lex.whitespace_split, lex.commenters = " \t\r", True, "#"
    out, cur, skip = [], [], False
    for tok in lex:
        if set(tok) <= set(PUNCT):
            skip = False
            if set(tok) & set("<>") and not set(tok) & set("();\n"):
                if cur and cur[-1].isdigit():
                    cur.pop()
                skip = True
                continue
            for ch in tok:
                if ch not in "<>":
                    out.append(cur) if cur else None
                    cur = []
                    if ch in "()":
                        out.append(ch)
        elif skip:
            skip = False
        else:
            cur.append(tok.replace("\n;", "\n"))
    return out + [cur] if cur else out


def base(w):
    return w.rsplit("/", 1)[-1]


def subs(word):
    """The text inside each $( ) of a word."""
    out, i = [], word.find("$(")
    while i != -1:
        depth, j = 1, i + 2
        while j < len(word) and depth:
            depth += (word[j] == "(") - (word[j] == ")")
            j += 1
        out.append(word[i + 2:j - 1] if depth == 0 else word[i + 2:])
        i = word.find("$(", j)
    return out


def strip(w):
    """w without its leading assignments and wrappers; None when it runs under heavy or is only a lookup."""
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
        elif h in ("timeout", "gtimeout"):
            i = 1
            while i < len(w) and w[i].startswith("-"):
                i += 2 if w[i] in ("-k", "-s") else 1
            w = w[i + 1:]
        elif h == "mise" and w[1:2] in (["exec"], ["x"]) and "--" in w:
            w = w[w.index("--") + 1:]
        elif h in ("time", "command", "exec", "nohup"):
            i = 1
            while i < len(w) and w[i].startswith("-"):
                i += 1
            if h == "command" and {"-v", "-V"} & set(w[1:i]):
                return None
            w = w[i:]
        else:
            return w
    return w


def walk(cmd, cwd):
    """Yield (words, folder) for every effective simple command in cmd; recurse into `sh -c '...'` and $( )."""
    stack = []
    for w in entries(cmd):
        if w == "(":
            stack.append(cwd)
            continue
        if w == ")":
            cwd = stack.pop() if stack else cwd
            continue
        for word in w:
            for inner in subs(word):
                yield from walk(inner, cwd)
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
    """w as written, and with its program found: the basename of the first word, then past an interpreter
    (`node`, `bunx`, `npx`, `bash`, `bun x`, `bun <file>`) to the program it runs, and `bun <script>` as `bun run <script>`.
    So `node /x/.bin/tsc -p a` is `tsc -p a`, and `./scripts/pre-queue.sh` and `bash scripts/pre-queue.sh` are both
    `pre-queue.sh`; `bun run build` has no other form."""
    if not w:
        return [w]
    n = [base(w[0])] + w[1:]
    out, h, i = [w] + ([n] if n != w else []), n[0], 1
    if h == "bun":
        if n[1:2] == ["x"]:
            i = 2
        elif n[1:2] and ("/" in n[1] or n[1].endswith((".js", ".ts", ".mjs", ".cjs"))):
            i = 1
        else:
            return out + ([["bun", "run"] + n[1:]] if n[1:2] and n[1] not in BUN and n[1][0] != "-" else [])
    elif h in ("node", "bunx", "npx") or h in SHELLS:
        while i < len(n) and n[i].startswith("-"):
            i += 1
    else:
        return out
    return out + ([[base(n[i])] + n[i + 1:]] if i < len(n) else [])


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
    except (OSError, ValueError):  # missing, unreadable, or not UTF-8: no list rules (the gitleaks rule stays on)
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
                                "--show-toplevel"], capture_output=True, text=True, timeout=10)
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
        text = prep(cmd)
        for m in HISTORY.finditer(text):
            line = text[text.rfind("\n", 0, m.start()) + 1:(text.find("\n", m.end()) + 1 or len(text) + 1) - 1]
            if not any(f in line for f in NOT_HISTORY):
                return gitleaks_reason()
        return None
    for w, folder in simple:
        if base(w[0]) == "gitleaks" and any(x in ("detect", "git") for x in w[1:]) and not any(
                x.split("=")[0] in NOT_HISTORY for x in w[1:]):
            return gitleaks_reason()
        for repo, lw, text in lines:
            if lw and hit(w, lw) and repo_of(folder)[0] == repo:
                who = os.path.basename(repo_of(folder)[1])
                return (f"`{text}` is on the heavy-check list for this repo: run it as `heavy {who} {shlex.join(w)}` "
                        f"(or `loopkit heavy {who} ...`), so one runs at a time.")
    return None


def gitleaks_reason():
    return ("a full-history gitleaks scan burns every core; scan the branch only: "
            "`/opt/homebrew/bin/gitleaks detect --no-banner --redact --log-opts origin/main..HEAD`, "
            "and under `heavy <who> ...` where the list names the repo.")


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
