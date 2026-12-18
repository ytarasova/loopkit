#!/usr/bin/env python3
"""loopkit shell guard: a PreToolUse hook (Bash) with seven refusals.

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
  (d) the session is L1, L2 or L3 and the command is a tracker write. Only simple commands whose program is curl, wget,
      http, https, xh (xhs, httpie), jira or acli are judged: git, rg, echo and any other program whose text merely names a
      tracker host are not. A client aimed at a tracker host (*.atlassian.net, api.atlassian.com, api.linear.app, or a host in
      a variable with `/rest/api/` in the path; Confluence under /wiki/ is not) passes ONLY as a plain read, by an
      ALLOW-LIST (plain_read): GET or HEAD, no body, every option on a short read-only list; anything else is refused. On
      api.linear.app curl may POST a literal GraphQL query (a `mutation`, or a body it cannot read, is refused). The Jira CLIs:
      a noun (issue, epic, sprint, workitem) then a write verb among the words (`jira -p ABC issue create`), `acli jira ...
      <write verb>`. `eval`, and `xargs` of one of those programs, with a tracker host in the command, fail closed. A heredoc
      body or a stdin pipe is not read. The reason is linear_guard's. An internal error in this rule fails closed.
  (e) at L2 and L3 the command changes a goal master plan (`*-master.md`): rm, chmod, chown or truncate on one; mv with one
      as a source or an existing one as destination; cp, install, rsync and ln only OVERWRITING one (an existing master as
      the destination or link, or a folder that is a plans folder or already holds that name; a new master is allowed, and
      so is copying or linking FROM one); `git checkout [rev] -- path`, `git checkout <existing path>` or `git restore path`
      where the path is a master or a folder holding one (one level, plus the plans folders: docs/plans,
      docs/superpowers/plans; any other pathspec magic, and what it does not read (`$`, a glob, an unknown option) on a
      master or a plans folder, is refused); and `git switch`, `git checkout <branch>` or
      `git checkout -b` when the repo is on a `state/*` branch (a goal's state worktree).
  (f) the session is a level session (L0-L3; no level is the owner's own and untouched) and the command runs `yes`, `stress`
      or `stress-ng` as a program, or has a `while true`, `while :` or `until false` loop and no `sleep` word anywhere
      (literal text, coarse): "no CPU burners: fake slowness in the test; to answer a prompt, use the installer's -y, or
      printf 'y\\n' |" (so `yes | installer` is refused too).
  (g) the session is a level session, the call is not run_in_background, and the command has a `sleep` over 60 s
      (`sleep 420`, `sleep 5m`; literal text, coarse): run it in the background and act on the completion notice.
A heredoc fed to bash, sh or zsh is read as commands: the refusals apply to its body. A command wrapped in `heavy <who>`
or `loopkit heavy <who>` is read as the command it wraps.
Anything else, and any other internal error, is allowed (exit 0, one line on stderr). Never writes a file (no .pyc either). The
command is read with heavy_guard's reader (imported): quotes, comments and heredoc bodies are data; `$( )`, backticks,
`bash -c`, `env`, `cd X &&` and the like are read through. When several refusals hit, the first of (a), (c), (e), (b), (d) is the reason.
"""

import sys

sys.dont_write_bytecode = True  # before the imports below: a hook writes no file, not even a .pyc

import fnmatch  # noqa: E402
import functools  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import posixpath  # noqa: E402
import re  # noqa: E402
import subprocess  # noqa: E402
from urllib.parse import unquote  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from heavy_guard import (MASK, MAX_DEPTH, QMASK, SHELL_WORD, SHELLS, TOO_LONG, XARGS_VALUE, after_options, base,  # noqa: E402
                         c_string, close, extract, heredocs, last_command, nested, prep, quiet, reads_stdin, ssh_command,
                         stream, too_long, unquoted, walk)
from level import level  # noqa: E402
from linear_guard import DENY, in_level  # noqa: E402 (one refusal text for the MCP tools and the API)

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
NAP = ("loopkit: no foreground sleep over 60 s: it blocks you and hides a stuck check. Run the long command with "
       "run_in_background, act on its completion notice, give it a timeout at the repo's test budget, and tell your lead "
       "at once when a check runs over budget.")
SLEEP = re.compile(r"\bsleep\s+(\d+(?:\.\d+)?)([smhd]?)(?![\w.])")
SLEEP_MAX = 60  # seconds one foreground sleep may take (2026-12-18: four engineers sat 2 h in `sleep 420` polls)
UNIT = {"": 1, "s": 1, "m": 60, "h": 3600, "d": 86400}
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
# The Jira CLIs: an allow-list of read verbs; any other verb is a write.
JIRA_READS = ("view", "show", "list", "ls", "search", "me", "open", "serverinfo", "version", "help")  # the only CLI verbs that pass
JIRA_NOUNS = ("issue", "issues", "epic", "epics", "sprint", "sprints", "workitem", "workitems", "board", "boards", "project",
              "projects", "release", "releases")  # a word before the verb (`jira issue list`)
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


@functools.lru_cache(maxsize=1)
def walked(cmd, cwd):
    """walk(cmd, cwd, True) read once for the four tracker rules (a 280 KB command is read once, not four times)."""
    return tuple(walk(cmd, cwd, True))


CLIENTS = ("curl", "wget", "http", "https", "httpie", "xh", "xhs")  # programs whose command line holds the request
CLI = ("jira", "acli")  # the Jira CLIs
TRACKER_HOST = re.compile(r"(?i)atlassian\.net|api\.atlassian\.com|api\.linear\.app|/rest/api/")  # a cheap test for text
URL = re.compile(r"(?:--url=)?(?:[A-Za-z][\w+.-]*://)?(?:[^/@?#\s]*@)?([^/:?#\s]*)(?::\d+)?(/[^?#]*)?")
UNREADABLE = re.compile("[$`" + MASK + QMASK + "]")  # an expansion or substitution: what it holds is not known
READ_METHODS = ("GET", "HEAD")
BODY = ("-d", "--data", "--data-raw", "--data-binary", "--json")  # a Linear query is the one body that may be read
OPTS = {  # the read-only options of each client: (without a value, with one); anything else on a tracker host is refused
    "curl": ("-s -S -f -L -i -v -O -k -I -G --silent --show-error --fail --location --include --verbose --remote-name "
             "--insecure --compressed --head --get".split(),
             "-o -w -H -u -x -E -m -A -X --output --write-out --header --user --oauth2-bearer --cacert --capath --proxy --cert "
             "--key --max-time --retry --connect-timeout --request --user-agent --url --data-urlencode".split()),
    "wget": ("-q -S -v --quiet --server-response --verbose --no-check-certificate --spider".split(),
             "-O -U -T -t --output-document --user --password --http-user --http-password --ca-certificate --certificate "
             "--private-key --header --timeout --tries --user-agent --method".split()),
    "httpie": ("-h --headers -b --body -v --verbose -F --follow --check-status -I --ignore-stdin -q --quiet -S --stream".split(),
               "-p --print --pretty -s --style --timeout --verify -a --auth -A --auth-type --cert --cert-key --proxy "
               "--max-redirects".split()),
}
STDIN_IN = re.compile(r"<|\|\s*(?:[\w=./-]+\s+)*(?:https?|httpie|xhs?)\b")  # httpie and xh send stdin as the body
QUERY_ITEM = re.compile(r"[^=:@\s]+==(?!@).*|[\w-]+:(?![=@]).*", re.S)  # `q==x` and `Header:v`: the httpie items that read


def aimed(a):
    """"linear" or "jira" when the word a is a URL on a tracker host, else None. The host is lowercased and loses a trailing
    dot; the path is unquoted and normalised (`/x/../rest`, `//rest`, `/%72est`) before it is judged. Confluence (`/wiki/` on
    `*.atlassian.net`, `/ex/confluence/` on api.atlassian.com) is not a tracker. A host held in a variable counts when the
    path holds `/rest/api/`."""
    m = URL.match(a)
    if m is None:  # cannot happen (every part of URL is optional); if it did, fail closed: judge it as a tracker
        return "jira"
    host = m.group(1).lower().rstrip(".")
    path = posixpath.normpath(re.sub(r"/+", "/", unquote(m.group(2) or "/")))
    if host == "api.linear.app":
        return "linear"
    if path == "/wiki" or path.startswith(("/wiki/", "/ex/confluence/")):
        return None
    if host.endswith(".atlassian.net") or host == "api.atlassian.com" or (UNREADABLE.search(host) and "/rest/" in path + "/"):
        return "jira"
    return None


def graphql_query(body):
    """Whether body, a literal string, is a GraphQL QUERY: raw, or JSON with a `query` string. After `\\uXXXX` escapes are
    decoded, whitespace, commas and comments are skipped; the document must then start with `{` (an anonymous query) or the
    keyword `query`. `mutation` (or subscription, fragment, anything else) first, a body that is not readable (`@file`, `@-`,
    a `$` or backtick or a substitution) or that is JSON with an operationName, a list or no query string, is not a query.
    `mutation` inside a string or an argument does not count: only the keyword that starts the document."""
    if body.startswith("@") or UNREADABLE.search(body):  # known false refusal: a query with $variables (quotes are not in the words)
        return False
    try:
        j = json.loads(body)
    except ValueError:
        j = None
    if j is not None:
        if not isinstance(j, dict) or not isinstance(j.get("query"), str) or j.get("operationName"):
            return False
        doc = j["query"]
    else:
        doc = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), body)
        if re.match(r"\s*\{\s*\"", doc):  # JSON that does not parse: not guessed
            return False
    doc = re.sub(r"\A(?:[\s,]|#[^\n\r]*)*", "", doc)
    return doc.startswith("{") or re.match(r"query(?![\w])", doc) is not None


def plain_read(args, kind, linear):
    """Whether args (the words of a client aimed at a tracker) read only. An ALLOW-LIST: every option is in OPTS (a combined
    short flag counts when every letter is), the method is GET or HEAD, there is no body (no data, form, upload, json or raw
    option, no httpie data item, no @file), `--data-urlencode` only with -G, and no word is an expansion that could hide an
    option. On Linear's API only, curl may POST a body (-d, --data, --data-raw, --data-binary, --json) that is a literal
    GraphQL query (see graphql_query). kind: curl, wget or httpie (http, https, xh, xhs share one shape)."""
    flags, values = OPTS[kind]
    if linear and kind == "curl":
        values = values + list(BODY)
    pos, bodies, st = [], [], {"post": False, "urlenc": False, "get": False}

    def take(opt, v):  # whether option opt may carry value v
        if opt in ("-X", "--request", "--method"):
            if v.upper() == "POST" and linear and kind == "curl":
                st["post"] = True
                return True
            return v.upper() in READ_METHODS
        if opt in BODY:
            bodies.append(v)
        elif opt == "--data-urlencode":
            st["urlenc"] = True
            return re.match(r"[^=]*@", v) is None  # `@file` and `name@file` read a file
        elif opt in ("-H", "--header"):
            return not v.startswith("@")
        return True

    i = 0
    while i < len(args):
        a, i = args[i], i + 1
        if a == "--":
            pos += args[i:]
            break
        if a.startswith("--"):
            name, eq, v = a.partition("=")
            if name in flags and not eq:
                st["get"] = st["get"] or name == "--get"
            elif name in values:
                if not eq:
                    v, i = (args[i], i + 1) if i < len(args) else (None, i)
                if v is None or not take(name, v):
                    return False
            else:
                return False
        elif a.startswith("-") and len(a) > 1:
            for j in range(1, len(a)):
                o = "-" + a[j]
                if o in flags:
                    st["get"] = st["get"] or o == "-G"
                elif o in values:
                    v = a[j + 1:]
                    if not v:
                        v, i = (args[i], i + 1) if i < len(args) else (None, i)
                    if v is None or not take(o, v):
                        return False
                    break
                else:
                    return False
        else:
            pos.append(a)
    if st["urlenc"] and not st["get"]:
        return False
    if kind == "httpie":  # [METHOD] URL [item...]: only `q==x` and `Header:v` read
        if len(pos) > 1 and re.fullmatch(r"[A-Za-z]+", pos[0]) and pos.pop(0).upper() not in READ_METHODS:
            return False
        return all(QUERY_ITEM.fullmatch(x) for x in pos[1:])
    if any(not aimed(p) and UNREADABLE.search(p) for p in pos):  # `$OPTS`, `"$@"`: could carry -X or -d
        return False
    if st["post"] or bodies:
        return bool(bodies) and all(graphql_query(b) for b in bodies)
    return True


def eval_xargs(text, depth=0):
    """Whether text runs `eval`, or `xargs` whose program is one of CLIENTS, jira or acli (read through `bash -c`, `eval` and
    `xargs` texts and `$( )` bodies, as shell_strings does); what they run cannot be read. Too deep: yes."""
    if depth > MAX_DEPTH:
        return True
    clean, bodies = extract(prep(text))
    for w, prev in stream(clean, True):
        if w in ("(", ")"):
            continue
        b = base(w[0])
        if b == "eval" or (b == "xargs" and w[after_options(w, XARGS_VALUE):][:1] and
                           base(w[after_options(w, XARGS_VALUE):][0]) in CLIENTS + CLI):
            return True
        if any(eval_xargs(s, depth + 1) for s in nested(w, prev, False)[0]):
            return True
    return any(eval_xargs(b, depth + 1) for b in bodies)


def jira_cli_write(b, args):
    """Whether a Jira CLI command is not a plain read. An ALLOW-LIST: the verb must be one of JIRA_READS, or there is none
    (`jira --help`). The words are the non-flag ones that do not directly follow a flag (a flag's value: `-p ABC`, `--fields
    comment`). For `jira`, the verb is the first word, or the second after a noun (`jira issue list`, `jira ls`); for `acli`,
    the second word after `jira` (`acli jira workitem view`). Any other verb (create, transition, close, take, mv, rm...) is refused."""
    if b == "acli":
        if "jira" not in args:
            return False
        args = args[args.index("jira") + 1:]
    words = [a for i, a in enumerate(args) if not a.startswith("-") and not (i and args[i - 1].startswith("-") and "=" not in args[i - 1])]
    if b == "acli":
        words = words[1:2]
    elif words[:1] and words[0] in JIRA_NOUNS:
        words = words[1:2]
    else:
        words = words[:1]
    return bool(words) and words[0] not in JIRA_READS


def tracker_write(cmd, cwd):
    """Whether cmd is a tracker write, or a tracker call the guard cannot read. It judges ONLY simple commands whose program is
    curl, wget, http, xh (https, xhs, httpie), jira or acli: git, rg, echo and the like that merely name a tracker host are
    not judged. A client aimed at a tracker host (see aimed) passes only as a plain read (see plain_read); `eval`, and
    `xargs` of one of those programs, with a tracker host in the command, fail closed. The refusal text is linear_guard's."""
    if TRACKER_HOST.search(cmd) and eval_xargs(cmd):
        return True
    for w, _ in walked(cmd, cwd):
        b = base(w[0])
        if b in CLI:
            if jira_cli_write(b, w[1:]):
                return True
        elif b in CLIENTS:
            hosts = {aimed(a) for a in w[1:]} - {None}
            kind = b if b in ("curl", "wget") else "httpie"
            # a tracker host in the command and an expansion in a client word: the host may be built from it, so judge it too
            hidden = TRACKER_HOST.search(cmd) and any(UNREADABLE.search(a) for a in w[1:])
            if (hosts or hidden) and (not plain_read(w[1:], kind, hosts == {"linear"}) or (kind == "httpie" and STDIN_IN.search(unquoted(cmd)))):
                return True
    return False


def names_tracker(cmd):
    """Whether cmd names a tracker host, jira or acli (a cheap text test, for the error paths)."""
    return TRACKER_HOST.search(cmd) is not None or re.search(r"\b(?:jira|acli)\b", cmd) is not None


def naps(cmd):
    """Whether cmd has a `sleep` longer than SLEEP_MAX (literal text, coarse, like the burner rule)."""
    return any(float(n) * UNIT[u] > SLEEP_MAX for n, u in SLEEP.findall(cmd))


def judge(cmd, cwd):
    """The refusal reason for cmd, or None. The level is read last, and only when there is something a level decides."""
    if too_long(cmd) and level(cwd):  # at L0 to L3 (no level: read as before)
        return TOO_LONG
    force, write, kill, opaque, (tail, switch), burn = scan(cmd, cwd)
    if force:
        return FORCE
    if kill:
        return kill
    try:
        tracker = tracker_write(cmd, cwd)
    except Exception as e:  # fail closed: a level session does not send what the guard could not read
        print(f"shell_guard: {type(e).__name__}: {e}; refusing a tracker call at L1-L3", file=sys.stderr)
        tracker = names_tracker(cmd)
    if not (write or opaque or tail or switch or burn or tracker):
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
    if tracker and lv and lv["level"] != "L0":
        return DENY
    return None


def main():
    cmd = None
    try:
        data = json.load(sys.stdin)
        if data.get("tool_name") != "Bash":
            return
        cmd = data["tool_input"]["command"]
        cwd = data.get("cwd") or os.getcwd()
        reason = judge(cmd, cwd)
        if not reason and not data["tool_input"].get("run_in_background") and naps(cmd) and level(cwd):
            reason = NAP
    except Exception as e:  # fail open, except a command that names a tracker in an L1-L3 session (scan or level crashed)
        closed = isinstance(cmd, str) and names_tracker(cmd) and in_level()
        print(f"shell_guard: {type(e).__name__}: {e}; {'refusing a tracker call at L1-L3' if closed else 'allowing'}", file=sys.stderr)
        reason = DENY if closed else None
    if reason:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                 "permissionDecisionReason": reason}}))


if __name__ == "__main__":
    main()
