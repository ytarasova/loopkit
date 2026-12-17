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
  (d) the session is L1, L2 or L3 and the command calls Jira's REST API to write (curl, wget, http/https, xh at a host ending
      in .atlassian.net, path /rest/..., with POST, PUT, PATCH or DELETE, or a body and no explicit GET; a GET passes),
      or runs a Jira CLI write (`acli jira <noun> <verb>`, or `jira issue|epic|sprint
      <verb>`, the verb create, edit, update, transition, comment, assign, link, delete, clone, move, add, remove, ...), or
      sends a GraphQL mutation to Linear's API: curl, wget, http, https, xh
      or python/node code with requests, fetch or urllib, that holds `api.linear.app` and the word `mutation` (case
      ignored) in its words, in a heredoc fed to it, or in a `-d @file` / `--data-binary @file` file (a regular file of
      at most 64 KB; a missing or unreadable one is not refused). A query passes. The reason is linear_guard's.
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
from linear_guard import DENY  # noqa: E402 (one refusal text for the MCP tools and the API)

FORCE = "never force-push without Yana: push a new branch instead, or ask"
KILL = "kill your own pids only (kill <pid>); a pattern kill can stop other sessions' work"
WRITE = ("loopkit: files change through the Read, Edit and Write tools, never the shell (the owner: \"this is SOP! not a "
         "one off ask\"). `cmd > file` is a shell write: use the program's own output flag. A program's own output file "
         "(a test report, a build artifact, a tool's -o) is fine. To change a file: use the Write/Edit tool; for long "
         "output use run_in_background or pipe to tail.")
GIT_VALUE = ("-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env")  # git's own options that take a value
DEVICE = r"/dev/(?:null|stderr|stdout|tty|fd/\d+)"  # not files
QUOTED_DEV = re.compile(rf"""(['"]){DEVICE}\1""")
PY_WRITES = re.compile(r"""open\([^)]*,\s*(?:mode\s*=\s*)?['"][wax][+bt]*['"]\s*[,)]|\bwrite_text\(|\bwrite_bytes\(""")
NODE_WRITES = re.compile(r"\b(?:writeFile|appendFile|createWriteStream)(?:Sync)?\(")
HTTP = ("curl", "wget", "http", "https", "httpie", "xh", "xhs")  # clients whose command line holds the request
# A Jira CLI verb that writes (the tracker names are linear_guard.TRACKERS); `comment add` and `worklog add` start with one
JIRA_VERBS = ("create", "edit", "update", "transition", "comment", "assign", "link", "unlink", "delete", "clone", "move",
              "add", "remove", "worklog")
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


def kills(cmd, cwd):
    """KILL when cmd runs `pkill` or `killall` (read through wrappers, `bash -c`, `heavy`, `$( )`), else None. A `kill`
    with a pattern or group target is not checked yet."""
    return KILL if any(base(w[0]) in ("pkill", "killall") for w, _ in walk(cmd, cwd, True)) else None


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


def data_file(w, folder):
    """The text of each `@file` data argument of w (`-d @f`, `--data-binary @f`, `-d@f`, `--data=@f`) that is a regular
    file of at most 64 KB and readable; a missing or unreadable one is nothing."""
    text = []
    for a in w[1:]:
        m = re.fullmatch(r"(?:-[A-Za-z]|--[\w-]+=)?@(.+)", a)
        if m:
            try:
                path = os.path.join(folder, os.path.expanduser(m.group(1)))
                if os.path.isfile(path) and os.path.getsize(path) <= 65536:
                    with open(path, encoding="utf-8", errors="replace") as f:
                        text.append(f.read())
            except OSError:
                pass
    return " ".join(text)


def linear_mutation(cmd, cwd):
    """Whether cmd is curl, wget, http/https/xh, or python/node code with requests, fetch or urllib, that holds
    `api.linear.app` and the word `mutation` (case ignored): in its words, a heredoc fed to it, or an `@file` it posts."""
    def hit(b, text):
        low = text.lower()
        return "api.linear.app" in low and "mutation" in low and (b in HTTP or re.search(r"requests|fetch|urllib", low) is not None)

    def tool(w):
        return base(w[0]) in HTTP or re.fullmatch(r"python[\d.]*|node", base(w[0])) is not None

    for w, folder in walk(cmd, cwd, True):
        if tool(w) and hit(base(w[0]), " ".join(w) + " " + data_file(w, folder)):
            return True
    for before, body in heredocs(cmd):
        if any(tool(w) and hit(base(w[0]), " ".join(w) + " " + body) for w, _ in walk(before, cwd, True)):
            return True
    return False


def jira_cli(cmd, cwd):
    """Whether cmd runs a Jira CLI write: `acli jira <noun> <verb>` or jira-cli's `jira issue|epic|sprint <verb>`, the
    verb in JIRA_VERBS. Cheap: the first three (two) words that are not flags; a flag with a value before them hides it."""
    for w, _ in walk(cmd, cwd, True):
        args = [a for a in w[1:] if not a.startswith("-")]
        if base(w[0]) == "acli" and len(args) > 2 and args[0] == "jira" and args[2] in JIRA_VERBS:
            return True
        if base(w[0]) == "jira" and len(args) > 1 and args[0] in ("issue", "epic", "sprint") and args[1] in JIRA_VERBS:
            return True
    return False


JIRA_URL = re.compile(r"(?i)(?:--url=)?(?:\w+://)?(?:[^/@]*@)?[\w-]+(?:\.[\w-]+)*\.atlassian\.net(?::\d+)?/rest/")
WRITE_METHODS = ("POST", "PUT", "PATCH", "DELETE")
DATA_FLAG = {  # the options that send a body, by client (wget's -d and -T are debug and timeout, so it has its own)
    "curl": re.compile(r"-d.*|--data(?:-\w+)?(?:=.*)?|--json(?:=.*)?|-F.*|--form(?:-string)?(?:=.*)?|-T.*|--upload-file(?:=.*)?"),
    "wget": re.compile(r"--(?:post-data|post-file|body-data|body-file)(?:=.*)?"),
    "httpie": re.compile(r"--json|-j|--form|-f|--multipart"),
}
DATA_ITEM = re.compile(r"[\w.-]+(?::=|=(?!=))")  # httpie and xh body items; `q==x` is a query parameter, `H:v` a header


def jira_rest(cmd, cwd):
    """Whether cmd is curl, wget, http/https or xh calling `<host>.atlassian.net/rest/...` to write: a POST, PUT, PATCH or
    DELETE (-X, --request, --method, or httpie's method word), or a body (-d, --data*, --json, -F, --form, -T, --post-data,
    httpie items) with no explicit GET (-X GET, -G, --method=GET, `GET`). A GET passes. The host must end in .atlassian.net."""
    for w, _ in walk(cmd, cwd, True):
        b, args = base(w[0]), w[1:]
        if b not in HTTP or not any(JIRA_URL.match(a) for a in args):
            continue
        method, body = None, False
        kind = b if b in ("curl", "wget") else "httpie"  # http, https, httpie, xh and xhs share one shape
        for i, a in enumerate(args):
            m = re.fullmatch(r"-X(\w+)|--request=(\w+)|--method=(\w+)", a)
            if m:
                method = next(g for g in m.groups() if g).upper()
            elif a in ("-X", "--request", "--method") and i + 1 < len(args):
                method = args[i + 1].upper()
            elif a in ("-G", "--get"):
                method = method or "GET"
            elif a.upper() in WRITE_METHODS + ("GET",) and kind == "httpie" and not a.startswith("-"):
                method = a.upper()  # httpie and xh: the method is a bare word
            elif DATA_FLAG[kind].fullmatch(a) or (kind == "httpie" and DATA_ITEM.match(a)):
                body = True
        if method in WRITE_METHODS or (method is None and body):
            return True
    return False


TRACKER_HOST = re.compile(r"(?i)atlassian\.net|api\.linear\.app")
BODY_OPT = re.compile(r"(?:-X|-d|-F|-T|--(?:request|method|data[\w-]*|json|form(?:-string)?|upload-file|post-data|post-file|body-data|body-file))(?:=.*|.+)?")
KNOWN_OPT = re.compile(  # the options a call to a tracker's API is read through; any other option is not parsed
    r"-[sSLkiIvfqnNpG]+|-[uHAmeb]|-[uHAm].+|--(?:silent|show-error|location|insecure|include|head|verbose|fail|compressed|get|user|header|"
    r"url|output|max-time|connect-timeout|no-check-certificate|quiet|user-agent|auth|print|pretty|ignore-stdin|check-status|"
    r"follow|verify|timeout|multipart|offline|https|server-response|tries|retry)(?:=.*)?|-O|-o|-j|-f|--form|--json|" + BODY_OPT.pattern)


def tracker_api_unreadable(cmd, cwd):
    """Whether cmd is curl, wget, http/https or xh naming atlassian.net or api.linear.app with something not parsed: a `$` or
    a backtick in the URL, the method or a body argument (httpie: anywhere), or an option not in KNOWN_OPT. Refused: what
    it sends cannot be read, so it is not guessed."""
    for w, _ in walk(cmd, cwd, True):
        args = w[1:]
        if base(w[0]) not in HTTP or not TRACKER_HOST.search(" ".join(args)):
            continue
        httpie = base(w[0]) not in ("curl", "wget")
        if "`" in cmd or "$(" in cmd:  # walk reads a substitution through, so its word no longer shows it
            return True
        for i, a in enumerate(args):
            if a.startswith("-") and a != "-" and not KNOWN_OPT.fullmatch(a):
                return True
            if ("$" in a or "`" in a) and (httpie or TRACKER_HOST.search(a) or BODY_OPT.fullmatch(a) or (i and BODY_OPT.fullmatch(args[i - 1]))):
                return True
    return False


def judge(cmd, cwd):
    """The refusal reason for cmd, or None."""
    force, write, kill = scan(cmd, cwd)
    if force:
        return FORCE
    if kill:
        return kill
    if write and level(cwd):
        return WRITE
    if (linear_mutation(cmd, cwd) or jira_cli(cmd, cwd) or jira_rest(cmd, cwd) or tracker_api_unreadable(cmd, cwd)) and (lv := level(cwd)) and lv["level"] != "L0":
        return DENY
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
