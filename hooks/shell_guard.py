#!/usr/bin/env python3
"""loopkit shell guard: a PreToolUse hook (Bash) with four refusals.

Reads the hook JSON on stdin. Refuses (exit 0 + a deny JSON on stdout) when
  (c) the command runs `pkill` or `killall`, in every session (a pattern kill can stop other sessions' work). A `kill`
      with a pattern or group target is not checked yet.
  (a) a `git push` carries --force, -f (also in `-fu`), --force-with-lease[=..], --force-if-includes, --mirror (any
      abbreviation of a long option) or a `+refspec`. In every session and subagent: it needs no level.
      `git push origin :old` (a delete) and `--dry-run` pass.
  (b) the session is a level session (L0-L3, see level.py) and the command writes a file through the shell: `sed -i`,
      `perl -i`, a `>` or `>>` redirection into a file, `tee FILE`, `python -c` or `node -e` code that writes a file, and
      a heredoc fed to python or node whose body does. `/dev/null`, `/dev/stderr`, `/dev/stdout`, `/dev/tty`,
      `/dev/fd/N`, fd dups (`2>&1`) and arithmetic (`(( a > b ))`) are not files.
  (d) the session is a level session (L0-L3; no level is the owner's own and untouched) and the command runs `yes`, `stress`
      or `stress-ng` as a program, or has a `while true`, `while :` or `until false` loop and no `sleep` word anywhere
      (literal text, coarse): "no CPU burners: fake slowness in the test; to answer a prompt, use the installer's -y, or
      printf 'y\\n' |" (so `yes | installer` is refused too).
A heredoc fed to bash, sh or zsh is read as commands: the refusals apply to its body. A command wrapped in `heavy <who>`
or `loopkit heavy <who>` is read as the command it wraps.
Anything else, and any internal error, is allowed (exit 0, one line on stderr). Never writes a file (no .pyc either). The
command is read with heavy_guard's reader (imported): quotes, comments and heredoc bodies are data; `$( )`, backticks,
`bash -c`, `env`, `cd X &&` and the like are read through. When several refusals hit, the first of (a), (c), (d), (b) is the reason.
"""

import sys

sys.dont_write_bytecode = True  # before the imports below: a hook writes no file, not even a .pyc

import json  # noqa: E402
import os  # noqa: E402
import re  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from heavy_guard import (MAX_DEPTH, SHELL_WORD, SHELLS, base, c_string, close, extract, heredocs, last_command,  # noqa: E402
                         nested, prep, quiet, reads_stdin, ssh_command, stream, unquoted, walk)
from level import level  # noqa: E402

FORCE = "never force-push without Yana: push a new branch instead, or ask"
INTERPRETER = re.compile(r"python|node|" + SHELL_WORD.pattern)  # a heredoc line with none of these feeds no program
PLAIN = {  # by the kind of unreadable part (heavy_guard.nested): what it is, and the form the guards can read
    "eval": "loopkit: `eval` of a variable cannot be read, so the guards cannot judge it: write it as a plain command: run "
            "the command itself, or eval \"$(<cmd>)\" with <cmd> written out.",
    "download": "loopkit: a download piped into a shell cannot be read, so the guards cannot judge it: write it as a plain "
                "command: download it with curl -o <file> (a program's own output file is allowed), read it, then bash <file>.",
    "cat": "loopkit: a file piped into a shell by cat cannot be read, so the guards cannot judge it: write it as a plain "
           "command: bash f (run the file itself).",
    "pipe": "loopkit: a script piped into a shell by a command the guards cannot read cannot be judged: write it as a plain "
            "command: write the command out.",
    "other": "loopkit: the guards cannot read what this command runs (a variable or a substitution where the command "
             "should be), so they cannot judge it: write it as a plain command: write the command out.",
    "deep": "loopkit: this command is too deeply nested to read; write it as a plain command.",
}
KILL = "kill your own pids only (kill <pid>); a pattern kill can stop other sessions' work"
WRITE = ("loopkit: files change through the Read, Edit and Write tools, never the shell (the owner: \"this is SOP! not a "
         "one off ask\"). `cmd > file` is a shell write: use the program's own output flag. A program's own output file "
         "(a test report, a build artifact, a tool's -o) is fine. To change a file: use the Write/Edit tool; for long "
         "output use run_in_background or pipe to tail.")
BURNER = "no CPU burners: fake slowness in the test; to answer a prompt, use the installer's -y, or printf 'y\\n' |"
BURNERS = ("yes", "stress", "stress-ng")
LOOP = re.compile(r"\b(?:while\s+(?:true|:)|until\s+false)\s*(?:[;&\n#]|$)")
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
    """The command texts nested in the commands of text: `bash -c '...'` (and sh, zsh, dash, ksh), `eval`, `xargs <cmd>`,
    and a literal `echo`/`printf` piped into a shell."""
    for w, prev in stream(text, True):
        if w not in ("(", ")"):
            yield from nested(w, prev, False)[0]


def no_arith(text):
    """text with each `$(( ... ))` and `(( ... ))` arithmetic span replaced by X: its `>` compares, it writes nothing.
    A span counts only when it reads as arithmetic: no `;` or newline (but `for ((i=9; i>0; i--))` has them), and no two
    words side by side (`echo x > f`; a `$( )` inside is masked first). At most 100 spans are tried: each costs a scan.
    Returns (text, exhausted): exhausted when the budget ran out with another span start still ahead, so a span was not
    read; the caller must then treat the command as a write (fail closed), or a real `(( ... ))` after quoted decoys hides one."""
    out, i, tries, exhausted = [], 0, 0, False
    while i < len(text):
        s = i + 1 if text.startswith("$((", i) else i if text.startswith("((", i) and (i == 0 or text[i - 1] in " \t\n;&|({") else None
        if s is not None and tries >= 100:  # HUNK budget: a span start the budget cannot afford
            exhausted = True
        if s is not None and tries < 100:
            tries += 1
            k = close(text, s + 2)  # the `)` that closes the inner paren; the outer one follows
            if k >= len(text):
                tries += 19  # unclosed: it scanned to the end, so a text of unclosed spans pays for only a few of them
            inner = extract(text[s + 2:k])[0]
            loop = re.search(r"\bfor\s*$", text[:i]) is not None
            if text[k + 1:k + 2] == ")" and not re.search(r"\n|[\w$\]]\s+[\w$]" if loop else r"[;\n]|[\w$\]]\s+[\w$]", inner):
                out.append("X")
                i = k + 2
                continue
        out.append(text[i])
        i += 1
    return "".join(out), exhausted


def redirects(cmd, depth=0):
    """Whether cmd has a `>` or `>>` into a file, outside quotes, comments, arithmetic and heredoc bodies; reads `$( )` and `bash -c` too."""
    if depth > MAX_DEPTH:  # too deep to read: judge() refuses it as "deep" when a level says so
        return False
    masked, exhausted = no_arith(prep(cmd))
    if exhausted:
        return True  # HUNK budget: fail closed, "too complex to read" counts as a write (a refusal at a level)
    text, bodies = extract(masked)
    bare = re.sub(r"\d*>&(?:\d+|-)", " ", unquoted(QUOTED_DEV.sub("/dev/null", text)))
    for m in re.finditer(r"(?<![<>=-])>>?(&?)\|?\s*([^\s;&|)]*)", bare):  # the target ends at a pipe, `;`, `&` or `)`, which may start the next redirect
        target = m.group(2)
        if m.group(1) and re.fullmatch(r"\d+|-", target):  # `>& 2`: an fd dup
            continue
        if not not_file(target) and target[:1] not in ("(", ">"):  # `>(cmd)` is a process substitution
            return True
    return any(redirects(b, depth + 1) for b in bodies) or any(redirects(s, depth + 1) for s in shell_strings(text))


def remote_force(found, cwd, depth=0):  # HUNK ssh: the remote command is read for force-push only (not writes or kills)
    """Whether an ssh command among found runs a force-push on the remote side."""
    for w, _ in found:
        t = ssh_command(w)
        if t and depth >= MAX_DEPTH:  # the next read would be past the limit
            return True  # too deep to read: refused, as a force-push is
        if t:
            inner = quiet(t, cwd, True, None, depth + 1)
            if any(force_push(x) for x, _ in inner) or remote_force(inner, cwd, depth + 1):
                return True
    return False


def writes(cmd, cwd, found):
    """Whether cmd writes a file through the shell; found: its commands (one walk, shared by the rules)."""
    if redirects(cmd):
        return True
    for w, _ in found:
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


def stdin_program(before):
    """`python`, `node` or `shell` when the command that ends `before` reads its program from stdin, else None."""
    w = last_command(before)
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
        return "shell" if c_string(w) is None and reads_stdin(w) else None
    return None


def kills(found):
    """KILL when the commands found run `pkill` or `killall` (read through wrappers, `bash -c`, `heavy`, `$( )`), else
    None. A `kill` with a pattern or group target is not checked yet."""
    return KILL if any(base(w[0]) in ("pkill", "killall") for w, _ in found) else None


def burns(cmd, found):
    """BURNER when a command found is `yes`, `stress` or `stress-ng`, or cmd has a `while true`, `while :` or `until false`
    loop and no `sleep` word anywhere (literal text: a `sleep` outside the loop body hides the loop), else None."""
    if any(base(w[0]) in BURNERS for w, _ in found):
        return BURNER
    if LOOP.search(cmd.replace("\\\n", " ")) and not re.search(r"\bsleep\b", cmd):
        return BURNER
    return None


def scan(cmd, cwd, depth=0):
    """(force, write, kill, opaque, burn): whether cmd force-pushes, writes a file through the shell, kills by pattern, the
    kinds of what cannot be read (see heavy_guard.nested; "deep" past MAX_DEPTH), and whether it burns CPU. A heredoc fed
    to python or node is scanned with that language's write patterns, one fed to a shell as commands."""
    opaque = []
    if depth > MAX_DEPTH:
        return False, False, False, ["deep"], None
    found = list(walk(cmd, cwd, True, opaque))  # one pass for the rules
    force = any(force_push(w) for w, _ in found) or remote_force(found, cwd)
    write, kill, burn = writes(cmd, cwd, found), kills(found), burns(cmd, found)
    for before, body in heredocs(cmd):
        if not INTERPRETER.search(before):
            continue
        kind = stdin_program(before)
        if kind == "python":
            write = write or bool(PY_WRITES.search(body))
        elif kind == "node":
            write = write or bool(NODE_WRITES.search(body))
        elif kind == "shell":
            f, wr, k, o, b = scan(body, cwd, depth + 1)  # its force, kill and unreadable parts were read by walk above
            force, write, kill, opaque, burn = force or f, write or wr, kill or k, opaque + o, burn or b
    return force, write, kill, opaque, burn


def judge(cmd, cwd):
    """The refusal reason for cmd, or None. The level is read last, and only when there is something a level decides."""
    force, write, kill, opaque, burn = scan(cmd, cwd)
    if force:
        return FORCE
    if kill:
        return kill
    if not (write or opaque or burn):
        return None
    lv = level(cwd)
    if burn and lv:
        return burn
    if write and lv:
        return WRITE
    if opaque and lv and lv["level"] in ("L2", "L3"):
        return PLAIN["deep" if "deep" in opaque else opaque[0]]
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
