"""Scaffold a goal's three files from the templates.

    python3 new-goal.py --slug S --title T [--date D] [--ends-at pr|production] [--level L0|L1|L2|L3|chief|lead|product-engineer] [--parent SESSION]

--level defaults to L3; --parent is required unless --level L0 (which reports to the owner and refuses one).

Writes <plans_dir>/<date>-<slug>-goal.md, -master.md and -progress.md, refusing to overwrite any file
that exists. Settings come from .claude/loopkit.json; templates from .claude/loopkit/ when the repo
has its own, else from this skill. Every per-goal blank reads {{FILL: ...}}; check-goal.py fails
until none is left.
"""

import argparse
import datetime
import os
import re
import sys

import config


def main() -> None:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument("--slug", required=True)
    p.add_argument("--title", required=True)
    now = datetime.datetime.now(datetime.timezone.utc)
    p.add_argument("--date", default=now.date().isoformat(), help="the goal's date (default: today in UTC)")
    p.add_argument("--ends-at", choices=("pr", "production"),
                   help="where this goal ends, from the intent's Grants (default: the repo's ends_at)")
    p.add_argument("--lead-model", "--orchestrator", dest="orchestrator",
                   help='the project lead model the intent recommended, e.g. "Fable 5.2" (default: the repo\'s orchestrator/lead_model)')
    p.add_argument("--level", choices=config.LEVELS, default="L3",
                   help="this session's level (default L3; accepts chief, lead, product-engineer, L0..L3, and legacy epic/worker); L0/chief takes no parent, every other level requires --parent")
    p.add_argument("--parent", help="the session this one reports to (required unless --level L0 or chief, refused with them)")
    a = p.parse_args()
    if a.level in ("L0", "chief") and a.parent:
        sys.exit(f"--parent is refused with --level {a.level}: {a.level} reports to the owner")
    if a.level not in ("L0", "chief") and not a.parent:
        sys.exit(f"--parent <session> is required for --level {a.level}: L1 reports to the owner, its parent L0, L3/product-engineer to its project lead/L2 (or to L1 in a repo with no L2)")
    if a.parent and not config.session_name(a.parent):
        sys.exit(f"--parent {a.parent!r}: one session name, letters, digits, '.', '_' and '-', not ending in '.', not 'none'")
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", a.slug):
        sys.exit(f"slug {a.slug!r}: lowercase letters, digits and hyphens only")
    try:
        datetime.date.fromisoformat(a.date)
    except ValueError:
        sys.exit(f"date {a.date!r}: use YYYY-MM-DD")

    config.to_top()
    cfg = config.load()
    plans = cfg["plans_dir"]
    subs = {
        "{{SLUG}}": a.slug,
        "{{TITLE}}": a.title,
        "{{DATE}}": a.date,
        "{{NOW}}": now.strftime("%Y-%m-%d %H:%M"),  # the clock, in UTC: the first stamps are never typed
        "{{OWNER}}": cfg["owner"],
        "{{PLANS_DIR}}": plans,
        "{{ORCHESTRATOR}}": a.orchestrator or cfg["orchestrator"],
        "{{MAX_PARALLEL}}": str(cfg["max_parallel"]),
        "{{RUNNER}}": cfg["runner"],
        "{{ASSURANCE}}": ", ".join(cfg["assurance"]),
        "{{ENDS_AT}}": a.ends_at or cfg["ends_at"],
        "{{KIT}}": config.KIT,
        "{{LEVEL}}": a.level,
        "{{PARENT}}": a.parent or f"none ({a.level} reports to the owner)",
        **{f"{{{{CLAUSE:{k}}}}}": v for k, v in cfg["clauses"].items()},
    }
    targets = {f"{plans}/{a.date}-{a.slug}-{k}.md": k for k in ("goal", "master", "progress")}
    clash = [t for t in targets if os.path.exists(t)]
    if clash:
        sys.exit("Already there, nothing written: " + ", ".join(clash))

    bodies = {}
    for dest, kind in targets.items():
        src = config.template(kind, cfg, a.ends_at or "")
        with open(src) as f:
            body = f.read()
        if "{{PROJECT:" in body:
            sys.exit(f"{src} still has {{{{PROJECT: ...}}}} blanks; run the loopkit adopt skill first")
        if "{{RUNNER}}" in body and not cfg["runner"]:
            sys.exit(f'{src} names the runner; set "runner" in {config.FILE} or drop that sentence')
        if "tracker" not in cfg:  # a repo with no tracker has no parent issue to name
            body = re.sub(r"^Issue: .*\n", "", body, flags=re.M)
        for k, v in subs.items():
            body = body.replace(k, v)
        bodies[dest] = body

    os.makedirs(plans, exist_ok=True)
    for dest, body in bodies.items():
        with open(dest, "w") as f:
            f.write(body)
        print("wrote", dest)
    print(
        "\nNext (write-goal skill): measure the baselines, fill every {{FILL: ...}}, then run"
        f" check-goal.py {a.slug}"
    )


if __name__ == "__main__":
    main()
