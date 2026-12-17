"""Check a goal's three files before the owner runs /goal.

    python3 check-goal.py <slug> [<date>]

Fails (exit 1) on what would break or mislead the run; warns on what a person should look at.
  all files   present and non-empty; no {{...}} left; no em-dash (unless ban_em_dash is false)
  goal        at most 4,000 characters (/goal refuses more; warns over 3,800); names the master
              plan and the progress file; keeps the core rules and the repo's goal_rules; ends on
              a "Done means:" line naming gates the master plan defines
  goal+master no backticked command from the repo's bypass list (every command goes through runner)
  master      Order and "Decisions, answered"; one "## Plan N:" section per Order row, each with
              its measured facts, steps, gates, failures, coverage, rollback and human steps;
              every gate with a baseline that is a number or (unconfirmed), a source, and a window
              ("within 15 min") when the goal ends in production (its master plan's "Ends at:", else
              ends_at); every Rollback non-empty, and every rollback matching rollback_pattern when one is set
  master      "## Asks": "| A<n> | <the owner's words> | <UC ids that exist, or dropped by <owner> YYYY-MM-DD> |"
  master      "## Use cases" with "| UC<n> | who does what | ui, service or cli |" rows, each on some plan's
              "Proves UC<n>." line (a use case no step proves is a hole)
  master      "## Models" with "Orchestrator: Opus 5.5" or "Fable 5.2" (and the goal naming the same model), and
              "Model: haiku|sonnet|opus" on every numbered step of every plan (write-goal's models.md)
  progress    a "Tracking: https://... ETA: YYYY-MM-DD HH:MM <zone>" line above the first section: the tracking page, built locally with page.py
  progress    a "**Now (YYYY-MM-DD HH:MM UTC):**" line no older than the last Log entry; no stamp (Now, Log,
              Approved by, the view, and on the reports kit a Reports line) more than 5 minutes ahead of the clock (progress.py writes them);
              "Waiting on", "In flight" and "What is left"; each In flight item ends with its time left,
              and each "What is left" row has one in its last column;
              the live view (`view`) stamped no earlier than Now; while In flight lists anything, a
              "Watched:" stamp (progress.py watch, first with the first dispatch) at most 45 minutes old; Steps with a checkbox per gate; a Log;
              over 80 KB fails (warns on a goal started before kit 0.14.4): history goes to a dated summary;
              the Tracking line's ETA in the owner's local time with its zone ("ETA: 2026-12-17 14:00 EST"), never
              UTC, and, in this machine's zone, no earlier than the Now line; from the plan-ETA kit each open plan
              (an unticked "Plan N step" line, or none) has "- Plan N ETA: YYYY-MM-DD HH:MM <zone>" under What is left, held to the same
  evidence    every ticked step is "Plan N step M" and names its own evidence file,
              "(<plans_dir>/<date>-<slug>-evidence/<N>.<M>.md)", which exists, passes check-pr.py with each
              use case proven for its surface on a running stack (from kit 0.14.4, never by test-runner output
              alone), and has a "### UC<n>" for each use case its step proves;
              once every step is ticked, "<date>-<slug>-evidence/goal.md" passes check-pr.py as a deliverable
              (release notes and the user guide too) and has a "### UC<n>" for every use case in the master plan
  progress    "## Owner corrections": every correction the owner gave, each row ending with the kit change that
              encodes it (a commit, a PR or a ticket)
  kit 0.14.4  for a goal whose master plan says "Kit: 0.14.4" or later: each ticket id (ABC-123) carries its title at
              its first mention in each file; evidence files have no em-dash; a Granted or Authority clause that
              grants merging names its command in backticks; the lessons file stays under 80 KB
  kit 0.14.5  for a goal whose master plan says "Kit: 0.14.5" or later: the goal carries "ladder" and "Read, Edit and
              Write" (files change only with those tools, never by shell scripting); each plan step names
              "Lands: main", "Lands: set <name>: <reason>" or "Lands: plan PR: <reason>", and none on opus or fable
              unless its line names design, review, diagnosis or orchestration; a ticked step names
              "landed: main|set <name>|plan PR", never above its plan's landing, and a lower one only with a
              "Ruling:" line naming "Plan N step M"; its evidence file passes check-pr.py --closed (Live and Signal
              reading); with a "tracker" setting, the master plan has an "Issue: ABC-12: <title>" line ("#42" for GitHub Issues)
  kit 0.14.6  for a goal whose master plan says "Kit: 0.14.6" or later: each plan step carries "Estimate: 1h" ("1.5h",
              "2h 30m", "90m"): none fails, over 4h fails, over 1h warns; a plan whose estimates total over 16h
              (a task's two 8-hour days) fails, the master plan as a whole (the epic) has no cap; a step whose evidence file
              passes check-pr.py but is not ticked is finished and unshipped: the first line printed is "next: ship Plan N
              step M ...", two of them fail, and so does the last one left
  levels      for a goal whose master plan says the levels release's "Kit:" or later: its header names "Level: L0|L1|L2|L3"
              and "Parent: <session>." (one token of letters, digits, ".", "_" and "-"); L1 to L3 need a parent, L0
              reports to the owner and says "Parent: none (L0 reports to the owner)."
  risk        for a goal whose master plan says the risk release's "Kit:" or later: each unticked step carries
              "Risk: R0|R1|R2 because <reason>"
  step landing for a goal whose master plan says the step-landing release's "Kit:" or later: each unticked step carries
              "PR: own" (its own PR off main) or "After: Plan N step M" (a step it needs; one that exists, not itself,
              no loop; several may be listed); two open steps whose "Branch: <name>" branches share commits not on
              origin/main, neither waiting on the other through any chain of After lines, are "stacked" (commits of a
              step both wait on do not count): the upper one needs an "After:" naming the other
  repo        .superpowers/ is git-ignored when it exists; on a branch other than main, no kit file
              (CONSTITUTION.md, .claude/, the lessons file) changes unless the master plan says it touches one
Settings: .claude/loopkit.json (see the write-goal skill).
"""

import datetime
import glob
import importlib
import itertools
import os
import re
import subprocess
import sys
import time

import config

check_pr = importlib.import_module("check-pr")  # the file keeps its CLI name

EM_DASH = "\u2014"
# C8, loopkit main's rule (src/core/plan.ts, 48bc006): a step on opus or fable is a build step unless its title starts with a
# design word and the whole step before `Model:` names no second, build verb.
STEP_PREFIX = re.compile(r"^(?:(?:fresh-context|whole-\w+|final|ux|security)\s+)*", re.I)
NOT_BUILD = re.compile(r"^(?:design|review|diagnose|diagnosis|orchestrate)\b", re.I)
BUILDS = re.compile(r"^\w+\s+fixes\b|(?:[,;:.]|\band\b|\bthen\b)\s*(?:then\s+)?(?:fix(?!es)|build|implement|port)\w*\b", re.I)
BIG_MODEL = re.compile(r"\bModel:\s*(?:[a-z]+-)?(opus|fable)\b", re.I)


def plan_steps(body: str) -> list[tuple[str, str]]:
    """The steps of a plan's Steps section as main's planCheck reads them: a line starting `1.`, `1a.` or `- ` opens a step, the
    lines after it join it, and only a `#` heading or a wholly bold line (unless it has `Model:`) ends the section."""
    out: list[list[str]] = []
    inside, cur = False, None
    for i, ln in enumerate(body.split("\n"), 1):
        h = re.match(r"^#{1,6}\s+(.*?)\s*#*$", ln) or (None if re.search(r"\bModel:", ln, re.I) else re.match(r"^\*\*(.+?)\*\*\s*$", ln))
        if h:
            inside, cur = re.fullmatch(r"steps:?", h.group(1).strip(), re.I) is not None, None
        elif inside:
            s = re.match(r"^(?:(\d+[a-z]?)\.|-)\s+(.*)$", ln)
            if s:
                cur = [s.group(1) or f"on line {i}", s.group(2)]
                out.append(cur)
            elif cur:
                cur[1] += "\n" + ln
    return [(n, t) for n, t in out]


def bold_steps(body: str) -> list[tuple[str, str]]:
    """plan_steps, but the steps end at the first line starting with `**`, as the old `\\n**` split ended them."""
    out = []
    for n, t in plan_steps(body):
        head, *rest = t.split("\n**", 1)
        out.append((n, head))
        if rest:
            break
    return out


ESTIMATE = re.compile(r"\bEstimate:[ \t]*(?:(\d+(?:\.\d+)?)[ \t]*h)?(?:[ \t]*(\d+)[ \t]*m)?")
STEP_MAX, STEP_IDEAL, PLAN_MAX = 4 * 60, 60, 16 * 60  # minutes: a step at most 4h (1h or less ideally), a plan (a task) at most 16h
KEEP = 'The owner: "always keep shipping!"'


def estimate(step: str) -> int | None:
    """The minutes of a step's first `Estimate: 1h`, `1.5h`, `2h 30m` or `90m`; None when it has none."""
    e = ESTIMATE.search(step)
    return round(float(e.group(1) or 0) * 60) + int(e.group(2) or 0) if e and (e.group(1) or e.group(2)) else None


def hours(minutes: int) -> str:
    h, m = divmod(minutes, 60)
    return " ".join(p for p in (f"{h}h" if h else "", f"{m}m" if m else "") if p) or "0m"


def finished(master: str, prog: str, evidence: str, cfg: dict) -> tuple[list[str], int]:
    """The unticked steps ("Plan 1 step 2") whose evidence file exists and passes check-pr, and how many unticked steps there are."""
    steps = sections(prog).get("Steps", "")
    open_ = re.findall(r"^- \[ \] (Plan (\d+) step (\d+))\b", steps, re.M | re.I)
    ucs = check_pr.master_surfaces(master)
    done = []
    for name, n, m in open_:
        path = f"{evidence}/{n}.{m}.md"
        if evidence and os.path.isfile(path):
            with open(path) as f:
                if not check_pr.problems(f.read(), [], cfg["surfaces"], cfg["assurance"], ucs, False, step=True, live=True, ladder=True, lay=check_pr.layout(cfg)):
                    done.append(name)
    return done, len(open_)


CORE_RULES = {
    "CONSTITUTION.md": "read CONSTITUTION.md and CLAUDE.md",
    "did not write": "each review stage runs in a context that did not write the change",
    "PASS is a claim": "an implementer's PASS is rerun, not trusted",
    "nothing skipped": "each task runs the write-goal sequence in order",
    "the model its step names": "each subagent runs on the model its step names",
    "progress.py": "times in the progress file come from the clock",
    "after a compaction": "the goal and the progress file are re-read after a compaction",
    "In flight": "a dispatch or unsafe step is recorded before it runs",
    "Waiting on": "a human step is recorded, pushed and ends the run",
    "ladder": "each step lands as the smallest unit main can hold (the delivery ladder)",
    "check-pr.py": "every changeset carries its complete evidence, checked",
}
# "Proves UC1, UC2 and UC3": the ids right after "Proves", and nothing after the first other word ("supports UC4").
PROVES = r"\bProves\s+(UC\d+(?:\s*(?:,\s*(?:and\s+)?|and|&)\s*UC\d+)*)"
UNIT = r"(s|sec|mins?|minutes?|m|h|hrs?|hours?|d|days?)\b"
# An issue key, "ABC-123", that is not a standard's name or the kit's own ids.
# An issue key, "ABC-123": letters only before the dash, so K8S-1 and MD5-1 are not keys, and not a standard's name.
TICKET = re.compile(r"(?<![\w-])((?!(?:UTF|SHA|AES|RSA|ISO|RFC|TLS|SSL|CVE|HTTP|IEEE|ECMA|ES|PEP|PR|US|COVID|UC|G)-)[A-Z]{2,10}-\d+)\b(?!-)")
# ABC-123 "title", ABC-123 (title), ABC-123: title, **ABC-123** "title", [ABC-123](url) (title)
TITLED = re.compile(r"""[*\]]{0,2}\s?(?:"|\(|: |\u201c)\S""")
SLUG = re.compile(r"https?://\S*?/([A-Z]{2,10}-\d+)/[a-z]")  # a link whose slug titles it: .../ABC-123/tracking-pages
HIDDEN = re.compile(r"^```.*?^```|`[^`\n]+`|\]\([^)\s]*\)|https?://\S+", re.M | re.S)  # code, output and links are not prose
GROWS = 80_000  # bytes: past this a file is history, not state
LANDINGS = {"mai": 1, "set": 2, "pla": 3}  # the delivery ladder: main, a merge set, one plan PR (by their first three letters)
PLAN_PARTS = [
    "**Measured facts",
    "**Steps**",
    "**Gates**",
    "**Failures.**",
    "**Coverage.**",
    "**Rollback.**",
    "**Human steps.**",
]


def sections(body: str) -> dict[str, str]:
    out = {}
    for chunk in re.split(r"^## ", body, flags=re.M)[1:]:
        head, _, rest = chunk.partition("\n")
        out[head.strip()] = rest
    return out


def gate_ids(text: str) -> set[int]:
    ids = set()
    for a, b in re.findall(r"\bG(\d+)(?:\s*(?:to|-)\s*G(\d+))?", text):
        ids.update(range(int(a), int(b or a) + 1))
    return ids


def section_of(secs: dict[str, str], name: str) -> str:
    """A progress section by the start of its heading, so "## In flight (2)" is still In flight."""
    return next((body for head, body in secs.items() if head.startswith(name)), "")


def is_utc(zone: str) -> bool:
    """UTC is never the owner's zone (a cloud session's clock is UTC); GMT is, from a machine on GMT (London in winter)."""
    return bool(re.fullmatch(r"(?:UTC|Z)(?:[+-]0+(?::?00)?)?", zone, re.I)) or zone.upper() == "GMT" and "GMT" not in time.tzname


def before_now(day: str, zone: str, now: str) -> bool:
    """Whether an ETA in this machine's own zone (the owner's, comparable with the UTC Now line) is already past."""
    if zone not in time.tzname:
        return False
    return datetime.datetime.strptime(day, "%Y-%m-%d %H:%M").astimezone(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M") < now


def step_landings(plans: dict[str, str], ticked: set) -> tuple[list[str], list[str]]:
    """Each open step says "PR: own" or "After: Plan N step M"; After names another step and never loops; two open steps whose
    named branches share commits not on origin/main are stacked, and the one on top needs an After naming the other."""
    fails: list[str] = []
    warns: list[str] = []
    steps = {(re.match(r"Plan (\d+)", h).group(1), m): line.replace("**", "").replace("`", "") for h, b in plans.items() for m, line in plan_steps(b)}
    name = lambda k: f"Plan {k[0]} step {k[1]}"
    after: dict[tuple, set] = {}  # every step's After lines, a ticked step's too; only an open step is held to them
    branches: dict[tuple, str] = {}
    for k, line in steps.items():
        lists = re.findall(r"\bAfter:[ \t]*([^\n]*?)(?:\.(?=\s|$)|$)", line, re.M)  # each list runs to its period
        heads = [re.match(r"(?:Plan \d+ step \d+[a-z]?\b(?:[ \t]*,[ \t]*)?)*", text).group() for text in lists]  # the steps right after "After:", not prose after them
        named = [t for text in heads for t in re.findall(r"Plan (\d+) step (\d+[a-z]?)\b", text)]
        after[k] = {t for t in named if t in steps and t != k}
        if b := re.search(r"\bBranch:[ \t]*([^\s,;]+)", line):
            branches[k] = b.group(1).rstrip(").,;:")
        if k in ticked:
            continue
        if not lists and not re.search(r"(?<!plan )\bPR:[ \t]*own\b", line):  # its own field, not inside "Lands: plan PR: own branch"
            fails.append(f'"{name(k)}" has no landing order: add "PR: own" (its own PR off main) or "After: Plan N step M" (a step it needs).')
        fails.extend(f'"{name(k)}" has an After: that names no step: write "After: Plan N step M".' for text in heads if not text)
        for p, s in named:
            if (p, s) == k:
                fails.append(f'"{name(k)}" is After itself: name the step it needs, or "PR: own".')
            elif (p, s) not in steps:
                fails.append(f'"{name(k)}" is After Plan {p} step {s}, which the plan does not have.')

    def reach(k: tuple) -> set:  # every step k waits on, through the After lines of each
        seen, todo = set(), list(after[k])
        while todo:
            x = todo.pop()
            if x not in seen:
                seen.add(x)
                todo += after[x]
        return seen

    reached = {k: reach(k) for k in steps}
    fails.extend(f'"{name(k)}" waits on itself through its After lines: break the loop.' for k in steps if k in reached[k] and k not in ticked)
    git = lambda *a: subprocess.run(["git", *a], capture_output=True, text=True)  # argv list, no shell; refs are spelled in full, so none starts with "-"
    refs = {}  # a branch git refuses or does not have skips this check only, and says so
    for k, b in branches.items():
        if git("check-ref-format", f"refs/heads/{b}").returncode == 0:
            refs[k] = next((r for r in (f"refs/heads/{b}", f"refs/remotes/origin/{b}") if git("rev-parse", "--verify", "--quiet", r).returncode == 0), "")
        if not refs.get(k) and k not in ticked:
            warns.append(f"{name(k)}: branch {b} not checked for stacking (git has no such branch, or refuses the name).")
    refs = {k: r for k, r in refs.items() if r}
    open_refs = [k for k in refs if k not in ticked]
    if len(open_refs) < 2:
        return fails, warns
    sets: dict[tuple, set] = {}  # each branch's commits not on origin/main: one rev-list per branch, then set arithmetic only
    for k in refs:
        made = git("rev-list", f"origin/main..{refs[k]}")
        if made.returncode:
            warns.append("git cannot say whether the branches of the open steps are stacked (no origin/main?): the stacked-branch check did not run")
            return fails, warns
        sets[k] = set(made.stdout.split())
    for a, b in itertools.combinations(open_refs, 2):
        if b in reached[a] or a in reached[b]:
            continue  # one waits on the other, through any chain of After lines
        shared = sets[a] & sets[b]
        if not shared:
            continue
        common = reached[a] & reached[b]  # what both wait on may own part of the shared commits (ticked steps too)
        if any(c not in refs for c in common):
            warns.append(f'"{name(a)}" and "{name(b)}" share commits not on main and both wait on a step whose branch is not known: '
                         "this pair was not checked for stacking.")
            continue
        for c in common:
            shared -= sets[c]
        if shared:
            top, low = (b, a) if sets[a] < sets[b] else (a, b)  # the one holding the other's commits is on top
            if c := next((t for t in refs if t in ticked and shared <= sets[t]), None):  # all they share is a ticked step's branch
                fails.append(f'"{name(a)}" and "{name(b)}" both sit on {name(c)} (branch {branches[c]}) with no After: add "After: {name(c)}" to each.')
                continue
            fails.append(f'"{name(top)}" is stacked on {name(low)} (branches {branches[top]} and {branches[low]} share commits not on main) '
                         f'with no After: add "After: {name(low)}" to the upper step, or give each its own branch off main.')
    return fails, warns


def check(goal: str, master: str, prog: str, cfg: dict, evidence: str = "") -> tuple[list[str], list[str]]:
    fails: list[str] = []
    warns: list[str] = []
    owner = check_pr.owner_rules(master)  # a goal started before 0.14 finishes on its own kit's rules
    new = check_pr.owner_rules(master, check_pr.LIVE)  # and one started before 0.14.4 on those
    ladder = check_pr.owner_rules(master, check_pr.LADDER)  # and one started before 0.14.5 on those
    sizing = check_pr.owner_rules(master, check_pr.SIZING)  # and one started before 0.14.6 on those
    levels = check_pr.owner_rules(master, check_pr.LEVELS)  # and one started before the levels release on those
    reports = check_pr.owner_rules(master, check_pr.REPORTS)  # and one started before report lines on those
    close = check_pr.owner_rules(master, check_pr.CLOSE)  # and one started before the close check on those
    plan_eta = check_pr.owner_rules(master, check_pr.PLAN_ETA)  # and one started before plan ETAs on those
    lands_1a = check_pr.owner_rules(master, check_pr.LANDS_1A)  # and one started before the Lands check read 1a steps on those
    risk = check_pr.owner_rules(master, check_pr.RISK_STEPS)  # and one started before risk levels on those
    step_landing = check_pr.owner_rules(master, check_pr.STEP_LANDING)  # and one started before step landing on those
    if master and not owner:
        warns.append('the master plan has no "Kit: <version>" line, so this goal started before kit 0.14: '
                     "the Owner read and the watch are not checked")
    gate_parts = [
        ('baseline read as a number ("Baseline: 404 at 09:10") or "(unconfirmed)"',
         r"\bBaseline:[^\n]*?(\d|\(unconfirmed\))"),
        ('source ("Source: <command or dashboard>")', r"\bSources?:\s*\S"),
    ]
    # A goal may end further than the repo's default (the intent granted shipping); its master plan says where.
    ends = re.search(r"\bEnds at: (pr|production)\b", master)
    if (ends.group(1) if ends else cfg["ends_at"]) == "production":
        gate_parts.append(('window ("within 15 min", "over 24 h")', rf"\b(within|over)\s+(the\b|\d+\s*{UNIT})"))
    bypass = (
        re.compile(
            r"(?:^|[\s;&|(\"'])(" + "|".join(re.escape(c) for c in cfg["bypass"]) + r")(?=$|[\s\"'])"
        )
        if cfg["bypass"]
        else None
    )

    for name, body in (("goal", goal), ("master plan", master), ("progress file", prog)):
        left = re.findall(r"\{\{[^}]*\}\}", body)
        if left:
            fails.append(f"{name} has {len(left)} unfilled placeholder(s), e.g. {left[0]}")
        if cfg["ban_em_dash"] and EM_DASH in body:
            fails.append(f"{name} has {body.count(EM_DASH)} em-dash(es)")
        if new:  # the reader sees what the ticket is, never a bare id to look up
            seen = set(SLUG.findall(body))
            prose = HIDDEN.sub(lambda m: "]" if m.group().startswith("]") else " ", body)
            for m in TICKET.finditer(prose):
                if m.group(1) not in seen and not TITLED.match(prose, m.end()):
                    t = m.group(1)
                    fails.append(f'{name}: {t} is named without its title (at its first mention: {t} "<title>", {t}: <title> or {t} (<title>))')
                seen.add(m.group(1))

    secs = sections(master)
    plans = {h: b for h, b in secs.items() if re.match(r"Plan \d+:", h)}
    defined: dict[int, str] = {}

    if goal:
        n = len(goal)
        if n > 4000:
            fails.append(f"goal is {n} characters; /goal refuses over 4,000")
        elif n > 3800:
            warns.append(f"goal is {n} characters; keep it under 3,800 so a revision has room")
        people = {cfg["clauses"]["people_data"]: "a choice about what people see or where their data goes is asked, not ruled"}
        for needle, rule in {**CORE_RULES, **people, **cfg["goal_rules"]}.items():
            # Section names are matched as written: "in flight" also means a CI run in progress.
            exact = needle in ("In flight", "Waiting on")
            if needle == "ladder" and not ladder and "stacked prs" in goal.lower():
                continue  # a goal on a kit before 0.14.5 may carry either
            if (needle not in goal) if exact else (needle.lower() not in goal.lower()):
                fails.append(f'goal lost a rule: {rule} (no "{needle}")')
        if ladder and "Read, Edit and Write" not in goal:
            fails.append('goal lost a rule: the file-edit rule, files change only with the Read, Edit and Write tools (no "Read, Edit and Write")')
        for kind in ("master", "progress"):
            if not re.search(rf"{re.escape(cfg['plans_dir'])}/\S+-{kind}\.md", goal):
                fails.append(f"goal does not name the {kind} file")

    grant = re.search(r"\b(?:Granted|Authority)[^:\n]{0,40}:\s*(.*?)(?:\.(?=\s+[A-Z]|\s*$)|\n)", goal)
    # A clause that names merging only to withhold it ("never merge", "no merging", "merge conflicts") grants none.
    granted = grant and re.sub(r"\b(?:never|not|no)\s+(?:\w+\s+){0,2}?merg\w*|\bmerge\s+conflicts?\b", "", grant.group(1), flags=re.I)
    if new and granted and re.search(r"\bmerg", granted, re.I) and not re.match(r"none\b", granted, re.I):
        if not re.search(r"`[^`\n]*\bmerge\b[^`\n]*`", grant.group(1)):
            fails.append("a merge grant names its command (`gh pr merge --squash --admin`, a merge train's), in the owner's "
                         "terms: a run refuses a merge the goal names only by a process")

    if bypass:
        for name, body in (("goal", goal), ("master plan", master)):
            fences = re.findall(r"^```[^\n]*\n(.*?)^```", body, re.M | re.S)
            spans = re.findall(r"`([^`\n]+)`", re.sub(r"^```.*?^```", "", body, flags=re.M | re.S))
            snippets = [ln for f in fences for ln in f.splitlines()] + spans
            for cmd in sorted({m for s in snippets for m in bypass.findall(s)}):
                fails.append(f"{name} runs `{cmd}` directly; every command goes through {cfg['runner']}")

    cases: list[str] = []
    step_proves: dict[tuple[str, str], set[str]] = {}
    lands: dict[tuple[str, str], tuple[int, str]] = {}  # (plan, step) -> the landing its Lands line plans, and its name
    if master:
        for s in ("Asks", "Use cases", "Models", "Order", "Decisions, answered"):
            if s not in secs:
                fails.append(f'master plan has no "## {s}" section')
        if levels:  # the header's "Level: L3. Parent: <session>."
            head = master.split("\n## ", 1)[0]
            level = re.search(r"^Level: (L[0-3])\.", head, re.M)
            parent = config.PARENT.search(head)  # one line, so the two cannot come from two
            who = parent.group(1) if parent else ""  # not stripped: a space before the closing period fails the token rule
            if len(re.findall(r"^Level:", head, re.M)) > 1:
                fails.append("the master plan's header has two Level lines: keep one.")
            elif not level:
                fails.append('master plan names no level: add "Level: L3. Parent: <session>." to its header '
                             "(L1 reports to the owner, its parent L0; L3 to its L2, or to the L1 in a repo with no L2).")
            elif level.group(1) == "L0":
                if not re.fullmatch(r"none( \(.*\))?", who):
                    fails.append('an L0 reports to the owner: write "Parent: none (L0 reports to the owner)."')
            elif not who.strip(". ") or re.fullmatch(r"none( \(.*\))?", who):
                fails.append('master plan names no parent: add "Parent: <session>." after its level '
                             "(L1 reports to the owner, its parent L0; L3 to its L2, or to the L1 in a repo with no L2).")
            elif not config.session_name(who):  # the line's one closing period is already gone, so a token cannot end in "."
                fails.append(f'master plan\'s parent "{who}" is not one session name (letters, digits, ".", "_" and "-")')
        cases = sorted(set(re.findall(r"^\| *(UC\d+) *\|", secs.get("Use cases", ""), re.M)), key=lambda c: int(c[2:]))
        if "Use cases" in secs and not cases:
            fails.append('master plan "## Use cases" has no "| UC1 | ..." row')
        ask_lines = re.findall(r"^\|? *A\d+ *\|[^\n]*", secs.get("Asks", ""), re.M)
        if "Asks" in secs and not ask_lines:
            fails.append('master plan "## Asks" has no "| A1 | <the owner\'s words> | UC1 |" row')
        dropped = rf"^dropped by {re.escape(cfg['owner'])} \d{{4}}-\d\d-\d\d\b"
        for line in ask_lines:
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if not line.startswith("|") or not line.rstrip().endswith("|") or len(cells) < 3:
                fails.append(f"Asks row is not \"| A<n> | <the owner's words> | <UC ids, or dropped by {cfg['owner']} YYYY-MM-DD> |\": {line[:60]}")
                continue
            ask, last = cells[0], cells[-1]
            ids = re.findall(r"\bUC\d+\b", last)
            if re.match(dropped, last, re.I):
                continue
            if not ids:
                fails.append(f"{ask} maps to no use case and was not dropped by {cfg['owner']} on a date: every ask is built and proven, or dropped by name")
            fails.extend(f"{ask} names {uc}, which the Use cases table does not define" for uc in ids if uc not in cases)
        orch = re.search(r"^Orchestrator:\s*((?:Opus|Fable)\s+[\d.]+)", secs.get("Models", ""), re.M)
        if "Models" in secs and not orch:
            fails.append('master plan "## Models" names no orchestrator ("Orchestrator: Opus 5.5" or "Fable 5.2", and why)')
        elif orch and goal and orch.group(1) not in goal:
            fails.append(f"master plan's orchestrator is {orch.group(1)} but the goal does not name it; rescaffold with --orchestrator")
        for head, body in plans.items():
            block = body.split("**Steps**", 1)[1].split("\n**", 1)[0] if "**Steps**" in body else ""
            for step in ([f"{m}. {t.split(chr(10))[0]}" for m, t in bold_steps(body)] if lands_1a else re.findall(r"^\d+\.\s[^\n]*", block, re.M)):
                if not re.search(r"\bModel:\s*(haiku|sonnet|opus)\b", step, re.I):
                    fails.append(f'"{head}" step names no model ("Model: haiku, sonnet or opus"): {step[:50]}')
        for head, body in plans.items():
            n = re.match(r"Plan (\d+)", head)
            block = body.split("**Steps**", 1)[1].split("\n**", 1)[0] if "**Steps**" in body else ""
            for m, line in (bold_steps(body) if lands_1a else re.findall(r"^(\d+)\.\s(.*?)(?=^\d+\.\s|\Z)", block, re.M | re.S)):  # a step runs to the next
                claim = re.search(PROVES, line)
                if n and claim:
                    step_proves[(n.group(1), m)] = set(re.findall(r"\bUC\d+\b", claim.group(1)))
                if ladder and n:
                    land = re.search(r"\bLands: (main\b|set [\w.-]+\b|plan PR\b)(?::[ \t]*(\S))?", line)
                    if not land:
                        fails.append(f'"{head}" step {m} has no landing ("Lands: main", "Lands: set <name>: <reason>" or "Lands: plan PR: <reason>")')
                    else:
                        lands[(n.group(1), m)] = LANDINGS[land.group(1)[:3]], land.group(1)
                        if land.group(1) != "main" and not land.group(2):
                            fails.append(f'"{head}" step {m} landing has no reason: a set or a plan PR says why a PR to main cannot hold it')
        for head, body in plans.items():  # C8, read as main's planCheck reads a plan
            for m, line in plan_steps(body) if ladder and re.match(r"Plan \d+", head) else ():
                plain = line.replace("**", "").replace("`", "")
                big = BIG_MODEL.search(plain)
                title = STEP_PREFIX.sub("", re.split(r"[:.]", plain, maxsplit=1)[0].strip(), count=1)  # the step's title, its first words
                before = STEP_PREFIX.sub("", plain[:big_at.start()] if (big_at := re.search(r"\bModel:", plain, re.I)) else plain, count=1)  # the whole step before its model line
                if big and (not NOT_BUILD.match(title) or BUILDS.search(before)):
                    fails.append(f'"{head}" step {m} is on {big.group(1).lower()} and names no design, review, diagnosis or orchestration: '
                                 "a step that writes code runs on sonnet, or haiku for mechanical work")
        for head, body in plans.items() if sizing else ():  # 0.14.6: pieces of 1h or less, at most 4h; a task at most 16h
            total = 0
            for m, line in plan_steps(body):
                mins = estimate(line)
                if mins is None:
                    fails.append(f'"{head}" step {m} has no estimate: add "Estimate: 1h" (aim for 1h or less, at most 4h).')
                    continue
                total += mins
                if mins > STEP_MAX:
                    fails.append(f'"{head}" step {m} is estimated at {hours(mins)}, over the 4h maximum: split it into pieces of 1h or less where it '
                                 'splits. The owner: "if we cannot deliver something in 4h it is too big!"')
                elif mins > STEP_IDEAL:
                    warns.append(f'"{head}" step {m} is estimated at {hours(mins)}: split it if it splits. The owner: "ideal size is 1h or less!"')
            if total > PLAN_MAX:
                fails.append(f'"{head}" totals {hours(total)}, over a task\'s 2 days of build (16h): split it into more plans (tasks) before it starts. '
                             'The owner: "the item should not take more than 1-2d to build total"')
        ticked = set(re.findall(r"^- \[x\] Plan (\d+) step (\d+[a-z]?)\b", sections(prog).get("Steps", ""), re.M | re.I))
        for head, body in plans.items() if risk else ():  # each open step names its risk level and why
            for m, line in plan_steps(body):
                if (re.match(r"Plan (\d+)", head).group(1), m) in ticked:
                    continue
                got = re.search(r"\bRisk:[ \t]*(\w*)(?:[ \t]+because[ \t]+(?!\w+:)(\S))?", line.replace("**", "").replace("`", ""))
                if not got:
                    fails.append(f'"{head}" step {m} has no risk: add "Risk: R0|R1|R2 because <reason>" (write-goal, Risk levels).')
                elif got.group(1) not in ("R0", "R1", "R2"):
                    fails.append(f'"{head}" step {m} has risk level "{got.group(1)}": it is R0, R1 or R2.')
                elif not got.group(2):
                    fails.append(f'"{head}" step {m} has no reason for {got.group(1)}: "Risk: {got.group(1)} because <reason>".')
        if step_landing:  # each open step lands as its own PR off main or after a step it needs, and none is stacked unannounced
            more_fails, more_warns = step_landings(plans, ticked)
            fails += more_fails
            warns += more_warns
        if ladder and "tracker" in cfg and not re.search(r"^Issue: (?:[A-Z][A-Z0-9]{1,9}-|#)\d+\b[: \t]+\S", master, re.M):
            fails.append('master plan has no "Issue: ABC-12: <title>" line: the parent issue this goal tracks, with its title')
        claims = re.findall(PROVES, "\n".join(plans.values()))
        proven = set(re.findall(r"\bUC\d+\b", "\n".join(claims)))
        for uc in cases:
            if uc not in proven:
                fails.append(f'{uc} is proven by no plan step ("Proves {uc}."): a use case no step proves is a hole')
        rows = re.findall(r"^\| *\d+ *\|", secs.get("Order", ""), re.M)
        if len(rows) != len(plans):
            fails.append(
                f'master plan Order has {len(rows)} row(s) but {len(plans)} "## Plan N:" section(s)'
            )
        for row in re.findall(r"^\|(.*)\|\s*$", secs.get("Decisions, answered", ""), re.M)[2:]:
            cells = [c.strip() for c in row.split("|")]
            if len(cells) < 2 or not cells[1]:
                fails.append(f"decision has no answer: {cells[0]}")
        roots = "|".join({"docs", re.escape(cfg["plans_dir"].split("/")[0])})
        for path in sorted(set(re.findall(rf"`((?:{roots})/[^`<>*]+\.md)`", master))):
            if not os.path.exists(path):
                fails.append(f"master plan names a file that does not exist: {path}")
        for head, body in plans.items():
            for part in PLAN_PARTS:
                if part not in body:
                    fails.append(f'"{head}" has no {part} paragraph')
            gates = body.split("**Gates**", 1)[-1].split("\n**", 1)[0] if "**Gates**" in body else ""
            items = re.split(r"\n(?=- \*\*G\d)", gates)[1:]
            if "**Gates**" in body and not items:
                fails.append(f'"{head}" has no gate ("- **G1 name.** ...")')
            for item in items:
                gid = int(re.match(r"- \*\*G(\d+)", item).group(1))
                if gid in defined:
                    fails.append(f"G{gid} is defined twice ({defined[gid]} and {head})")
                defined[gid] = head
                for what, pattern in gate_parts:
                    if not re.search(pattern, item, re.I):
                        fails.append(f"G{gid} has no {what}")
            rollback = (
                body.split("**Rollback.**", 1)[-1].split("\n**", 1)[0].strip()
                if "**Rollback.**" in body
                else None
            )
            if rollback == "":
                fails.append(f'"{head}" Rollback is empty')
            elif rollback and cfg["rollback_pattern"] and not re.search(cfg["rollback_pattern"], rollback):
                fails.append(f'"{head}" Rollback does not match /{cfg["rollback_pattern"]}/')
        unconfirmed = len(re.findall(r"(?<!`)\(unconfirmed\)", master))
        if unconfirmed:
            warns.append(f"master plan marks {unconfirmed} fact(s) (unconfirmed); each needs a step that reads it")

    if goal:
        done = re.search(r"^Done means:(.*)$", goal, re.M)
        if not done or not gate_ids(done.group(1)):
            fails.append('goal does not end on a measurement: no "Done means:" line naming gates (G1 ...)')
        elif master:
            named = gate_ids(done.group(1))
            for g in sorted(named - defined.keys()):
                fails.append(f"goal's Done means names G{g}, which the master plan does not define")
            for g in sorted(defined.keys() - named):
                warns.append(f"G{g} is in the master plan but not in the goal's Done means")

    if prog:
        psecs = sections(prog)
        tracking = re.search(r"^(?:\*\*)?Tracking:(?:\*\*)? https://\S+(.*)$", prog.split("\n## ", 1)[0], re.M)
        stamp = r"\bETA:[ \t]+(\d{4}-\d\d-\d\d \d\d:\d\d) ([A-Za-z+-][\w+:-]{0,9})(?![\w+:-])"  # anywhere on the line, a word before, text after
        eta = tracking and re.search(stamp, tracking.group(1))
        under = next((c.split("\n", 1)[0] for c in re.split(r"^## ", prog, flags=re.M)[1:]
                      if re.search(r"^(?:\*\*)?Tracking:(?:\*\*)? https://", c, re.M)), None) if not tracking else None
        if under:  # a Tracking line below the first section: name the section
            fails.append(f"the Tracking line is under ## {under}: move it above the first section")
        elif not tracking:
            fails.append('progress file has no tracking page: a "Tracking: https://... ETA: YYYY-MM-DD HH:MM <zone>" line above '
                         "its first section, the tracking page, built locally with page.py "
                         "(write-goal, The tracking page)")
        elif not eta:
            fails.append('the Tracking line has no ETA: end it "ETA: YYYY-MM-DD HH:MM <zone>", the run\'s finish from measured '
                         "durations in the owner's local time and zone (date +%Z), restated whenever it changes")
        # UTC is never the owner's zone (a cloud session's clock is UTC); GMT is, from a machine on GMT (London in winter).
        elif is_utc(eta.group(2)):
            fails.append(f"the ETA is in UTC ({eta.group(1)} {eta.group(2)}): the owner reads it in their local time, "
                         "labelled with its zone as date +%Z prints it on their machine")
        if tracking and plan_eta and len(re.findall(stamp, tracking.group(1))) > 1:
            fails.append(f"the Tracking line has {len(re.findall(stamp, tracking.group(1)))} ETAs: keep one.")
        # Each open plan has its own ETA line under What is left: a plan is open while a step of it is unticked or it has none.
        plan_etas: dict[str, tuple[str, str]] = {}
        if plan_eta:
            steps = re.findall(r"^- \[( |x)\] Plan (\d+) step\b", section_of(psecs, "Steps"), re.M | re.I)
            left = section_of(psecs, "What is left")
            for n in (re.match(r"Plan (\d+):", h).group(1) for h in plans):
                if all(m.lower() == "x" for m, p in steps if p == n) and any(p == n for _, p in steps):
                    continue  # finished: needs no ETA (one is allowed)
                found = re.search(rf"^- Plan {n} ETA:[ \t]+(\d{{4}}-\d\d-\d\d \d\d:\d\d) ([A-Za-z+-][\w+:-]{{0,9}})(?![\w+:-])", left, re.M)
                k = sum(len(re.findall(stamp, line)) for line in re.findall(rf"^- Plan {n} ETA:.*$", left, re.M))  # valid stamps, as on the Tracking line
                if k > 1:
                    fails.append(f"Plan {n} has {k} ETA lines under ## What is left: keep one.")
                if found:
                    plan_etas[n] = found.groups()
                if not found and not re.search(rf"^- Plan {n} ETA:.*\{{\{{FILL", left, re.M):  # an unfilled blank fails on its own
                    fails.append(f'Plan {n} is open and has no ETA: add "- Plan {n} ETA: YYYY-MM-DD HH:MM <zone>" under ## What is left, '
                                 "from measured durations, in the owner's local time")
                elif found and is_utc(found.group(2)):
                    fails.append(f"Plan {n}'s ETA is in UTC ({found.group(1)} {found.group(2)}): the owner reads it in their local time, "
                                 "labelled with its zone as date +%Z prints it on their machine")
        stamp_at = r"(\d{4}-\d\d-\d\d \d\d:\d\d)(?::\d\d)? UTC"
        now_at = re.search(rf"^\*\*Now \({stamp_at}\):\*\*", prog, re.M)
        logged = re.findall(rf"^- {stamp_at}", section_of(psecs, "Log"), re.M)
        approved = re.search(rf"^Approved by .+? {stamp_at}: \S", prog, re.M)
        view_at = re.search(rf"^{re.escape(cfg['view'])} updated: {stamp_at}", prog, re.M) if cfg["view"] else None
        watched = re.search(rf"^Watched: {stamp_at}", prog, re.M)
        # Stamped times come from the clock (progress.py), never reckoned: one ahead of now was made up.
        # Other dates in the file (a freeze that lifts next week) are plans, not stamps, and are not checked.
        clock = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M")
        late = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(minutes=5)).strftime("%Y-%m-%d %H:%M")
        reported = re.findall(rf"^- {stamp_at}", section_of(psecs, "Reports"), re.M) if reports else []
        stamps = [m.group(1) for m in (now_at, approved, view_at, watched) if m] + logged + reported
        fails.extend(f"progress file has a stamp ahead of the clock: {t} UTC (now {clock} UTC); stamp with progress.py"
                     for t in sorted(set(stamps)) if t > late)
        if not now_at:
            fails.append('progress file has no "**Now (YYYY-MM-DD HH:MM UTC):**" line (progress.py now "<text>" writes it)')
        else:
            if eta and before_now(eta.group(1), eta.group(2), now_at.group(1)):
                fails.append(f"the ETA ({eta.group(1)} {eta.group(2)}) is before the Now line ({now_at.group(1)} UTC): "
                             "restate it from measured durations, on the line and the page")
            for n, (day, zone) in plan_etas.items():
                if before_now(day, zone, now_at.group(1)):
                    fails.append(f"Plan {n}'s ETA ({day} {zone}) is before the Now line ({now_at.group(1)} UTC): "
                                 "restate it from measured durations, on the line and the page")
            if logged and max(logged) > now_at.group(1):
                fails.append(f"the Now line ({now_at.group(1)} UTC) is older than the last Log entry ({max(logged)} UTC): rewrite it at every state change")
            if cfg["view"] and (not view_at or view_at.group(1) < now_at.group(1)):
                fails.append(f'the {cfg["view"]} lags the progress file: no "{cfg["view"]} updated: <time>" at or after the Now line '
                             f'(update it, then progress.py view)')
        time_left = rf"\d+\s*{UNIT}(?:\s*\d+\s*{UNIT})?"
        flying = re.findall(r"^- (?!(?:nothing|none)\b)([^\n]+)", section_of(psecs, "In flight"), re.M | re.I)
        if owner and flying and not watched:  # the first dispatch starts the watch's clock
            fails.append("the watch has not started while work is in flight: stamp progress.py watch with the first "
                         "dispatch, then run a fresh pass at least every 30 min (write-goal/owner-reader.md)")
        elif owner and flying:
            utc = lambda t: datetime.datetime.strptime(t, "%Y-%m-%d %H:%M").replace(tzinfo=datetime.timezone.utc)
            age = int((datetime.datetime.now(datetime.timezone.utc) - utc(watched.group(1))).total_seconds() // 60)
            if age > 45:
                fails.append(f"the watch is {age} min old while work is in flight: a fresh pass runs at least every 30 min "
                             "(dispatch a watch pass, then progress.py watch)")
        for item in flying:
            if not re.search(rf"{time_left}[\s.)]*$", item, re.I):
                fails.append(f'In flight item does not end with its time left ("1h 20m", "35m"): {item[:60]}')
        left = re.sub(r"^```.*?^```", "", section_of(psecs, "What is left"), flags=re.M | re.S)
        tables = re.findall(r"(?:^\|[^\n]*\|[ \t]*\n?)+", left, re.M)
        rows = [r for t in tables for r in t.splitlines()[1:] if not re.fullmatch(r"[|:\- \t]+", r)]
        for row in rows:  # each table's first row is its header
            last = row.strip().strip("|").split("|")[-1]
            if not re.search(time_left, last, re.I):
                fails.append(f'"What is left" row has no time left in its last column: {row.strip()[:60]}')
        for row in re.findall(r"^\|(?! *(?:When|:?-+:?) *\|)[^\n]*\|[ \t]*$", section_of(psecs, "Owner corrections"), re.M):
            last = row.strip().strip("|").split("|")[-1]
            if not re.search(r"\b[0-9a-f]{7,40}\b|#\d+|https://\S+/pull/\d+|\b(?!(?:UTF|SHA|ISO|RFC|TLS|CVE)-)[A-Z][A-Z0-9]+-\d+\b", last):
                fails.append(f"owner correction with no kit change: {row.strip()[:60]} (its commit, PR or ticket, {cfg['clauses']['owner_correction']})")
        for s in ("Waiting on", "In flight", "What is left", "Owner corrections"):
            if not any(h.startswith(s) for h in psecs):
                fails.append(f'progress file has no "## {s}" section')
        steps = psecs.get("Steps", "")
        if not re.search(r"^- \[[ xX]\] ", steps, re.M):
            fails.append('progress file has no "## Steps" checklist')
        for g in sorted(defined):
            if not re.search(rf"^- \[[ xX]\] G{g}\b", steps, re.M):
                fails.append(f"progress file Steps has no checkbox for G{g}")
        if evidence:
            ucs = check_pr.master_surfaces(master)
            lay = check_pr.layout(cfg)  # the repo's PR-body shape (pr_body): evidence files are read in it

            def proven(path: str, deliverable: bool = False) -> str:
                """The evidence file's text, after recording each way it falls short."""
                if not os.path.isfile(path):
                    return ""
                with open(path) as f:
                    body = f.read()
                if new and cfg["ban_em_dash"] and EM_DASH in body:
                    fails.append(f"{path} has {body.count(EM_DASH)} em-dash(es)")
                fails.extend(f"{path}: {p}" for p in check_pr.problems(body, [], cfg["surfaces"], cfg["assurance"], ucs, deliverable,
                                                                                    step=owner and not deliverable,
                                                                                    live=check_pr.owner_rules(master, check_pr.LIVE),
                                                                                    ladder=ladder, lay=lay))
                return body

            ticked = re.findall(r"^- \[[xX]\] ([^\n]*)", steps, re.M)
            reported = section_of(psecs, "Reports")
            if close:  # a live or signal line with "none:" and no reason fails like progress.py's --none refusal
                fails.extend(f'{k} merged: #{n} has "none" with no reason: say why.'
                             for k, n in re.findall(r"^- [\d: -]+ UTC: (live|signal) merged: #(\d+) none:[ \t]*$", reported, re.M))
            for line in ticked:
                if re.match(r"(G\d+|Baselines)\b", line):
                    continue
                step = re.match(r"Plan (\d+) step (\d+)\b", line, re.I)
                if not step:
                    fails.append(f'ticked step is not "Plan N step M", so its evidence cannot be checked: {line[:60]}')
                    continue
                if close:  # the step names its merge, and the merge has its live and signal lines
                    at = f"Plan {step.group(1)} step {step.group(2)}"
                    text = line.replace(f"({evidence}/{step.group(1)}.{step.group(2)}.md)", "")  # the evidence path is not a reason
                    segs = re.split(r"\bmerged:", text)[1:]  # each "merged:" runs to the next one or the line end
                    nones = [s.strip()[5:].strip() for s in segs if s.strip().startswith("none:")]
                    nums = {int(n) for s in segs for n in re.findall(r"#(\d+)", re.match(r"\s*(?:#\d+(?:\s*(?:,|&|and)?\s*)?)*", s).group())}
                    if any(not r for r in nones):
                        fails.append(f'{at} has "merged: none" with no reason: say why nothing merged.')
                    if not nones and not nums:
                        fails.append(f'{at} names no merge: add "merged: #<n>" (or "merged: none: <reason>") to its line.')
                    have = {(k, int(n)) for k, n in re.findall(r"^- [\d: -]+ UTC: (live|signal) merged: #(\d+)(?::| none:)", reported, re.M)}
                    for n in sorted(nums):
                        for kind, ask in (("live", f'run progress.py report live {n} "<where it runs>", or report live {n} --none "<why it is never live>"'),
                                          ("signal", f'run progress.py report signal {n} "<the reading>", or report signal {n} --none "<why it has no signal>"')):
                            if (kind, n) not in have:
                                fails.append(f"{at} (merge #{n}) has no {kind} report: {ask}.")
                path = f"{evidence}/{step.group(1)}.{step.group(2)}.md"
                if f"({path})" not in line:
                    fails.append(f"ticked step does not name its evidence file ({path}): {line[:60]}")
                elif not os.path.isfile(path):
                    fails.append(f"ticked step's evidence file does not exist: {path}")
                else:
                    body = proven(path)
                    if ladder:  # a step closes on its deployed sha and its signal's reading
                        shut, notes = check_pr.closed(body)
                        fails.extend(f"{path}: {p}" for p in shut)
                        warns.extend(f"{path}: {p}" for p in notes)
                        landed = re.search(r"\blanded: (main\b|set [\w.-]+\b|plan PR\b)", line)
                        plan = lands.get((step.group(1), step.group(2)))
                        at = f"Plan {step.group(1)} step {step.group(2)}"
                        if not landed:
                            fails.append(f'ticked step names no landing ("landed: main", "landed: set <name>" or "landed: plan PR"): {line[:60]}')
                        elif plan and LANDINGS[landed.group(1)[:3]] < plan[0]:
                            fails.append(f"{at} landed on {landed.group(1)}, up the ladder from its plan ({plan[1]}): a step only moves down it, to a bigger unit")
                        elif plan and LANDINGS[landed.group(1)[:3]] > plan[0] and not re.search(rf"Ruling:.*\b{at}\b", prog):
                            fails.append(f"{at} landed on {landed.group(1)} but the plan says {plan[1]}: the landing differs from the plan, "
                                         f'so a "Ruling: {at} ..." line is needed')
                    shown = check_pr.use_cases(check_pr.parts(body, lay)[1])
                    fails.extend(f"{path} has no \"### {uc}\": Plan {step.group(1)} step {step.group(2)} proves it, "
                                 f"so \"Supports {uc}\" does not stand in for its proof"
                                 for uc in sorted(step_proves.get((step.group(1), step.group(2)), ())) if uc not in shown)
            if sizing:  # a piece ships as its evidence comes in: two finished and waiting, or the last one, is batching
                ready, left = finished(master, prog, evidence, cfg)
                if len(ready) > 1 or (ready and len(ready) == left):
                    names = ready[0] if len(ready) == 1 else ", ".join(ready[:-1]) + f" and {ready[-1]}"
                    fails.append(f"{names} {'is' if len(ready) == 1 else 'are'} finished but not shipped: ship each as its evidence is in, never batched. {KEEP}")
            if ticked and not re.search(r"^- \[ \] ", steps, re.M):
                # Every piece is proven; now the whole: every use case gathered on the final code, in one file.
                whole = f"{evidence}/goal.md"
                if not os.path.isfile(whole):
                    fails.append(f"every step is ticked but the whole has no evidence: {whole} (every use case, on the final code)")
                else:
                    shown = check_pr.use_cases(check_pr.parts(proven(whole, deliverable=True), lay)[1])
                    fails.extend(f"{whole} does not prove {uc}" for uc in cases if uc not in shown)
        if not re.search(r"^- \S", psecs.get("Log", ""), re.M):
            fails.append('progress file has no "## Log" line')
        size = len(prog.encode())
        if size > GROWS:
            (fails if new else warns).append(
                f"progress file is {size // 1000} KB: it keeps current state; move the Log's history to a dated summary "
                f"beside it (<date>-<slug>-log-<YYYY-MM-DD>.md), so a resume reads what is true now")

    return fails, warns


_FACTS: dict = {}


def git_fact(name: str):
    """One git fact ("top", "branch" or "ignored") about the repo the cwd is in, read on first ask and kept per resolved
    cwd, never across repos. A run is one check per process, so it reads each once and only when it gets that far;
    a caller that keeps one process across repo changes calls reset_git_facts() between."""
    facts = _FACTS.setdefault(os.path.realpath(os.getcwd()), {})
    if name not in facts:
        git = lambda *a: subprocess.run(["git", *a], capture_output=True, text=True)
        facts[name] = (git("rev-parse", "--show-toplevel").stdout.strip() or "." if name == "top"
                       else git("branch", "--show-current").stdout.strip() if name == "branch"
                       else git("check-ignore", "-q", ".superpowers").returncode == 0)
    return facts[name]


def reset_git_facts() -> None:
    _FACTS.clear()


def main() -> None:
    args = sys.argv[1:]
    if len(args) not in (1, 2):
        sys.exit(__doc__)
    os.chdir(git_fact("top"))
    cfg = config.load()
    base = config.goal_base(cfg, args[0], args[1] if len(args) > 1 else "")

    texts, missing = [], []
    for kind in ("goal", "master", "progress"):
        path = f"{base}-{kind}.md"
        if os.path.exists(path) and os.path.getsize(path):
            with open(path) as f:
                texts.append(f.read())
        else:
            missing.append(f"missing or empty: {path}")
            texts.append("")
    fails, warns = check(*texts, cfg, f"{base}-evidence")
    branch = git_fact("branch")
    if not branch:
        warns.append("HEAD is detached: the kit-on-a-feature-branch check did not run")
    elif branch not in ("main", "master"):
        diff = subprocess.run(["git", "diff", "--name-only", "origin/main...HEAD", "--", "CONSTITUTION.md", ".claude", cfg["lessons"]],
                              capture_output=True, text=True)
        # A kit file the master plan names is part of the goal's own work; any other is a fix that belongs off main.
        kit = [f for f in diff.stdout.split() if f"`{f}`" not in texts[1]]  # named as a path, not merely mentioned
        if diff.returncode:
            warns.append("no origin/main to compare with: the kit-on-a-feature-branch check did not run")
        elif kit:
            fails.append(f"kit files changed on {branch} ({kit[0]}{' and more' if len(kit) > 1 else ''}): a kit fix ships as its "
                         "own PR off main, so the next run and the other repos get it (rollout.md)")
    if os.path.isfile(cfg["lessons"]) and os.path.getsize(cfg["lessons"]) > GROWS:
        kb = os.path.getsize(cfg["lessons"]) // 1000
        (fails if check_pr.owner_rules(texts[1], check_pr.LIVE) else warns).append(
            f"{cfg['lessons']} is {kb} KB: it keeps the lessons that hold now; move the rest to a dated summary beside it")
    if os.path.isdir(".superpowers") and not git_fact("ignored"):
        fails.append(".superpowers/ is not git-ignored: subagent ledgers will be committed (add it to .gitignore)")
    fails = missing + fails

    if check_pr.owner_rules(texts[1], check_pr.SIZING):  # a finished piece waits to ship: that comes before everything else
        ready = finished(texts[1], texts[2], f"{base}-evidence", cfg)[0]
        if ready:
            print(f"next: ship {ready[0]}: its evidence is in; merge it, read it live and tick it (landed:, Live:) before any new piece. {KEEP}")
    for w in warns:
        print("warn:", w)
    for f in fails:
        print("FAIL:", f)
    print("ok" if not fails else f"{len(fails)} failing")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
