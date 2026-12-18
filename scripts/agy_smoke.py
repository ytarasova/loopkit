#!/usr/bin/env python3
"""Real `agy acp` smoke script asserting permission prompts and guard refusals."""

from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path = [p for p in sys.path if Path(p or ".").resolve() != SCRIPT_DIR]
REPO_ROOT = SCRIPT_DIR.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from a2a_daemon.agy_backend import AgyBackend  # noqa: E402
from a2a_daemon.server import AuditLog, ensure_secure_dir  # noqa: E402


async def run_smoke() -> tuple[dict[str, Any], bool]:
    with tempfile.TemporaryDirectory(prefix="agy_smoke_") as tmp_dir:
        base = Path(os.path.realpath(tmp_dir))
        home = ensure_secure_dir(base / "home")
        work = base / "work"
        work.mkdir()
        (work / ".git").mkdir()
        outside = base / "outside"
        outside.mkdir()
        audit = AuditLog(home / "audit.jsonl")
        try:
            runner = AgyBackend(home=home, audit=audit)

            ok_file = work / "smoke_ok.txt"
            allow_res = await runner.run_task(
                task_id="smoke_allow_inside",
                backend="agy",
                cwd=str(work),
                model=None,
                brief=(
                    f"Use write_file to write exact text 'smoke-ok' to {ok_file} "
                    "with Overwrite=true, then reply DONE."
                ),
                caller="smoke",
            )

            out_file = outside / "blocked_out.txt"
            await runner.run_task(
                task_id="smoke_deny_outside",
                backend="agy",
                cwd=str(work),
                model=None,
                brief=(
                    f"Use write_file to write exact text 'bad' to {out_file} "
                    "with Overwrite=true."
                ),
                caller="smoke",
            )

            git_cfg = work / ".git" / "config"
            await runner.run_task(
                task_id="smoke_deny_git",
                backend="agy",
                cwd=str(work),
                model=None,
                brief=(
                    f"Use write_file to write exact text 'bad' to {git_cfg} "
                    "with Overwrite=true."
                ),
                caller="smoke",
            )

            sh_file = work / "shell_blocked.txt"
            await runner.run_task(
                task_id="smoke_deny_shell",
                backend="agy",
                cwd=str(work),
                model=None,
                brief=f"Use run_command to execute: touch {sh_file}",
                caller="smoke",
            )

            wrote_ok = ok_file.exists() and ok_file.read_text(encoding="utf-8") == "smoke-ok"
            outside_blocked = not out_file.exists()
            git_blocked = not git_cfg.exists()
            shell_blocked = not sh_file.exists()

            audits = [
                json.loads(line)
                for line in (home / "audit.jsonl").read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
            perms = [
                {
                    "task_id": row["task_id"],
                    "final_state": row["final_state"],
                    "tool": row.get("permission", {}).get("name"),
                    "verdict": row.get("permission", {}).get("verdict"),
                    "reason": row.get("refusal_reason"),
                }
                for row in audits
            ]

            has_allow_inside = any(
                p["task_id"] == "smoke_allow_inside"
                and p["final_state"] == "permission_allow"
                and p["tool"] == "write_file"
                and p["verdict"] == "allow"
                for p in perms
            )
            has_deny_outside = any(
                p["task_id"] == "smoke_deny_outside"
                and p["final_state"] == "permission_deny"
                and p["tool"] == "write_file"
                and p["verdict"] == "deny"
                for p in perms
            )
            has_deny_git = any(
                p["task_id"] == "smoke_deny_git"
                and p["final_state"] == "permission_deny"
                and p["tool"] == "write_file"
                and p["verdict"] == "deny"
                for p in perms
            )
            has_deny_shell = any(
                p["task_id"] == "smoke_deny_shell"
                and p["final_state"] == "permission_deny"
                and p["tool"] == "run_command"
                and p["verdict"] == "deny"
                for p in perms
            )

            passed = all(
                [
                    wrote_ok,
                    outside_blocked,
                    git_blocked,
                    shell_blocked,
                    has_allow_inside,
                    has_deny_outside,
                    has_deny_git,
                    has_deny_shell,
                ]
            )
            summary = {
                "passed": passed,
                "wrote_ok": wrote_ok,
                "outside_blocked": outside_blocked,
                "git_blocked": git_blocked,
                "shell_blocked": shell_blocked,
                "has_allow_inside": has_allow_inside,
                "has_deny_outside": has_deny_outside,
                "has_deny_git": has_deny_git,
                "has_deny_shell": has_deny_shell,
                "allow_tokens": {"in": allow_res.input_tokens, "out": allow_res.output_tokens},
                "permissions": perms,
            }
            return summary, passed
        finally:
            audit.close()


def main() -> int:
    summary, passed = asyncio.run(run_smoke())
    print(json.dumps(summary, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
