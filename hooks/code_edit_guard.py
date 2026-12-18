#!/usr/bin/env python3
"""loopkit code-edit guard: a PreToolUse hook (Edit, Write, MultiEdit, NotebookEdit): chief (L0), L1 and project lead (L2)
main threads write no repo code; a product engineer (L3) may write code in its own linked git worktree or a sibling
linked worktree of the same repo in the same parent folder, never on the default branch.

Reads the hook JSON on stdin. Refuses (exit 0 + a deny JSON on stdout) a write to a file in a git working tree when
  - the session has a level (L0-L3, see level.py), and
  - the call is the main thread's (`agent_id` unset), and
  - it is not L3 in its own linked git worktree (or a sibling linked worktree of the same repo) on a non-default branch.
Allowed by path relative to the repo top: <plans_dir>/ (config.py, default docs/plans),
docs/superpowers/plans/ and .claude/loopkit/; the pages folder (LOOPKIT_PAGES, else <git-common-dir>/loopkit/pages),
which is inside .git/ (the rest of .git/ is refused); and any path in no git tree (scratch, memory). Nested repos
inherit an enclosing repo's `code_edit_exempt` when they define none of their own. A session
with no level is untouched. The file is `file_path` or `notebook_path`; a relative one is resolved against cwd. A path
that does not exist yet is judged from its nearest existing folder. Any internal error, and a git that hangs (10 s) or is
missing, allows the write (exit 0, one line on stderr). Never writes a file (no .pyc either).
"""

import sys

sys.dont_write_bytecode = True  # before the imports below: a hook writes no file, not even a .pyc

import json  # noqa: E402
import os  # noqa: E402
import subprocess  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from level import GIT_SECONDS, LEVEL_MAP, level  # noqa: E402

TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")
ROUTE_CLAUDE = "Hand this to a product engineer: a Neon (agy), Sonnet or Opus goal session in its own worktree, started by the project lead"
ROUTE_AGY = "Hand this to a product engineer: a Neon (agy), Sonnet or Opus goal session in its own worktree, started by the project lead"
REASON = ("loopkit: this {} session's main thread writes no code. The owner: \"can we make sure we don't use opus models "
          "for actual buildin\" and \"that should be part of loopkit\". {} for this edit; plans, progress, evidence and "
          "page files are yours.")


def git(d, *args):
    return subprocess.run(["git", "-C", d, "rev-parse", "--path-format=absolute", *args], capture_output=True, text=True,
                          timeout=GIT_SECONDS)


def repo_config(top):
    """The repo's validated loopkit settings, or {} on any error."""
    try:
        import config  # the kit's own loader, as level.py reaches it
        cfg = config.load(top)
        return cfg if isinstance(cfg, dict) else {}
    except (SystemExit, Exception):  # any config error: defaults (fail closed)
        return {}


def plans_dir(cfg):
    """The repo's configured plans folder (config.py's plans_dir, default docs/plans), relative to its top."""
    try:
        plans = os.path.normpath(cfg["plans_dir"]).strip("/")  # "./notes/plans/" is notes/plans
        return plans if plans not in ("", ".") else "docs/plans"
    except (OSError, ValueError, KeyError, AttributeError, TypeError):
        return "docs/plans"


def check_write(path):
    """Return (allowed, repo_cfg, top, git_dir, common, rel) for the absolute path."""
    d = os.path.dirname(path)
    while not os.path.isdir(d) and d != "/":
        d = os.path.dirname(d)
    r = git(d, "--show-toplevel", "--git-dir", "--git-common-dir")
    parts = r.stdout.splitlines()
    top = parts[0].strip() if len(parts) > 0 else ""
    git_dir = parts[1].strip() if len(parts) > 1 else ""
    common = parts[2].strip() if len(parts) > 2 else ""
    if r.returncode != 0 or not top:
        g = git(d, "--is-inside-git-dir", "--git-common-dir")  # inside .git/ there is no work tree: not "outside git"
        inside, _, common = g.stdout.partition("\n")
        if g.returncode != 0 or inside.strip() != "true":
            return True, {}, None, "", "", ""  # not in a git working tree
        top, git_dir = None, ""
    pages = os.path.realpath(os.environ.get("LOOPKIT_PAGES") or os.path.join(common.strip(), "loopkit", "pages"))
    if path.startswith(pages + "/"):
        return True, {}, top, git_dir, common, ""
    if top is None:
        return False, {}, None, "", common, ""
    cfg = repo_config(top)
    rel = os.path.relpath(path, top)
    allowed = any(rel.startswith(p + "/") for p in (plans_dir(cfg), "docs/superpowers/plans", ".claude/loopkit"))
    return allowed, cfg, top, git_dir, common, rel


def own_worktree_code_allowed(cwd, top, git_dir, common, rel):
    """Whether an L3 (product-engineer) session may write code here: its own or a sibling linked worktree of the same repo, never .git or default branch."""
    if top is None or rel == ".git" or rel.startswith(".git/"):
        return False
    rt_top, rt_git_dir, rt_common = os.path.realpath(top), os.path.realpath(git_dir), os.path.realpath(common)
    if not git_dir or not common or rt_git_dir == rt_common:
        return False  # must be a linked git worktree, not the main checkout
    s = git(cwd, "--show-toplevel", "--git-dir", "--git-common-dir")
    parts = s.stdout.splitlines()
    cwd_top = parts[0].strip() if len(parts) > 0 else ""
    cwd_git_dir = parts[1].strip() if len(parts) > 1 else ""
    cwd_common = parts[2].strip() if len(parts) > 2 else ""
    if s.returncode != 0 or not cwd_top or not cwd_git_dir or not cwd_common:
        return False
    rt_cwd_top = os.path.realpath(cwd_top)
    rt_cwd_git_dir = os.path.realpath(cwd_git_dir)
    rt_cwd_common = os.path.realpath(cwd_common)
    if rt_cwd_git_dir == rt_cwd_common:
        return False  # session cwd must itself be a linked git worktree
    same_wt = rt_top == rt_cwd_top
    sibling_wt = rt_common == rt_cwd_common and os.path.dirname(rt_top) == os.path.dirname(rt_cwd_top)
    if not (same_wt or sibling_wt):
        return False  # must belong to this session's own worktree or a sibling linked worktree in the same parent folder
    br = subprocess.run(["git", "-C", top, "symbolic-ref", "--short", "-q", "HEAD"], capture_output=True, text=True,
                        timeout=GIT_SECONDS)
    branch = br.stdout.strip()
    if br.returncode != 0 or not branch:
        return False  # detached HEAD or unreadable branch fails closed
    defaults = {"main", "master"}
    oh = subprocess.run(["git", "-C", top, "symbolic-ref", "--short", "-q", "refs/remotes/origin/HEAD"],
                        capture_output=True, text=True, timeout=GIT_SECONDS)
    if oh.returncode == 0 and oh.stdout.strip():
        defaults.add(oh.stdout.strip().removeprefix("origin/"))
    return branch not in defaults


def repo_exempt(top):
    """Effective code_edit_exempt list for top, walking to enclosing git repos when top defines none."""
    seen = set()
    cur = os.path.realpath(top)
    while cur and cur not in seen:
        seen.add(cur)
        try:
            import config  # the kit's own loader, as level.py reaches it
            raw = config._read_raw(cur)
            cfg = config.load(cur)
        except (SystemExit, Exception):
            return []  # invalid config in this repo fails closed; never fall through to an outer repo
        if "code_edit_exempt" in raw:
            return cfg.get("code_edit_exempt") if isinstance(cfg, dict) else []
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        r = git(parent, "--show-toplevel")
        if r.returncode != 0 or not r.stdout.strip():
            break
        cur = os.path.realpath(r.stdout.strip())
    return []


def is_exempt(level_name, top, rel):
    """Whether level_name is listed in the repo's (or enclosing repo's) code_edit_exempt setting (never exempts .git)."""
    if top is None or rel == ".git" or rel.startswith(".git/"):
        return False
    raw = repo_exempt(top)
    if not isinstance(raw, list):
        return False
    return level_name in {LEVEL_MAP[x] for x in raw if isinstance(x, str) and x in LEVEL_MAP}


def judge(data):
    """The refusal reason for a hook input, or None."""
    ti = data.get("tool_input") or {}
    file = ti.get("file_path") or ti.get("notebook_path")
    if data.get("tool_name") not in TOOLS or data.get("agent_id") or not file:
        return None
    cwd = data.get("cwd") or os.getcwd()
    lv = level(cwd)
    if not lv:
        return None
    path = os.path.realpath(os.path.join(cwd, file))
    allowed, cfg, top, git_dir, common, rel = check_write(path)
    if allowed:
        return None
    if is_exempt(lv["level"], top, rel):
        return None
    if lv["level"] == "L3" and own_worktree_code_allowed(cwd, top, git_dir, common, rel):
        return None
    route = ROUTE_AGY if cfg.get("subagents") == "agy" else ROUTE_CLAUDE
    return REASON.format(lv["level"], route)


def main():
    try:
        reason = judge(json.load(sys.stdin))
    except Exception as e:  # fail open
        print(f"code_edit_guard: {type(e).__name__}: {e}; allowing", file=sys.stderr)
        return
    if reason:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                 "permissionDecisionReason": reason}}))


if __name__ == "__main__":
    main()
