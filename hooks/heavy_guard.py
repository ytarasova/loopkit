#!/usr/bin/env python3
"""loopkit heavy guard: a PreToolUse hook (Bash) that refuses heavy checks run outside `heavy`.

Reads the hook JSON on stdin. Refuses (exit 0 + a deny JSON on stdout) when
  (a) a simple command starts with a line of <HEAVY_LOCK>.checks whose [repo <path>] section is the repo of its folder, or
  (b) it is a full-history `gitleaks detect` / `gitleaks git` (no --log-opts, --staged, --pre-commit or --no-git).
Anything else, and any internal error, is allowed (exit 0, no output). Never writes a file. It keys on nothing about the
session: no LOOPKIT_LEVEL, LOOPKIT_SESSION or LOOPKIT_PARENT, no agent_id; every session and subagent is judged alike.
The one exception: a command over MAX_BYTES is refused at a level (L0 to L3), and with no level only its first MAX_BYTES are judged.
Text in quotes, in a comment or in a heredoc body is data; `$( )` and backticks outside single quotes are commands.
"""

import functools
import json
import os
import re
import shlex
import subprocess
import sys

try:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from level import level  # pyright: ignore[reportAssignmentType]  # the fallback below is the same call that answers None
except Exception:  # no level reader: no level, as before
    def level(cwd):
        return None

PUNCT = ";&|()<>\n"  # shlex splits these out of words; a token made only of them ends a command or is a redirection
KEYWORDS = {"then", "do", "else", "elif", "if", "while", "until", "!", "{", "}"}
SHELLS = {"bash", "sh", "zsh", "dash", "ksh"}
SHELL_WORD = re.compile(r"\b(?:%s)\b" % "|".join(sorted(SHELLS)))  # a cheap test before a line is parsed for its shell
CFLAG = re.compile(r"-[a-zA-Z]*c[a-zA-Z]*")
XARGS_VALUE = {"-n", "-I", "-L", "-P", "-d", "-a", "-s", "-E", "--max-args", "--max-procs", "--max-lines", "--delimiter",
               "--arg-file", "--max-chars", "--eof"}  # xargs's own options that take a separate value
SUDO_VALUE = {"-u", "-g", "-h", "-p", "-C", "-D", "-r", "-t", "-U", "-T", "-R"}
WATCH_VALUE = {"-n", "--interval"}
PARALLEL_VALUE = {"-j", "-n", "-N", "-L", "-S", "-a", "-d", "--jobs", "--max-args", "--sshlogin", "--arg-file", "--delimiter",
                  "--colsep"}
SSH_VALUE = set("-" + c for c in "plioFJLRDbcEeImOSWwBQP")
MASK, QMASK = "\u2460", "\u2461"  # what extract leaves for a `$( )`/backtick and for a `$'..'`: letters (\w) no command is named
UV_VALUE = {"--with", "--python", "-p", "--project", "--directory", "--env-file", "--extra", "--group"}  # `uv run` options likewise
BUN = {"test", "x", "run", "build", "install", "add", "remove", "pm", "link", "create", "init", "upgrade", "exec",
       "repl", "update", "outdated", "publish", "patch", "why", "audit", "info"}  # `bun <anything else>` runs a script
HEREDOC = re.compile(r"<<(?!<)-?\s*\\?(['\"]?)([^\s'\"<>;&|()]+)\1")  # group 2: the terminator word
HERESTRING = re.compile(r"""<<<\s*('[^']*'|"[^"]*"|[^\s;&|()<>]+)""")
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


def extract(text):
    """(text with comments cut and every `$( )`, backtick and `$'..'` span masked as X, the bodies of the `$( )` and
    backticks). One pass over the raw text, tracking quotes and backslashes: nothing inside single quotes, or after a
    backslash, is a substitution; a `#` starts a comment only at the start of a word."""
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
            out.append(QMASK)  # its own mask: `$'..'` is a string, not a substitution whose body is walked
            i = j + 1
            continue
        elif c == "$" and text[i + 1:i + 2] == "(":
            j = close(text, i + 2)
            bodies.append(text[i + 2:j])
            out.append(MASK)
            i = j + 1
            continue
        elif c == "`":
            j = i + 1
            while j < n and text[j] != "`":
                j += 2 if text[j] == "\\" else 1
            bodies.append(re.sub(r"\\([`\\$])", r"\1", text[i + 1:j]))
            out.append(MASK)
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


@functools.lru_cache(maxsize=8)  # the walk and the redirect check read the same text; callers only read the result
def entries(text, pipes=False):
    """text as a list of simple commands (word lists), with "(" and ")" between them, and with pipes "|" where a `|` or
    `|&` ends a command; raises ValueError when it does not parse. A redirection is dropped with its target and its
    file-descriptor digit (`2>&1`)."""
    lex = shlex.shlex(text, posix=True, punctuation_chars=PUNCT)
    lex.whitespace, lex.whitespace_split, lex.commenters = " \t\r", True, ""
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
            if pipes and tok in ("|", "|&"):
                out.append("|")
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


def after_options(w, value):
    """The index in w of the first word after w[0]'s options: an option in `value` takes the next word too, `--` ends them."""
    i = 1
    while i < len(w) and w[i].startswith("-"):
        if w[i] == "--":
            return i + 1
        i += 2 if w[i] in value else 1
    return i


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
        elif h == "uv" and w[1:2] == ["run"]:
            i = 2
            while i < len(w) and w[i].startswith("-"):
                i += 2 if w[i] in UV_VALUE else 1
            w = w[i:]
        elif h == "mise" and w[1:2] in (["exec"], ["x"]) and "--" in w:
            w = w[w.index("--") + 1:]
        elif h in ("sudo", "doas"):
            w = w[after_options(w, SUDO_VALUE):]
        elif h in ("time", "command", "exec", "nohup", "setsid", "builtin"):
            i = 1
            while i < len(w) and w[i].startswith("-"):
                i += 2 if h == "exec" and w[i] == "-a" else 1
            if h == "command" and {"-v", "-V"} & set(w[1:i]):
                return None
            w = w[i:]
        else:
            return w
    return w


def heredocs(cmd):
    """(the line's text before the `<<`, the body) for each heredoc of cmd whose terminator is there (as prep reads them),
    and, for each here-string `<<< word`, (the text before it, the word unquoted): a script fed to stdin like a heredoc."""
    lines, i = cmd.replace("\\\n", " ").split("\n"), 0
    while i < len(lines):
        last = i
        for m in HERESTRING.finditer(lines[i]):
            t = m.group(1)
            yield lines[i][:m.start()], t[1:-1] if t[:1] in ("'", '"') else t
        for m in HEREDOC.finditer(lines[i]):
            end = next((j for j in range(last + 1, len(lines)) if lines[j].strip() == m.group(2)), None)
            if end is not None:
                yield lines[i][:m.start()], "\n".join(lines[last + 1:end])
                last = end
        i = last + 1


@functools.lru_cache(maxsize=64)  # walk and the shell guard ask about the same heredoc lines
def last_command(before):
    """The words of the last command in `before` (the text in front of a `<<`), wrappers stripped, else None."""
    text, _ = extract(before)
    try:
        cmds = entries(text)
    except ValueError:
        cmds = loose(text)
    cmds = [c for c in cmds if c not in ("(", ")")]
    try:
        return strip(cmds[-1], True) if cmds else None
    except ValueError:
        return None


def c_string(w):
    """The code string of the shell command w (`bash -c '...'`, any option cluster holding c), else None."""
    i = 1
    while i < len(w) and w[i].startswith("-") and not CFLAG.fullmatch(w[i]):
        i += 2 if w[i] == "-o" else 1
    return w[i + 1] if i + 1 < len(w) and w[i].startswith("-") else None


def reads_stdin(w):
    """Whether the shell command w (no -c) reads its script from stdin: no file argument, or `-s`."""
    pos, s, i = [], False, 1
    while i < len(w):
        if w[i] == "-o":
            i += 1  # its value
        elif w[i] == "-s":
            s = True
        elif not w[i].startswith("-"):
            pos.append(w[i])
        i += 1
    return not pos or s


def heredoc_scripts(cmd):
    """The body of each heredoc of cmd that is fed to a shell as its script (`bash <<EOF`, `sh -s <<'EOF'`)."""
    for before, body in heredocs(cmd):
        if not SHELL_WORD.search(before):
            continue
        w = last_command(before)
        if w and base(w[0]) in SHELLS and c_string(w) is None and reads_stdin(w):
            yield body


BARE_EXPANSION = re.compile(r"\$(\{[^}]*\}|[\w@*#?!$-]+)")  # `$X`, `${X}`, `$1`, `$@`: the whole word is an expansion


def unknown(s, subst_ok=False):
    """Whether the command text s starts with an expansion, so the command is not known: a bare `$X`, a `$'..'`
    (QMASK), a `$( )` or backtick (MASK: its output is the command), or any of them followed by other text (`$(a)b`,
    `${PRE}${CMD}`); `$HOME/x.sh` is a path under a variable, which is known enough, and `x=$1 make` is an assignment. With subst_ok, a text made only of
    `$( )` and backticks is known enough: their bodies are walked (`eval "$(ssh-agent -s)"`); what they print is not."""
    words = s.split()
    first = words[0].strip("'\"") if words else ""  # shlex.join quotes a `$X` word
    if first == MASK:
        return not (subst_ok and all(x == MASK for x in words))
    if first.startswith((MASK, QMASK)):
        return True
    m = BARE_EXPANSION.match(first)
    return first.startswith("$") and not (m and first[m.end():m.end() + 1] == "/")


def texts(found):
    """(the command texts of found, "other" when one starts with an expansion and so cannot be read, else "")."""
    return [s for s in found if s.strip()], "other" if any(unknown(s) for s in found) else ""


def ssh_command(w):
    """The remote command text of the ssh command w, joined as ssh sends it, else ''."""
    if base(w[0]) != "ssh":
        return ""
    rest = w[after_options(w, SSH_VALUE):][1:]  # past the options and the host; OpenSSH reads options after the host too, and drops `--`
    return " ".join(rest[after_options(["ssh"] + rest, SSH_VALUE) - 1:]) if rest else ""


def nested(w, prev, fed):
    """(commands, kind) for w, a command that runs other commands given as text: `eval`, `xargs [opts] <cmd>`,
    `sh -c '...'` (bash, zsh, dash, ksh) and a shell that reads its script from a pipe (prev: the words of the command
    that feeds it, None when nothing does; fed: a heredoc already feeds a shell). The commands are texts to read in turn.
    kind is "" when they can be read, else why not: "eval" (`eval "$X"`), "download" (`curl x | sh`), "cat"
    (`cat f | sh`), "pipe" (any other producer, or an echo of an expansion), "other" (`sh -c "$X"`, `trap "$X" EXIT`,
    `ssh host "$CMD"`, `parallel ::: "$@"`)."""
    b = base(w[0])
    if b == "eval":  # HUNK eval: a text of only `$( )` and backticks is read through their bodies, which walk reads
        s = " ".join(w[1:])
        if not s.strip():
            return [], ""
        if set(s.split()) == {MASK}:
            return [], "subst"  # walk makes it "download" when a body fetches (`eval "$(curl u)"`), else readable
        return ([], "eval") if unknown(s) else ([s], "")
    if b == "xargs":
        rest = w[after_options(w, XARGS_VALUE):]
        return ([shlex.join(rest)] if rest else []), ""
    if b == "trap":  # trap [--] 'cmd' SIGNAL...: the body is a command (`-`, an empty body, -p and -l are not)
        a = w[2:] if w[1:2] == ["--"] else w[1:]
        return ([], "") if len(a) < 2 or a[0] in ("", "-") or a[0].startswith("-") else texts([a[0]])
    if b == "find":  # -exec|-execdir|-ok|-okdir cmd... ; or +
        out, j = [], 1
        while j < len(w):  # past each clause once (its own `-exec` is read when the clause is): not exponential in nested `-exec`
            if w[j] in ("-exec", "-execdir", "-ok", "-okdir"):
                end = next((k for k in range(j + 1, len(w)) if w[k] in (";", "+")), len(w))
                if end > j + 1:
                    out.append(shlex.join(w[j + 1:end]))
                j = end
            j += 1
        return texts(out)
    if b == "parallel":  # parallel [opts] cmd... ::: args; with no cmd the args are the commands
        a = w[after_options(w, PARALLEL_VALUE):]
        k = next((k for k, x in enumerate(a) if x.startswith(":::")), len(a))
        if k:
            return texts([a[0] if k == 1 else shlex.join(a[:k])])
        return texts([x for x in a[1:] if not x.startswith(":::")]) if len(a) > 1 else ([], "")
    if b == "watch":
        a = w[after_options(w, WATCH_VALUE):]
        return texts([a[0] if len(a) == 1 else shlex.join(a)]) if a else ([], "")
    if b == "su":  # su [-] [user] -c 'cmd'
        s = next((w[i + 1] for i, x in enumerate(w[:-1]) if x == "--command" or CFLAG.fullmatch(x)), None)
        return ([], "") if s is None else texts([s])
    if b == "ssh":  # HUNK ssh: its remote command is not walked here (it runs elsewhere); the shell guard reads it for force-push
        return [], "other" if unknown(ssh_command(w)) else ""
    if b in SHELLS:
        s = c_string(w)
        if s is not None:  # HUNK bash -c "$CMD": a code string that is a variable is unreadable, like `eval "$X"`
            if set(s.split()) == {MASK}:
                return [], "subst"
            return [s], "other" if unknown(s, True) else ""
        if prev is not None and not fed and reads_stdin(w):
            p = base(prev[0]) if prev else ""
            if p == "echo":
                args = prev[1:]
                while args and re.fullmatch(r"-[neE]+", args[0]):
                    args = args[1:]
                s = " ".join(args)
            elif p == "printf" and len(prev) > 1 and "%" not in prev[1]:
                s = prev[1]
            else:
                return [], "download" if p in ("curl", "wget") else "cat" if p == "cat" else "pipe"
            s = s.replace("\\n", "\n")
            return ([], "pipe") if unknown(s) else ([s] if s.strip() else [], "")
    return [], ""


def fetches(body):
    """Whether the first command of the substitution body is `curl` or `wget` (by basename): its output is a downloaded script."""
    try:
        w = next((w for w, _ in stream(extract(prep(body))[0]) if w not in ("(", ")")), None)
    except ValueError:
        return False
    return bool(w) and base(w[0]) in ("curl", "wget")


def stream(text, into_heavy=False):
    """Yield (w, prev) for each command of text, wrappers stripped (and "(" or ")" with None): prev is the words of the
    command whose output a `|` feeds to w ([] when it is not a plain command), None when no pipe does."""
    try:
        cmds = entries(text, True)
    except ValueError:  # does not parse (an unclosed quote): read what is outside quotes word by word
        cmds = loose(text)
    prev, piped = [], False
    for w in cmds:
        if w == "|":
            piped = True
            continue
        if w in ("(", ")"):
            prev = []
            yield w, None
            continue
        try:
            w = strip(w, into_heavy)
        except ValueError:
            continue
        if w:
            yield w, prev if piped else None
            prev, piped = w, False


MAX_BYTES = 64 * 1024  # a Bash command over this many UTF-8 bytes is not read whole (the longest in a day of sessions: 26 KB)
TOO_LONG = "command too long for the guard to read: split it"


MAX_HERE = 100  # `<<` (heredocs and here-strings; reading each is quadratic) past this is not read either, as for the arithmetic spans


def too_long(cmd):
    n = len(cmd.encode("utf-8", "replace"))
    here = cmd.count("<<")
    return here > MAX_HERE or n > MAX_BYTES or here * n > 4 * MAX_BYTES  # the last: 4 here-strings at 64 KB, 100 at 2.6 KB


def cut_heredoc(text):
    """Whether text, a prefix cut from a longer command, holds a `<<` the reader cannot judge: more than MAX_HERE of them,
    or a heredoc whose terminator line is missing (its body would be read as commands)."""
    if text.count("<<") > MAX_HERE:
        return True
    lines = text.replace("\\\n", " ").split("\n")
    return any(not any(x.strip() == m.group(2) for x in lines[i + 1:]) for i, line in enumerate(lines)
               for m in HEREDOC.finditer(line))


MAX_DEPTH = 50  # nested reads (eval, -c shells, $( ), wrappers) past this are not read: the shell guard refuses them


def quiet(cmd, cwd, into_heavy=False, opaque=None, depth=0):
    """The commands of cmd (walk), or none when a word in it (an `env -S` string) does not parse."""
    try:
        return list(walk(cmd, cwd, into_heavy, opaque, depth))
    except ValueError:
        return []


def walk(cmd, cwd, into_heavy=False, opaque=None, depth=0):
    """Yield (words, folder) for every effective simple command in cmd; recurse into `sh -c '...'`, `eval`, `xargs`, a shell
    fed by a heredoc or by `echo`/`printf`, and `$( )`. What cannot be read is appended to the list `opaque`, when one is
    given (the callers that do not judge it pass none): a kind from nested(), or "deep" past MAX_DEPTH nested reads (checked
    here, before recursing, so no RecursionError ever reaches a hook's fail-open)."""
    if depth > MAX_DEPTH:  # HUNK depth limit
        if opaque is not None:
            opaque.append("deep")
        return
    text, bodies = extract(prep(cmd))
    scripts = list(heredoc_scripts(cmd))
    for b in bodies + scripts:
        if opaque is not None and b in scripts and unknown(b):
            opaque.append("other")  # a here-string or heredoc whose script is an expansion
        yield from quiet(b, cwd, into_heavy, opaque, depth + 1)
    stack = []
    for w, prev in stream(text, into_heavy):
        if w == "(":
            stack.append(cwd)
            continue
        if w == ")":
            cwd = stack.pop() if stack else cwd
            continue
        if w[0] == "cd":
            d = os.path.expandvars(os.path.expanduser(w[1])) if len(w) > 1 and w[1] != "-" else None
            if len(w) == 1:
                d = os.path.expanduser("~")
            if d:
                cwd = os.path.normpath(os.path.join(cwd, d))
        else:
            inner, kind = nested(w, prev, bool(scripts))
            if kind == "subst":  # HUNK download: an eval or -c of only substitutions is read through their bodies, but not a fetch
                kind = "download" if any(fetches(b) for b in bodies) else ""
            if kind and opaque is not None:
                opaque.append(kind)
            if inner:
                for s in inner:
                    yield from quiet(s, cwd, into_heavy, opaque, depth + 1)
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


@functools.lru_cache(maxsize=None)  # a long command repeats its words; each distinct one is read once
def forms_of(w):
    return forms(list(w))


def hit(w, lw):
    """Whether w starts with the line's words; a line ending in ` $` also needs every later word to be an option.
    ponytail: an option's separate value (`--timeout 5000`) counts as an argument, so that form is not matched."""
    exact = lw[-1] == "$"
    lw = lw[:-1] if exact else lw
    return bool(lw) and any(a[:len(b)] == b and (not exact or all(x.startswith("-") for x in a[len(b):]))
                            for a in forms_of(tuple(w)) for b in forms_of(tuple(lw)))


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
        line = re.sub(r"(?:\s+(?:cap=\d+|lock=\S*))+$", "", line)  # bin/heavy's time cap and lock name, not part of the command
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
    if too_long(cmd):
        if level(cwd):  # L0 to L3: refused unread
            return TOO_LONG
        cmd = cmd.encode("utf-8", "replace")[:MAX_BYTES].decode("utf-8", "ignore")  # no level: only the first N bytes are judged
        if too_long(cmd) or cut_heredoc(cmd):  # ... unless the cut leaves a heredoc open, or too many: a body must not become commands
            return None
    default = "~/.local/state/ark-heavy.lock"
    lines = checks_list(os.path.expanduser(os.environ.get("HEAVY_LOCK") or default) + ".checks")
    done = set()  # a repeated command (same words, same folder) has the same verdict
    for w, folder in walk(cmd, cwd):
        if (tuple(w), folder) in done:
            continue
        done.add((tuple(w), folder))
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
