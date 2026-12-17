#!/usr/bin/env python3
"""loopkit shell guard: a PreToolUse hook (Bash) with three refusals.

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
      docs/superpowers/plans, plans_dir of .claude/loopkit.json); and `git switch`, `git checkout <branch>` or
      `git checkout -b` when the repo is on a `state/*` branch (a goal's state worktree).
A heredoc fed to bash, sh or zsh is read as commands: the refusals apply to its body. A command wrapped in `heavy <who>`
or `loopkit heavy <who>` is read as the command it wraps.
Anything else, and any internal error, is allowed (exit 0, one line on stderr). Never writes a file (no .pyc either). The
command is read with heavy_guard's reader (imported): quotes, comments and heredoc bodies are data; `$( )`, backticks,
`bash -c`, `env`, `cd X &&` and the like are read through. When both refusals hit, (a) is the reason.
"""

import sys

sys.dont_write_bytecode = True  # before the imports below: a hook writes no file, not even a .pyc

import fnmatch  # noqa: E402
import glob  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import re  # noqa: E402
import subprocess  # noqa: E402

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
MASTER = ("loopkit: that changes a goal master plan (or its state worktree) by shell; the master is edited only by its goal "
          "session through Edit, and never its Level line")
FILE_TAIL = " (cp, mv, rm, chmod, ln and the like on a *-master.md file; reading one is fine)"
GIT_TAIL = (" (a git checkout or restore of a path that is, or holds, a *-master.md file; to restore the rest, exclude the "
            "masters: git checkout <rev> -- <paths> ':!*-master.md' (a master is restored only by its goal session))")
STATE_TAIL = " (this repo is on a state/ branch: switching it away loses the goal's live plan)"
MASTER_CMDS = {"cp", "mv", "rm", "chmod", "chown", "ln", "install", "rsync", "truncate"}
PUTS = {"cp", "install", "rsync", "ln"}  # only an existing master as the destination (the link) counts
PLANS = ("docs/plans", "docs/superpowers/plans")  # plus plans_dir of .claude/loopkit.json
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
    words side by side (`echo x > f`; a `$( )` inside is masked first). At most 100 spans are tried: each costs a scan."""
    out, i, tries = [], 0, 0
    while i < len(text):
        s = i + 1 if text.startswith("$((", i) else i if text.startswith("((", i) and (i == 0 or text[i - 1] in " \t\n;&|({") else None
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
    return "".join(out)


def redirects(cmd, depth=0):
    """Whether cmd has a `>` or `>>` into a file, outside quotes, comments, arithmetic and heredoc bodies; reads `$( )` and `bash -c` too."""
    if depth > MAX_DEPTH:  # too deep to read: judge() refuses it as "deep" when a level says so
        return False
    text, bodies = extract(no_arith(prep(cmd)))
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
    """Whether cmd writes a file through the shell; found: its commands (one walk, shared by the three rules)."""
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


def is_master(p):
    return fnmatch.fnmatchcase(base(p.rstrip("/")), "*-master.md")


def absolute(cwd, p):
    return os.path.normpath(os.path.join(cwd, os.path.expanduser(p)))


def masterish(p, cwd):
    """Whether the word p is a master plan file, or a glob that matches one."""
    if is_master(p):
        return True
    return re.search(r"[*?\[]", p) is not None and any(is_master(m) for m in glob.glob(absolute(cwd, p))[:200])


def names(folder):
    try:
        return os.listdir(folder)[:5000]
    except OSError:
        return []


def plans_of(top):
    """The plans folders of the repo at top: docs/plans, docs/superpowers/plans, and plans_dir of .claude/loopkit.json (read-only)."""
    out = [os.path.join(top, p) for p in PLANS]
    try:
        with open(os.path.join(top, ".claude", "loopkit.json"), encoding="utf-8") as f:
            p = json.load(f).get("plans_dir")
        if isinstance(p, str) and p.strip("/ ."):
            out.append(absolute(top, p))
    except (OSError, ValueError, AttributeError):
        pass
    return out


def is_plans(d, cwd):
    """Whether the folder d (absolute) is a plans folder, by the repo at cwd or by its own name."""
    return d in plans_of(cwd) or d.endswith(tuple("/" + p for p in PLANS))


def masters_in(p, cwd):
    """The masters (absolute paths) the git path p covers: p itself, the masters a glob matches, or the ones in a folder:
    1 level deep in the folder, plus the plans folders that are inside it."""
    d = absolute(cwd, p)
    if is_master(p):
        return [d]
    if re.search(r"[*?\[]", p):
        found = [m for m in glob.glob(d)[:200] if is_master(m)]
        if found:
            return found
    if not os.path.isdir(d):
        return []
    inside = [x for r in (d, cwd) for x in plans_of(r) if x.startswith(d.rstrip("/") + "/")]
    return [os.path.join(x, n) for x in [d] + inside for n in names(x) if is_master(n)]


def exclude_of(p):
    """The pattern of an exclude pathspec (`:!pat`, `:^pat`, `:(exclude)pat`, `:(top,exclude)pat`), else None."""
    m = re.fullmatch(r":(?:[!^]|\([^)]*\bexclude\b[^)]*\))(.*)", p, re.S)
    return m.group(1) if m else None


def covers(paths, cwd):
    """Whether the git pathspecs cover a master that no exclude pathspec among them excludes."""
    ex = [e for e in map(exclude_of, paths) if e is not None]
    inc = [p for p in paths if exclude_of(p) is None] or (["."] if ex else [])
    for p in inc:
        for m in masters_in(p, cwd):
            rel = os.path.relpath(m, cwd)
            if not any(fnmatch.fnmatchcase(rel, e) or rel.startswith(e.rstrip("/") + "/") for e in ex):
                return True
    return False


def positionals(args, value=()):
    """(the words that are not options, the value of -t / --target-directory); an option in value takes the next word."""
    pos, tdir, i, opts = [], None, 0, True
    while i < len(args):
        a = args[i]
        if opts and a == "--":
            opts = False
        elif opts and a in ("-t", "--target-directory") and i + 1 < len(args):
            tdir, i = args[i + 1], i + 1
        elif opts and a.startswith("--target-directory="):
            tdir = a.split("=", 1)[1]
        elif opts and a in value:
            i += 1
        elif not (opts and a.startswith("-") and len(a) > 1):
            pos.append(a)
        i += 1
    return pos, tdir


def old_master(p, cwd):
    """Whether p is a master that exists now (or a glob, which matches only what exists): overwriting it changes a goal."""
    return masterish(p, cwd) and (os.path.lexists(absolute(cwd, p)) or re.search(r"[*?\[]", p) is not None)


def file_master(b, args, cwd):
    """Whether `b args` (cp, mv, rm, ...) changes a master. rm, chmod, chown, truncate: any argument. mv: a master as a
    source, or an existing master as the destination. cp, install, rsync, ln: only the destination (the link, for ln):
    an existing master, or a folder that is a plans folder or already holds a file named like a master being put in."""
    pos, tdir = positionals(args)
    if b == "mv":
        srcs, dest = (pos, tdir) if tdir else (pos[:-1], pos[-1] if pos else None)
        return any(masterish(s, cwd) for s in srcs) or dest is not None and old_master(dest, cwd)
    if b not in PUTS:
        return any(masterish(a, cwd) for a in pos + ([tdir] if tdir else []))
    if tdir:
        dest, srcs = tdir, pos
    elif len(pos) == 1 and b == "ln":
        dest, srcs = ".", pos
    elif pos:
        dest, srcs = pos[-1], pos[:-1]
    else:
        return False
    d = absolute(cwd, dest)
    if os.path.isdir(d):
        masters = [s for s in srcs if masterish(s, cwd)]
        return bool(masters) and (is_plans(d, cwd) or any(os.path.lexists(os.path.join(d, base(s.rstrip("/")))) for s in masters))
    return old_master(dest, cwd)


def is_path(a, cwd):
    return os.path.exists(absolute(cwd, a)) or masterish(a, cwd)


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
        paths = positionals(args, ("-s", "--source", "--pathspec-from-file"))[0]
    else:
        return None, (cwd if sub == "switch" or sub == "checkout" and args else None)
    return (GIT_TAIL if covers(paths, cwd) else None), None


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
    """(force, write, kill, opaque, master): whether cmd force-pushes, writes a file through the shell, kills by pattern,
    the kinds of what cannot be read (see heavy_guard.nested; "deep" past MAX_DEPTH), and master() of its commands. A
    heredoc fed to python or node is scanned with that language's write patterns, one fed to a shell as commands."""
    opaque = []
    if depth > MAX_DEPTH:
        return False, False, False, ["deep"], (None, None)
    found = list(walk(cmd, cwd, True, opaque))  # one pass for the rules
    force = any(force_push(w) for w, _ in found) or remote_force(found, cwd)
    write, kill, mast = writes(cmd, cwd, found), kills(found), master(found)
    for before, body in heredocs(cmd):
        if not INTERPRETER.search(before):
            continue
        kind = stdin_program(before)
        if kind == "python":
            write = write or bool(PY_WRITES.search(body))
        elif kind == "node":
            write = write or bool(NODE_WRITES.search(body))
        elif kind == "shell":
            f, wr, k, o, _ = scan(body, cwd, depth + 1)  # its force, kill, master and unreadable parts were read by walk above
            force, write, kill, opaque = force or f, write or wr, kill or k, opaque + o
    return force, write, kill, opaque, mast


def judge(cmd, cwd):
    """The refusal reason for cmd, or None. The level is read last, and only when there is something a level decides."""
    force, write, kill, opaque, (tail, switch) = scan(cmd, cwd)
    if force:
        return FORCE
    if kill:
        return kill
    if not (write or opaque or tail or switch):
        return None
    lv = level(cwd)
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
