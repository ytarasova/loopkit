"""Measure Claude token spend per task and per merged PR, from Claude Code session transcripts.

    python3 token-spend.py [--projects-dir DIR] [--match TEXT] [--days N] [--merged N] [--json]

Reads `<projects-dir>/<project>/<session>.jsonl` and `<session>/subagents/*.jsonl` for each project folder whose name
holds --match (default "loopkit", in ~/.claude/projects), counting the assistant rows of the last --days (default 7).
One task is the assistant rows from a triggering user row to the next user row that is not a tool result; its class:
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


def trigger_class(row: dict) -> str:
    if (row.get("origin") or {}).get("kind") == "human":
        return "human"
    content = (row.get("message") or {}).get("content")
    text = (
        content
        if isinstance(content, str)
        else " ".join(b.get("text", "") for b in content or [] if isinstance(b, dict))
    )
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
    path: str, subagent: bool, since: datetime.datetime, unpriced: list
) -> tuple[list, int]:
    """The tasks of one transcript with an assistant row in the window, and the lines that were not JSON rows."""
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
            if kind == "user" and not subagent and not is_tool_result(row):
                tasks.append(cur)
                cur = new_task(trigger_class(row))
            elif kind == "assistant" and when >= since:
                msg = row.get("message") or {}
                u = msg.get("usage") or {}
                cur["in"] += u.get("input_tokens", 0)
                cur["cw"] += u.get("cache_creation_input_tokens", 0)
                cur["cr"] += u.get("cache_read_input_tokens", 0)
                cur["out"] += u.get("output_tokens", 0)
                cur["usd"] += dollars(u, msg.get("model", ""), unpriced)
                cur["seen"] = True
                for b in msg.get("content") or []:
                    if (
                        isinstance(b, dict)
                        and b.get("type") == "tool_use"
                        and b.get("name") == "Bash"
                    ):
                        cur["agy"] += bool(
                            AGY.search(str((b.get("input") or {}).get("command", "")))
                        )
    tasks.append(cur)
    return [t for t in tasks if t.pop("seen", False)], skipped


def merged_prs(days: int) -> int | None:
    since = (datetime.date.today() - datetime.timedelta(days=days)).isoformat()
    cmd = [
        "gh",
        "pr",
        "list",
        "--state",
        "merged",
        "--search",
        f"merged:>={since}",
        "--json",
        "number",
        "--limit",
        "1000",
    ]
    try:
        return len(
            json.loads(
                subprocess.run(cmd, capture_output=True, text=True, check=True).stdout
            )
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
    ap.add_argument("--match", default="loopkit")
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
    unpriced, skipped, tasks = [0], 0, []
    for proj in sorted(glob.glob(os.path.join(args.projects_dir, f"*{args.match}*"))):
        for path in sorted(glob.glob(os.path.join(proj, "*.jsonl"))):
            t, s = read_file(path, False, since, unpriced)
            tasks += t
            skipped += s
        for path in sorted(glob.glob(os.path.join(proj, "*", "subagents", "*.jsonl"))):
            t, s = read_file(path, True, since, unpriced)
            tasks += t
            skipped += s
    merged = args.merged if args.merged is not None else merged_prs(args.days)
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
            f"unpriced: {out['unpriced_rows']} rows of an unknown model, priced as opus"
        )
    if skipped:
        print(f"skipped lines: {skipped} (not JSON rows)")
    per = f"{total / merged:.2f}" if merged else "n/a"
    print(
        f"Claude $ per merged PR: {per} (window {args.days} days, {merged if merged is not None else '?'} PRs)"
    )


if __name__ == "__main__":
    main()
