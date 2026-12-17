#!/usr/bin/env python3
"""loopkit shell guard: a PreToolUse hook (Bash) with five refusals.

Reads the hook JSON on stdin. Refuses (exit 0 + a deny JSON on stdout) when
  (a) a `git push` carries --force, -f (also in `-fu`), --force-with-lease[=..], --force-if-includes, --mirror (any
      abbreviation of a long option) or a `+refspec`. In every session and subagent: it needs no level.
      `git push origin :old` (a delete) and `--dry-run` pass.
  (c) the command runs `pkill` or `killall`, in every session (a pattern kill can stop other sessions' work). A `kill`
      with a pattern or group target is not checked yet.
  (d) the session is a level session (L0-L3, see level.py) and the command starts a claude session (CLAUDE, and CLAUDE_VIA
      for a tmux command or a launcher): the program `claude` (by basename; a native install path too) unless its first
      argument is `plugin`, `--version`/`-v`, `--help`/`-h`, or `agents` with `--json`; also through `tmux` (a command
      run by new-session, new-window, split-window, respawn-pane, respawn-window, display-popup, run-shell, tmux's own
      `-c`, or typed by send-keys; a tmux command sequence is read piece by piece; `source-file` and `-f` are not
      checked), `script`, `npx`/`bunx`/`pnpm dlx`/`bun x`/`npm exec`/`yarn dlx` of `@anthropic-ai/claude-code`, `node`
      on that package, and a command word `$(which claude)`. The one function that reads them is `starts_claude`.
  (e) the session is L3 and the command runs `ade new`.
  (b) the session is a level session (L0-L3) and the command writes a file through the shell: `sed -i`,
      `perl -i`, a `>` or `>>` redirection into a file, `tee FILE`, `python -c` or `node -e` code that writes a file, and
      a heredoc fed to python or node whose body does. `/dev/null`, `/dev/stderr`, `/dev/stdout`, `/dev/tty`,
      `/dev/fd/N`, fd dups (`2>&1`) and arithmetic (`(( a > b ))`) are not files.
When several hit, `judge` answers with the first of (a), (c), (d), (e), (b), in that order. A heredoc fed to bash, sh or
zsh is read as commands: every refusal applies to its body. A command wrapped in `heavy <who>` or `loopkit heavy <who>`
is read as the command it wraps.
Anything else, and any internal error, is allowed (exit 0, one line on stderr). Never writes a file (no .pyc either). The
command is read with heavy_guard's reader (imported): quotes, comments and heredoc bodies are data; `$( )`, backticks,
`bash -c`, `env`, `cd X &&` and the like are read through.
"""

import sys

sys.dont_write_bytecode = True  # before the imports below: a hook writes no file, not even a .pyc

import json  # noqa: E402
import os  # noqa: E402
import re  # noqa: E402
import shlex  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from heavy_guard import HEREDOC, SHELLS, base, close, entries, extract, loose, prep, quiet, strip, unquoted, walk  # noqa: E402
from level import level  # noqa: E402

FORCE = "never force-push without Yana: push a new branch instead, or ask"
KILL = "kill your own pids only (kill <pid>); a pattern kill can stop other sessions' work"
WRITE = ("loopkit: files change through the Read, Edit and Write tools, never the shell (the owner: \"this is SOP! not a "
         "one off ask\"). `cmd > file` is a shell write: use the program's own output flag. A program's own output file "
         "(a test report, a build artifact, a tool's -o) is fine. To change a file: use the Write/Edit tool; for long "
         "output use run_in_background or pipe to tail.")
CLAUDE = ("starting a claude session is the owner's alone (an interactive one can raise a folder-trust prompt; -p runs "
          "skip the dispatch and model guards). Instead: a headless review becomes an Agent-tool subagent with a named "
          "model; a -p --plugin-dir live check becomes piping hook JSON into the hook script; read Linear with your "
          "Linear tool if you have one, otherwise ask chief-of-staff.")
ADE_NEW = "an L3 goal never starts sessions; ask your parent (SendMessage) to start one"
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


def kills(cmd, cwd):
    """KILL when cmd runs `pkill` or `killall` (read through wrappers, `bash -c`, `heavy`, `$( )`), else None. A `kill`
    with a pattern or group target is not checked yet."""
    return KILL if any(base(w[0]) in ("pkill", "killall") for w, _ in walk(cmd, cwd, True)) else None


CLAUDE_PKG = re.compile(r"(?:--package=)?@anthropic-ai/claude-code(?:@\S*)?")
CLAUDE_DIR = "/@anthropic-ai/claude-code/"
NATIVE_DIR = "/claude/versions/"  # the native install: ~/.local/share/claude/versions/<ver>
MOD = "to see a mod live, prove it with the mod's own test suite; a live render is the owner's, ask your parent"
CLAUDE_VIA = CLAUDE + " " + MOD  # the reason when a tmux command or a launcher starts claude
TMUX_OWN = ("-L", "-S", "-f", "-c", "-T")  # tmux's own options that take a value (-c's is a shell command)
TMUX_VALUE = {  # the tmux commands that run or type a command, and their options that take a value
    "new-session": ("-c", "-e", "-F", "-n", "-s", "-t", "-x", "-y", "-f"),
    "new-window": ("-c", "-e", "-F", "-n", "-t"),
    "split-window": ("-c", "-e", "-F", "-l", "-t", "-p"),
    "respawn-pane": ("-c", "-e", "-t"),
    "respawn-window": ("-c", "-e", "-t"),
    "send-keys": ("-c", "-N", "-t"),
    "display-popup": ("-c", "-d", "-e", "-h", "-s", "-S", "-t", "-T", "-w", "-x", "-y", "-b"),  # -E is a flag
    "run-shell": ("-c", "-d", "-t"),
}
TMUX_ALIAS = {"new": "new-session", "neww": "new-window", "splitw": "split-window", "respawnp": "respawn-pane",
              "respawnw": "respawn-window", "send": "send-keys", "popup": "display-popup", "run": "run-shell"}
TMUX_PUNCT = re.compile(r"""(['"])([;&|()<>]+)\1|\\([;&|()<>])""")  # a `;`, `&&` ... given to a command as an argument (`\;`, `';'`)
KEYS = {"Enter": "\n", "C-m": "\n", "C-j": "\n", "KPEnter": "\n", "Space": " "}  # send-keys key names that type a character
SUBSTITUTED = re.compile(r"(?:^|[;&|(\n]|\b(?:then|do|else)\s)\s*(?:(?:\w+=\S*|env|nohup|exec|command|time)\s+)*"
                         r"\"?(?:\$\(|`)\s*(?:which|command\s+-v|type\s+-[pP])\s+(?:\S*/)?claude\s*(?:\)|`)\"?([^;&|()\n`]*)")


def claude_allowed(w):
    """Whether the `claude` command w (w[0] is the program) starts no session: its first argument is `plugin`,
    `--version`/`-v`, `--help`/`-h`, or `agents` with `--json`. An allow-list: anything else, and anything new, starts one."""
    first = w[1] if len(w) > 1 else None
    return first in ("plugin", "--version", "-v", "--help", "-h") or (first == "agents" and "--json" in w)


def hide_punct(text):
    """text with each punctuation word given as an argument (`\\;`, `';'`, `'&&'`) turned into a word the reader keeps in
    its command (it would end the command there); show_punct turns such a word back."""
    return TMUX_PUNCT.sub(lambda m: " \x00P" + (m.group(2) or m.group(3)).encode().hex() + " ", text)


def show_punct(a):
    return bytes.fromhex(a[2:]).decode() if a.startswith("\x00P") else a


def single_gone(text):
    """text without what is inside single quotes (double quotes stay: a `$( )` in them runs)."""
    out, q, i = [], None, 0
    while i < len(text):
        c = text[i]
        if q == "'":
            q = None if c == "'" else q
        elif c == "\\":
            out.append(text[i:i + 2])
            i += 2
            continue
        elif c == "'" and q is None:
            q = "'"
        else:
            q = (None if q == '"' else '"') if c == '"' else q
            out.append(c)
        i += 1
    return "".join(out)


def tmux_command(word):
    """The full name in TMUX_VALUE of the tmux command `word` stands for: the name, a tmux alias, or a unique prefix of
    at least 3 characters (tmux takes any unambiguous prefix); else None."""
    if word in TMUX_VALUE:
        return word
    if word in TMUX_ALIAS:
        return TMUX_ALIAS[word]
    names = [n for n in TMUX_VALUE if len(word) >= 3 and n.startswith(word)]
    return names[0] if len(names) == 1 else None


def tmux_texts(w):
    """The shell commands a `tmux [options] command [args] [; command ...]` word list runs or types, one text each: the
    value of tmux's own `-c`; the shell command of new-session, new-window, split-window, respawn-pane, respawn-window,
    display-popup and run-shell (their trailing words); and, for send-keys, each line typed (its words joined with no
    separator, `Enter`, `C-m`, `C-j` and `KPEnter` a newline, `Space` a space; with -l they are literal). A `;` word
    ends a command. Not checked: `source-file`, and tmux's `-f` config file."""
    w = [show_punct(a) for a in w]
    i, texts = 1, []
    while i < len(w) and w[i].startswith("-"):
        if w[i] == "-c" and i + 1 < len(w):
            texts.append(w[i + 1])
        i += 2 if w[i] in TMUX_OWN else 1
    pieces = [[]]
    for a in w[i:]:
        pieces.append([]) if a == ";" else pieces[-1].append(a)
    for p in pieces:
        sub = tmux_command(p[0]) if p else None
        if not sub:
            continue
        values, pos, flags, literal, j = TMUX_VALUE[sub], [], True, False, 1
        while j < len(p):
            a = p[j]
            if flags and a == "--":
                flags = False
            elif flags and a.startswith("-") and len(a) > 1:
                literal = literal or "l" in a[1:]
                for k, ch in enumerate(a[1:]):  # a cluster: the first option taking a value ends it (`-dt s`, `-ts`)
                    if "-" + ch in values:
                        j += k == len(a) - 2
                        break
            else:
                pos.append(a)
            j += 1
        if sub == "send-keys":
            texts += "".join(a if literal else KEYS.get(a, a) for a in pos).split("\n")
        else:  # one word is the shell command as written; several are an argv
            texts.append(shlex.join(pos) if len(pos) > 1 else " ".join(pos))
    return texts


def starts_claude(w, cwd="/"):
    """0 when the command w starts no claude session, 1 when it is `claude` itself, 2 when a launcher starts one. One
    function for every path to claude, so another guard can reuse it:
      - the program `claude` (by basename), or a native install path (`.../claude/versions/<ver>`), unless claude_allowed(w);
      - `tmux` whose commands (tmux_texts) run or type one, each read as a whole command line (`cd X && claude` counts);
      - `script [-q] file claude ...`, `script -c|-qc|--command 'claude ...' file`;
      - `npx`, `bunx`, `pnpm dlx`, `bun x`, `npm exec`, `yarn dlx` of `@anthropic-ai/claude-code[@ver]` (also as
        `--package=`), and `node .../@anthropic-ai/claude-code/...`, read as `claude` with the words after the package."""
    b = base(w[0])
    if b == "claude" or NATIVE_DIR in w[0]:
        return 0 if claude_allowed(w) else 1
    if b == "tmux":
        return 2 if any(claude_kind(t, cwd) for t in tmux_texts(w)) else 0
    if b == "script":
        i, texts = 1, []
        while i < len(w) and w[i].startswith("-"):
            a = w[i]
            if a.startswith("--command="):
                texts.append(a.partition("=")[2])
            elif a == "--command" and i + 1 < len(w):
                texts.append(w[i + 1])
                i += 1
            elif not a.startswith("--") and "c" in a[1:]:  # a cluster with c (`-c`, `-qc`): the command follows, or is glued
                if a[a.index("c") + 1:]:
                    texts.append(a[a.index("c") + 1:])
                elif i + 1 < len(w):
                    texts.append(w[i + 1])
                    i += 1
            elif a in ("-t", "-F", "-T", "-E", "-I", "-O", "-B", "-m"):
                i += 1
            i += 1
        rest = w[i + 1:]  # w[i] is the typescript file
        texts.append(shlex.join(rest) if len(rest) > 1 else " ".join(rest))
        return 2 if any(claude_kind(t, cwd) for t in texts) else 0
    dlx = b in ("npx", "bunx") or (b == "pnpm" and w[1:2] == ["dlx"]) or (b == "yarn" and w[1:2] == ["dlx"]) \
        or (b == "bun" and w[1:2] == ["x"]) or (b == "npm" and w[1:2] in (["exec"], ["x"]))
    pkg = CLAUDE_PKG.fullmatch if dlx else (lambda a: CLAUDE_DIR in a) if b == "node" else None
    i = next((i for i, a in enumerate(w) if pkg and pkg(a)), None)
    return 2 if i is not None and starts_claude(["claude"] + w[i + 1:], cwd) else 0


def claude_kind(cmd, cwd):
    """0 when cmd starts no claude session, 1 when a `claude` command does, 2 when a launcher does. cmd is read through
    wrappers, `bash -c`/`sh -c` strings, `heavy`, `$( )` bodies, a tmux command sequence (a `;` argument, `\\;` or `';'`,
    does not end the command), and a command word that is `$(which claude)`, `` `which claude` ``, `$(command -v claude)`
    or `$(type -P claude)`, bare or in double quotes."""
    text, bodies = extract(prep(cmd))
    kinds = [starts_claude(w, c) for w, c in walk(cmd, cwd, True)]
    if TMUX_PUNCT.search(cmd):
        kinds += [starts_claude(w, c) for w, c in quiet(hide_punct(cmd), cwd, True)]
    kinds += [2 for m in SUBSTITUTED.finditer(single_gone(prep(cmd))) if starts_claude(["claude"] + m.group(1).split(), cwd)]
    kinds += [claude_kind(s, cwd) for s in list(shell_strings(text)) + bodies]
    return max(kinds, default=0)


def claude_starts(cmd, cwd):
    """CLAUDE when cmd starts a claude session (see claude_kind), CLAUDE_VIA when a tmux command or a launcher does, else None."""
    return (None, CLAUDE, CLAUDE_VIA)[claude_kind(cmd, cwd)]


def ade_new(cmd, cwd):
    """ADE_NEW when cmd runs `ade new` (read like any command), else None."""
    return ADE_NEW if any(base(w[0]) == "ade" and w[1:2] == ["new"] for w, _ in walk(cmd, cwd, True)) else None


def scan(cmd, cwd):
    """(force, write, kill, claude, ade): whether cmd force-pushes, writes a file through the shell, kills by pattern,
    starts a claude session, or runs `ade new`. A heredoc fed to python or node is scanned with that language's write
    patterns, one fed to a shell as commands."""
    force, write, kill = any(force_push(w) for w, _ in walk(cmd, cwd, True)), writes(cmd, cwd), kills(cmd, cwd)
    claude, ade = claude_starts(cmd, cwd), ade_new(cmd, cwd)
    for before, body in heredocs(cmd):
        kind = stdin_program(before)
        if kind == "python":
            write = write or bool(PY_WRITES.search(body))
        elif kind == "node":
            write = write or bool(NODE_WRITES.search(body))
        elif kind == "shell":
            f, wr, k, c, a = scan(body, cwd)
            force, write, kill, claude, ade = force or f, write or wr, kill or k, claude or c, ade or a
    return force, write, kill, claude, ade


def judge(cmd, cwd):
    """The refusal reason for cmd, or None."""
    force, write, kill, claude, ade = scan(cmd, cwd)
    if force:
        return FORCE
    if kill:
        return kill
    lv = level(cwd) if write or claude or ade else None
    if claude and lv:  # every level, L0 to L3
        return claude
    if ade and lv and lv["level"] == "L3":
        return ade
    if write and lv:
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
