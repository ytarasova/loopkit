"""Stamp a goal's progress file with the clock, so no time in it is typed or reckoned.

    python3 progress.py <slug> [<date>] now "<text>"       rewrite the Now paragraph: **Now (YYYY-MM-DD HH:MM UTC):** <text>
    python3 progress.py <slug> [<date>] log "<text>"       add "- YYYY-MM-DD HH:MM UTC: <text>" at the end of ## Log
    python3 progress.py <slug> [<date>] approve "<words>"  record "Approved by <owner> YYYY-MM-DD HH:MM UTC: <words>"
    python3 progress.py <slug> [<date>] view               stamp "<view> updated: YYYY-MM-DD HH:MM UTC" after updating it
    python3 progress.py <slug> [<date>] watch              stamp "Watched: YYYY-MM-DD HH:MM UTC" after a watch pass
    python3 progress.py <slug> [<date>] report <kind> [<n>] [--none "<reason>"] "<text>"
                                                           add "- YYYY-MM-DD HH:MM UTC: <kind> merged: #<n>: <text>" at the end of ## Reports
        kinds: blocker, decision, finish, live, signal. finish, live and signal need the merge number <n>; blocker takes
        no number, decision takes an optional one before its text. --none "<reason>" (live and signal only) writes
        "none: <reason>" in place of the text, and the text may then be left out (the number is still needed).
        Send the report to the parent too, with the host's message (e.g. ade send): this command only writes the line.
    python3 progress.py <slug> [<date>] dispatch <plan>.<step> [--runner <name>] [--model <id>]
                                                           stamp the Log "dispatched Plan <plan> step <step>" (with "; runner <name>, model <id>"
                                                           when given) when a step starts; each value is one token of letters, digits, ., _ and -
    python3 progress.py <slug> [<date>] report finish <n> --step <plan>.<step> "<text>"
                                                           the finish line ends "; level R<n>, target <t>m, actual <a>m" (the level
                                                           from the step's Risk line, targets R0 15m, R1 45m, R2 120m, actual from
                                                           the step's dispatch stamp; no stamp: "actual unknown (no dispatch stamp)";
                                                           past target it adds ", over target"; when that dispatch carries runner or
                                                           model, it adds ", runner <name>, model <id>" at the end)

The time is read once, from the system clock in UTC. The file is replaced whole, or left as it was.
Each stamp is a state change, so it then runs check-goal.py on the goal and prints each failure: a live view
that lags, a progress file to archive, a ticked step with no evidence. The stamp stands either way. Last it names
the commit (and the push of the state branch, unless push_state is false) and the local page rebuild with page.py.
Settings: .claude/loopkit.json (see the write-goal skill).
"""

import datetime
import importlib
import os
import re
import subprocess
import sys
import tempfile

import config

# The Now paragraph: its line and the lines that continue it, up to a blank line, a heading or another stamp.
NOW = re.compile(r"^\*\*Now \([^)\n]*\):\*\*[^\n]*(?:\n(?!\n|#|Approved by |Watched: |[^\n]* updated: )[^\n]*)*", re.M)


def after_now(text: str, line: str, pattern: str) -> str:
    """Replace the line `pattern` matches, or put `line` right after the Now paragraph."""
    new, count = re.subn(pattern, lambda _: line, text, count=1, flags=re.M)
    if count:
        return new
    new, count = NOW.subn(lambda m: f"{m.group(0)}\n\n{line}", text, count=1)
    if not count:
        sys.exit('the progress file has no "**Now (...):**" paragraph to stamp after')
    return new


# Minutes from a step's dispatch to its merge, by risk level (the owner's targets). A named constant, not a setting yet.
TARGETS = {"R0": 15, "R1": 45, "R2": 120}

NEEDS_NUMBER = ("finish", "live", "signal")


def report_body(rest: list[str]) -> str:
    """`<kind> [<n>] [--none "<reason>"] "<text>"` as the line's words after the stamp, or exit with what is wrong."""
    kind = rest[0] if rest else ""
    if kind not in ("blocker", "decision", *NEEDS_NUMBER):
        sys.exit(f'unknown report kind "{kind}": one of blocker, decision, finish, live, signal')
    rest = rest[1:]
    none = None
    if "--none" in rest:
        i = rest.index("--none")
        if kind not in ("live", "signal"):
            sys.exit(f"--none is for live and signal reports, not {kind}")
        if i + 1 >= len(rest) or not rest[i + 1].strip():
            sys.exit('--none needs a reason: say why, e.g. --none "docs only, nothing deploys"')
        none = rest[i + 1]
        rest = rest[:i] + rest[i + 2:]
    n = None
    if kind in NEEDS_NUMBER:
        if not rest or (len(rest) < 2 and none is None):
            sys.exit(f'report {kind} needs a merge number and its text: report {kind} <n> "<text>"')
        n, rest = rest[0], rest[1:]
    elif kind == "decision" and len(rest) == 2:
        n, rest = rest[0], rest[1:]
    if n is not None and not re.fullmatch(r"\d+", n):
        sys.exit(f'the merge number must be digits (got "{n}"): 12, not #12')
    if len(rest) > 1:
        sys.exit(f'report {kind} takes one text: quote it (a blocker takes no number)')
    if (not rest and none is None) or (rest and not rest[0].strip()):
        sys.exit(f'report {kind} needs text: report {kind} "<text>"')
    head = f"{kind}" + (f" merged: #{n}" if n else "") + (f" none: {none}" if none is not None else "")
    return head + (f": {rest[0]}" if rest else "")


TOKEN = re.compile(r"[A-Za-z0-9._-]+")


def dispatch_body(rest: list[str]) -> str:
    """`<plan>.<step> [--runner <name>] [--model <id>]` as the Log line's words after the stamp."""
    if not rest or not re.fullmatch(r"\d+\.\d+[a-z]?", rest[0]):
        sys.exit("dispatch needs the step as <plan>.<step>, e.g. dispatch 1.2")
    plan, _, num = rest[0].partition(".")
    meta: dict[str, str] = {}
    i = 1
    while i < len(rest):
        flag = rest[i]
        if flag not in ("--runner", "--model"):
            sys.exit(f"unknown dispatch argument {flag!r}: only --runner <name> and --model <id> are accepted")
        key = flag[2:]
        if key in meta:
            sys.exit(f"duplicate {flag} on dispatch")
        if i + 1 >= len(rest) or rest[i + 1] in ("--runner", "--model"):
            sys.exit(f"{flag} needs one token of letters, digits, ., _ and -")
        val = rest[i + 1]
        if not TOKEN.fullmatch(val):
            sys.exit(f"{flag} must be one token of letters, digits, ., _ and - (got {val!r})")
        meta[key] = val
        i += 2
    tail = ", ".join(f"{k} {meta[k]}" for k in ("runner", "model") if k in meta)
    return f"dispatched Plan {plan} step {num}" + (f"; {tail}" if tail else "")


def level_note(master: str, prog: str, step: str, at: str) -> str:
    """`level R<n>, target <t>m, actual <a>m` (and `, runner <name>, model <id>` when the step's latest dispatch carries them)
    for step `<plan>.<step>`: the risk line of the master plan (check-goal's parser) and the step's own dispatch stamp in the
    Log, up to `at`. No stamp is `actual unknown`, never a guess."""
    plan, _, num = step.partition(".")
    stamps = re.findall(
        rf"^- (\d{{4}}-\d\d-\d\d \d\d:\d\d) UTC: dispatched Plan {re.escape(plan)} step {re.escape(num)}(?:; ([^\n]+))?$",
        prog,
        re.M,
    )
    extra = ""
    if stamps and stamps[-1][1]:
        meta = dict(re.findall(rf"(?:^|, )(runner|model) ({TOKEN.pattern})(?=, |$)", stamps[-1][1]))
        tail = ", ".join(f"{k} {meta[k]}" for k in ("runner", "model") if k in meta)
        if tail:
            extra = f", {tail}"
    risk = importlib.import_module("check-goal").step_risk(master, plan, num)
    level = risk.group(1) if risk and risk.group(1) in TARGETS else None
    if not level:
        return "level unknown (no risk line)" + extra
    note = f"level {level}, target {TARGETS[level]}m, "
    if not stamps:
        return note + "actual unknown (no dispatch stamp)"
    when = lambda s: datetime.datetime.strptime(s, "%Y-%m-%d %H:%M")
    actual = int((when(at) - when(stamps[-1][0])).total_seconds() // 60)
    return note + f"actual {actual}m" + (", over target" if actual > TARGETS[level] else "") + extra


def stamp(text: str, verb: str, words: str, cfg: dict, at: str) -> str:
    if "\n" in words:
        sys.exit("the text must be one line")
    if verb == "report":
        sec = re.search(r"^## Reports\b[^\n]*\n(.*?)(?=^## |\Z)", text, re.M | re.S)
        if not sec:  # a goal begun before the section: make it right after Owner corrections
            sec = re.search(r"^## Owner corrections\b[^\n]*\n(.*?)(?=^## |\Z)", text, re.M | re.S)
            if not sec:
                sys.exit('the progress file has no "## Reports" or "## Owner corrections" section')
            end = sec.start(1) + len(sec.group(1).rstrip("\n"))
            return f"{text[:end]}\n\n## Reports\n\n- {at} UTC: {words}{text[end:]}"
        body = sec.group(1).rstrip("\n")
        end = sec.start(1) + len(body)
        sep = "\n" if body.rsplit("\n", 1)[-1].startswith("- ") else "\n\n"
        return f"{text[:end]}{sep}- {at} UTC: {words}{text[end:]}"
    if verb == "now":
        new, count = NOW.subn(lambda _: f"**Now ({at} UTC):** {words}", text, count=1)
        if not count:
            sys.exit('the progress file has no "**Now (...):**" paragraph to rewrite')
        return new
    if verb == "log":
        log = re.search(r"^## Log\b[^\n]*\n(.*?)(?=^## |\Z)", text, re.M | re.S)
        if not log:
            sys.exit('the progress file has no "## Log" section')
        end = log.start(1) + len(log.group(1).rstrip("\n"))
        text = f"{text[:end]}\n- {at} UTC: {words}{text[end:]}"
        # A log entry is a state change, so the Now line's time moves with it; its text stays.
        return re.sub(r"^(\*\*Now \()[^)\n]*(\):\*\*)", lambda m: f"{m.group(1)}{at} UTC{m.group(2)}", text, count=1, flags=re.M)
    if verb == "approve":
        if not words.strip():
            sys.exit("approve needs the owner's words")
        return after_now(text, f"Approved by {cfg['owner']} {at} UTC: {words}", r"^Approved by [^\n]*")
    if verb == "view":
        if not cfg["view"]:
            sys.exit('no "view" in .claude/loopkit.json: this repo has no live view to stamp')
        return after_now(text, f"{cfg['view']} updated: {at} UTC", rf"^{re.escape(cfg['view'])} updated: [^\n]*")
    if verb == "watch":
        return after_now(text, f"Watched: {at} UTC", r"^Watched: [^\n]*")
    sys.exit(__doc__)


def main() -> None:
    args = sys.argv[1:]
    date = args.pop(1) if len(args) > 2 and re.fullmatch(r"\d{4}-\d\d-\d\d", args[1]) else ""
    step = ""
    if "--step" in args:  # report finish <n> --step <plan>.<step> "<text>": the line gains the step's level, target and actual
        i = args.index("--step")
        step = args[i + 1] if i + 1 < len(args) else ""
        # Only after `report finish <n>`: the page gate reads `<slug> report <kind>`, so a flag before `report` must not get past it.
        if i < 4 or args[1:3] != ["report", "finish"] or not re.fullmatch(r"\d+\.\d+[a-z]?", step):
            print('usage: progress.py <slug> report finish <n> --step <plan>.<step> "<text>" (--step only after report finish <n>)', file=sys.stderr)
            sys.exit(2)
        args = args[:i] + args[i + 2:]
    if len(args) > 2 and args[1] == "report":
        args = [*args[:2], report_body(args[2:])]
    if len(args) >= 3 and args[1] == "dispatch":  # a step starts: its own Log stamp, the start of its actual time
        args = [args[0], "log", dispatch_body(args[2:])]
    verbs = {"now": 3, "log": 3, "approve": 3, "view": 2, "watch": 2, "report": 3}
    if len(args) < 2 or verbs.get(args[1]) != len(args):
        sys.exit(__doc__)
    config.to_top()
    cfg = config.load()
    path = f"{config.goal_base(cfg, args[0], date)}-progress.md"
    at = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M")
    if not os.path.isfile(path):
        sys.exit(f"no progress file at {path}: check the slug and the date (the default date is UTC)")
    with open(path) as f:
        old = f.read()
    words = args[2] if len(args) == 3 else ""
    if step:
        master = f"{config.goal_base(cfg, args[0], date)}-master.md"
        if not os.path.isfile(master):
            sys.exit(f"no master plan at {master}: --step reads the step's Risk line from it")
        with open(master) as f:
            words += "; " + level_note(f.read(), old, step, at)
    new = stamp(old, args[1], words, cfg, at)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path) or ".")
    with os.fdopen(fd, "w") as f:
        f.write(new)
    os.chmod(tmp, os.stat(path).st_mode)
    os.replace(tmp, path)
    print(f"{path}: {args[1]} at {at} UTC")
    check = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "check-goal.py"),
                            args[0], *([date] if date else [])], capture_output=True, text=True)
    fails = [line for line in check.stdout.splitlines() if line.startswith("FAIL:")]
    if check.returncode and not fails:  # it stopped before judging the goal: say why, never "ok"
        fails = ["FAIL: check-goal did not finish: " + ((check.stderr or check.stdout).strip().splitlines() or [f"exit {check.returncode}"])[-1]]
    print(*[line for line in check.stdout.splitlines() if line.startswith("next:")], *fails, f"check-goal: {len(fails)} failing; fix each before the next step, or put it under Waiting on"
          if fails else "check-goal: ok", sep="\n")
    if os.path.isfile(f"{config.goal_base(cfg, args[0], date)}-page.html"):  # a reminder to rebuild it; the stamp stands
        page = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "check-page.py"),
                               args[0], *([date] if date else [])], capture_output=True, text=True)
        if page.returncode:
            print(*(page.stdout.splitlines() or [f'page "{args[0]}" was not checked: ' + ((page.stderr.strip().splitlines() or [f"exit {page.returncode}"])[-1])]), sep="\n")
    link = re.search(r"^(?:\*\*)?Tracking:(?:\*\*)? (https://\S+)", new, re.M)
    if link:  # a stamp is a state change: the push and the page follow it
        print("then commit and push your state branch" if cfg["push_state"] else "then commit (state stays local)",
              f"rebuild the page locally with page.py {' '.join(args[0:1] + ([date] if date else []))}", sep="; ")


if __name__ == "__main__":
    main()
