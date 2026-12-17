#!/usr/bin/env python3
"""loopkit heavy guard: a PreToolUse hook (Bash) that refuses heavy checks run outside `heavy`.

Reads the hook JSON on stdin. Refuses (exit 0 + a deny JSON on stdout) when
  (a) a simple command starts with a line of <HEAVY_LOCK>.checks whose [repo <path>] section is the repo of its folder, or
  (b) it is a full-history `gitleaks detect` / `gitleaks git` (no --log-opts, --staged, --pre-commit or --no-git).
Anything else, and any internal error, is allowed (exit 0, no output). Never writes a file. It keys on nothing about the
session: no LOOPKIT_LEVEL, LOOPKIT_SESSION or LOOPKIT_PARENT, no agent_id; every session and subagent is judged alike.
Text in quotes, in a comment or in a heredoc body is data; `$( )` and backticks outside single quotes are commands.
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
HEREDOC = re.compile(r"<<(?!<)-?\s*\\?(['\"]?)([^\s'\"<>;&|()]+)\1")  # group 2: the terminator word
NOT_HISTORY = ("--log-opts", "--staged", "--pre-commit", "--no-git", "--help", "-h")


def prep(cmd):
    """cmd with line continuations joined and heredoc bodies cut (when their terminator is there)."""
    lines, out, i = cmd.replace("\\\n", " ").split("\n"), [], 0
    while i < len(lines):
        out.append(lines[i])
        last = i
        for m in HEREDOC.finditer(lines[i]):  # one body per heredoc on the line, in order
            end = next((j for j in range(last + 1, len(lines)) if lines[j].strip() == m.group(2)), None)
            last = last if end is None else end
        i = last + 1
    return "\n".join(out)


def close(text, i):
    """The index of the `)` that closes a `$(` whose body starts at i (the end of text when there is none)."""
    depth, q = 1, None
    while i < len(text):
        c = text[i]
        if q == "'":
            q = None if c == "'" else q
        elif c == "\\":
            i += 1
        elif q == '"':
            q = None if c == '"' else q
        elif c in "'\"":
            q = c
        elif c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return len(text)


def extract(text, plain=None):
    """(text with comments cut and every `$( )`, backtick and `$'..'` span masked as X, the bodies of the `$( )` and
    backticks). One pass over the raw text, tracking quotes and backslashes: nothing inside single quotes, or after a
    backslash, is a substitution; a `#` starts a comment only at the start of a word. A `$( )` whose body `plain(body)`
    accepts is masked as `${pf}` (a variable word) instead of X."""
    out, bodies, i, n, q = [], [], 0, len(text), None
    while i < n:
        c = text[i]
        if q == "'":
            q = None if c == "'" else q
        elif c == "\\":
            out.append(text[i:i + 2])
            i += 2
            continue
        elif c == '"':
            q = None if q == '"' else '"'
        elif q is None and c == "'":
            q = "'"
        elif q is None and c == "#" and (i == 0 or text[i - 1] in " \t\n;&|()"):
            while i < n and text[i] != "\n":
                i += 1
            continue
        elif c == "$" and q is None and text[i + 1:i + 2] == "'":
            j = i + 2
            while j < n and text[j] != "'":
                j += 2 if text[j] == "\\" else 1
            out.append("X")
            i = j + 1
            continue
        elif c == "$" and text[i + 1:i + 2] == "(":
            j = close(text, i + 2)
            bodies.append(text[i + 2:j])
            out.append("${pf}" if plain and plain(text[i + 2:j]) else "X")
            i = j + 1
            continue
        elif c == "`":
            j = i + 1
            while j < n and text[j] != "`":
                j += 2 if text[j] == "\\" else 1
            bodies.append(re.sub(r"\\([`\\$])", r"\1", text[i + 1:j]))
            out.append("X")
            i = j + 1
            continue
        out.append(c)
        i += 1
    return "".join(out), bodies


def unquoted(text):
    """text without what is inside quotes (an unclosed quote runs to the end)."""
    out, q, i = [], None, 0
    while i < len(text):
        c = text[i]
        if q:
            if c == "\\" and q == '"':
                i += 1
            elif c == q:
                q = None
        elif c == "\\":
            i += 1
        elif c in "'\"":
            q = c
        else:
            out.append(c)
        i += 1
    return "".join(out)


def fd_marked(text):
    """text with each file-descriptor digit that touches its redirection operator (`2>`, `3<`) outside quotes replaced
    by \\x01; a number set apart (`kill 0 >f`) is an argument, not a descriptor."""
    out, q, i, n = [], None, 0, len(text)
    while i < n:
        c = text[i]
        if q:
            if c == "\\" and q == '"':  # `\"` inside double quotes does not close them
                out.append(text[i:i + 2])
                i += 2
                continue
            q = None if c == q else q
        elif c == "\\":
            out.append(text[i:i + 2])
            i += 2
            continue
        elif c in "'\"":
            q = c
        elif c.isdigit() and (i == 0 or text[i - 1] in " \t\n;&|()"):
            j = i
            while j < n and text[j].isdigit():
                j += 1
            if j < n and text[j] in "<>":
                out.append("\x01")
                i = j
                continue
        out.append(c)
        i += 1
    return "".join(out)


def entries(text):
    """text as a list of simple commands (word lists), with "(" and ")" between them; raises ValueError when it does
    not parse. A redirection is dropped with its target and its file-descriptor digit (`2>&1`, not `0 >f`)."""
    text = fd_marked(text)
    lex = shlex.shlex(text, posix=True, punctuation_chars=PUNCT)
    lex.whitespace, lex.whitespace_split, lex.commenters = " \t\r", True, ""
    out, cur, skip = [], [], False
    for tok in lex:
        if set(tok) <= set(PUNCT):
            skip = False
            if set(tok) & set("<>") and not set(tok) & set("();\n"):
                if cur and cur[-1] == "\x01":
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
            cur.append(tok)
    return out + [cur] if cur else out


def loose(text):
    """What entries() cannot parse, read word by word: the text outside quotes, split on whitespace and ; & | ( ) `."""
    return [p.split() for p in re.split(r"[;&|()`\n]", unquoted(text)) if p.split()]


def base(w):
    return w.rsplit("/", 1)[-1]


def strip(w, into_heavy=False):
    """w without its leading assignments and wrappers; None when it runs under heavy or is only a lookup. With
    into_heavy, `heavy <who>` and `loopkit heavy <who>` are wrappers too (`heavy status` is still nothing)."""
    while w:
        h = base(w[0])
        if w[0] in KEYWORDS or re.match(r"[A-Za-z_]\w*=", w[0]):
            w = w[1:]
        elif h == "heavy" or w[:2] == ["loopkit", "heavy"]:
            k = 1 + (w[0] == "loopkit")
            if not into_heavy or w[k:k + 1] == ["status"]:
                return None
            w = w[k + 1:]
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
                i += 2 if w[i] in ("-k", "-s", "--signal", "--kill-after") else 1
            w = w[i + 1:]
        elif h == "mise" and w[1:2] in (["exec"], ["x"]) and "--" in w:
            w = w[w.index("--") + 1:]
        elif h in ("time", "command", "exec", "nohup"):
            i = 1
            while i < len(w) and w[i].startswith("-"):
                i += 2 if h == "exec" and w[i] == "-a" else 1
            if h == "command" and {"-v", "-V"} & set(w[1:i]):
                return None
            w = w[i:]
        else:
            return w
    return w


def quiet(cmd, cwd, into_heavy=False):
    """The commands of cmd (walk), or none when a word in it (an `env -S` string) does not parse."""
    try:
        return list(walk(cmd, cwd, into_heavy))
    except ValueError:
        return []


def walk(cmd, cwd, into_heavy=False):
    """Yield (words, folder) for every effective simple command in cmd; recurse into `sh -c '...'` and `$( )`."""
    text, bodies = extract(prep(cmd))
    for b in bodies:
        yield from quiet(b, cwd, into_heavy)
    try:
        cmds = entries(text)
    except ValueError:  # does not parse (an unclosed quote): read what is outside quotes word by word
        cmds = loose(text)
    stack = []
    for w in cmds:
        if w == "(":
            stack.append(cwd)
            continue
        if w == ")":
            cwd = stack.pop() if stack else cwd
            continue
        try:
            w = strip(w, into_heavy)
        except ValueError:
            continue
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
                yield from quiet(w[i + 1], cwd, into_heavy)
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
GIT_VARS = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR")  # would point git at another repo


def repo_of(folder):
    """(main folder of the repo, its worktree's top folder) for folder, or (None, None)."""
    while folder and not os.path.isdir(folder) and folder != os.path.dirname(folder):
        folder = os.path.dirname(folder)
    if folder not in _git:
        try:
            r = subprocess.run(["git", "-C", folder, "rev-parse", "--path-format=absolute", "--git-common-dir",
                                "--show-toplevel"], capture_output=True, text=True, timeout=10,
                               env={k: v for k, v in os.environ.items() if k not in GIT_VARS})
            common, top = r.stdout.splitlines()[:2]
            _git[folder] = (os.path.realpath(os.path.dirname(common)), top)
        except Exception:
            _git[folder] = (None, None)
    return _git[folder]


def by_path(folder, repos):
    """(repo, worktree's top folder) when folder is a repo, under it, or under `<repo>.worktrees/`; else None.
    Decided from the path alone, so a slow git cannot change it. repos are realpaths; folder is resolved here."""
    folder = os.path.realpath(folder)  # a folder that does not exist yet resolves too, so no walk up is needed
    fold = str.lower if sys.platform == "darwin" else str  # macOS file systems ignore case
    f = fold(folder)
    for repo in repos:
        r = fold(repo)
        if f == r or f.startswith(r + "/"):
            return repo, repo
        if f.startswith(r + ".worktrees/"):
            top, wts = folder, folder[:len(repo) + 10]  # wts: `<repo>.worktrees` as the folder spells it
            while len(top) > len(wts) and not os.path.exists(os.path.join(top, ".git")):  # the worktree: the nearest folder with a .git
                top = os.path.dirname(top)
            if len(top) <= len(wts):  # none has one: the path under .worktrees names it
                top = os.path.join(wts, folder[len(wts) + 1:].replace("/", "-"))
            return repo, top
    return None


INFO_V = {"tsc", "node", "bun", "npm", "npx", "make", "yarn", "pnpm"}  # programs whose `-v` is a version


def info(w):
    """Whether w only asks a program for its version or help, which runs nothing heavy. Two shapes, nothing else:
    (a) `[program, flag]`: no shell, no path (a script may ignore its flag), `-v` only for a program in INFO_V;
    (b) `[node|bun|bunx|npx (bun x), target, flag]` with the target's basename in INFO_V (`node /x/.bin/tsc -v`)."""
    if len(w) < 2 or w[-1] not in ("--version", "-v", "--help", "-h"):
        return False
    if len(w) == 2:
        return "/" not in w[0] and w[0] not in SHELLS and (w[1] != "-v" or w[0] in INFO_V)
    mid = w[1:-1]
    if w[0] == "bun" and mid[:1] == ["x"]:
        mid = mid[1:]
    return w[0] in ("node", "bun", "bunx", "npx") and len(mid) == 1 and base(mid[0]) in INFO_V


def judge(cmd, cwd):
    """The refusal reason for cmd, or None."""
    default = "~/.local/state/ark-heavy.lock"
    lines = checks_list(os.path.expanduser(os.environ.get("HEAVY_LOCK") or default) + ".checks")
    for w, folder in walk(cmd, cwd):
        if base(w[0]) == "gitleaks" and next((x for x in w[1:] if not x.startswith("-")), "") in ("detect", "git") \
                and not any(x.split("=")[0] in NOT_HISTORY for x in w[1:]):  # the subcommand: the first word that is no option
            return gitleaks_reason()
        if info(w):
            continue
        where = None  # (repo, top), found only if a line matches: the path first, git only when no listed repo's path decides
        for repo, lw, text in lines:
            if lw and hit(w, lw):
                where = where or by_path(folder, sorted({r for r, _, _ in lines}, key=len, reverse=True)) or repo_of(folder)
                if where[0] != repo:
                    continue
                who = os.path.basename(where[1])
                return (f"`{text}` is on the heavy-check list for this repo: run it as `heavy {who} {shlex.join(w)}` "
                        f"so one runs at a time.")
    return None


def gitleaks_reason():
    return ("a full-history gitleaks scan burns every core; scan the branch only: "
            "`gitleaks detect --no-banner --redact --log-opts origin/main..HEAD` (the full path on macOS with Homebrew "
            "is `/opt/homebrew/bin/gitleaks`), and under `heavy <who> ...` where the list names the repo.")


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
