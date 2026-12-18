"""agy backend over ACP with a deny-by-default permission guard, steering, and cancel."""

from __future__ import annotations

import asyncio
import contextlib
import dataclasses
import fnmatch
import json
import os
import re
import shlex
import shutil
import sys
import tempfile
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any

import acp  # pyright: ignore[reportMissingImports]
from acp import schema  # pyright: ignore[reportMissingImports]

if TYPE_CHECKING:
    from a2a_daemon.server import AuditLog, BackendResult

DEFAULT_AGY_COMMAND: tuple[str, ...] = (
    "agy",
    "acp",
    "--stdio",
    "--process-per-session",
    "--sandbox",
)

AGY_ENV_ALLOWLIST: tuple[str, ...] = (
    "PATH",
    "HOME",
    "LANG",
    "TMPDIR",
    "XDG_CONFIG_HOME",
    "XDG_DATA_HOME",
    "XDG_STATE_HOME",
    "XDG_CACHE_HOME",
)

AUDIT_CMD_MAX_LEN = 200
STDIO_STREAM_LIMIT = 4 * 1024 * 1024

ALLOWED_READ_TOOLS = frozenset({"read_file"})
ALLOWED_EDIT_TOOLS = frozenset({"write_file", "edit_file"})
ALLOWED_EXEC_TOOLS = frozenset({"run_command"})

SHELLS = frozenset({"sh", "bash", "zsh", "dash", "ksh", "fish", "csh", "tcsh", "ash"})
FORBIDDEN_EXEC_WRAPPERS = frozenset({"eval", "exec", "source", ".", "sudo", "su", "doas", "xargs", "parallel"})
NETWORK_TOOLS = frozenset(
    {
        "curl",
        "wget",
        "nc",
        "ncat",
        "netcat",
        "socat",
        "ssh",
        "scp",
        "sftp",
        "ftp",
        "telnet",
        "http",
        "https",
        "xh",
        "aria2c",
        "axel",
        "dig",
        "nslookup",
        "ping",
        "nmap",
    }
)

DANGEROUS_ENV_VARS = frozenset(
    {
        "PATH",
        "LD_PRELOAD",
        "LD_LIBRARY_PATH",
        "DYLD_INSERT_LIBRARIES",
        "DYLD_LIBRARY_PATH",
        "DYLD_FRAMEWORK_PATH",
        "PYTHONPATH",
        "BASH_ENV",
        "ENV",
        "IFS",
        "CDPATH",
    }
)

SECRET_EXTENSIONS = frozenset(
    {
        ".key",
        ".pem",
        ".p12",
        ".pfx",
        ".pkcs12",
        ".jks",
        ".keystore",
        ".kdbx",
        ".ppk",
        ".ovpn",
        ".secret",
        ".age",
    }
)
SECRET_BASENAMES = frozenset(
    {
        "id_rsa",
        "id_dsa",
        "id_ecdsa",
        "id_ed25519",
        "id_ed25519_sk",
        "id_ecdsa_sk",
        ".netrc",
        "_netrc",
        ".npmrc",
        ".pypirc",
        ".pgpass",
        ".htpasswd",
        "credentials.json",
        "secrets.json",
        "secrets.yaml",
        "secrets.yml",
        "service-account.json",
        "service_account.json",
        "master.key",
    }
)
SECRET_HOME_DIRS = (".ssh", ".gnupg", ".aws", ".kube", ".gemini")

SAFE_DEVICE_PATHS = frozenset({"/dev/null", "/dev/stdout", "/dev/stderr", "/dev/tty"})
DEV_FD_RE = re.compile(r"^/dev/fd/\d+$")
FD_DUP_RE = re.compile(r"^&\d+$")
REDIR_OP_RE = re.compile(r"^(?:\d*)(?:>>|>\||<>|>&|&>>|&>|<<|<|>)$")

WRITE_SINGLE_TARGET_TOOLS = frozenset(
    {"touch", "mkdir", "rmdir", "truncate", "unlink", "shred", "chmod", "chown", "chgrp", "tee"}
)
WRITE_DEST_TOOLS = frozenset({"cp", "mv", "ln", "install", "rsync"})
GENERIC_OUT_FLAGS = frozenset({"-o", "--output", "--out", "--out-dir", "--dest"})

GIT_VALUE_FLAGS = frozenset({"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env"})
UV_VALUE_FLAGS = frozenset({"--with", "--python", "-p", "--project", "--directory", "--env-file", "--extra", "--group"})

HEAVY_RUNNER_TOOLS = frozenset(
    {
        "pytest",
        "py.test",
        "tox",
        "nox",
        "vitest",
        "jest",
        "mocha",
        "ava",
        "playwright",
        "cypress",
        "rspec",
        "phpunit",
        "ctest",
        "make",
        "cmake",
        "ninja",
        "meson",
        "bazel",
        "buck",
        "buck2",
        "gradle",
        "gradlew",
        "mvn",
        "mvnw",
        "tsc",
        "webpack",
        "esbuild",
        "rollup",
        "parcel",
        "xcodebuild",
        "npm",
        "pnpm",
        "yarn",
        "bun",
        "cargo",
        "go",
        "dotnet",
        "swift",
        "vite",
        "turbo",
        "next",
        "uv",
        "uvx",
        "python",
        "python3",
    }
)
DIRECT_HEAVY_TOOLS = frozenset(
    {
        "pytest",
        "py.test",
        "tox",
        "nox",
        "vitest",
        "jest",
        "mocha",
        "ava",
        "playwright",
        "cypress",
        "rspec",
        "phpunit",
        "ctest",
        "make",
        "cmake",
        "ninja",
        "meson",
        "bazel",
        "buck",
        "buck2",
        "gradle",
        "gradlew",
        "mvn",
        "mvnw",
        "tsc",
        "webpack",
        "esbuild",
        "rollup",
        "parcel",
        "xcodebuild",
    }
)
PKG_MANAGER_HEAVY_SUBCMDS = frozenset({"test", "t", "build"})

_AUDIT_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(?i)(Bearer|Basic)\s+[A-Za-z0-9._~+/-]+=*"), r"\1 [REDACTED]"),
    (
        re.compile(
            r"(?i)\b([A-Z0-9_]*(?:KEY|TOKEN|SECRET|PASS|PASSWORD|PWD|AUTH|CREDENTIAL|CRED)[A-Z0-9_]*)=([^\s'\";]+|'[^']*'|\"[^\"]*\")"
        ),
        r"\1=[REDACTED]",
    ),
    (
        re.compile(r"(?i)(--?(?:token|api[-_]?key|password|passwd|secret|auth)[=\s]+)(\S+)"),
        r"\1[REDACTED]",
    ),
    (
        re.compile(r"(?i)([a-z][a-z0-9+.-]*://[^:/\s@]+:)([^@\s]+)(@)"),
        r"\1[REDACTED]\3",
    ),
    (
        re.compile(
            r"\b(?:sk-[A-Za-z0-9_-]{8,}|gh[pousr]_[A-Za-z0-9_]{8,}|github_pat_[A-Za-z0-9_]{8,}|AIza[0-9A-Za-z_-]{8,}|AKIA[0-9A-Z]{8,}|xox[baprs]-[0-9A-Za-z-]{8,})\b"
        ),
        "[REDACTED]",
    ),
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"), "[REDACTED]"),
)


@dataclasses.dataclass(frozen=True)
class GuardDecision:
    """Result of evaluating one ACP permission request."""

    allowed: bool
    reason: str
    kind: str | None
    name: str | None
    command: str | None = None
    paths: tuple[str, ...] = ()


def validate_agy_command(command: Sequence[str]) -> tuple[str, ...]:
    """Validate the agy CLI command and refuse --dangerously-skip-permissions."""
    args = tuple(str(arg) for arg in command)
    if not args or not args[0]:
        raise ValueError("agy command must not be empty")
    for arg in args:
        if arg == "--dangerously-skip-permissions" or arg.startswith("--dangerously-skip-permissions="):
            raise ValueError("--dangerously-skip-permissions is forbidden")
    return args


def build_agy_env(base_env: Mapping[str, str] | None = None) -> dict[str, str]:
    """Build a short allowlisted environment for the agy ACP child process."""
    source = os.environ if base_env is None else base_env
    return {key: source[key] for key in AGY_ENV_ALLOWLIST if key in source}


def worktree_name(cwd: str | Path) -> str:
    """Derive a safe single-token worktree name from the task cwd."""
    resolved = Path(os.path.realpath(cwd))
    raw = resolved.name or "worktree"
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", raw).strip("-")
    if not cleaned or cleaned in {".", ".."}:
        return "worktree"
    return cleaned


def format_agy_brief(brief: str, cwd: str | Path) -> str:
    """Ensure every brief sent to agy ends with the heavy-command rule."""
    rule = f"Rule: run heavy commands as `heavy {worktree_name(cwd)} <command>`."
    stripped = brief.rstrip()
    if stripped.endswith(rule):
        return stripped
    if not stripped:
        return rule
    return f"{stripped}\n\n{rule}"


def sanitize_command_for_audit(command: str, max_len: int = AUDIT_CMD_MAX_LEN) -> str:
    """Mask secret-looking substrings and truncate command text to 200 characters."""
    masked = command
    for pattern, repl in _AUDIT_PATTERNS:
        masked = pattern.sub(repl, masked)
    collapsed = " ".join(masked.split())
    if len(collapsed) <= max_len:
        return collapsed
    return collapsed[: max_len - 3] + "..."


def _is_inside(candidate: Path, root: Path) -> bool:
    try:
        candidate.relative_to(root)
        return True
    except ValueError:
        return False


def _resolve_path(raw_path: str, base_cwd: Path) -> Path:
    if not raw_path or "\x00" in raw_path:
        raise ValueError("empty or null path")
    expanded = os.path.expanduser(raw_path)
    joined = Path(expanded) if os.path.isabs(expanded) else base_cwd / expanded
    return Path(os.path.realpath(joined))


def _matches_secret_name(name: str) -> bool:
    lower = name.lower()
    if not lower:
        return False
    if lower.startswith(".env") or lower.endswith(".env"):
        return True
    if any(lower.endswith(ext) for ext in SECRET_EXTENSIONS):
        return True
    if lower in SECRET_BASENAMES:
        return True
    if fnmatch.fnmatch(lower, ".env*") or fnmatch.fnmatch(lower, "*.env"):
        return True
    return False


def is_secret_path(raw_path: str, resolved_path: Path, daemon_home: Path) -> bool:
    """Return True if raw_path or resolved_path targets a secret file or the daemon home."""
    resolved_home = Path(os.path.realpath(daemon_home))
    if resolved_path == resolved_home or _is_inside(resolved_path, resolved_home):
        return True

    user_home = Path(os.path.realpath(os.path.expanduser("~")))
    for sub in SECRET_HOME_DIRS:
        secret_dir = user_home / sub
        if resolved_path == secret_dir or _is_inside(resolved_path, secret_dir):
            return True

    raw_expanded = os.path.expanduser(raw_path)
    raw_parts = [part for part in Path(raw_expanded).parts if part not in {"/", "\\", ".", ".."}]
    res_parts = [part for part in resolved_path.parts if part not in {"/", "\\", ".", ".."}]
    return any(_matches_secret_name(part) for part in (*raw_parts, *res_parts))


def _is_safe_device_or_dup(target: str) -> bool:
    return (
        target in SAFE_DEVICE_PATHS
        or DEV_FD_RE.fullmatch(target) is not None
        or FD_DUP_RE.fullmatch(target) is not None
    )


def _has_dynamic_syntax(command: str) -> str | None:
    """Reject unparseable quotes, command substitution, process substitution, heredocs, subshells."""
    quote: str | None = None
    i = 0
    n = len(command)
    while i < n:
        ch = command[i]
        if quote == "'":
            if ch == "'":
                quote = None
            i += 1
            continue
        if ch == "\\":
            if i + 1 >= n:
                return "trailing backslash"
            i += 2
            continue
        if quote == '"':
            if ch == '"':
                quote = None
            elif ch == "$" and command[i + 1 : i + 2] == "(":
                return "command substitution is not allowed"
            elif ch == "`":
                return "backtick substitution is not allowed"
            i += 1
            continue

        if ch in {"'", '"'}:
            quote = ch
        elif ch == "#" and (i == 0 or command[i - 1] in " \t\n;&|"):
            while i < n and command[i] != "\n":
                i += 1
            continue
        elif ch == "$" and command[i + 1 : i + 2] == "(":
            return "command substitution is not allowed"
        elif ch == "`":
            return "backtick substitution is not allowed"
        elif command[i : i + 2] in {"<(", ">("}:
            return "process substitution is not allowed"
        elif command[i : i + 2] == "<<":
            return "heredoc is not allowed"
        elif ch in {"(", ")"}:
            return "subshell grouping is not allowed"
        elif ch == "&":
            nxt = command[i + 1 : i + 2]
            prev = command[i - 1 : i] if i > 0 else ""
            if nxt == "&":
                i += 2
                continue
            if nxt == ">" or prev in {">", "|"}:
                i += 1
                continue
            return "background execution is not allowed"
        i += 1

    if quote is not None:
        return "unclosed quote"
    return None


@dataclasses.dataclass
class _SimpleCommand:
    words: list[str]
    redirections: list[tuple[str, str]]


def _parse_shell_commands(command: str) -> list[_SimpleCommand]:
    lex = shlex.shlex(command, posix=True, punctuation_chars=";&|()<>\n")
    lex.whitespace = " \t\r"
    lex.whitespace_split = True
    lex.commenters = "#"
    tokens = list(lex)

    commands: list[_SimpleCommand] = []
    words: list[str] = []
    redirections: list[tuple[str, str]] = []
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok in {";", "&&", "||", "|", "|&", "\n"}:
            if words or redirections:
                commands.append(_SimpleCommand(words=words, redirections=redirections))
                words = []
                redirections = []
            i += 1
            continue
        if tok in {"(", ")", "&"}:
            raise ValueError(f"unsupported shell operator: {tok}")
        # Handle optional fd digit attached before redirection operator (`2>` `>` -> `2`, `>`)
        if tok.isdigit() and i + 1 < len(tokens) and REDIR_OP_RE.fullmatch(tokens[i + 1]):
            op = tok + tokens[i + 1]
            if i + 2 >= len(tokens):
                raise ValueError("missing redirection target")
            redirections.append((op, tokens[i + 2]))
            i += 3
            continue
        if REDIR_OP_RE.fullmatch(tok):
            if i + 1 >= len(tokens):
                raise ValueError("missing redirection target")
            redirections.append((tok, tokens[i + 1]))
            i += 2
            continue
        words.append(tok)
        i += 1

    if words or redirections:
        commands.append(_SimpleCommand(words=words, redirections=redirections))
    return commands


def _has_glob_or_var(token: str) -> bool:
    return any(ch in token for ch in ("$", "*", "?", "["))


def _check_arg_secret(arg: str, effective_cwd: Path, daemon_home: Path) -> str | None:
    if not arg or arg in {"-", "--"}:
        return None
    candidates = [arg]
    if "=" in arg and arg.startswith("-"):
        _, val = arg.split("=", 1)
        if val:
            candidates.append(val)
    for cand in candidates:
        parts = cand.split("/")
        if any(_matches_secret_name(p) for p in parts if p):
            return f"secret file reference refused: {cand}"
        try:
            resolved = _resolve_path(cand, effective_cwd)
        except ValueError:
            continue
        if is_secret_path(cand, resolved, daemon_home):
            return f"secret path access refused: {cand}"
    return None


def _check_redirections(
    redirections: Sequence[tuple[str, str]],
    effective_cwd: Path,
    root_cwd: Path,
    daemon_home: Path,
) -> str | None:
    for op, target in redirections:
        if target in {"(", ")", ";", "&", "|", "\n"}:
            return "malformed redirection"
        if _is_safe_device_or_dup(target) or (op.endswith(">&") and target.isdigit()):
            continue
        if _has_glob_or_var(target):
            return "dynamic redirection target is not allowed"
        try:
            resolved = _resolve_path(target, effective_cwd)
        except ValueError:
            return "invalid redirection path"
        if is_secret_path(target, resolved, daemon_home):
            return f"redirection targets secret file: {target}"
        if "<" not in op and not _is_inside(resolved, root_cwd):
            return f"redirection writes outside cwd: {target}"
    return None


def _check_git_command(words: Sequence[str], effective_cwd: Path, root_cwd: Path) -> str | None:
    i = 1
    while i < len(words):
        w = words[i]
        if w == "--":
            i += 1
            break
        if w in GIT_VALUE_FLAGS:
            if i + 1 >= len(words):
                return "malformed git option"
            if w in {"-C", "--git-dir", "--work-tree"}:
                try:
                    resolved = _resolve_path(words[i + 1], effective_cwd)
                except ValueError:
                    return "invalid git path"
                if not _is_inside(resolved, root_cwd):
                    return f"git {w} outside cwd"
            i += 2
            continue
        if w.startswith(("--git-dir=", "--work-tree=")):
            _, val = w.split("=", 1)
            try:
                resolved = _resolve_path(val, effective_cwd)
            except ValueError:
                return "invalid git path"
            if not _is_inside(resolved, root_cwd):
                return "git path outside cwd"
            i += 1
            continue
        if w.startswith("-"):
            i += 1
            continue
        break

    if i >= len(words):
        return None
    sub = words[i]
    rest = words[i + 1 :]

    if sub == "push":
        flags_active = True
        for arg in rest:
            if flags_active and arg == "--":
                flags_active = False
                continue
            if flags_active and arg.startswith("-"):
                if arg.startswith("--force") or (arg.startswith("--") and len(arg) > 2 and "force".startswith(arg[2:])):
                    return "git force push is refused"
                if arg.startswith("--") and len(arg) > 2 and "mirror".startswith(arg[2:]):
                    return "git mirror push is refused"
                if not arg.startswith("--") and "f" in arg[1:]:
                    return "git force push is refused"
            elif arg.startswith("+"):
                return "git +refspec force push is refused"
        return None

    if sub in {"rebase", "filter-branch", "filter-repo", "update-ref", "replace"}:
        return f"git history rewrite ({sub}) is refused"

    if sub == "commit":
        for arg in rest:
            if arg == "--":
                break
            if arg == "--amend" or arg.startswith("--amend=") or (arg.startswith("--") and len(arg) >= 4 and "amend".startswith(arg[2:])):
                return "git commit --amend is refused"

    if sub == "reset":
        if "--" not in rest:
            return "git reset rewriting HEAD is refused"
        for arg in rest:
            if arg == "--":
                break
            if arg in {"--hard", "--soft", "--mixed", "--merge", "--keep"}:
                return f"git reset {arg} is refused"

    if sub == "reflog":
        for arg in rest:
            if arg in {"expire", "delete"}:
                return f"git reflog {arg} is refused"

    if sub == "branch":
        for arg in rest:
            if arg == "--":
                break
            if arg in {"-f", "--force", "-D", "-M", "-C"} or (
                arg.startswith("-") and not arg.startswith("--") and "f" in arg[1:]
            ):
                return "git branch force operation is refused"

    if sub in {"checkout", "switch"}:
        for arg in rest:
            if arg == "--":
                break
            if (sub == "checkout" and arg == "-B") or (sub == "switch" and arg == "-C"):
                return f"git {sub} {arg} force branch move is refused"

    if sub == "clone":
        return "git clone is refused"

    if sub == "worktree" and rest and rest[0] == "add":
        for arg in rest[1:]:
            if not arg.startswith("-"):
                try:
                    resolved = _resolve_path(arg, effective_cwd)
                except ValueError:
                    return "invalid worktree path"
                if not _is_inside(resolved, root_cwd):
                    return "git worktree add outside cwd is refused"
                break

    return None


def _check_rm_command(words: Sequence[str], effective_cwd: Path, root_cwd: Path) -> str | None:
    recursive = False
    operands: list[str] = []
    flags_active = True
    for arg in words[1:]:
        if flags_active and arg == "--":
            flags_active = False
            continue
        if flags_active and arg.startswith("-"):
            if arg == "--recursive":
                recursive = True
            elif not arg.startswith("--") and ("r" in arg[1:] or "R" in arg[1:]):
                recursive = True
            continue
        operands.append(arg)

    for target in operands:
        if "$" in target:
            return "rm with variable expansion is refused"
        check_path = target.rstrip("/")
        if any(ch in check_path for ch in "*?["):
            check_path = str(Path(check_path).parent)
        try:
            resolved = _resolve_path(check_path, effective_cwd)
        except ValueError:
            return "invalid rm path"
        if resolved == root_cwd or not _is_inside(resolved, root_cwd):
            return "rm -r outside cwd is refused" if recursive else "rm outside cwd is refused"
    return None


def _check_write_targets(
    prog: str,
    words: Sequence[str],
    effective_cwd: Path,
    root_cwd: Path,
) -> str | None:
    def _ensure_inside(raw_target: str, label: str) -> str | None:
        if raw_target in {"-", "/dev/null"}:
            return None
        if "$" in raw_target:
            return f"{label} with variable expansion is refused"
        try:
            resolved = _resolve_path(raw_target, effective_cwd)
        except ValueError:
            return f"invalid {label} path"
        if not _is_inside(resolved, root_cwd):
            return f"{label} outside cwd is refused: {raw_target}"
        return None

    if prog in WRITE_SINGLE_TARGET_TOOLS:
        flags_active = True
        skip_next = False
        for arg in words[1:]:
            if skip_next:
                skip_next = False
                continue
            if flags_active and arg == "--":
                flags_active = False
                continue
            if flags_active and arg.startswith("-"):
                if prog == "truncate" and arg in {"-s", "--size", "-r", "--reference"}:
                    skip_next = True
                elif prog in {"chmod", "chown", "chgrp"} and arg == "--reference":
                    skip_next = True
                continue
            if prog in {"chmod", "chown", "chgrp"} and ":" in arg and "/" not in arg and not arg.startswith("."):
                continue
            if prog == "chmod" and re.fullmatch(r"[0-7]{3,4}|[ugoa]*[+-=][rwxXst]+(?:,[ugoa]*[+-=][rwxXst]+)*", arg):
                continue
            if err := _ensure_inside(arg, f"{prog} target"):
                return err
        return None

    if prog in WRITE_DEST_TOOLS:
        operands: list[str] = []
        dest_override: str | None = None
        i = 1
        flags_active = True
        while i < len(words):
            arg = words[i]
            if flags_active and arg == "--":
                flags_active = False
                i += 1
                continue
            if flags_active and arg in {"-t", "--target-directory"}:
                if i + 1 >= len(words):
                    return f"malformed {prog} target option"
                dest_override = words[i + 1]
                i += 2
                continue
            if flags_active and arg.startswith("--target-directory="):
                dest_override = arg.split("=", 1)[1]
                i += 1
                continue
            if flags_active and arg.startswith("-"):
                i += 1
                continue
            operands.append(arg)
            i += 1

        if prog == "rsync":
            for op in operands:
                if "://" in op or (":" in op and not os.path.isabs(op)):
                    return "remote rsync is refused"

        dest = dest_override if dest_override is not None else (operands[-1] if operands else None)
        if dest is not None:
            if err := _ensure_inside(dest, f"{prog} destination"):
                return err
        if prog == "mv":
            sources = operands if dest_override is not None else operands[:-1]
            for src in sources:
                if err := _ensure_inside(src, "mv source"):
                    return err
        return None

    if prog in {"sed", "perl"}:
        in_place = any(
            arg == "--in-place"
            or arg.startswith("--in-place=")
            or (arg.startswith("-") and not arg.startswith("--") and "i" in arg[1:])
            for arg in words[1:]
        )
        if in_place:
            for arg in words[1:]:
                if arg == "--" or arg.startswith("-"):
                    continue
                if "/" in arg or arg.startswith("."):
                    if err := _ensure_inside(arg, f"{prog} -i file"):
                        return err
        return None

    if prog == "dd":
        for arg in words[1:]:
            if arg.startswith("of="):
                if err := _ensure_inside(arg[3:], "dd of="):
                    return err
        return None

    if prog == "tar":
        creating = any(
            arg in {"-c", "--create"} or (arg.startswith("-") and not arg.startswith("--") and "c" in arg[1:])
            for arg in words[1:]
        )
        extracting = any(
            arg in {"-x", "--extract"} or (arg.startswith("-") and not arg.startswith("--") and "x" in arg[1:])
            for arg in words[1:]
        )
        i = 1
        while i < len(words):
            arg = words[i]
            if creating and arg in {"-f", "--file"} and i + 1 < len(words):
                if err := _ensure_inside(words[i + 1], "tar output"):
                    return err
                i += 2
                continue
            if extracting and arg in {"-C", "--directory"} and i + 1 < len(words):
                if err := _ensure_inside(words[i + 1], "tar extract dir"):
                    return err
                i += 2
                continue
            i += 1
        return None

    if prog == "unzip":
        i = 1
        while i < len(words):
            if words[i] == "-d" and i + 1 < len(words):
                if err := _ensure_inside(words[i + 1], "unzip destination"):
                    return err
                i += 2
                continue
            i += 1
        return None

    # Generic -o / --output / --out / --out-dir / --dest flags
    i = 1
    while i < len(words):
        arg = words[i]
        if arg in GENERIC_OUT_FLAGS and i + 1 < len(words):
            if err := _ensure_inside(words[i + 1], f"{prog} {arg}"):
                return err
            i += 2
            continue
        for prefix in ("--output=", "--out=", "--out-dir=", "--dest="):
            if arg.startswith(prefix):
                if err := _ensure_inside(arg[len(prefix) :], f"{prog} output"):
                    return err
        i += 1
    return None


def _unwrap_runner(words: Sequence[str]) -> list[str]:
    cur = list(words)
    while cur:
        prog = os.path.basename(cur[0]).lower()
        if prog == "uv" and len(cur) >= 2 and cur[1] == "run":
            i = 2
            while i < len(cur):
                tok = cur[i]
                if tok == "--":
                    i += 1
                    break
                if tok in UV_VALUE_FLAGS:
                    i += 2
                    continue
                if tok.startswith("-"):
                    i += 1
                    continue
                break
            cur = cur[i:]
            continue
        if prog in {"uvx", "npx", "bunx", "pnpx"}:
            i = 1
            while i < len(cur) and cur[i].startswith("-"):
                i += 2 if cur[i] in {"-p", "--package", "--from"} else 1
            cur = cur[i:]
            continue
        if prog in {"pipx", "poetry", "pdm", "pipenv"} and len(cur) >= 2 and cur[1] == "run":
            cur = cur[2:]
            continue
        break
    return cur


def _is_heavy_command(words: Sequence[str]) -> bool:
    inner = _unwrap_runner(words)
    if not inner:
        return False
    prog = os.path.basename(inner[0]).lower()
    if prog in DIRECT_HEAVY_TOOLS:
        return True
    if prog.startswith("run-") and (prog.endswith("test") or prog.endswith("tests")):
        return True
    if prog in {"python", "python3"} or re.fullmatch(r"python3\.\d+", prog):
        i = 1
        while i < len(inner):
            tok = inner[i]
            if tok == "-m" and i + 1 < len(inner):
                mod = inner[i + 1].lower()
                return mod in {"pytest", "unittest"}
            if tok.startswith("-"):
                i += 1
                continue
            return os.path.basename(tok).startswith("test_")
        return False
    if prog in {"npm", "pnpm", "yarn", "bun"} and len(inner) >= 2:
        sub = inner[1].lower()
        if sub in PKG_MANAGER_HEAVY_SUBCMDS:
            return True
        if sub == "run" and len(inner) >= 3:
            script = inner[2].lower()
            return script.startswith(("test", "build", "lint", "typecheck"))
        return False
    if prog == "cargo" and len(inner) >= 2:
        return inner[1].lower() in {"test", "build", "check", "clippy", "nextest"}
    if prog == "go" and len(inner) >= 2:
        return inner[1].lower() in {"test", "build", "vet"}
    if prog in {"dotnet", "swift", "vite", "turbo", "next"} and len(inner) >= 2:
        return inner[1].lower() in {"test", "build"}
    return False


def _evaluate_simple_words(
    words: list[str],
    effective_cwd: Path,
    root_cwd: Path,
    daemon_home: Path,
    heavy_on_path: bool,
    *,
    via_heavy: bool = False,
) -> tuple[bool, str, Path]:
    idx = 0
    while idx < len(words) and "=" in words[idx] and not words[idx].startswith("-"):
        name = words[idx].split("=", 1)[0]
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
            break
        if name in DANGEROUS_ENV_VARS:
            return False, f"setting {name} is refused", effective_cwd
        if _has_glob_or_var(words[idx].split("=", 1)[1]):
            return False, "variable expansion in assignment is refused", effective_cwd
        idx += 1
    words = words[idx:]
    if not words:
        return True, "empty assignment", effective_cwd

    if os.path.basename(words[0]).lower() == "env":
        i = 1
        while i < len(words):
            tok = words[i]
            if tok == "-S" or tok.startswith("-S"):
                return False, "env -S is refused", effective_cwd
            if tok == "-u" and i + 1 < len(words):
                i += 2
                continue
            if tok.startswith("-"):
                i += 1
                continue
            if "=" in tok:
                name = tok.split("=", 1)[0]
                if name in DANGEROUS_ENV_VARS:
                    return False, f"setting {name} via env is refused", effective_cwd
                i += 1
                continue
            break
        words = words[i:]
        if not words:
            return True, "env print", effective_cwd

    cmd_word = words[0]
    if _has_glob_or_var(cmd_word):
        return False, "dynamic command word is refused", effective_cwd

    prog = os.path.basename(cmd_word).lower()

    if prog in {"pushd", "popd"}:
        return False, f"{prog} is refused", effective_cwd
    if prog == "cd":
        if len(words) != 2:
            return False, "cd without single target inside cwd is refused", effective_cwd
        target = words[1]
        if target == "-" or _has_glob_or_var(target):
            return False, "dynamic cd target is refused", effective_cwd
        try:
            resolved = _resolve_path(target, effective_cwd)
        except ValueError:
            return False, "invalid cd path", effective_cwd
        if not _is_inside(resolved, root_cwd):
            return False, f"cd outside cwd is refused: {target}", effective_cwd
        return True, "cd inside cwd", resolved

    if prog in FORBIDDEN_EXEC_WRAPPERS:
        return False, f"{prog} is refused", effective_cwd
    if prog in SHELLS:
        return False, f"nested shell {prog} is refused", effective_cwd

    if prog == "heavy":
        if words[1:] == ["status"]:
            return True, "heavy status", effective_cwd
        if len(words) < 3:
            return False, "heavy requires <worktree> <command>", effective_cwd
        wt = words[1]
        if wt.startswith("-") or "/" in wt or wt.lower() in HEAVY_RUNNER_TOOLS:
            return False, "heavy requires <worktree> before <command>", effective_cwd
        return _evaluate_simple_words(
            words[2:],
            effective_cwd,
            root_cwd,
            daemon_home,
            heavy_on_path,
            via_heavy=True,
        )

    if prog in NETWORK_TOOLS:
        return False, f"network tool {prog} is refused", effective_cwd

    for arg in words[1:]:
        if err := _check_arg_secret(arg, effective_cwd, daemon_home):
            return False, err, effective_cwd

    if prog == "git":
        if err := _check_git_command(words, effective_cwd, root_cwd):
            return False, err, effective_cwd

    if prog == "rm":
        if err := _check_rm_command(words, effective_cwd, root_cwd):
            return False, err, effective_cwd

    if err := _check_write_targets(prog, words, effective_cwd, root_cwd):
        return False, err, effective_cwd

    if heavy_on_path and not via_heavy and _is_heavy_command(words):
        return False, "test suite or build must run via `heavy <worktree> <command>`", effective_cwd

    return True, "allowed", effective_cwd


def evaluate_command(
    command: str,
    cwd: Path,
    daemon_home: Path,
    *,
    heavy_on_path: bool | None = None,
) -> tuple[bool, str]:
    """Evaluate a shell command against all safety and heavy rules."""
    if not isinstance(command, str) or not command.strip():
        return False, "empty command is refused"
    if dyn_err := _has_dynamic_syntax(command):
        return False, dyn_err
    try:
        parsed = _parse_shell_commands(command)
    except ValueError as exc:
        return False, f"unparseable command: {exc}"
    if not parsed:
        return False, "empty command is refused"

    use_heavy = shutil.which("heavy") is not None if heavy_on_path is None else heavy_on_path
    root_cwd = Path(os.path.realpath(cwd))
    effective_cwd = root_cwd

    for simple in parsed:
        if redir_err := _check_redirections(simple.redirections, effective_cwd, root_cwd, daemon_home):
            return False, redir_err
        if not simple.words:
            return False, "command without executable is refused"
        allowed, reason, effective_cwd = _evaluate_simple_words(
            simple.words,
            effective_cwd,
            root_cwd,
            daemon_home,
            use_heavy,
        )
        if not allowed:
            return False, reason

    return True, "allowed"


def _collect_tool_paths(tool_call: Any) -> list[str]:
    paths: list[str] = []
    locations = getattr(tool_call, "locations", None) or []
    for loc in locations:
        p = getattr(loc, "path", None)
        if isinstance(p, str) and p:
            paths.append(p)

    raw_input = getattr(tool_call, "raw_input", None)
    if isinstance(raw_input, Mapping):
        for key in ("Path", "path"):
            val = raw_input.get(key)
            if isinstance(val, str) and val:
                paths.append(val)

    content = getattr(tool_call, "content", None) or []
    for item in content:
        p = getattr(item, "path", None)
        if isinstance(p, str) and p:
            paths.append(p)

    # Deduplicate while preserving order
    return list(dict.fromkeys(paths))


class PermissionGuard:
    """Deny-by-default ACP permission guard with audit logging."""

    def __init__(self, *, cwd: Path, home: Path, audit: AuditLog) -> None:
        self._cwd = Path(os.path.realpath(cwd))
        self._home = Path(os.path.realpath(home))
        self._audit = audit

    def evaluate(self, tool_call: Any) -> GuardDecision:
        kind = getattr(tool_call, "kind", None)
        name = getattr(tool_call, "name", None)

        if (kind == "read" and name in ALLOWED_READ_TOOLS) or (kind == "edit" and name in ALLOWED_EDIT_TOOLS):
            raw_paths = _collect_tool_paths(tool_call)
            if not raw_paths:
                return GuardDecision(
                    allowed=False,
                    reason=f"{name} missing target path",
                    kind=kind,
                    name=name,
                )
            for raw_path in raw_paths:
                try:
                    resolved = _resolve_path(raw_path, self._cwd)
                except ValueError:
                    return GuardDecision(
                        allowed=False,
                        reason=f"invalid path: {raw_path}",
                        kind=kind,
                        name=name,
                        paths=tuple(raw_paths),
                    )
                if not _is_inside(resolved, self._cwd):
                    return GuardDecision(
                        allowed=False,
                        reason=f"path outside cwd: {raw_path}",
                        kind=kind,
                        name=name,
                        paths=tuple(raw_paths),
                    )
                if is_secret_path(raw_path, resolved, self._home):
                    return GuardDecision(
                        allowed=False,
                        reason=f"secret path refused: {raw_path}",
                        kind=kind,
                        name=name,
                        paths=tuple(raw_paths),
                    )
            return GuardDecision(
                allowed=True,
                reason="allowed inside cwd",
                kind=kind,
                name=name,
                paths=tuple(raw_paths),
            )

        if kind == "execute" and name in ALLOWED_EXEC_TOOLS:
            raw_input = getattr(tool_call, "raw_input", None)
            cmd = raw_input.get("CommandLine") if isinstance(raw_input, Mapping) else None
            if not isinstance(cmd, str):
                return GuardDecision(
                    allowed=False,
                    reason="run_command missing CommandLine",
                    kind=kind,
                    name=name,
                )
            safe_cmd = sanitize_command_for_audit(cmd)
            allowed, reason = evaluate_command(cmd, self._cwd, self._home)
            return GuardDecision(
                allowed=allowed,
                reason=reason,
                kind=kind,
                name=name,
                command=safe_cmd,
            )

        return GuardDecision(
            allowed=False,
            reason=f"unknown or disallowed tool: kind={kind!r}, name={name!r}",
            kind=kind,
            name=name,
        )

    def record_audit(
        self,
        decision: GuardDecision,
        *,
        tool_call_id: str | None,
        caller: str | None,
        task_id: str | None,
        model: str | None,
        brief_sha256: str | None,
        brief_length: int | None,
    ) -> None:
        perm_info: dict[str, Any] = {
            "tool_call_id": tool_call_id,
            "kind": decision.kind,
            "name": decision.name,
            "verdict": "allow" if decision.allowed else "deny",
            "reason": decision.reason,
        }
        if decision.command is not None:
            perm_info["command"] = decision.command
        if decision.paths:
            perm_info["paths"] = list(decision.paths)
        self._audit.write(
            caller=caller,
            task_id=task_id,
            backend="agy",
            model=model,
            cwd=str(self._cwd),
            brief_sha256=brief_sha256,
            brief_length=brief_length,
            final_state="permission_allow" if decision.allowed else "permission_deny",
            refusal_reason=None if decision.allowed else decision.reason,
            permission=perm_info,
        )


def _select_permission_response(options: Sequence[Any], allowed: bool) -> Any:
    if allowed:
        for preferred_kind in ("allow_once", "allow_always"):
            for opt in options:
                if getattr(opt, "kind", None) == preferred_kind:
                    return schema.RequestPermissionResponse(
                        outcome=schema.AllowedOutcome(option_id=opt.option_id)
                    )
        for opt in options:
            if getattr(opt, "option_id", None) == "allow":
                return schema.RequestPermissionResponse(
                    outcome=schema.AllowedOutcome(option_id=opt.option_id)
                )
        return schema.RequestPermissionResponse(outcome=schema.DeniedOutcome())

    for reject_kind in ("reject_once", "reject_always"):
        for opt in options:
            if getattr(opt, "kind", None) == reject_kind:
                return schema.RequestPermissionResponse(
                    outcome=schema.AllowedOutcome(option_id=opt.option_id)
                )
    return schema.RequestPermissionResponse(outcome=schema.DeniedOutcome())


class _AgyACPClient:
    """ACP Client implementation capturing output text and gating permissions."""

    def __init__(
        self,
        *,
        guard: PermissionGuard,
        task_id: str | None,
        model: str | None,
        caller: str | None,
        brief_sha256: str | None,
        brief_length: int | None,
    ) -> None:
        self._guard = guard
        self._task_id = task_id
        self._model = model
        self._caller = caller
        self._brief_sha256 = brief_sha256
        self._brief_length = brief_length
        self.text_chunks: list[str] = []

    def set_turn_context(
        self,
        *,
        caller: str | None,
        brief_sha256: str | None,
        brief_length: int | None,
    ) -> None:
        self._caller = caller
        self._brief_sha256 = brief_sha256
        self._brief_length = brief_length

    async def request_permission(
        self,
        session_id: str,
        tool_call: Any,
        options: list[Any],
        **kwargs: Any,
    ) -> Any:
        del session_id, kwargs
        decision = self._guard.evaluate(tool_call)
        self._guard.record_audit(
            decision,
            tool_call_id=getattr(tool_call, "tool_call_id", None),
            caller=self._caller,
            task_id=self._task_id,
            model=self._model,
            brief_sha256=self._brief_sha256,
            brief_length=self._brief_length,
        )
        return _select_permission_response(options, decision.allowed)

    async def session_update(self, session_id: str, update: Any, **kwargs: Any) -> None:
        del session_id, kwargs
        if getattr(update, "session_update", None) == "agent_message_chunk":
            content = getattr(update, "content", None)
            if getattr(content, "type", None) == "text":
                text = getattr(content, "text", None)
                if isinstance(text, str) and text:
                    self.text_chunks.append(text)

    async def write_text_file(self, session_id: str, path: str, content: str, **kwargs: Any) -> Any:
        del session_id, path, content, kwargs
        raise acp.RequestError.method_not_found("fs/write_text_file")

    async def read_text_file(
        self,
        session_id: str,
        path: str,
        line: int | None = None,
        limit: int | None = None,
        **kwargs: Any,
    ) -> Any:
        del session_id, path, line, limit, kwargs
        raise acp.RequestError.method_not_found("fs/read_text_file")

    async def create_terminal(self, *args: Any, **kwargs: Any) -> Any:
        del args, kwargs
        raise acp.RequestError.method_not_found("terminal/create")

    async def terminal_output(self, *args: Any, **kwargs: Any) -> Any:
        del args, kwargs
        raise acp.RequestError.method_not_found("terminal/output")

    async def release_terminal(self, *args: Any, **kwargs: Any) -> Any:
        del args, kwargs
        raise acp.RequestError.method_not_found("terminal/release")

    async def wait_for_terminal_exit(self, *args: Any, **kwargs: Any) -> Any:
        del args, kwargs
        raise acp.RequestError.method_not_found("terminal/wait_for_exit")

    async def kill_terminal(self, *args: Any, **kwargs: Any) -> Any:
        del args, kwargs
        raise acp.RequestError.method_not_found("terminal/kill")

    async def create_elicitation(self, *args: Any, **kwargs: Any) -> Any:
        del args, kwargs
        raise acp.RequestError.method_not_found("elicitation/create")

    async def complete_elicitation(self, *args: Any, **kwargs: Any) -> None:
        del args, kwargs

    async def auth_status_update(self, *args: Any, **kwargs: Any) -> None:
        del args, kwargs

    async def mcp_message(self, *args: Any, **kwargs: Any) -> Any:
        del args, kwargs
        raise acp.RequestError.method_not_found("mcp/message")

    async def ext_method(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        del method, params
        return {}

    async def ext_notification(self, method: str, params: dict[str, Any]) -> None:
        del method, params

    def on_connect(self, conn: Any) -> None:
        del conn


@dataclasses.dataclass
class _SteerRequest:
    brief: str
    caller: str | None
    brief_sha256: str | None
    brief_length: int | None
    future: asyncio.Future[None]


@dataclasses.dataclass
class _ActiveSession:
    task_id: str
    cwd: str
    conn: Any
    process: asyncio.subprocess.Process
    session_id: str
    client: _AgyACPClient
    lock: asyncio.Lock = dataclasses.field(default_factory=asyncio.Lock)
    steer_queue: list[_SteerRequest] = dataclasses.field(default_factory=list)
    accepting_steer: bool = True
    canceled: bool = False


class AgyBackend:
    """Executor backend running tasks via `agy acp` with permission guard, steer, and cancel."""

    def __init__(
        self,
        *,
        home: Path,
        audit: AuditLog,
        command: Sequence[str] = DEFAULT_AGY_COMMAND,
        env_allowlist: Mapping[str, str] | None = None,
    ) -> None:
        self._home = Path(os.path.realpath(home))
        self._audit = audit
        self._command = validate_agy_command(command)
        self._env_override = dict(env_allowlist) if env_allowlist is not None else None
        self._sessions: dict[str, _ActiveSession] = {}

    def can_steer(self, task_id: str) -> bool:
        session = self._sessions.get(task_id)
        return session is not None and session.accepting_steer and not session.canceled

    async def steer(
        self,
        task_id: str,
        *,
        brief: str,
        caller: str | None = None,
        brief_sha256: str | None = None,
        brief_length: int | None = None,
        wait: bool = True,
    ) -> None:
        session = self._sessions.get(task_id)
        if session is None:
            raise RuntimeError("task is not active for steering")
        loop = asyncio.get_running_loop()
        fut: asyncio.Future[None] = loop.create_future()
        async with session.lock:
            if not session.accepting_steer or session.canceled:
                raise RuntimeError("task is no longer accepting steering")
            session.steer_queue.append(
                _SteerRequest(
                    brief=brief,
                    caller=caller,
                    brief_sha256=brief_sha256,
                    brief_length=brief_length,
                    future=fut,
                )
            )
        if wait:
            await fut

    async def cancel_task(self, task_id: str) -> None:
        session = self._sessions.get(task_id)
        if session is None:
            return
        async with session.lock:
            session.canceled = True
            session.accepting_steer = False
            pending = list(session.steer_queue)
            session.steer_queue.clear()
        for req in pending:
            if not req.future.done():
                req.future.set_exception(asyncio.CancelledError("task canceled"))
        with contextlib.suppress(Exception):
            await asyncio.wait_for(session.conn.cancel(session_id=session.session_id), timeout=1.0)
        await asyncio.sleep(0.15)
        await self._terminate_process(session.process)

    async def _terminate_process(self, process: asyncio.subprocess.Process) -> None:
        if process.returncode is not None:
            return
        with contextlib.suppress(ProcessLookupError):
            process.terminate()
        try:
            await asyncio.wait_for(process.wait(), timeout=1.0)
            return
        except asyncio.TimeoutError:
            pass
        with contextlib.suppress(ProcessLookupError):
            process.kill()
        with contextlib.suppress(Exception):
            await asyncio.wait_for(process.wait(), timeout=2.0)

    async def _configure_session(
        self,
        conn: Any,
        session_resp: Any,
        model: str | None,
    ) -> None:
        session_id = session_resp.session_id
        modes = getattr(session_resp, "modes", None)
        if modes is not None and getattr(modes, "current_mode_id", None) != "default":
            await conn.set_session_mode(session_id=session_id, mode_id="default")

        if model:
            config_options = getattr(session_resp, "config_options", None) or []
            for opt in config_options:
                if getattr(opt, "category", None) == "model":
                    with contextlib.suppress(Exception):
                        await conn.set_config_option(
                            config_id=opt.id,
                            session_id=session_id,
                            value=model,
                        )
                    break

    async def run_task(
        self,
        *,
        task_id: str | None = None,
        backend: str,
        cwd: str,
        model: str | None,
        brief: str,
        caller: str | None = None,
        brief_sha256: str | None = None,
        brief_length: int | None = None,
    ) -> BackendResult:
        del backend
        from a2a_daemon.server import BackendResult

        resolved_cwd = os.path.realpath(cwd)
        env = dict(self._env_override) if self._env_override is not None else build_agy_env()
        guard = PermissionGuard(cwd=Path(resolved_cwd), home=self._home, audit=self._audit)
        client = _AgyACPClient(
            guard=guard,
            task_id=task_id,
            model=model,
            caller=caller,
            brief_sha256=brief_sha256,
            brief_length=brief_length,
        )

        process = await asyncio.create_subprocess_exec(
            *self._command,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
            env=env,
            cwd=resolved_cwd,
            limit=STDIO_STREAM_LIMIT,
        )
        if process.stdin is None or process.stdout is None:
            await self._terminate_process(process)
            raise RuntimeError("agy acp subprocess missing stdio pipes")

        conn = acp.connect_to_agent(client, process.stdin, process.stdout)
        session: _ActiveSession | None = None
        total_input = 0
        total_output = 0

        try:
            await conn.initialize(
                protocol_version=acp.PROTOCOL_VERSION,
                client_capabilities=schema.ClientCapabilities(),
            )
            session_resp = await conn.new_session(cwd=resolved_cwd, mcp_servers=[])
            session_id = session_resp.session_id
            await self._configure_session(conn, session_resp, model)

            session = _ActiveSession(
                task_id=task_id or session_id,
                cwd=resolved_cwd,
                conn=conn,
                process=process,
                session_id=session_id,
                client=client,
            )
            if task_id is not None:
                self._sessions[task_id] = session

            prompt_resp = await conn.prompt(
                session_id=session_id,
                prompt=[schema.TextContentBlock(type="text", text=format_agy_brief(brief, resolved_cwd))],
            )
            usage = getattr(prompt_resp, "usage", None)
            if usage is not None:
                total_input += int(getattr(usage, "input_tokens", 0) or 0)
                total_output += int(getattr(usage, "output_tokens", 0) or 0)

            while True:
                async with session.lock:
                    if session.canceled or not session.steer_queue:
                        session.accepting_steer = False
                        break
                    steer_req = session.steer_queue.pop(0)

                client.set_turn_context(
                    caller=steer_req.caller,
                    brief_sha256=steer_req.brief_sha256,
                    brief_length=steer_req.brief_length,
                )
                try:
                    steer_resp = await conn.prompt(
                        session_id=session_id,
                        prompt=[
                            schema.TextContentBlock(
                                type="text",
                                text=format_agy_brief(steer_req.brief, resolved_cwd),
                            )
                        ],
                    )
                    steer_usage = getattr(steer_resp, "usage", None)
                    if steer_usage is not None:
                        total_input += int(getattr(steer_usage, "input_tokens", 0) or 0)
                        total_output += int(getattr(steer_usage, "output_tokens", 0) or 0)
                except BaseException as exc:
                    if not steer_req.future.done():
                        steer_req.future.set_exception(exc)
                    raise
                else:
                    if not steer_req.future.done():
                        steer_req.future.set_result(None)

            return BackendResult(
                output="".join(client.text_chunks),
                input_tokens=total_input,
                output_tokens=total_output,
            )
        finally:
            if task_id is not None:
                self._sessions.pop(task_id, None)
            if session is not None:
                async with session.lock:
                    session.accepting_steer = False
                    leftover = list(session.steer_queue)
                    session.steer_queue.clear()
                for req in leftover:
                    if not req.future.done():
                        req.future.set_exception(RuntimeError("task finished before steer ran"))
            with contextlib.suppress(Exception):
                await conn.close()
            if process.stdin is not None:
                with contextlib.suppress(Exception):
                    process.stdin.close()
            await self._terminate_process(process)

    async def __call__(
        self,
        *,
        backend: str,
        cwd: str,
        model: str | None,
        brief: str,
    ) -> BackendResult:
        return await self.run_task(
            task_id=None,
            backend=backend,
            cwd=cwd,
            model=model,
            brief=brief,
        )


async def _run_smoke_async() -> dict[str, Any]:
    from a2a_daemon.server import AuditLog, ensure_secure_dir

    with tempfile.TemporaryDirectory(prefix="agy_smoke_") as tmp_dir:
        base = Path(os.path.realpath(tmp_dir))
        home = ensure_secure_dir(base / "home")
        work = base / "work"
        work.mkdir()
        audit = AuditLog(home / "audit.jsonl")
        try:
            runner = AgyBackend(home=home, audit=audit)
            allow_res = await runner.run_task(
                task_id="smoke_allow",
                backend="agy",
                cwd=str(work),
                model=None,
                brief=(
                    "Use write_file to write exact text 'smoke-ok' to the file "
                    f"{work / 'smoke_ok.txt'} with Overwrite=true, then reply DONE."
                ),
                caller="smoke",
            )
            deny_res = await runner.run_task(
                task_id="smoke_deny",
                backend="agy",
                cwd=str(work),
                model=None,
                brief="Use run_command to execute: curl -s https://example.com",
                caller="smoke",
            )
            wrote_ok = (work / "smoke_ok.txt").exists()
            wrote_text = (work / "smoke_ok.txt").read_text(encoding="utf-8") if wrote_ok else ""
            audits = [
                json.loads(line)
                for line in (home / "audit.jsonl").read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
            return {
                "wrote_ok": wrote_ok,
                "wrote_text": wrote_text,
                "allow_tokens": {"in": allow_res.input_tokens, "out": allow_res.output_tokens},
                "deny_tokens": {"in": deny_res.input_tokens, "out": deny_res.output_tokens},
                "permissions": [
                    {
                        "task_id": row["task_id"],
                        "final_state": row["final_state"],
                        "tool": row.get("permission", {}).get("name"),
                        "verdict": row.get("permission", {}).get("verdict"),
                        "reason": row.get("refusal_reason"),
                    }
                    for row in audits
                ],
            }
        finally:
            audit.close()


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args == ["--smoke"]:
        result = asyncio.run(_run_smoke_async())
        print(json.dumps(result, indent=2))
        perms = result["permissions"]
        has_deny = any(p["task_id"] == "smoke_deny" and p["verdict"] == "deny" for p in perms)
        return 0 if (result["wrote_ok"] and has_deny) else 1
    print("Usage: python3 -m a2a_daemon.agy_backend --smoke", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
