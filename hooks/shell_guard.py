#!/usr/bin/env python3
"""loopkit shell guard: a PreToolUse hook (Bash) with three refusals.

Reads the hook JSON on stdin. Refuses (exit 0 + a deny JSON on stdout) when
  (c) the command runs `pkill`, `killall` or `xargs kill`, or a `kill` (also `builtin kill`, `/bin/kill`, any quoting)
      with a target that is not a pid, in every session. Allowed targets: a number from 2, `$!`, `$name`, `${name}`, `%N`.
      So `kill -TERM 123`, `kill $!`, `kill %1`, `kill -l` pass; `kill 0`, `kill -9 -1`, `kill $(pgrep x)` do not.
  (a) a `git push` carries --force, -f (also in `-fu`), --force-with-lease[=..], --force-if-includes, --mirror (any
      abbreviation of a long option) or a `+refspec`. In every session and subagent: it needs no level.
      `git push origin :old` (a delete) and `--dry-run` pass.
  (b) the session is a level session (L0-L3, see level.py) and the command writes a file through the shell: `sed -i`,
      `perl -i`, a `>` or `>>` redirection into a file, `tee FILE`, `python -c` or `node -e` code that writes a file, and
      a heredoc fed to python or node whose body does. `/dev/null`, `/dev/stderr`, `/dev/stdout`, `/dev/tty`,
      `/dev/fd/N`, fd dups (`2>&1`) and arithmetic (`(( a > b ))`) are not files.
A heredoc fed to bash, sh or zsh is read as commands: both refusals apply to its body. A command wrapped in `heavy <who>`
or `loopkit heavy <who>` is read as the command it wraps.
Anything else, and any internal error, is allowed (exit 0, one line on stderr). Never writes a file (no .pyc either). The
command is read with heavy_guard's reader (imported): quotes, comments and heredoc bodies are data; `$( )`, backticks,
`bash -c`, `env`, `cd X &&` and the like are read through. When both refusals hit, (a) is the reason.
"""

import sys

sys.dont_write_bytecode = True  # before the imports below: a hook writes no file, not even a .pyc

import json  # noqa: E402
import os  # noqa: E402
import re  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from heavy_guard import HEREDOC, SHELLS, base, close, entries, extract, loose, prep, strip, unquoted, walk  # noqa: E402
from level import level  # noqa: E402

FORCE = "never force-push without Yana: push a new branch instead, or ask"
KILL = "kill your own pids only (kill <pid>); a pattern kill can stop other sessions' work"
TARGET_TEXT = ("kill only the pid you started: kill <pid>, kill $!, kill $(cat pidfile) or kill %1; to stop a worktree's "
               "processes use `ade stop`. A pattern, group (0, -1), $(pgrep ...) or xargs kill can stop other sessions' work")
# `cat FILE` or `< FILE`: one plain file word (no glob, pipe, redirect, substitution, option), bare or in one pair of quotes
PIDFILE = re.compile(r"""\s*(?:cat\s+(?:--\s+)?|<\s*)(["']?)([^\s"'`;&|()<>\\*?\[\]!{}-][^\s"'`;&|()<>\\*?\[\]!]*)\1\s*""")
WRITE = ("loopkit: files change through the Read, Edit and Write tools, never the shell (the owner: \"this is SOP! not a "
         "one off ask\"). `cmd > file` is a shell write: use the program's own output flag. A program's own output file "
         "(a test report, a build artifact, a tool's -o) is fine. To change a file: use the Write/Edit tool; for long "
         "output use run_in_background or pipe to tail.")
GIT_VALUE = ("-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env")  # git's own options that take a value
DEVICE = r"/dev/(?:null|stderr|stdout|tty|fd/\d+)"  # not files
QUOTED_DEV = re.compile(rf"""(['"]){DEVICE}\1""")
PY_WRITES = re.compile(r"""open\([^)]*,\s*(?:mode\s*=\s*)?['"][wax][+bt]*['"]\s*[,)]|\bwrite_text\(|\bwrite_bytes\(""")
NODE_WRITES = re.compile(r"\b(?:writeFile|appendFile|createWriteStream)(?:Sync)?\(")
OPTION_VALUE = ("-W", "-X", "-r", "--require", "--import")  # an interpreter's own options that take a value


def not_file(target):
    return re.fullmatch(DEVICE, target) is not None


def long_option(a, name):
    """Whether a is `--name` or an abbreviation of it (git takes any unambiguous prefix of a long option)."""
    return a.startswith("--") and len(a) > 2 and name.startswith(a[2:])


def force_push(w):
    """Whether w is `git [options] push` with a force flag, --mirror or a `+refspec`."""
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
            if a.startswith("--force") or long_option(a, "force") or long_option(a, "mirror") \
                    or (not a.startswith("--") and "f" in a):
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
            w = strip(w, True) if w not in ("(", ")") else None
        except ValueError:
            continue
        if w and base(w[0]) in SHELLS:
            c = next((i for i, x in enumerate(w) if re.fullmatch(r"-[a-zA-Z]*c[a-zA-Z]*", x)), None)
            if c is not None and c + 1 < len(w):
                yield w[c + 1]


def no_arith(text):
    """text with each `$(( ... ))` and `(( ... ))` arithmetic span replaced by X: its `>` compares, it writes nothing.
    A span counts only when it reads as arithmetic: no `;` or newline (but `for ((i=9; i>0; i--))` has them), and no two
    words side by side (`echo x > f`; a `$( )` inside is masked first). At most 100 spans are tried: each costs a scan."""
    out, i, tries = [], 0, 0
    while i < len(text):
        s = i + 1 if text.startswith("$((", i) else i if text.startswith("((", i) and (i == 0 or text[i - 1] in " \t\n;&|({") else None
        if s is not None and tries < 100:
            tries += 1
            k = close(text, s + 2)  # the `)` that closes the inner paren; the outer one follows
            inner = extract(text[s + 2:k])[0]
            loop = re.search(r"\bfor\s*$", text[:i]) is not None
            if text[k + 1:k + 2] == ")" and not re.search(r"\n|[\w$\]]\s+[\w$]" if loop else r"[;\n]|[\w$\]]\s+[\w$]", inner):
                out.append("X")
                i = k + 2
                continue
        out.append(text[i])
        i += 1
    return "".join(out)


def redirects(cmd):
    """Whether cmd has a `>` or `>>` into a file, outside quotes, comments, arithmetic and heredoc bodies; reads `$( )` and `bash -c` too."""
    text, bodies = extract(no_arith(prep(cmd)))
    bare = re.sub(r"\d*>&(?:\d+|-)", " ", unquoted(QUOTED_DEV.sub("/dev/null", text)))
    for m in re.finditer(r"(?<![<>=-])>>?(&?)\|?\s*([^\s;&|)]*)", bare):  # the target ends at a pipe, `;`, `&` or `)`, which may start the next redirect
        target = m.group(2)
        if m.group(1) and re.fullmatch(r"\d+|-", target):  # `>& 2`: an fd dup
            continue
        if not not_file(target) and target[:1] not in ("(", ">"):  # `>(cmd)` is a process substitution
            return True
    return any(redirects(b) for b in bodies) or any(redirects(s) for s in shell_strings(text))


def writes(cmd, cwd):
    """Whether cmd writes a file through the shell."""
    if redirects(cmd):
        return True
    for w, _ in walk(cmd, cwd, True):
        b, args = base(w[0]), w[1:]
        if b == "sed" and any(re.fullmatch(r"-[nErsuz]*i.*|--in-place.*", a) for a in args):
            return True
        if b == "perl" and any(re.fullmatch(r"-[0-9plnaswWtTuUCDXx]*i.*", a) for a in args):
            return True
        if b == "tee" and any(a and not a.startswith("-") and not not_file(a) for a in args):
            return True
        if re.fullmatch(r"python[\d.]*", b) and any(re.match(r"-[A-Za-z]*c", a) for a in args if a[:2] != "--") \
                and PY_WRITES.search(" ".join(args)):
            return True
        if b == "node" and ("-e" in args or "--eval" in args) and NODE_WRITES.search(" ".join(args)):
            return True
    return False


def heredocs(cmd):
    """(the line's text before the `<<`, the body) for each heredoc of cmd whose terminator is there (as heavy_guard.prep reads them)."""
    lines, i = cmd.replace("\\\n", " ").split("\n"), 0
    while i < len(lines):
        last = i
        for m in HEREDOC.finditer(lines[i]):
            end = next((j for j in range(last + 1, len(lines)) if lines[j].strip() == m.group(2)), None)
            if end is not None:
                yield lines[i][:m.start()], "\n".join(lines[last + 1:end])
                last = end
        i = last + 1


def stdin_program(before):
    """`python`, `node` or `shell` when the command that ends `before` reads its program from stdin, else None."""
    text, _ = extract(before)
    try:
        cmds = entries(text)
    except ValueError:
        cmds = loose(text)
    cmds = [c for c in cmds if c not in ("(", ")")]
    try:
        w = strip(cmds[-1], True) if cmds else None
    except ValueError:
        return None
    if not w:
        return None
    b, args, pos, i = base(w[0]), w[1:], [], 0
    while i < len(args):
        if args[i] in OPTION_VALUE:
            i += 1
        elif not args[i].startswith("-") or args[i] == "-":
            pos.append(args[i])
        i += 1
    plain = [a for a in args if a[:2] != "--"]
    if re.fullmatch(r"python[\d.]*", b):
        return None if pos not in ([], ["-"]) or any(re.match(r"-[A-Za-z]*[cm]", a) for a in plain) else "python"
    if b == "node":
        return None if pos not in ([], ["-"]) or any(re.fullmatch(r"-[ep]{1,2}", a) for a in plain) \
            or {"--eval", "--print"} & set(args) else "node"
    if b in SHELLS:
        return None if any(re.fullmatch(r"-[a-zA-Z]*c[a-zA-Z]*", a) for a in args) or (pos not in ([], ["-"]) and "-s" not in args) else "shell"
    return None




def pidfile(body):
    """Whether a `$( )` body is `cat FILE` / `< FILE` of one plain file that a session can have written: not under /dev
    or /proc (they read standard input: `cat /dev/stdin`, `/dev/fd/0`, `/proc/self/fd/0`), no `..`, not `-`."""
    m = PIDFILE.fullmatch(body)
    if not m:
        return False
    path = m.group(2)
    norm = re.sub(r"^/+", "/", os.path.normpath(path))
    return ".." not in path.split("/") and not re.match(r"/(?:dev|proc)(?:/|$)", norm)


VAR = (r"\$(?:(?!(?:PPID|BASHPID)\b)[A-Za-z_]\w*|\d|[@*]|\{(?!(?:PPID|BASHPID)\b)[A-Za-z_]\w*(?:\[[@*0-9]+\])?\})")  # not $PPID, $BASHPID, $$
TARGET = re.compile(rf'[2-9]|[1-9][0-9]+|\$!|%(?:\d+|[+%-])|{VAR}|"{VAR}"')


# The reader drops a number before a redirection (`2>&1`), even a spaced one (`kill 0 >f` reads as a bare `kill`): fail
# closed on a number that is not a pid (0, 1, 01) set before an operator, anywhere in a command that runs `kill`.
HIDDEN = re.compile(r"(?:^|[\s;&|()])(?![2-9]\s|[1-9][0-9]+\s)\d+\s+(?:[<>]|&>)")


def bad_target(args):
    """Whether `kill args` has a target that is not a pid: after its one signal option (`-9`, `-TERM`, `-s TERM`) and
    an optional `--`, every word must be a number from 2, `$!`, `$name`, `${name}`, `%N`, or a double-quoted `"$name"`.
    A `$( )` is masked: `0`, `-1`, `-1234`, ` -1`, `$(...)` are refused. `kill -l` (as the first argument only) just lists signal names."""
    if args[:1] in (["-l"], ["-L"]):
        return False
    if args[:1] in (["-s"], ["-n"]):
        args = args[2:]
    elif args[:1] and args[0].startswith("-") and args[0] != "--":
        args = args[1:]
    if args[:1] == ["--"]:
        args = args[1:]
    return any(not TARGET.fullmatch(a) for a in args)


def kills(cmd, cwd):
    """The refusal reason when cmd kills by pattern or by group, else None: `pkill` or `killall` (KILL), `xargs kill`, or a
    `kill` (also `builtin kill`, `command kill`, `/bin/kill`) with a target that is not a pid (TARGET_TEXT)."""
    if any(base(w[0]) in ("pkill", "killall") for w, _ in walk(cmd, cwd, True)):
        return KILL
    if any(base(w[0]) == "xargs" and any(base(a) == "kill" for a in w[1:]) for w, _ in walk(cmd, cwd, True)):
        return TARGET_TEXT
    text, bodies = extract(prep(cmd), pidfile)
    try:  # the parser reads `\kill` and `k"ill"` as `kill`; text it cannot parse is read by the word splitter
        cmds = entries(text)
    except ValueError:
        cmds = loose(text)
    for w in cmds:
        try:
            w = strip(w, True) if w not in ("(", ")") else None
            while w and w[0] == "builtin":
                w = strip(w[1:], True)
        except ValueError:
            continue
        if w and base(w[0]) == "kill" and (bad_target(w[1:]) or HIDDEN.search(text)):
            return TARGET_TEXT
    return next(filter(None, [kills(s, cwd) for s in shell_strings(text)] + [kills(b, cwd) for b in bodies]), None)


def scan(cmd, cwd):
    """(force, write, kill): whether cmd force-pushes, writes a file through the shell, or kills by pattern. A heredoc
    fed to python or node is scanned with that language's write patterns, one fed to a shell as commands."""
    force, write, kill = any(force_push(w) for w, _ in walk(cmd, cwd, True)), writes(cmd, cwd), kills(cmd, cwd)
    for before, body in heredocs(cmd):
        kind = stdin_program(before)
        if kind == "python":
            write = write or bool(PY_WRITES.search(body))
        elif kind == "node":
            write = write or bool(NODE_WRITES.search(body))
        elif kind == "shell":
            f, wr, k = scan(body, cwd)
            force, write, kill = force or f, write or wr, kill or k
    return force, write, kill


def judge(cmd, cwd):
    """The refusal reason for cmd, or None."""
    force, write, kill = scan(cmd, cwd)
    if force:
        return FORCE
    if kill:
        return kill
    if write and level(cwd):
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
