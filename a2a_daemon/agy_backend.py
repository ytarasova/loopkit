"""agy backend over ACP with a deny-by-default permission guard, steering, and cancel."""

from __future__ import annotations

import asyncio
import contextlib
import dataclasses
import json
import os
import re
import shlex
import signal
import stat
import subprocess
from collections.abc import Callable, Mapping, Sequence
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

AGY_GEMINI_DIR_NAME = "agy_gemini"
AGY_APP_DATA_DIR_NAME = "app"
ISOLATED_AGY_SETTINGS: dict[str, Any] = {
    "toolPermission": "strict",
    "permissions": {
        "ask": [
            "write_file(*)",
            "read_file(*)",
            "command(*)",
            "unsandboxed(*)",
            "mcp(*)",
            "read_url(*)",
            "execute_url(*)",
        ]
    },
}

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
AGY_FORCED_ENV: dict[str, str] = {
    "ZDOTDIR": "/var/empty",
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_CONFIG_GLOBAL": "/dev/null",
    "GIT_PAGER": "cat",
    "GIT_TERMINAL_PROMPT": "0",
}

AUDIT_CMD_MAX_LEN = 200
STDIO_STREAM_LIMIT = 4 * 1024 * 1024

ALLOWED_READ_TOOLS = frozenset({"read_file"})
ALLOWED_EDIT_TOOLS = frozenset({"write_file", "edit_file"})
ALLOWED_EXEC_TOOLS = frozenset({"run_command"})
ALLOWED_READ_COMMANDS = frozenset({"ls", "pwd", "cat", "head", "wc", "grep", "rg", "git"})
ALLOWED_GIT_SUBCOMMANDS = frozenset({"status", "diff", "log"})

SHELL_METACHARS = frozenset(";|&<>$`(){}*?[]^#\n\r\x00")
FORBIDDEN_DIRS = frozenset({".git", ".agents", ".claude", ".gemini"})
FORBIDDEN_EDIT_DIRS = FORBIDDEN_DIRS
FORBIDDEN_EDIT_FILES = frozenset({".gitignore", ".rgignore"})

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
        ".envrc",
        ".git-credentials",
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

LS_SHORT_FLAGS = frozenset("1AFGRSTacdfghiklmnopqrstuvwx")
LS_LONG_FLAGS = frozenset(
    {"--all", "--almost-all", "--human-readable", "--directory", "--reverse", "--recursive", "--classify", "--color"}
)

CAT_SHORT_FLAGS = frozenset("AbeEnstuvT")
CAT_LONG_FLAGS = frozenset(
    {
        "--number",
        "--number-nonblank",
        "--squeeze-blank",
        "--show-all",
        "--show-ends",
        "--show-tabs",
        "--show-nonprinting",
    }
)

WC_SHORT_FLAGS = frozenset("lwcmL")
WC_LONG_FLAGS = frozenset({"--lines", "--words", "--bytes", "--chars", "--max-line-length"})

GREP_SHORT_FLAGS = frozenset("inHhlLcvwxFEoqsI")
GREP_LONG_FLAGS = frozenset(
    {
        "--ignore-case",
        "--line-number",
        "--with-filename",
        "--no-filename",
        "--files-with-matches",
        "--files-without-match",
        "--count",
        "--invert-match",
        "--word-regexp",
        "--line-regexp",
        "--fixed-strings",
        "--extended-regexp",
        "--only-matching",
        "--quiet",
        "--silent",
        "--no-messages",
        "--color",
    }
)

RG_SHORT_FLAGS = frozenset("isSnNHIlcvwFoq")
RG_LONG_FLAGS = frozenset(
    {
        "--ignore-case",
        "--case-sensitive",
        "--smart-case",
        "--line-number",
        "--no-line-number",
        "--with-filename",
        "--no-filename",
        "--files-with-matches",
        "--files-without-match",
        "--count",
        "--count-matches",
        "--invert-match",
        "--word-regexp",
        "--fixed-strings",
        "--only-matching",
        "--quiet",
        "--no-heading",
        "--heading",
        "--vimgrep",
        "--json",
        "--stats",
        "--color",
    }
)

GIT_STATUS_FLAGS = frozenset(
    {
        "-s",
        "--short",
        "-b",
        "--branch",
        "--porcelain",
        "-u",
        "-uno",
        "-unormal",
        "-uall",
        "--untracked-files",
        "--ignored",
        "--long",
        "-v",
        "--verbose",
        "--show-stash",
        "--ahead-behind",
        "--no-ahead-behind",
        "--renames",
        "--no-renames",
        "--no-column",
    }
)
GIT_DIFF_FLAGS = frozenset(
    {
        "--stat",
        "--numstat",
        "--shortstat",
        "--summary",
        "--name-only",
        "--name-status",
        "--cached",
        "--staged",
        "--check",
        "--compact-summary",
        "--patch",
        "-p",
        "-u",
        "-w",
        "--ignore-all-space",
        "-b",
        "--ignore-space-change",
        "--ignore-blank-lines",
        "--no-color",
        "--color",
        "--word-diff",
        "-M",
        "--find-renames",
        "--no-renames",
        "--no-ext-diff",
        "--no-textconv",
        "--relative",
        "--raw",
        "--abbrev",
        "--dirstat",
        "--exit-code",
        "--quiet",
        "-q",
        "--merge-base",
    }
)
GIT_LOG_FLAGS = frozenset(
    {
        "--oneline",
        "--stat",
        "--numstat",
        "--shortstat",
        "--name-only",
        "--name-status",
        "--graph",
        "--decorate",
        "--no-decorate",
        "--all",
        "--branches",
        "--tags",
        "--remotes",
        "--merges",
        "--no-merges",
        "--first-parent",
        "--reverse",
        "--abbrev-commit",
        "--no-abbrev-commit",
        "--no-patch",
        "-s",
        "--follow",
        "--color",
        "--no-color",
        "--no-ext-diff",
        "--no-textconv",
    }
)
GIT_COLOR_VALUES = frozenset({"always", "never", "auto"})

_AUDIT_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(?i)(Bearer|Basic|Authorization:\s*token)\s+[A-Za-z0-9._~+-]+=*"), r"\1 [REDACTED]"),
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
            r"\b(?:sk-[A-Za-z0-9_-]{8,}|gh[pousr]_[A-Za-z0-9_]{8,}|github_pat_[A-Za-z0-9_]{8,}|AIza[0-9A-Za-z_-]{8,}|AKIA[0-9A-Z]{8,}|xox[baprs]-[0-9A-Za-z-]{8,}|ya29\.[A-Za-z0-9._-]{6,})\b"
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


def _ensure_isolated_agy_settings(home: Path) -> Path:
    """Create daemon-owned 0700 gemini/app dirs and 0600 strict settings.json."""
    from a2a_daemon.server import _write_private_file, ensure_secure_dir

    gemini_dir = ensure_secure_dir(home / AGY_GEMINI_DIR_NAME)
    app_dir = ensure_secure_dir(gemini_dir / AGY_APP_DATA_DIR_NAME)
    payload = (json.dumps(ISOLATED_AGY_SETTINGS, indent=2) + "\n").encode("utf-8")
    _write_private_file(app_dir / "settings.json", payload, atomic=True)
    return gemini_dir


def validate_agy_command(command: Sequence[str]) -> tuple[str, ...]:
    """Validate the agy CLI command and enforce isolated dir and sandbox flags."""
    args = tuple(str(arg) for arg in command)
    if not args or not args[0]:
        raise ValueError("agy command must not be empty")
    is_agy = os.path.basename(args[0]).lower() == "agy"
    has_sandbox = False
    for arg in args[1:]:
        if not arg.startswith("-"):
            continue
        raw = arg[2:] if arg.startswith("--") else arg[1:]
        name, has_eq, val = raw.partition("=")
        norm = name.lower().replace("_", "-")
        if norm == "dangerously-skip-permissions":
            raise ValueError("-dangerously-skip-permissions is forbidden")
        if norm in {"gemini-dir", "app-data-dir", "cli-dir-name"}:
            raise ValueError(f"overriding {arg} is forbidden")
        if norm == "sandbox":
            if has_eq and val.lower() not in {"true", "1"}:
                raise ValueError("--sandbox cannot be disabled")
            has_sandbox = True
    if is_agy and not has_sandbox:
        raise ValueError("agy command must include --sandbox")
    return args


def build_agy_env(base_env: Mapping[str, str] | None = None) -> dict[str, str]:
    """Build a short allowlisted environment for the agy ACP child process."""
    source = os.environ if base_env is None else base_env
    env = {key: source[key] for key in AGY_ENV_ALLOWLIST if key in source}
    env.update(AGY_FORCED_ENV)
    return env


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
    """Mask secret-looking substrings and truncate text to 200 characters."""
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
    from a2a_daemon.server import is_forbidden_env_name

    if not name:
        return False
    if is_forbidden_env_name(name):
        return True
    lower = name.lower()
    if any(lower.endswith(ext) for ext in SECRET_EXTENSIONS):
        return True
    return lower in SECRET_BASENAMES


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


def _targets_forbidden_dir(raw_path: str, resolved_path: Path, root_cwd: Path) -> bool:
    if _is_inside(resolved_path, root_cwd):
        rel_parts = resolved_path.relative_to(root_cwd).parts
        if any(part.lower() in FORBIDDEN_DIRS for part in rel_parts):
            return True
    raw_expanded = Path(os.path.expanduser(raw_path))
    if not raw_expanded.is_absolute():
        return any(part.lower() in FORBIDDEN_DIRS for part in raw_expanded.parts)
    try:
        raw_rel = raw_expanded.relative_to(root_cwd)
    except ValueError:
        return False
    return any(part.lower() in FORBIDDEN_DIRS for part in raw_rel.parts)


def _targets_forbidden_edit_file(raw_path: str, resolved_path: Path) -> bool:
    raw_name = Path(os.path.expanduser(raw_path)).name.lower()
    res_name = resolved_path.name.lower()
    return raw_name in FORBIDDEN_EDIT_FILES or res_name in FORBIDDEN_EDIT_FILES


def _check_read_path(raw_path: str, root_cwd: Path, daemon_home: Path) -> str | None:
    if not raw_path or raw_path == "-" or raw_path.startswith(("~", "=")) or "\x00" in raw_path:
        return f"invalid path: {raw_path}"
    try:
        resolved = _resolve_path(raw_path, root_cwd)
    except ValueError:
        return f"invalid path: {raw_path}"
    if not _is_inside(resolved, root_cwd):
        return f"path outside cwd: {raw_path}"
    if is_secret_path(raw_path, resolved, daemon_home):
        return f"secret path refused: {raw_path}"
    if _targets_forbidden_dir(raw_path, resolved, root_cwd):
        return f"forbidden directory refused: {raw_path}"
    return None


def _check_search_file_path(raw_path: str, root_cwd: Path, daemon_home: Path, prog: str) -> str | None:
    if err := _check_read_path(raw_path, root_cwd, daemon_home):
        return err
    if raw_path.endswith("/"):
        return f"{prog} directory argument is refused: {raw_path}"
    resolved = _resolve_path(raw_path, root_cwd)
    try:
        st = os.stat(resolved)
    except OSError:
        return f"{prog} target must be an existing regular file: {raw_path}"
    if not stat.S_ISREG(st.st_mode):
        return f"{prog} directory or non-file argument is refused: {raw_path}"
    return None


def _check_short_cluster(arg: str, allowed_chars: frozenset[str]) -> bool:
    return arg.startswith("-") and not arg.startswith("--") and len(arg) > 1 and all(ch in allowed_chars for ch in arg[1:])


def _validate_simple_read_args(
    prog: str,
    args: Sequence[str],
    short_flags: frozenset[str],
    long_flags: frozenset[str],
    *,
    allow_color_eq: bool = False,
) -> tuple[list[str], str | None]:
    positionals: list[str] = []
    flags_active = True
    for arg in args:
        if flags_active and arg == "--":
            flags_active = False
            continue
        if flags_active and arg.startswith("-"):
            if _check_short_cluster(arg, short_flags) or arg in long_flags:
                continue
            if allow_color_eq and arg.startswith("--color=") and arg.split("=", 1)[1] in GIT_COLOR_VALUES:
                continue
            return [], f"disallowed {prog} flag: {arg}"
        positionals.append(arg)
    return positionals, None


def _validate_head_args(args: Sequence[str]) -> tuple[list[str], str | None]:
    positionals: list[str] = []
    i = 0
    flags_active = True
    while i < len(args):
        arg = args[i]
        if flags_active and arg == "--":
            flags_active = False
            i += 1
            continue
        if flags_active and arg.startswith("-"):
            if arg in {"-q", "-v", "--quiet", "--silent", "--verbose"}:
                i += 1
                continue
            if len(arg) > 1 and arg[1:].isdigit():
                i += 1
                continue
            if arg in {"-n", "-c", "--lines", "--bytes"}:
                if i + 1 >= len(args) or not args[i + 1].isdigit():
                    return [], f"disallowed head flag: {arg}"
                i += 2
                continue
            if (arg.startswith("-n") or arg.startswith("-c")) and arg[2:].isdigit():
                i += 1
                continue
            if arg.startswith(("--lines=", "--bytes=")) and arg.split("=", 1)[1].isdigit():
                i += 1
                continue
            return [], f"disallowed head flag: {arg}"
        positionals.append(arg)
        i += 1
    return positionals, None


def _validate_search_args(
    prog: str,
    args: Sequence[str],
    short_flags: frozenset[str],
    long_flags: frozenset[str],
    *,
    allow_rg_extras: bool,
) -> tuple[list[str], str | None]:
    positionals: list[str] = []
    has_explicit_pattern = False
    i = 0
    flags_active = True
    digit_value_flags = {"-m", "--max-count", "-A", "--after-context", "-B", "--before-context", "-C", "--context"}
    while i < len(args):
        arg = args[i]
        if flags_active and arg == "--":
            flags_active = False
            i += 1
            continue
        if flags_active and arg.startswith("-"):
            if arg in {"-e", "--regexp"}:
                if i + 1 >= len(args):
                    return [], f"missing pattern for {arg}"
                has_explicit_pattern = True
                i += 2
                continue
            if arg.startswith("-e") and len(arg) > 2:
                has_explicit_pattern = True
                i += 1
                continue
            if arg.startswith("--regexp="):
                has_explicit_pattern = True
                i += 1
                continue
            if arg in digit_value_flags:
                if i + 1 >= len(args) or not args[i + 1].isdigit():
                    return [], f"disallowed {prog} flag: {arg}"
                i += 2
                continue
            if any(arg.startswith(p) and arg[len(p) :].isdigit() for p in ("-m", "-A", "-B", "-C")):
                i += 1
                continue
            if any(
                arg.startswith(p) and arg.split("=", 1)[1].isdigit()
                for p in ("--max-count=", "--after-context=", "--before-context=", "--context=")
            ):
                i += 1
                continue
            if allow_rg_extras and arg in {"-t", "--type", "-T", "--type-not"}:
                if i + 1 >= len(args) or not re.fullmatch(r"[A-Za-z0-9_-]+", args[i + 1]):
                    return [], f"disallowed rg type flag: {arg}"
                i += 2
                continue
            if allow_rg_extras and arg.startswith(("--type=", "--type-not=")):
                val = arg.split("=", 1)[1]
                if not re.fullmatch(r"[A-Za-z0-9_-]+", val):
                    return [], f"disallowed rg type flag: {arg}"
                i += 1
                continue
            if allow_rg_extras and arg.startswith("--sort="):
                if arg.split("=", 1)[1] not in {"path", "modified", "accessed", "created", "none"}:
                    return [], f"disallowed rg sort flag: {arg}"
                i += 1
                continue
            if arg.startswith("--color=") and arg.split("=", 1)[1] in GIT_COLOR_VALUES:
                i += 1
                continue
            if _check_short_cluster(arg, short_flags) or arg in long_flags:
                i += 1
                continue
            return [], f"disallowed {prog} flag: {arg}"
        positionals.append(arg)
        i += 1
    if not has_explicit_pattern:
        if not positionals:
            return [], f"{prog} requires a search pattern"
        return positionals[1:], None
    return positionals, None


def _repo_has_tracked_secret(root_cwd: Path) -> bool:
    git_env = {
        "PATH": os.environ.get("PATH", ""),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": "/dev/null",
        "GIT_PAGER": "cat",
        "GIT_TERMINAL_PROMPT": "0",
    }
    try:
        top = subprocess.run(
            ["git", "-c", "core.fsmonitor=false", "rev-parse", "--show-toplevel"],
            cwd=str(root_cwd),
            env=git_env,
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return True
    if top.returncode != 0:
        return "not a git repository" not in (top.stderr or "").lower()
    repo_root = top.stdout.strip() or str(root_cwd)
    try:
        res = subprocess.run(
            ["git", "-c", "core.fsmonitor=false", "ls-files", "-z"],
            cwd=repo_root,
            env=git_env,
            capture_output=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return True
    if res.returncode != 0:
        return True
    for raw_entry in res.stdout.split(b"\x00"):
        if not raw_entry:
            continue
        rel = raw_entry.decode("utf-8", errors="surrogateescape")
        if any(_matches_secret_name(part) for part in Path(rel).parts if part not in {"/", "\\", ".", ".."}):
            return True
    return False


def _validate_git_read_args(
    args: Sequence[str],
    root_cwd: Path,
    daemon_home: Path,
    *,
    tracked_secret_checker: Callable[[], bool] | None = None,
) -> str | None:
    idx = 0
    if idx < len(args) and args[idx] == "--no-pager":
        idx += 1
    if idx >= len(args):
        return "git subcommand is required"
    sub = args[idx]
    if sub not in ALLOWED_GIT_SUBCOMMANDS:
        return f"git subcommand {sub} is refused"
    rest = args[idx + 1 :]

    positionals: list[str] = []
    has_no_ext_diff = False
    has_no_textconv = False
    i = 0
    flags_active = True
    while i < len(rest):
        arg = rest[i]
        if flags_active and arg == "--":
            flags_active = False
            i += 1
            continue
        if flags_active and arg.startswith("-"):
            if arg in {"-c", "-C", "--config-env", "--output", "--no-index", "--ext-diff", "--textconv"} or arg.startswith(
                ("-c", "-C", "--config-env=", "--output=")
            ):
                return f"disallowed git flag: {arg}"
            if arg == "--no-ext-diff":
                has_no_ext_diff = True
            elif arg == "--no-textconv":
                has_no_textconv = True
            if sub == "status":
                if (
                    arg in GIT_STATUS_FLAGS
                    or (arg.startswith("--porcelain=") and arg.split("=", 1)[1] in {"v1", "v2"})
                    or (arg.startswith("--untracked-files=") and arg.split("=", 1)[1] in {"no", "normal", "all"})
                    or (arg.startswith("--ignored=") and arg.split("=", 1)[1] in {"traditional", "no", "matching"})
                ):
                    i += 1
                    continue
                return f"disallowed git status flag: {arg}"
            if sub == "diff":
                if (
                    arg in GIT_DIFF_FLAGS
                    or (arg.startswith("--color=") and arg.split("=", 1)[1] in GIT_COLOR_VALUES)
                    or (arg.startswith("--unified=") and arg.split("=", 1)[1].isdigit())
                    or (arg.startswith("-U") and arg[2:].isdigit())
                    or (arg.startswith("--word-diff=") and arg.split("=", 1)[1] in {"color", "plain", "porcelain", "none"})
                    or (arg.startswith("--abbrev=") and arg.split("=", 1)[1].isdigit())
                ):
                    i += 1
                    continue
                return f"disallowed git diff flag: {arg}"
            if sub == "log":
                if arg in {"-n", "--max-count", "--skip"}:
                    if i + 1 >= len(rest) or not rest[i + 1].isdigit():
                        return f"disallowed git log flag: {arg}"
                    i += 2
                    continue
                if (
                    (arg.startswith("-n") and arg[2:].isdigit())
                    or (len(arg) > 1 and arg[1:].isdigit())
                    or (arg.startswith("--max-count=") and arg.split("=", 1)[1].isdigit())
                    or (arg.startswith("--skip=") and arg.split("=", 1)[1].isdigit())
                ):
                    i += 1
                    continue
                if arg in {"--date", "--pretty", "--format", "--since", "--after", "--until", "--before", "--author", "--grep"}:
                    if i + 1 >= len(rest):
                        return f"missing value for {arg}"
                    i += 2
                    continue
                if (
                    arg in GIT_LOG_FLAGS
                    or arg.startswith(("--date=", "--pretty=", "--format=", "--since=", "--after=", "--until=", "--before=", "--author=", "--grep="))
                    or (arg.startswith("--decorate=") and arg.split("=", 1)[1] in {"short", "full", "auto", "no"})
                    or (arg.startswith("--color=") and arg.split("=", 1)[1] in GIT_COLOR_VALUES)
                ):
                    i += 1
                    continue
                return f"disallowed git log flag: {arg}"
        positionals.append(arg)
        i += 1

    if sub in {"diff", "log"} and not (has_no_ext_diff and has_no_textconv):
        return f"git {sub} requires --no-ext-diff and --no-textconv"

    for pos in positionals:
        if ":" in pos:
            return f"git colon path/revision syntax is refused: {pos}"
        if err := _check_read_path(pos, root_cwd, daemon_home):
            return err

    if sub == "diff":
        has_secret = (
            tracked_secret_checker()
            if tracked_secret_checker is not None
            else _repo_has_tracked_secret(root_cwd)
        )
        if has_secret:
            return "git diff refused because repository tracks a secret-named file"
    return None


def evaluate_command(
    command: str,
    cwd: Path,
    daemon_home: Path,
    *,
    tracked_secret_checker: Callable[[], bool] | None = None,
) -> tuple[bool, str]:
    """Allow only listed read-only commands with metachar-free args inside cwd."""
    if not isinstance(command, str) or not command.strip():
        return False, "empty command is refused"
    if any(ch in SHELL_METACHARS for ch in command):
        return False, "shell metacharacter is refused"
    try:
        words = shlex.split(command, comments=False, posix=True)
    except ValueError as exc:
        return False, f"unparseable command: {exc}"
    if not words:
        return False, "empty command is refused"
    if any(word.startswith("=") for word in words):
        return False, "leading '=' in argument is refused"

    prog = words[0]
    if prog not in ALLOWED_READ_COMMANDS:
        return False, f"command {prog} is not in read-only allowlist"

    root_cwd = Path(os.path.realpath(cwd))
    args = words[1:]

    if prog == "pwd":
        if any(arg not in {"-L", "-P"} for arg in args):
            return False, "disallowed pwd argument"
        return True, "allowed"

    if prog == "ls":
        paths, err = _validate_simple_read_args("ls", args, LS_SHORT_FLAGS, LS_LONG_FLAGS, allow_color_eq=True)
    elif prog == "cat":
        paths, err = _validate_simple_read_args("cat", args, CAT_SHORT_FLAGS, CAT_LONG_FLAGS)
    elif prog == "head":
        paths, err = _validate_head_args(args)
    elif prog == "wc":
        paths, err = _validate_simple_read_args("wc", args, WC_SHORT_FLAGS, WC_LONG_FLAGS)
    elif prog == "grep":
        paths, err = _validate_search_args("grep", args, GREP_SHORT_FLAGS, GREP_LONG_FLAGS, allow_rg_extras=False)
    elif prog == "rg":
        paths, err = _validate_search_args("rg", args, RG_SHORT_FLAGS, RG_LONG_FLAGS, allow_rg_extras=True)
    else:
        if err := _validate_git_read_args(
            args,
            root_cwd,
            daemon_home,
            tracked_secret_checker=tracked_secret_checker,
        ):
            return False, err
        return True, "allowed"

    if err is not None:
        return False, err
    if prog in {"grep", "rg"}:
        if not paths:
            return False, f"{prog} requires explicit file paths"
        for p in paths:
            if path_err := _check_search_file_path(p, root_cwd, daemon_home, prog):
                return False, path_err
        return True, "allowed"
    for p in paths:
        if path_err := _check_read_path(p, root_cwd, daemon_home):
            return False, path_err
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

    return list(dict.fromkeys(paths))


class PermissionGuard:
    """Deny-by-default ACP permission guard with audit logging."""

    def __init__(self, *, cwd: Path, home: Path, audit: AuditLog) -> None:
        self._cwd = Path(os.path.realpath(cwd))
        self._home = Path(os.path.realpath(home))
        self._audit = audit
        self._repo_has_tracked_secret_cache: bool | None = None

    def _has_tracked_secret(self) -> bool:
        if self._repo_has_tracked_secret_cache is None:
            self._repo_has_tracked_secret_cache = _repo_has_tracked_secret(self._cwd)
        return self._repo_has_tracked_secret_cache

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
                if _targets_forbidden_dir(raw_path, resolved, self._cwd):
                    return GuardDecision(
                        allowed=False,
                        reason=f"forbidden directory: {raw_path}",
                        kind=kind,
                        name=name,
                        paths=tuple(raw_paths),
                    )
                if kind == "edit" and _targets_forbidden_edit_file(raw_path, resolved):
                    return GuardDecision(
                        allowed=False,
                        reason=f"forbidden edit file: {raw_path}",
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
            allowed, reason = evaluate_command(
                cmd,
                self._cwd,
                self._home,
                tracked_secret_checker=self._has_tracked_secret,
            )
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
        safe_reason = sanitize_command_for_audit(decision.reason)
        perm_info: dict[str, Any] = {
            "tool_call_id": tool_call_id,
            "kind": decision.kind,
            "name": decision.name,
            "verdict": "allow" if decision.allowed else "deny",
            "reason": safe_reason,
        }
        if decision.command is not None:
            perm_info["command"] = sanitize_command_for_audit(decision.command)
        if decision.paths:
            perm_info["paths"] = [sanitize_command_for_audit(p) for p in decision.paths]
        self._audit.write(
            caller=caller,
            task_id=task_id,
            backend="agy",
            model=model,
            cwd=str(self._cwd),
            brief_sha256=brief_sha256,
            brief_length=brief_length,
            final_state="permission_allow" if decision.allowed else "permission_deny",
            refusal_reason=None if decision.allowed else safe_reason,
            permission=perm_info,
        )


def _has_allow_once(options: Sequence[Any]) -> bool:
    return any(getattr(opt, "kind", None) == "allow_once" for opt in options)


def _select_permission_response(options: Sequence[Any], allowed: bool) -> Any:
    if allowed:
        for opt in options:
            if getattr(opt, "kind", None) == "allow_once":
                return schema.RequestPermissionResponse(
                    outcome=schema.AllowedOutcome(option_id=opt.option_id)
                )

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
        if decision.allowed and not _has_allow_once(options):
            decision = GuardDecision(
                allowed=False,
                reason="no allow_once permission option available",
                kind=decision.kind,
                name=decision.name,
                command=decision.command,
                paths=decision.paths,
            )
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
        self._gemini_dir = _ensure_isolated_agy_settings(self._home)
        self._launch_command: tuple[str, ...] = (
            *self._command,
            "--gemini-dir",
            str(self._gemini_dir),
            "--app-data-dir",
            AGY_APP_DATA_DIR_NAME,
        )
        self._env_override = dict(env_allowlist) if env_allowlist is not None else None
        self._sessions: dict[str, _ActiveSession] = {}
        self._processes: dict[str, asyncio.subprocess.Process] = {}
        self._canceled_tasks: set[str] = set()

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
        self._canceled_tasks.add(task_id)
        session = self._sessions.get(task_id)
        if session is not None:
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
            return
        proc = self._processes.get(task_id)
        if proc is not None:
            await self._terminate_process(proc)

    async def _terminate_process(self, process: asyncio.subprocess.Process) -> None:
        pid = process.pid
        if pid:
            with contextlib.suppress(ProcessLookupError, PermissionError, OSError):
                os.killpg(pid, signal.SIGTERM)
        if process.returncode is None:
            with contextlib.suppress(asyncio.TimeoutError):
                await asyncio.wait_for(process.wait(), timeout=1.0)
        if pid:
            group_alive = process.returncode is None
            if not group_alive:
                with contextlib.suppress(ProcessLookupError, PermissionError, OSError):
                    os.killpg(pid, 0)
                    group_alive = True
            if group_alive:
                with contextlib.suppress(ProcessLookupError, PermissionError, OSError):
                    os.killpg(pid, signal.SIGKILL)
        if process.returncode is None:
            with contextlib.suppress(Exception):
                await asyncio.wait_for(process.wait(), timeout=2.0)
        transport = getattr(process, "_transport", None)
        if transport is not None:
            with contextlib.suppress(Exception):
                transport.close()

    async def _configure_session(
        self,
        conn: Any,
        session_resp: Any,
        model: str | None,
    ) -> None:
        session_id = session_resp.session_id
        modes = getattr(session_resp, "modes", None)
        if modes is None:
            raise RuntimeError("agy session did not report modes")
        if getattr(modes, "current_mode_id", None) != "default":
            await conn.set_session_mode(session_id=session_id, mode_id="default")

        if model:
            config_options = getattr(session_resp, "config_options", None) or []
            model_opt = next(
                (opt for opt in config_options if getattr(opt, "category", None) == "model"),
                None,
            )
            if model_opt is None:
                raise RuntimeError("agy session does not support model selection")
            await conn.set_config_option(
                config_id=model_opt.id,
                session_id=session_id,
                value=model,
            )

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

        if task_id is not None and task_id in self._canceled_tasks:
            self._canceled_tasks.discard(task_id)
            raise asyncio.CancelledError("task canceled before start")

        _ensure_isolated_agy_settings(self._home)
        resolved_cwd = os.path.realpath(cwd)
        env = dict(self._env_override) if self._env_override is not None else build_agy_env()
        env.update(AGY_FORCED_ENV)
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
            *self._launch_command,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
            env=env,
            cwd=resolved_cwd,
            start_new_session=True,
            limit=STDIO_STREAM_LIMIT,
        )
        if task_id is not None:
            self._processes[task_id] = process
        if process.stdin is None or process.stdout is None:
            if task_id is not None:
                self._processes.pop(task_id, None)
            await self._terminate_process(process)
            raise RuntimeError("agy acp subprocess missing stdio pipes")

        conn = acp.connect_to_agent(client, process.stdin, process.stdout)
        session: _ActiveSession | None = None
        total_input = 0
        total_output = 0

        try:
            if task_id is not None and task_id in self._canceled_tasks:
                raise asyncio.CancelledError("task canceled during startup")
            await conn.initialize(
                protocol_version=acp.PROTOCOL_VERSION,
                client_capabilities=schema.ClientCapabilities(),
            )
            session_resp = await conn.new_session(cwd=resolved_cwd, mcp_servers=[])
            session_id = session_resp.session_id
            await self._configure_session(conn, session_resp, model)
            if task_id is not None and task_id in self._canceled_tasks:
                raise asyncio.CancelledError("task canceled during startup")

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
                self._processes.pop(task_id, None)
                self._canceled_tasks.discard(task_id)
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
