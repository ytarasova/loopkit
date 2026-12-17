#!/usr/bin/env python3
"""loopkit skill guard ("repo skills win"): a hook that stops the plugin's `loopkit:<name>` skill where the repo has its own.

Reads the hook JSON on stdin. In a git repo (the top level of `cwd`; a worktree counts as itself) that has
`.claude/skills/<name>/SKILL.md`, it refuses
  (a) PreToolUse, tool Skill, `tool_input.skill` = `loopkit:<name>`: a deny JSON on stdout, exit 0;
  (b) UserPromptSubmit, a prompt whose first word is `/loopkit:<name>`: a block JSON on stdout, exit 0.
Anything else (not a git repo, no prefix, no repo copy, switched off), and any internal error, is allowed (exit 0, no
stdout; an error also prints one line on stderr). Off with the plugin option `repoSkillsWin` = false, or env
LOOPKIT_REPO_SKILLS_WIN = 0, false, off or no. Never writes a file, no network. It keys on nothing about the session: no
LOOPKIT_LEVEL, LOOPKIT_SESSION or LOOPKIT_PARENT, no agent_id; every session and subagent is judged alike.
"""

import json
import os
import re
import subprocess
import sys

OFF = {"", "0", "false", "off", "no"}  # set to one of these: off. Unset: on. ("" because how Claude Code exports false is undocumented)
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*\Z")  # a skill folder name; never a path
PREFIX = "loopkit:"
GIT_SECONDS = 10  # a hung git must not hang the session; the timeout fails open


def switched_off():
    for var in ("LOOPKIT_REPO_SKILLS_WIN", "CLAUDE_PLUGIN_OPTION_REPOSKILLSWIN"):
        if var in os.environ and os.environ[var].strip().lower() in OFF:
            return True
    return False


def repo_skill(cwd, name):
    """True when the git repo of cwd has .claude/skills/<name>/SKILL.md."""
    if not NAME.match(name) or not cwd or not os.path.isdir(cwd):
        return False
    env = {k: v for k, v in os.environ.items() if k not in ("GIT_DIR", "GIT_WORK_TREE")}  # the repo of cwd, not of the env
    r = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=cwd, env=env, capture_output=True, text=True,
                       timeout=GIT_SECONDS)
    top = r.stdout.strip()
    return r.returncode == 0 and bool(top) and os.path.isfile(os.path.join(top, ".claude", "skills", name, "SKILL.md"))


def say(name, verb, typed):
    return f'this repo has its own {name} skill (.claude/skills/{name}); {verb} "{typed}", not "loopkit:{name}"'


def decide(data):
    """The JSON to print, or None to allow."""
    if switched_off():
        return None
    cwd = data.get("cwd") or os.getcwd()
    if data.get("hook_event_name") == "UserPromptSubmit":
        words = str(data.get("prompt") or "").split(None, 1)
        if not words or not words[0].startswith("/" + PREFIX):
            return None
        name = words[0][len(PREFIX) + 1:]
        if not repo_skill(cwd, name):
            return None
        return {"decision": "block", "reason": say(name, "type", "/" + name)}
    if data.get("tool_name") != "Skill":
        return None
    tin = data.get("tool_input") or {}
    words = str(tin.get("skill") or tin.get("name") or "").split()  # "x args" is skill x; the tool takes "/x" as "x"
    skill = words[0].lstrip("/") if words else ""
    if not skill.startswith(PREFIX) or not repo_skill(cwd, skill[len(PREFIX):]):
        return None
    name = skill[len(PREFIX):]
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": say(name, "use", name)}}


def main():
    try:
        out = decide(json.load(sys.stdin))
    except Exception as e:  # fail open: a broken guard must never block a session
        print(f"loopkit skill guard: {type(e).__name__}: {e}; allowed", file=sys.stderr)
        return 0
    if out:
        print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
