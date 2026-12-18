"""Measure Claude token spend per task and per merged PR, from Claude Code session transcripts.

    python3 token-spend.py [--projects-dir DIR] [--match TEXT] [--days N] [--merged N] [--json]

Reads `<projects-dir>/<project>/<session>.jsonl` and `<session>/subagents/*.jsonl` (projects-dir: ~/.claude/projects) for
the project folders of the current repo and its worktrees, or with --match each folder whose name holds it, counting the
assistant rows of the last --days (default 7). Each response's usage counts once per message.id across all files;
`<synthetic>` and zero-usage rows are skipped.
One task is the assistant rows from a triggering user row to the next; a tool result, a compact summary, local command
output and a meta row (other than a peer's or a scheduled prompt, promptSource system) trigger none. Its class:
  human         the owner typed the trigger (origin kind human)
  wake          the trigger is a message from another session (`<cross-session-message`, or a line starting `[hive `)
  notification  the trigger holds `<task-notification`
  other         any other trigger in a main transcript
  subagent      one whole subagents/*.jsonl file
`agy` is reported apart: the Bash calls whose command matches \\bagy\\b, and the Claude dollars of the tasks that hold them.
Dollars are list price (see PRICES), cache read a per-family share of input (2.5% fable, 5% opus and sonnet, 10% haiku), 5-minute cache write 1.25x, 1-hour write 2x. A model that is
no fable, opus, sonnet or haiku is priced as opus and counted as unpriced. The merged PRs are --merged, else
`gh pr list --state merged` for the window, run in the current folder. Signal: Claude $ per merged PR.
No message text is printed, only counts. --json prints the same numbers as one JSON object.
"""

import argparse
import datetime
import glob
import json
import os
import re
import statistics
import subprocess
import sys

# USD per million tokens (input, output, cache-read share of input). Fable, opus, sonnet base prices: skills/write-goal/models.md
# line 7. Haiku 5.5 and the cache-read shares: platform.claude.com/docs/en/models/haiku-5-5/overview, read 2026-12-17.
# ponytail: haiku is priced at its up-to-100k-token prompt tier; the over-100k tier ($0.50 / $2.50) is ignored.
PRICES = {
    "fable": (8, 40, 0.025),
    "opus": (4, 20, 0.05),
    "sonnet": (2, 10, 0.05),
    "haiku": (0.10, 0.50, 0.10),
}
CLASSES = ("human", "wake", "notification", "other", "subagent")
FIELDS = (
    "input_tokens",
    "cache_creation_input_tokens",
    "cache_read_input_tokens",
    "output_tokens",
)
AGY = re.compile(r"\bagy\b")


def family(model: str) -> str | None:
    return next((f for f in PRICES if f in (model or "").lower()), None)


def dollars(usage: dict, model: str, unpriced: list) -> float:
    fam = family(model)
    if fam is None:
        unpriced[0] += 1
    pin, pout, read = PRICES[fam or "opus"]
    cc = usage.get("cache_creation") or {}
    w1h = cc.get("ephemeral_1h_input_tokens", 0)
    w5m = (
        usage.get("cache_creation_input_tokens", 0) - w1h
        if cc
        else usage.get("cache_creation_input_tokens", 0)
    )
    return (
        usage.get("input_tokens", 0) * pin
        + w5m * pin * 1.25
        + w1h * pin * 2
        + usage.get("cache_read_input_tokens", 0) * pin * read
        + usage.get("output_tokens", 0) * pout
    ) / 1e6


def text_of(row: dict) -> str:
    content = (row.get("message") or {}).get("content")
    if isinstance(content, str):
        return content
    return " ".join(b.get("text", "") for b in content or [] if isinstance(b, dict))


def starts_task(row: dict) -> bool:
    """A user row that triggers a task: no tool result, compact summary, local command output or meta row (a peer's is)."""
    if row.get("isCompactSummary") or text_of(row).lstrip().startswith(
        "<local-command"
    ):
        return False
    if (
        row.get("isMeta") and row.get("promptSource") != "system"
    ):  # system: a scheduled prompt
        if (row.get("origin") or {}).get("kind") != "peer":
            return False
    return not is_tool_result(row)


def trigger_class(row: dict) -> str:
    if (row.get("origin") or {}).get("kind") == "human":
        return "human"
    text = text_of(row)
    if "<cross-session-message" in text or re.search(r"^\[hive ", text, re.M):
        return "wake"
    return "notification" if "<task-notification" in text else "other"


def is_tool_result(row: dict) -> bool:
    content = (row.get("message") or {}).get("content")
    return isinstance(content, list) and any(
        isinstance(b, dict) and b.get("type") == "tool_result" for b in content
    )


def new_task(cls: str) -> dict:
    return {"class": cls, "in": 0, "cw": 0, "cr": 0, "out": 0, "usd": 0.0, "agy": 0}


def read_file(
    path: str, subagent: bool, since: datetime.datetime, responses: dict, calls: set
) -> tuple[list, int]:
    """The tasks of one transcript, and the lines that were not JSON rows. One API response spans several rows that
    repeat its usage, and a resumed session copies them: `responses` (all files) holds each message.id once, with the
    largest value of each usage field and the task that saw it first; `calls` holds the agy tool_use ids counted."""
    tasks, skipped, cur = [], 0, new_task("subagent" if subagent else "other")
    with open(path, errors="replace") as f:
        for line in f:
            try:
                row = json.loads(line)
                kind = row["type"]
            except (ValueError, KeyError, TypeError):
                skipped += line.strip() != ""
                continue
            try:  # a row with no usable time (a summary row) is not a turn: left out, not malformed
                when = datetime.datetime.fromisoformat(
                    row["timestamp"].replace("Z", "+00:00")
                )
            except (ValueError, KeyError, TypeError, AttributeError):
                continue
            if kind == "user" and not subagent and starts_task(row):
                tasks.append(cur)
                cur = new_task(trigger_class(row))
            elif kind == "assistant" and when >= since:
                msg = row.get("message") or {}
                u = msg.get("usage") or {}
                key = msg.get("id") or object()
                if msg.get("model") != "<synthetic>" and any(u.get(k) for k in FIELDS):
                    r = responses.setdefault(
                        key, {"task": cur, "usage": {}, "model": msg.get("model", "")}
                    )
                    for k, v in u.items():
                        if k in FIELDS:
                            r["usage"][k] = max(v or 0, r["usage"].get(k, 0))
                        elif k == "cache_creation" and v:
                            cc = r["usage"].setdefault(k, {})
                            for ck, cv in v.items():
                                if isinstance(cv, int):
                                    cc[ck] = max(cv, cc.get(ck, 0))
                owner = responses[key]["task"] if key in responses else cur
                for b in msg.get("content") or []:
                    if (
                        isinstance(b, dict)
                        and b.get("type") == "tool_use"
                        and b.get("name") == "Bash"
                        and AGY.search(str((b.get("input") or {}).get("command", "")))
                    ):
                        call = b.get("id") or object()
                        owner["agy"] += call not in calls
                        calls.add(call)
    tasks.append(cur)
    return tasks, skipped


def repo_projects(projects: str) -> list:
    """The current repo's project folders, worktrees included. A folder is named for its path, punctuation as `-`."""
    cmd = ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        sys.exit("not in a git repository: run it in the repo, or pass --match")
    enc = re.sub(r"[^A-Za-z0-9]", "-", os.path.dirname(r.stdout.strip()))
    trees = (enc + "-worktrees-", enc + "--claude-worktrees-")
    names = os.listdir(projects) if os.path.isdir(projects) else []
    return [os.path.join(projects, n) for n in names if n == enc or n.startswith(trees)]


def merged_prs(since: datetime.datetime) -> int | None:
    cmd = [
        "gh",
        "pr",
        "list",
        "--state",
        "merged",
        "--search",
        f"merged:>={since.date().isoformat()}",  # by day; mergedAt then cuts at the tokens' instant
        "--json",
        "mergedAt",
        "--limit",
        "1000",
    ]
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, check=True).stdout
        return sum(
            datetime.datetime.fromisoformat(p["mergedAt"].replace("Z", "+00:00"))
            >= since
            for p in json.loads(out)
        )
    except (OSError, subprocess.CalledProcessError, ValueError):
        return None


def p90(xs: list) -> float:
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(0.9 * len(xs)))] if xs else 0.0


def main() -> None:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--projects-dir", default=os.path.expanduser("~/.claude/projects"))
    ap.add_argument(
        "--match",
        default=None,
        help="project folders whose name holds this; default: the current repo's",
    )
    ap.add_argument("--days", type=int, default=7)
    ap.add_argument(
        "--merged",
        type=int,
        default=None,
        help="merged PRs in the window; default: gh pr list",
    )
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    since = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(
        days=args.days
    )
    unpriced, skipped, tasks, responses, seen_calls = [0], 0, [], {}, set()
    projects = (
        repo_projects(args.projects_dir)
        if args.match is None
        else glob.glob(os.path.join(args.projects_dir, f"*{args.match}*"))
    )
    for proj in sorted(projects):
        for subagent, parts in (
            (False, ("*.jsonl",)),
            (True, ("*", "subagents", "*.jsonl")),
        ):
            for path in sorted(glob.glob(os.path.join(proj, *parts))):
                t, s = read_file(path, subagent, since, responses, seen_calls)
                tasks += t
                skipped += s
    for r in responses.values():
        u, task = r["usage"], r["task"]
        task["in"] += u.get("input_tokens", 0)
        task["cw"] += u.get("cache_creation_input_tokens", 0)
        task["cr"] += u.get("cache_read_input_tokens", 0)
        task["out"] += u.get("output_tokens", 0)
        task["usd"] += dollars(u, r["model"], unpriced)
        task["seen"] = True
    tasks = [t for t in tasks if t.get("seen")]
    merged = args.merged if args.merged is not None else merged_prs(since)
    rows = {}
    for c in CLASSES:
        ts = [t for t in tasks if t["class"] == c]
        usd = [t["usd"] for t in ts]
        rows[c] = {
            "tasks": len(ts),
            "input": sum(t["in"] for t in ts),
            "cache_write": sum(t["cw"] for t in ts),
            "cache_read": sum(t["cr"] for t in ts),
            "output": sum(t["out"] for t in ts),
            "usd": sum(usd),
            "median_usd": statistics.median(usd) if usd else 0.0,
            "p90_usd": p90(usd),
        }
    total = sum(r["usd"] for r in rows.values())
    calls = sum(t["agy"] for t in tasks)
    agy_usd = sum(t["usd"] for t in tasks if t["agy"])
    out = {
        "days": args.days,
        "classes": rows,
        "agy": {
            "calls": calls,
            "tasks": sum(1 for t in tasks if t["agy"]),
            "usd": agy_usd,
            "usd_per_call": agy_usd / calls if calls else 0.0,
        },
        "total_usd": total,
        "merged_prs": merged,
        "usd_per_merged_pr": total / merged if merged else None,
        "unpriced_rows": unpriced[0],
        "skipped_lines": skipped,
    }
    if args.json:
        print(json.dumps(out, indent=2))
        return
    print(
        f"{'class':<13}{'tasks':>6}{'input':>12}{'cache write':>13}{'cache read':>15}{'output':>12}{'$':>9}{'median $':>10}{'p90 $':>8}"
    )
    for c, r in rows.items():
        print(
            f"{c:<13}{r['tasks']:>6}{r['input']:>12,}{r['cache_write']:>13,}{r['cache_read']:>15,}{r['output']:>12,}"
            f"{r['usd']:>9.2f}{r['median_usd']:>10.2f}{r['p90_usd']:>8.2f}"
        )
    a = out["agy"]
    print(
        f"agy: {a['calls']} calls in {a['tasks']} tasks, ${a['usd']:.2f} Claude, ${a['usd_per_call']:.2f} per call"
    )
    print(
        f"merged PRs: {merged if merged is not None else 'unknown (gh failed; pass --merged N)'}"
    )
    if out["unpriced_rows"]:
        print(
            f"unpriced: {out['unpriced_rows']} responses of an unknown model, priced as opus"
        )
    if skipped:
        print(f"skipped lines: {skipped} (not JSON rows)")
    per = f"{total / merged:.2f}" if merged else "n/a"
    print(
        f"Claude $ per merged PR: {per} (window {args.days} days, {merged if merged is not None else '?'} PRs)"
    )


if __name__ == "__main__":
    main()
