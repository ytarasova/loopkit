#!/usr/bin/env python3
"""loopkit shell guard: a PreToolUse hook (Bash) with five refusals.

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
  (d) at L2 and L3 the command changes a goal master plan (`*-master.md`): rm, chmod, chown or truncate on one; mv with one
      as a source or an existing one as destination; cp, install, rsync and ln only OVERWRITING one (an existing master as
      the destination or link, or a folder that is a plans folder or already holds that name; a new master is allowed, and
      so is copying or linking FROM one); `git checkout [rev] -- path`, `git checkout <existing path>` or `git restore path`
      where the path is a master or a folder holding one (one level, plus the plans folders: docs/plans,
      docs/superpowers/plans; any other pathspec magic, and what it does not read (`$`, a glob, an unknown option) on a
      master or a plans folder, is refused); and `git switch`, `git checkout <branch>` or
      `git checkout -b` when the repo is on a `state/*` branch (a goal's state worktree).
  (e) the session is a level session (L0-L3; no level is the owner's own and untouched) and the command runs `yes`, `stress`
      or `stress-ng` as a program, or has a `while true`, `while :` or `until false` loop and no `sleep` word anywhere
      (literal text, coarse): "no CPU burners: fake slowness in the test; to answer a prompt, use the installer's -y, or
      printf 'y\\n' |" (so `yes | installer` is refused too).
A heredoc fed to bash, sh or zsh is read as commands: the refusals apply to its body. A command wrapped in `heavy <who>`
or `loopkit heavy <who>` is read as the command it wraps.
Anything else, and any internal error, is allowed (exit 0, one line on stderr). Never writes a file (no .pyc either). The
command is read with heavy_guard's reader (imported): quotes, comments and heredoc bodies are data; `$( )`, backticks,
`bash -c`, `env`, `cd X &&` and the like are read through. When several refusals hit, the first of (a), (c), (e), (b), (d) is the reason.
"""

import sys

sys.dont_write_bytecode = True  # before the imports below: a hook writes no file, not even a .pyc

import fnmatch  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import re  # noqa: E402
import subprocess  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from heavy_guard import (MASK, MAX_DEPTH, QMASK, SHELL_WORD, SHELLS, TOO_LONG, base, c_string, close, extract,  # noqa: E402
                         heredocs, last_command, nested, prep, quiet, reads_stdin, ssh_command, stream, too_long,
                         unquoted, walk)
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
MASTER = ("loopkit: that changes a goal master plan (or its state worktree) by shell; the master is edited only by its goal "
          "session through Edit, and never its Level line")
FILE_TAIL = " (cp, mv, rm, chmod, ln and the like on a *-master.md file; reading one is fine)"
GIT_TAIL = (" (a git checkout or restore of a path that is, or holds, a *-master.md file; to restore the rest, exclude the "
            "masters: git checkout <rev> -- <paths> ':!*-master.md' (a master is restored only by its goal session))")
STATE_TAIL = " (this repo is on a state/ branch: switching it away loses the goal's live plan)"
MASTER_CMDS = {"cp", "mv", "rm", "chmod", "chown", "ln", "install", "rsync", "truncate"}
PUTS = {"cp", "install", "rsync", "ln"}  # only an existing master as the destination (the link) counts
PLANS = ("docs/plans", "docs/superpowers/plans")  # the plans folders; no config is read
STATE_CHECK = True  # the replay sets it False: no git call per historical command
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


def is_master(p):
    return fnmatch.fnmatchcase(base(p.rstrip("/")), "*-master.md")


def absolute(cwd, p):
    return os.path.normpath(os.path.join(cwd, os.path.expanduser(p)))


def names(folder):
    try:
        return os.listdir(folder)[:5000]
    except OSError:
        return []


def is_plans(d):
    """Whether the folder d (absolute) is a plans folder: docs/plans or docs/superpowers/plans (no config is read)."""
    return d.endswith(tuple("/" + p for p in PLANS))


def odd_option(w):
    """An option the guard does not read: anything but `-` and `--` and plain short ones without t."""
    return w.startswith("-") and w not in ("-", "--") and not re.fullmatch(r"-[a-su-zA-SU-Z]+", w)


def unread(words, cwd):
    """Whether the words hold what the guard does not read (`$`, a backtick, a glob character, an odd option, or a
    folder that does not exist: a `cd "$X"` or `git -C "$X"` before it) AND touch a master or a plans folder: such a
    command is refused, as it cannot be judged."""
    odd = not os.path.isdir(cwd) or any(re.search(r"[$`*?\[" + MASK + QMASK + "]", w) or odd_option(w) for w in words)
    return odd and (is_plans(cwd) or any("-master.md" in w or any(p in w for p in PLANS) or is_plans(absolute(cwd, w))
                                         or is_plans(os.path.dirname(absolute(cwd, w))) for w in words))


def masters_in(p, cwd):
    """The masters (absolute paths) the git path p covers: p itself, or the ones in a folder: 1 level deep in the folder,
    plus the plans folders that are inside it."""
    d = absolute(cwd, p)
    if is_master(p):
        return [d]
    if not os.path.isdir(d):
        return []
    roots, a = [d], cwd
    while a != os.path.dirname(a):  # the folder, and the cwd and each folder above it: a path below the repo top still reaches its plans folders
        roots.append(a)
        a = os.path.dirname(a)
    inside = [x for x in (os.path.join(r, q) for r in roots for q in PLANS) if x.startswith(d.rstrip("/") + "/")]
    return [os.path.join(x, n) for x in [d] + inside for n in names(x) if is_master(n)]


def exclude_of(p):
    """The pattern of an exclude pathspec, only these forms: `:!pat`, `:^pat`, `:(exclude)pat`, `:(top,exclude)pat`."""
    m = re.fullmatch(r":(?:[!^]|\((?:top,)?exclude\))(.*)", p, re.S)
    return m.group(1) if m else None


def covers(paths, cwd):
    """Whether the git pathspecs cover a master that no exclude pathspec among them excludes."""
    ex = [e for e in map(exclude_of, paths) if e is not None]
    inc = [p for p in paths if exclude_of(p) is None]
    if ex and not any(os.path.exists(absolute(cwd, p)) for p in inc):  # only excludes, or includes that are no path (`--source main`)
        inc.append(".")
    for p in inc:
        for m in masters_in(p, cwd):
            rel = os.path.relpath(m, cwd)
            if not any(fnmatch.fnmatchcase(rel, e) or rel.startswith(e.rstrip("/") + "/") for e in ex):
                return True
    return False


def positionals(args):
    """The words that are not options (those before a `--`)."""
    pos, opts = [], True
    for a in args:
        if opts and a == "--":
            opts = False
        elif not (opts and a.startswith("-") and len(a) > 1):
            pos.append(a)
    return pos


def old_master(p, cwd):
    """Whether p is a master that exists now: overwriting it changes a goal."""
    return is_master(p) and os.path.lexists(absolute(cwd, p))


def file_master(b, args, cwd):
    """Whether `b args` (cp, mv, rm, ...) changes a master. What it does not read, touching a master or a plans folder, is
    refused (unread). rm, chmod, chown, truncate: any argument. mv: a master as a source, or an existing master as the
    destination. cp, install, rsync, ln: only the destination (the link, for ln): an existing master, or a folder that is
    a plans folder or already holds a file named like a master being put in."""
    pos = positionals(args)
    # cp, install, rsync, ln: unread looks at the options and the destination, and at the sources only into a plans folder
    dest = absolute(cwd, pos[-1]) if pos else cwd
    into_plans = is_plans(dest) or any("/" + q + "/" in dest + "/" for q in PLANS)
    if unread(args if b not in PUTS or into_plans or any(map(odd_option, args)) else pos[-1:], cwd):
        return True
    if b == "mv":
        return any(map(is_master, pos[:-1])) or bool(pos) and old_master(pos[-1], cwd)
    if b == "rm":  # a folder that is, or holds, a master goes too (the same check as a git restore of a folder)
        return any(masters_in(a, cwd) for a in pos)
    if b not in PUTS:
        return any(map(is_master, pos))
    if len(pos) == 1 and b == "ln":
        pos = pos + ["."]
    if len(pos) < 2:
        return False
    d, masters = absolute(cwd, pos[-1]), [s for s in pos[:-1] if is_master(s)]
    if os.path.isdir(d):
        # a plans folder takes no master; inside one, a master of the same name is an overwrite
        return bool(masters) and (is_plans(d) or any("/" + q + "/" in d + "/" for q in PLANS)
                                  and any(os.path.lexists(os.path.join(d, base(s.rstrip("/")))) for s in masters))
    return old_master(pos[-1], cwd)


def is_path(a, cwd):
    return a.startswith(":") or os.path.exists(absolute(cwd, a)) or is_master(a)


def git_master(w, cwd):
    """(a tail when `git checkout|restore` takes a path that covers a master, the folder when it is `git switch` or
    `git checkout <branch>`: a refusal only when that repo is on a state/ branch)."""
    i = 1
    while i < len(w) and w[i].startswith("-"):
        if w[i] == "-C" and i + 1 < len(w):
            cwd = absolute(cwd, w[i + 1])
        i += 2 if w[i] in GIT_VALUE else 1
    sub, args = (w[i], w[i + 1:]) if i < len(w) else ("", [])
    named = [a for a in args if not a.startswith("-")]
    if sub == "checkout" and "--" in args:
        paths = args[args.index("--") + 1:]
    elif sub == "checkout" and named and not any(a.startswith(("-b", "-B")) for a in args) and is_path(named[0], cwd):
        paths = named  # `git checkout <existing path>` restores it: it is not a branch switch
    elif sub == "restore":
        paths = positionals(args)  # (`--source main`: main is read as a path, which is harmless)
    else:
        return None, (cwd if sub == "switch" or sub == "checkout" and args else None)
    magic = any(p.startswith(":") and exclude_of(p) is None for p in paths)  # any other pathspec magic: not read, refused
    return (GIT_TAIL if magic or unread([p for p in paths if exclude_of(p) is None], cwd) or covers(paths, cwd) else None), None


def master(found):
    """(a tail, a folder): the tail when a command found changes a master plan file by shell, the folder of a branch
    switch (rule 3, decided in judge: it needs a git call)."""
    tail, switch = None, None
    for w, cwd in found:
        b = base(w[0])
        if b in MASTER_CMDS and file_master(b, w[1:], cwd):
            tail = tail or FILE_TAIL
        elif b == "git":
            t, s = git_master(w, cwd)
            tail, switch = tail or t, switch or s
    return tail, switch


def on_state(folder):
    """Whether the repo at folder is on a state/* branch; fail open (False, one line on stderr) on any error."""
    if not STATE_CHECK:
        return False
    try:
        p = subprocess.run(["git", "-C", folder, "symbolic-ref", "--short", "-q", "HEAD"], capture_output=True, text=True, timeout=2)
        return p.returncode == 0 and p.stdout.strip().startswith("state/")
    except (OSError, subprocess.SubprocessError) as e:
        print(f"shell_guard: branch of {folder}: {type(e).__name__}; allowing", file=sys.stderr)
        return False


def scan(cmd, cwd, depth=0):
    """(force, write, kill, opaque, master, burn): whether cmd force-pushes, writes a file through the shell, kills by
    pattern, the kinds of what cannot be read (see heavy_guard.nested; "deep" past MAX_DEPTH), master() of its commands,
    and whether it burns CPU. A heredoc fed to python or node is scanned with that language's write patterns, one fed to a
    shell as commands."""
    opaque = []
    if depth > MAX_DEPTH:
        return False, False, False, ["deep"], (None, None), None
    found = list(walk(cmd, cwd, True, opaque))  # one pass for the rules
    force = any(force_push(w) for w, _ in found) or remote_force(found, cwd)
    write, kill, mast, burn = writes(cmd, cwd, found), kills(found), master(found), burns(cmd, found)
    for before, body in heredocs(cmd):
        if not INTERPRETER.search(before):
            continue
        kind = stdin_program(before)
        if kind == "python":
            write = write or bool(PY_WRITES.search(body))
        elif kind == "node":
            write = write or bool(NODE_WRITES.search(body))
        elif kind == "shell":
            f, wr, k, o, _, b = scan(body, cwd, depth + 1)  # its force, kill, master and unreadable parts were read by walk above
            force, write, kill, opaque, burn = force or f, write or wr, kill or k, opaque + o, burn or b
    return force, write, kill, opaque, mast, burn


def judge(cmd, cwd):
    """The refusal reason for cmd, or None. The level is read last, and only when there is something a level decides."""
    if too_long(cmd) and level(cwd):  # at L0 to L3 (no level: read as before)
        return TOO_LONG
    force, write, kill, opaque, (tail, switch), burn = scan(cmd, cwd)
    if force:
        return FORCE
    if kill:
        return kill
    if not (write or opaque or tail or switch or burn):
        return None
    lv = level(cwd)
    if burn and lv:
        return burn
    if write and lv:
        return WRITE
    if lv and lv["level"] in ("L2", "L3"):
        if tail:
            return MASTER + tail
        if switch and on_state(switch):
            return MASTER + STATE_TAIL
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
