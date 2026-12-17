"""Check that a changeset (a PR, or a goal step's evidence file) carries its complete evidence.

    python3 check-pr.py <PR number or URL | evidence file> [--master <master plan>] [--ready] [--closed] [--base <ref>]

A PR body (not a step's evidence file) carries "Risk: R0|R1|R2 because <reason>". R0 or R1 is refused when a changed
file matches a `risk_r2` glob, or a line of a changed hunk (git diff -W: the @@ header, context and changed lines, so the
whole enclosing function) matches a `risk_r2_diff` regex; R0 also above 50 changed lines. R0 needs no mutation result and
one Review line; R1 may write "mutation: not-applicable, <why>"; R2's Review names opus or fable. The diff is HEAD against
--base (origin/main) for a body file, or the PR's head against its base, fetched; unreadable, it fails.

--ready, on a PR, before it is marked ready or put to anyone for review: it also fails while the PR conflicts with
its base, or a reviewer's latest review requests changes (an open finding at its head).

--closed, on a step that is done (merged and live): it also fails without a "Live: <sha>" line (7 to 40 hex: the sha
deployed, the merge commit on main for a kit) and a "Signal reading: <reading>" line whose text holds a number, or is
"not-applicable: <why>" (each reason is printed as a note, so a reviewer sees it).

Fails (exit 1) unless the body has these four sections, and a deliverable two more (below):
  ## Assurance  each check in the repo's `assurance` list (tests, coverage, mutation, lint, typecheck, violations,
                security), naming the commit it ran on (on a PR, its head, or an earlier commit when every
                file changed since matches not_code or is under plans_dir); mutation as "N of M killed" in
                its fenced output, with a "Survivor: <mutant>, <why it stands>" line per mutant that lived,
                or "mutation: not-applicable, <why>",
                named in a heading, a bullet or a fenced block, with the output it printed in a fenced block
  ## Evidence   a "### UC<n> <who does what, and what they end up with>" per use case it proves, each with
                its proof for the use case's surface (a step that only enables one, such as a fake or a
                client, writes "### Supports UC<n> <how>" with its tests' output instead):
                  ui       the flow in screenshots, two or more (https URLs, not inside code): where the person
                           lands, each step, and what they end up with
                  service  a fenced block holding the curl request and the response it got
                  cli      a fenced block holding the run, "$ <command>" and its output
                  unknown  a fenced block or a screenshot
                each on a running stack: a test run ("$ pytest", "$ make test", "12 passed", "Ran 4 tests") is
                Assurance, never a use case's proof, so a use case shown only by test-runner output fails
                (on a step of a goal whose master plan says "Kit:" earlier than 0.14.4, it is not checked)
                a command line chaining a runner with a live program (`make test && curl ...`) is a live run (cd,
                export, source, ".", VAR=value, tee, tail, head, grep, cat, sort, wc, sed, true and echo are plumbing,
                not programs, unless they hold $( ), <( ) or backticks); a block with
                no "$ " line that starts with a runner is a test run; a link or bare https URL
                ending in .png, .jpg, .jpeg, .gif or .webp is a screenshot
                A use case's surface comes from the master plan's Use cases table (--master, or check-goal);
                a PR's changed files matching the repo's `surfaces` also require that kind of proof somewhere.
  ## Signal     a "Success: ..." line and a "Failure: ..." line, each with a threshold (a number) and a window to
                read it over ("for 1 h", "within 15 minutes of the deploy"), or, with neither, "not-applicable" and why
  ## Review     a line each for simplify, a self-review (by a context that did not write it, naming its model), a security
                review and the constitution cross-check, each with its result; on a step's evidence file, the Owner read
                (a fresh context asked what the owner would object to, naming its model); a UI changeset also a "UX review:" line: each
                use case walked as a first-time person from where they land, never a deep link (can they find
                it, read it, tell what happened, recover from an error; does it match the screens around it)
A deliverable (a PR, a body file, or a goal's evidence/goal.md; not a step's file inside a *-evidence/ directory) also:
  ## Release notes  a paragraph in its users' words: what changed, for whom, what they now see or do (twelve
                    words or more, no PR or issue numbers), or "No user-visible change." alone
  ## User guide     the guide that walks its users through it, by repo path or https URL (not an image, a PR or
                    an issue); on a PR, a guide named only by repo path is among its changed files;
                    "not-applicable, <why>" only beside "No user-visible change."
Section headings match in any case, with or without a trailing colon.
Anything shaped like a credential fails, reported by line number only: AWS and Google keys, GitHub, GitLab,
Anthropic, OpenAI, Stripe, npm and Slack tokens, private keys, JWTs, signed URLs, credentials in a URL or a
curl -u, bearer and basic headers, and password=, token= or api_key= values that mix letters and digits: evidence is posted where others read it.
An image that is not an https URL fails: a local or relative path renders for nobody. "## " and "### " lines
inside fenced blocks are output, not sections, and HTML comments outside them are not read (GitHub does not
render them), except by the credential scan; an unclosed one fails. A PR reads its body and changed files with `gh`.
Settings: .claude/loopkit.json (see the write-goal skill).
"""

import fnmatch
import json
import os
import re
import subprocess
import sys

import config

FENCE = re.compile(r"^```.*?^```[^\n]*$", re.M | re.S)
IMAGE = re.compile(r"!\[[^\]\n]{0,512}\]\(\s*([^)\s]+)|<img[^>]{0,1024}\ssrc=[\"']([^\"']+)", re.I)  # bounded: linear scan
PICTURE_URL = re.compile(r"[^\s<>()\[\]\"'`]*?\.(?:png|jpe?g|gif|webp)(?=$|[?#\s)<>\]\"',;:!]|\.(?:\s|$))", re.I)  # matched at one start per https://, so linear
HTTPS = re.compile(r"https://", re.I)
SPAN = re.compile(r"`[^`\n]+`")
# A test run is Assurance, never a use case's proof: a runner's command, or, with no command, what runners print.
TEST_COMMAND = re.compile(
    r"\b(?:pytest|py\.test|jest|vitest|mocha|jasmine|karma|ava|rspec|phpunit|unittest|nose2?|tox|nox|ctest)\b"
    r"|\b(?:playwright|cypress|go|cargo|bun|deno|dotnet|mvn|gradle|gradlew|swift|mix|npm|yarn|pnpm|make|just|rake|bundle exec rake)"
    r"\s+(?:run\s+)?(?:tests?(?::(?!live\b)[\w:-]+)?|test-(?:unit|e2e|integration|ci))(?=\s|$)|\btest_\w+\.py\b|\.(?:test|spec)\.[cm]?[jt]sx?\b", re.I)
TEST_OUTPUT = re.compile(
    r"^[ \t=]*\d+ (?:passed|passing|pass)\b|^Ran \d+ tests?\b|^test result: |^(?:PASS|FAIL)\s+\S|^Tests?:?\s+\d+ passed"
    r"|^ok\s+\S+\s+[\d.]+m?s\b", re.M | re.I)
_N = r"(?<![\d,])(\d{1,7}(?:,\d{3}){0,3})"  # bounded: the scan stays linear on long digit runs
KILLED = re.compile(rf"{_N}\s*(?:/|of|out\s+of)\s*(?:the\s+)?{_N}\s+(?:mutants?\s+)?(?:were\s+)?killed\b"
                    rf"|\bkilled\s+{_N}\s*(?:/|of|out\s+of)\s*{_N}\b", re.I)
# "Survivor: <mutant>, <why it stands>", one line per mutant that lived; "none" or a bare name is no reason
SURVIVOR = re.compile(r"^[^\w\n]*(?:\d+[.)]\s*)?survivors?\b[^\w\n]*(?!(?:none|n/?a|0)\b)\w[^\n]*?[,;:]\s*\w", re.M | re.I)
QUIET = re.compile(r"[\W_]*no user[- ]visible changes?[\W_]*", re.I)  # the whole section, nothing beside it
GUIDE = re.compile(r"https://\S+|(?<![\w./-])[\w./-]{0,255}\w\.(?:md|mdx|rst|adoc|txt|html?|pdf)\b", re.I)  # bounded: linear
PICTURE = re.compile(r"!\[[^\][\n]{0,512}\]\([^)\n]{0,2048}\)")  # an image is not a guide
REVIEW = {"simplify": r"simplif\w*", "a self-review": r"self-review\w*", "a security review": r"security review\w*",
          "the constitution cross-check": r"constitution\w*"}
# Shapes of credentials that evidence (a curl exchange, a CLI run, a screenshot's caption) must never carry.
# A value that is wholly a placeholder, or names itself one, is not a credential.
_PLACEHOLDER = (r"(?!(?:x+|X+|\*+|\.+|<[^>\s]{0,64}>|\[?redacted\]?|\$\{?\w+\}?)(?![\w.~+/=-]))"
                r"(?![\w-]{0,64}(?i:example|dummy|fake|sample|your_|placeholder|changeme))")
# A keyword's value counts only when it mixes letters and digits, as real secrets do ("hunter2..."), so test names,
# resource names ("app-db-credentials-prod") and calls ("make_test_token()") pass.
_MIXED = r"(?=[^\s\"'<>]{0,256}\d)(?=[^\s\"'<>]{0,256}[A-Za-z])"  # bounded: the scan stays linear on large bodies
SECRET = re.compile(
    r"AKIA(?![0-9A-Z]{0,9}EXAMPLE)[0-9A-Z]{16}|ASIA[0-9A-Z]{16}"
    r"|(?i:aws.{0,20}?secret.{0,20}?[=:\"'\s])\s*[\"']?[A-Za-z0-9/+]{40}\b"
    r"|AIza[0-9A-Za-z_-]{35}"
    r"|gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,}|glpat-[A-Za-z0-9_-]{20,}"
    r"|sk-ant-[A-Za-z0-9_-]{20,}|sk-(?:proj|svcacct|admin)-[A-Za-z0-9_-]{20,}|sk-[A-Za-z0-9]{32,}"
    r"|[sr]k_live_[0-9A-Za-z]{20,}|npm_[A-Za-z0-9]{36}"
    r"|xox[abprs]-[A-Za-z0-9-]{10,}|xapp-[0-9A-Za-z-]{10,}|hooks\.slack\.com/services/T\w+/B\w+/\w+"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY(?: BLOCK)?-----"
    r"|(?<![A-Za-z0-9_-])eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"
    r"|\b[a-z][a-z0-9+.-]{0,31}://[^\s:/@]{0,128}:(?!\$|\*+@|<)[^\s@/<*]{3,128}@"
    r"|(?i:x-goog-signature|x-amz-signature|[?&]sig)=[A-Za-z0-9%/+=]{16,}"
    r"|(?i:authorization:\s*bearer\s+)" + _PLACEHOLDER + r"[A-Za-z0-9._~+/=-]{20,}"
    r"|(?i:authorization:\s*basic\s+)" + _PLACEHOLDER + r"[A-Za-z0-9+/=]{12,}"
    r"|(?i:(?:^|\s)(?:-u|--user)\s+)[^\s:'\"]+:" + _PLACEHOLDER + r"[^\s'\"]{6,}"
    r"|(?i:(?<![A-Za-z0-9])(?:password|passwd|pwd|secret|client[_-]?secret|api[_-]?key|access[_-]?key|token)\b[\"']?\s*[=:]\s*[\"']?)"
    + _PLACEHOLDER + _MIXED + r"[^\s\"'<>,;()]{8,}(?![\w(])"
)
_UNIT = r"(?:s|sec|seconds?|mins?|minutes?|m|h|hrs?|hours?|d|days?|weeks?)"
_COUNT = r"(?:\d+|one|two|three|four|five|six|ten|fifteen|twenty|thirty|an?)"
_FILLER = r"(?:(?:the|a|an|first|next|any|last|consecutive)\s+){0,2}"
# A window to read a signal over, told apart from a threshold ("p99 over 2 s" has none):
WINDOW = "|".join((
    rf"\b(?:for|within|during)\s+{_FILLER}{_COUNT}[\s-]*(?:consecutive\s+)?{_UNIT}\b",  # for 1 h, within 15 minutes, for five minutes
    rf"\b(?:over|in|for|during)\s+(?:the|a|an|any)\s+(?:(?:first|next|last|following|consecutive)\s+(?:{_COUNT}[\s-]*)?{_UNIT}"
    rf"|(?:{_COUNT}[\s-]*{_UNIT}[\s-]+)?(?:rolling\s+)?window|{_UNIT})\b",  # over the next 24 hours, in any 5-minute window, over the first hour
    rf"\b{_COUNT}[\s-]*{_UNIT}\s+(?:rolling\s+)?window\b",  # a 1h window, a 1-hour rolling window
    rf"/\s*{_COUNT}\s*{_UNIT}\b",  # 5 errors / 10 min
    rf"\b(?:over|in|after)\s+(?:the\s+)?{_COUNT}[\s-]*{_UNIT}\s+(?:of|after)\s+the\s+(?:deploy|release|rollout)",  # in the 30 min after the deploy
))
# "in 10 min" or "over 2 h" alone may be a threshold ("responds in 1 s"); it is a window when the line has its own threshold.
# Seconds read as latency, so a bare window is minutes or longer: "in 10 min" beside its own number, not "in 1 s".
_BARE = r"\b(?:over|in)\s+(?:\d+|one|two|three|four|five|six|ten|fifteen|twenty|thirty|an?)[\s-]*(?:mins?|minutes?|m|h|hrs?|hours?|d|days?|weeks?)\b"
_THRESHOLD = r"\d"


def has_window(line: str) -> bool:
    if re.search(WINDOW, line, re.I):
        return True
    bare = re.search(_BARE, line, re.I)
    return bool(bare and re.search(_THRESHOLD, line[:bare.start()] + line[bare.end():], re.I))


LIVE = (0, 14, 4)  # the kit that made a use case's proof a live run
LADDER = (0, 14, 5)  # the kit that made each step land as the smallest unit main can hold, and a step close on its signal
SIZING = (0, 14, 6)  # the kit that sized each step (1h or less, 4h at most), each plan (16h at most), and shipped each as it finished
LEVELS = (0, 14, 10)  # the kit that made a master plan name its level and parent
REPORTS = (0, 14, 15)  # the kit that added report lines
CLOSE = (0, 14, 21)  # the kit that added the close check
LANDS_1A = (0, 14, 25)  # the kit whose step checks read 1a steps
PLAN_ETA = (0, 14, 26)  # the kit whose open plans carry their own ETA
NEED = {"ui": "the flow in screenshots (two or more: where the person lands, through to the outcome)", "service": "a curl request and its response", "cli": 'a "$ <command>" run and its output'}


def masked(text: str) -> str:
    """The text with fenced blocks blanked, offsets kept, so headings inside output are not read as sections."""
    return FENCE.sub(lambda m: re.sub(r"[^\n]", " ", m.group()), text)


def comments(text: str) -> tuple[str, int]:
    """The text with HTML comments blanked, offsets kept, as GitHub hides them: nothing inside one is evidence. A comment
    inside a fenced block or an inline code span is output. An unclosed one hides the rest of the body (GitHub does so
    after a line start, a list marker, a quote or an HTML line; failing closed covers them all), and its offset is
    returned, or -1."""
    shown = SPAN.sub(lambda m: " " * len(m.group()), masked(text))
    out, i, unclosed = [], 0, -1
    while (start := shown.find("<!--", i)) != -1:
        end = shown.find("-->", start + 2)
        if end < 0:
            unclosed, end = start, len(text)
        else:
            end += 3
        out += [text[i:start], re.sub(r"[^\n]", " ", text[start:end])]
        i = end
    return "".join(out) + text[i:], unclosed


def uncommented(text: str) -> str:
    return comments(text)[0]


def section(body: str, name: str) -> str:
    body = uncommented(body.replace("\r\n", "\n"))  # a body edited in the browser comes back with CRLF
    m = re.search(rf"^## (?i:{name}):?[ \t]*\n(.*?)(?=^## |\Z)", masked(body), re.M | re.S)
    return body[m.start(1):m.end(1)].strip() if m else ""


def use_cases(evidence: str) -> dict[str, str]:
    heads = list(re.finditer(r"^### ((?:Supports )?UC\d+)\b", masked(evidence), re.M))
    ends = [h.start() for h in heads[1:]] + [len(evidence)]
    return {h.group(1): evidence[h.start():end] for h, end in zip(heads, ends)}


def images(text: str) -> list[str]:
    """Every screenshot: an image, or a link or bare https URL ending in an image extension (each counted once)."""
    text = SPAN.sub('', FENCE.sub('', text))
    shown, gaps, end = [], [], 0  # one pass: each image's source, and the text between images for the bare-URL scan
    for hit in IMAGE.finditer(text):
        shown.append(hit.group(1) or hit.group(2))
        gaps.append(text[end:hit.start()])
        end = hit.end()
    pieces = HTTPS.split(' '.join(gaps + [text[end:]]))[1:]  # each piece starts right after one https://
    return shown + ['https://' + hit.group(0) for hit in map(PICTURE_URL.match, pieces) if hit]


PLUMBING = re.compile(r"\s*(?:\w+=\S*\s*)*(?:(?:(?:cd|export|source|tee|tail|head|grep|cat|sort|wc|sed|true|echo)\b|\.(?=\s)).*)?")  # no program of its own
SUBSTITUTION = re.compile(r"\$\(|<\(|`")  # a segment that runs another program is never plumbing


def runner(command: str, anchored: bool = False) -> bool:
    """Whether a command line is only test runners: every segment of a chain (&&, ||, ;, |) is one, apart from plumbing
    (cd, export, source, ".", VAR=value, tee, tail, head, grep, cat, sort, wc, sed, true, echo; none holding $( ), <( )
    or backticks), so `pytest | tee out` and `cd api && pytest` are
    test runs and `make test && curl ...` is a live run. Anchored: a segment must start with its runner."""
    segs = [c for c in re.split(r"&&|\|\||;|\|", command) if SUBSTITUTION.search(c) or not PLUMBING.fullmatch(c)]
    find = TEST_COMMAND.match if anchored else TEST_COMMAND.search
    return bool(segs) and all(find(c.strip()) for c in segs)


def test_run(fence: str, ladder: bool = True) -> bool:
    """Whether a fenced block is only a test run: every command in it a test runner; with no "$ " command, what runners
    print, or (kit 0.14.5) a runner at the start of its first line."""
    commands = re.findall(r"^\$ ([^\n]*)", fence, re.M)
    if commands:
        return all(runner(c) for c in commands)
    first = next((ln for ln in fence.splitlines()[1:-1] if ln.strip()), "")
    return (ladder and runner(first, anchored=True)) or bool(TEST_OUTPUT.search(fence))


def proof(text: str, surface: str, live: bool = False, ladder: bool = True) -> bool:
    fences = [f for f in FENCE.findall(text) if not (live and test_run(f, ladder))]
    if surface == "ui":
        return len(images(text)) >= 2  # a flow: where the person lands, through to what they end up with
    if surface == "service":
        return any(re.search(r"\bcurl\b", f) for f in fences)
    if surface == "cli":
        return any(re.search(r"^\$ \S", f, re.M) for f in fences)
    return bool(fences or images(text))


def owner_rules(master: str, since: tuple[int, ...] = (0, 14)) -> bool:
    """Whether a goal started on a kit with the Owner read and the watch (0.14 and later), or with what came in `since`.
    A master plan with no "Kit: <version>" line was written before 0.14: its goal finishes on that kit's rules
    (adopt/rollout.md, rule 8)."""
    v = re.search(r"\bKit: (\d+)\.(\d+)(?:\.(\d+))?", master)
    return bool(v) and tuple(int(x or 0) for x in v.groups()) >= since


def master_surfaces(master: str) -> dict[str, str]:
    """{UC: surface} from a master plan's Use cases table: | UC<n> | who does what | surface |."""
    rows = re.findall(r"^\| *(UC\d+) *\|.*\| *(ui|service|cli) *\|\s*$", section(master, "Use cases"), re.M)
    return dict(rows)


VERSION_FILES = {".claude-plugin/plugin.json", "CHANGELOG.md", "skills/write-goal/scripts/config.py"}
VERSION_LINES = (  # one changed line of a release's version substitutions, exactly, with the number blanked
    (r'(  "version": ")0\.14\.\d+(",)', r"\g<1>N\g<2>", ".claude-plugin/plugin.json"),
    (r'(KIT = ")0\.14\.\d+(".*)', r"\g<1>N\g<2>", "skills/write-goal/scripts/config.py"),
    (r"## (?:Unreleased|0\.14\.\d+)", "## V", "CHANGELOG.md"),
    (r"### Upgrading from .*", "### Upgrading from V", "CHANGELOG.md"),
)
GATE_SET = r"(\w+ = \(0, 14, )\d+(\)  # )set at merge"
GATE_SINCE = r"(\w+ = \(0, 14, )(\d+)(\)  # )since 0\.14\.(\d+)"


def version_only(files: dict[str, list[str]]) -> bool:
    """True when a commit's per-file changed lines (`-old`/`+new`) are exactly version substitutions: the
    known files, every line a version, KIT or heading line, or a gate constant changing between `# set at
    merge` and `# since 0.14.N` (N the same in the tuple and the comment; a `# since` gate never moves), and the
    old lines match the new ones once the number is blanked (a trailing comment stays identical). One other
    line, a file with no changed line, or any other file makes it code."""
    for path, lines in files.items():
        if not lines or not (path in VERSION_FILES or re.fullmatch(r"skills/write-goal/scripts/[^/]+\.py", path)):
            return False
        old, new, gold, gnew = [], [], [], []  # the gates: the names of the `-` and `+` gate lines, in order
        for line in lines:
            sign, text = line[:1], line[1:]
            g = re.fullmatch(GATE_SET, text)
            s = re.fullmatch(GATE_SINCE, text)
            if sign not in ("+", "-"):
                return False
            if re.fullmatch(r"skills/write-goal/scripts/[^/]+\.py", path) and (g or (s and s.group(2) == s.group(4))):
                if (sign == "-") != bool(g):  # the old line is `set at merge`, the new one `since`: never the reverse
                    return False
                (gold if sign == "-" else gnew).append(text.split(" = ")[0])
                continue
            for pat, repl, where in VERSION_LINES:
                if path == where and re.fullmatch(pat, text):
                    (old if sign == "-" else new).append(re.sub(pat, repl, text))
                    break
            else:
                return False
        if sorted(old) != sorted(new) or gold != gnew:  # gates pair in order: - set, + since, same name
            return False
    return True


def stale(body: str, head: str, changed=lambda a, b: None, plans_dir: str = "docs/plans",
          not_code: tuple[str, ...] = (r"\.md$",), commits=lambda a, b: None) -> list[str]:
    """The Assurance must name the commit it ran on: the PR's head, or one since which no code changed.

    `changed(a, b)` lists the files changed between two commits, or None when it cannot tell. Evidence is
    written once: a commit that touches only the goal's own files or `not_code` (Markdown, by default) never
    makes it be taken again. When code did change, `commits(a, b)` lists each commit since as (parent count,
    {file: changed lines}); a commit that is only version substitutions (`version_only`, by its lines, never its
    subject) does not count either, and a merge always does.
    """
    plans = os.path.normpath(plans_dir) + "/"  # "./docs/plans/" and "docs/plans" alike
    shas = re.findall(r"\b[0-9a-f]{7,40}\b", section(body, "Assurance"))
    if not shas:
        return [f'Assurance names no commit: say what it ran on ("on {head[:9]}"), so a reader can tell it is current']
    if any(head.startswith(s) for s in shas):
        return []
    for s in shas:
        files = changed(s, head)
        if files is not None and all(f.startswith(plans) or any(re.search(r, f) for r in not_code) for f in files):
            return []
        since = commits(s, head)
        if since is not None and all(n == 1 and (version_only(d) or all(f.startswith(plans) or any(re.search(r, f) for r in not_code) for f in d))
                                     for n, d in since):
            return []
    return [f"Assurance ran on {', '.join(sorted(set(s[:9] for s in shas)))}, not the PR head {head[:9]}, and code changed "
            "since (or the commits are not fetched): run it again on the head"]


def git_commits(a: str, b: str, cwd: str | None = None) -> list[tuple[int, dict[str, list[str]]]] | None:
    """Each commit in a..b, oldest first, as (parent count, {path: its changed lines, `-`/`+` prefixed}).
    Paths come from `--raw -z`, with the modes (never from the diff's headers), the lines from parse_diff. A path that
    is not a plain modification (added, deleted, mode or type change), appears twice, has no changed line, or
    shows in the diff but not in the list gets a `!` line, which no version line is. None when not fetched."""
    def git(*args):
        r = subprocess.run(["git", "-c", "core.quotePath=false", *args], capture_output=True, cwd=cwd)
        r.stdout = r.stdout.decode("utf-8", "surrogateescape")
        return r
    r = git("rev-list", "--reverse", "--parents", f"{a}..{b}")
    if r.returncode:
        return None
    out = []
    for row in r.stdout.splitlines():
        sha, *parents = row.split()
        files: dict[str, list[str]] = {}
        if len(parents) == 1:
            p = parents[0]
            st = git("diff", "--raw", "-z", "--no-renames", "--ignore-submodules=none", "--end-of-options", p, sha)
            d = git("diff", "-U0", "--text", "--no-textconv", "--no-color", "--no-ext-diff", "--no-renames", "--ignore-submodules=none",
                    "--src-prefix=a/", "--dst-prefix=b/", "--end-of-options", p, sha)
            if st.returncode or d.returncode:
                return None
            counts, lines = parse_diff(d.stdout, signed=True)
            tok = st.stdout.split("\0")[:-1]
            for meta, path in zip(tok[::2], tok[1::2]):  # meta: ":<old mode> <new mode> <old sha> <new sha> <status>"
                m = meta.split()
                bad = len(m) != 5 or m[4] != "M" or m[0][1:] != m[1] or path in files or not counts.get(path)
                files.setdefault(path, [])
                files[path] += [ln for f, ln in lines if f == path and ln[:1] in ("+", "-")] + (["!"] if bad else [])
            if set(counts) - set(files):
                files["\0unlisted"] = ["!"]
        out.append((len(parents), files))
    return out


def git_changed(a: str, b: str) -> list[str] | None:
    """Every path changed between two commits; a rename lists both names. None when either is not fetched."""
    r = subprocess.run(["git", "diff", "--name-only", "--no-renames", "-z", a, b], capture_output=True, text=True)
    return None if r.returncode else [f for f in r.stdout.split("\0") if f]


def notes_and_guide(body: str, files: list[str]) -> list[str]:
    """What a deliverable tells its users: the release notes, and the guide they follow."""
    out = []
    notes, guide = section(body, "Release notes"), section(body, "User guide")
    quiet = QUIET.fullmatch(notes)
    if not notes:
        out.append('no "## Release notes": what changed, for whom, and what they now see, in their words; '
                   'or "No user-visible change."')
    elif not quiet and len(re.findall(r"[^\W\d_]{2,}", masked(notes))) < 12:  # words in any script
        out.append("Release notes are too short to tell a user what changed (what, for whom, what they now see or do); "
                   'a change no user sees writes "No user-visible change." alone')
    if re.search(r"(?<![\w&])#\d+\b|/(?:pull|issues)/\d+", SPAN.sub("", masked(notes))):
        out.append("Release notes cite a PR or issue number: say what changed in the reader's words; receipts stay in the PR")
    named = [n for n in GUIDE.findall(PICTURE.sub("", masked(guide))) if not re.search(r"/(?:pull|issues)/\d", n)]  # nor a PR
    paths = [n for n in named if not n.startswith("https://")]
    if not guide:
        out.append('no "## User guide": the guide that walks users through the change, by repo path or https URL, '
                   'or "not-applicable, <why>" for no user-visible change')
    elif named:
        if files and len(paths) == len(named) and not set(paths) & set(files):
            out.append(f"User guide names {', '.join(paths[:3])}, which this PR does not change: update the guide in the same change")
    elif re.search(r"^[^\w\n]*not-applicable[^\w\n]+\w", guide, re.M | re.I):
        if notes and not quiet:
            out.append("User guide is not-applicable, but the Release notes describe a change: update the guide users follow")
    else:
        out.append('User guide names no guide: its repo path or https URL and what this change added to it; or '
                   '"not-applicable, <why>" beside "No user-visible change."')
    return out


def problems(body: str, files: list[str], surfaces: dict[str, list[str]], checks: list[str],
             ucs: dict[str, str] | None = None, deliverable: bool = False, step: bool = False,
             live: bool = True, ladder: bool = True, risk: str = "") -> list[str]:
    out = []
    if risk == "R0":  # R0 needs no mutation result
        checks = [c for c in checks if c.lower() != "mutation"]
    assurance, evidence, signal, review = (section(body, s) for s in ("Assurance", "Evidence", "Signal", "Review"))

    fences = FENCE.findall(assurance)
    if not fences:
        out.append('no "## Assurance" with each check\'s output in a fenced block')
    else:
        named = "\n".join(fences + re.findall(r"^[ \t]*(?:#+|[-*]|\*\*)[^\n]*", masked(assurance), re.M)).lower()
        out += [f"Assurance does not show {c} (in a heading, a bullet or a fenced block)"
                for c in checks if not re.search(rf"\b{re.escape(c.lower())}\b", named)]

    if ("mutation" in (c.lower() for c in checks) and assurance
            and not any(x.startswith("Assurance does not show mutation") for x in out)):
        num = lambda x: int((x or "0").replace(",", ""))
        runs = [(num(a or c), num(b or d)) for a, b, c, d in KILLED.findall("\n".join(FENCE.findall(assurance)))]
        runs = [(k, m) for k, m in runs if 1 <= m and k <= m]  # 0 of 0 claims nothing ran
        if not runs and not re.search(r"^[^\w\n]*mutation\w*\b[^\n]*?\bnot-applicable[^\w\n]+\w", assurance, re.M | re.I):
            out.append('Assurance shows no mutation result: "N of M killed" in the fenced output (each new rule or branch '
                       'disabled in turn, its tests run each time), or "mutation: not-applicable, <why>" for a change with no logic')
        lived = max((m - k for k, m in runs), default=0)
        named = len(SURVIVOR.findall(masked(assurance)))
        if lived > named:
            out.append(f"{lived} mutant(s) survived and {named} named: give each its own \"Survivor: <mutant>, <why it stands>\" "
                       "line (equivalent to the original, or the test that now kills it)")

    cases = use_cases(evidence)
    if not evidence:
        out.append('no "## Evidence" section: the change working, told by use case')
    elif not cases:
        out.append('Evidence is not told by use case: no "### UC<n> <who does what>" heading')
    for uc, text in cases.items():
        kind = (ucs or {}).get(uc, "")  # "Supports UC<n>" is no key of ucs: plumbing shows its tests, not a surface
        if not proof(text, kind, live and not uc.startswith("Supports"), ladder):
            label = f"{uc} ({kind})" if kind else uc
            if live and any(test_run(f, ladder) for f in FENCE.findall(text)):  # it shows tests where a live run belongs
                out.append(f"{label} is proven only by test-runner output: tests are Assurance; show it working on a running stack, "
                           f"{NEED.get(kind, 'its output or a screenshot')}")
            else:
                out.append(f"{label} is not proven: it needs {NEED.get(kind, 'output or a screenshot')}; a link alone is not evidence")
    for src in (s for s in images(evidence) if not s.startswith("https://")):
        shown = re.split(r"[?#]", re.sub(r"//[^/@]*@", "//", src))[0]  # never echo a URL's credentials, query or fragment
        out.append("image no reviewer can open (not an https URL)" + ("" if SECRET.search(shown) else f": {shown}"))
    hit = {kind for kind, pats in surfaces.items() for f in files if any(re.search(p, f) for p in pats)}
    out += [f"changes {kind} files, so Evidence needs {NEED[kind]}" for kind in sorted(hit) if not proof(evidence, kind, live, ladder)]

    found = {w: re.search(rf"^[^\w\n]*{w}\b[^\w\n]*\w", signal, re.M | re.I) for w in ("Success", "Failure")}
    if not signal:
        out.append('no "## Signal" section: a Success and a Failure line for the rollout, or not-applicable and why')
    elif not any(found.values()):
        if not re.search(r"not-applicable[^\w\n]+\w+[^\w\n]+\w", signal, re.I):
            out.append('Signal has no "Success:" or "Failure:" line, and no "not-applicable" with a reason')
    else:
        out += [f'Signal has no "{w}: <metric, log line or alert, and threshold>" line' for w, m in found.items() if not m]
        # The watch after the merge reads these lines: each needs a number to compare and a window to read it over.
        for w in ("Success", "Failure"):
            # the bullet and its indented continuation lines only: never the window of the bullet after it
            line = re.search(rf"^[^\w\n]*{w}\b[^\n]*(?:\n(?![ \t]*(?:[-*+]|\d+\.)\s)[ \t]+\S[^\n]*)*", signal, re.M | re.I)
            if line and not (re.search(r"\d", line.group(0)) and has_window(line.group(0))):
                out.append(f'Signal\'s {w} line needs a threshold and a window to read it over ("above 99% for 1 h", "0 errors within 15 min")')

    if "ui" in hit or "ui" in {(ucs or {}).get(uc) for uc in cases}:
        if not re.search(r"^[^\w\n]*UX review\b[^\w\n]*\w", review, re.M | re.I):
            out.append('a UI changeset needs a "UX review: <result>" line: each use case walked as a first-time person '
                       "from where they land (navigation, legibility, coherence with the screens around it, every state, copy)")
    if not review:
        out.append('no "## Review" section: simplify, a self-review, a security review and the constitution cross-check, each with its result')
    elif risk == "R0":  # one line with its result is enough
        if not re.search(r"\w[^\n]*\s\w", review):
            out.append("Review has no line with its result")
    else:
        out += [f"Review has no line for {what} with its result" for what, pat in REVIEW.items()
                if not re.search(rf"^[^\w\n]*{pat}\b[^\w\n]*\w", review, re.M | re.I)]
        if risk == "R2" and not re.search(r"\b(?:opus|fable)\b", review, re.I):
            out.append("an R2 change needs a Review line naming opus or fable, the model that reviewed it")
        own = re.search(r"^[^\w\n]*self-review\w*\b[^\n]*", review, re.M | re.I)
        if own and not re.search(r"\b(?:haiku|sonnet|opus|fable)\b", own.group(0), re.I):
            out.append('the Self-review line names no model: say which ran it, in a context that did not write the change ("Self-review, by a fresh opus context: ...")')
        if step:  # a task's own evidence: the owner's reader judged it as the owner would (write-goal/owner-reader.md)
            read = re.search(r"^[^\w\n]*owner read\w*\b[^\w\n]*\w[^\n]*", review, re.M | re.I)
            if not read:
                out.append('a step\'s evidence needs an "Owner read, by a fresh <model> context: <result>" line in Review '
                           "(write-goal/owner-reader.md)")
            elif not re.search(r"\b(?:haiku|sonnet|opus|fable)\b", read.group(0), re.I):
                out.append('the Owner read line names no model: say which fresh context read it ("Owner read, by a fresh sonnet context: ...")')
    if deliverable:
        out += notes_and_guide(body, files)
    unclosed = comments(body.replace("\r\n", "\n"))[1]
    if unclosed >= 0:
        out.append(f"an unclosed <!-- at line {body.count(chr(10), 0, unclosed) + 1} hides the rest of the body on GitHub: "
                   "close it with -->, or put it in `code`")
    out += [f"line {body.count(chr(10), 0, m.start()) + 1} carries what looks like a credential: blank it before it is posted"
            for m in SECRET.finditer(body)][:3]
    return out


def closed(body: str) -> tuple[list[str], list[str]]:
    """What closes a step: the sha it went live as and its signal's reading, the shape of loopkit's
    `send live <sha>` and `send signal <reading>`. Returns (failures, notes): each not-applicable reason is noted."""
    text, out, notes = uncommented(body.replace("\r\n", "\n")), [], []
    if not re.search(r"^[^\w\n]*Live:[ \t*_`]*[0-9a-f]{7,40}\b", text, re.M | re.I):  # bold and backticks are markdown
        out.append('not closed: no "Live: <sha>" line (7 to 40 hex): the sha deployed, the merge commit on main for a kit')
    reading = re.search(r"^[^\w\n]*Signal reading:[ \t*_`]*([^\n]*)", text, re.M)
    why = re.sub(r"^not-applicable[^\w\n]*", "", reading.group(1).strip(), flags=re.I).rstrip("*_` \t") if reading else ""
    if not reading:
        out.append('not closed: no "Signal reading: <reading>" line')
    elif reading.group(1).strip().lower().startswith("not-applicable"):
        notes.append(f"Signal reading not-applicable: {why}")
        if not why:
            out.append('Signal reading is not-applicable with no reason: say why no signal applies ("not-applicable: no deploy")')
    elif not re.search(r"\d", reading.group(1)):
        out.append('Signal reading holds no number: the value read over its window, or "not-applicable: <why>"')
    return out, notes


def ready(pr: dict) -> list[str]:
    """What keeps a PR from review: a conflict with its base, or a change request its reviewer has not taken back."""
    out = []
    if pr.get("mergeable") == "CONFLICTING":
        out.append("the PR conflicts with its base: merge the base in and rerun its assurance before it goes to review")
    latest: dict[str, dict] = {}
    for r in sorted(pr.get("reviews") or [], key=lambda r: r.get("submittedAt") or ""):
        if r.get("state") in ("APPROVED", "CHANGES_REQUESTED", "DISMISSED"):  # a comment does not take a request back
            latest[(r.get("author") or {}).get("login", "?")] = r
    open_ = sorted(who for who, r in latest.items() if r["state"] == "CHANGES_REQUESTED")
    if open_ or pr.get("reviewDecision") == "CHANGES_REQUESTED":
        out.append(f"open change request by {', '.join(open_) or 'a reviewer'}: fix each finding at the head "
                   f"{(pr.get('headRefOid') or '')[:9]} and get it re-reviewed before marking the PR ready")
    return out


RISK = re.compile(r"^[^\w\n]*Risk[*_` ]*:[*_` ]*([^\n]*)", re.M | re.I)


def risk_level(body: str) -> tuple[str, list[str]]:
    """The body's `Risk: R0|R1|R2 because <reason>` line: (level, failures)."""
    m = RISK.search(masked(uncommented(body.replace("\r\n", "\n"))))
    if not m:
        return "", ['no "Risk: R0|R1|R2 because <reason>" line: say how much this change can break, and why']
    word = re.match(r"[\w-]+", m.group(1))  # the whole word: "R0-ish" is not R0
    level = word.group(0).upper() if word else ""
    out = [] if level in ("R0", "R1", "R2") else [f"Risk level {level or m.group(1)[:20]!r} is not R0, R1 or R2"]
    if len(re.findall(r"\bR\d\b", re.split(r"\bbecause\b", m.group(1), maxsplit=1, flags=re.I)[0], re.I)) > 1:
        out.append("Risk line names more than one level: pick one (the higher, when unsure)")
    if not re.search(r"\bbecause\b[\s*_`:,-]*\w", m.group(1), re.I):
        out.append('Risk line has no reason: "Risk: R1 because <reason>"')
    return (level if not out else ""), out


UNQUOTE = {"a": "\a", "b": "\b", "f": "\f", "n": "\n", "r": "\r", "t": "\t", "v": "\v", '"': '"', "\\": "\\"}


def parse_diff(text: str, signed: bool = False) -> tuple[dict[str, int], list[tuple[str, str]]]:
    """({path: changed lines (added plus removed)}, [(path, line)]): every line of every hunk (its @@ header, context
    and changed lines, the +, - or space dropped), so a change carries the whole function it sits in (git diff -W)."""
    counts: dict[str, int] = {}
    lines: list[tuple[str, str]] = []
    path, hunk = "", False
    for ln in text.split("\n"):  # "\n" only: a lone "\r" is part of its line; one trailing "\r" (CRLF) is not
        ln = ln[:-1] if ln.endswith("\r") else ln
        if ln.startswith("diff --git "):  # no renames: both sides name one path, so its length is known
            rest = ln[11:]
            if rest.startswith('"'):  # git quotes a path holding a tab, quote, backslash or newline
                path = re.sub(r"\\([0-7]{3}|.)", lambda m: UNQUOTE.get(m.group(1)) or chr(int(m.group(1), 8)), rest[3:3 + (len(rest) - 9) // 2])
            else:
                path = rest[2:2 + (len(rest) - 5) // 2]
            hunk = False
            counts.setdefault(path, 0)
        elif ln.startswith("@@"):
            hunk = True
            lines.append((path, ln))
        elif hunk and ln[:1] in ("+", "-", " "):
            counts[path] += ln[0] in "+-"
            lines.append((path, ln if signed else ln[1:]))  # signed: the +, - or space stays (version_only reads it)
    return counts, lines


def read_diff(pr: dict | None = None, base: str = "origin/main"):
    """parse_diff of the change: a PR's head against its base (both fetched here, gh pr diff has no -W), or HEAD
    against `base`. (counts, lines), or an error string when it cannot be read."""
    def git(*a: str) -> subprocess.CompletedProcess:
        r = subprocess.run(["git", "-c", "core.quotePath=false", *a], capture_output=True)  # bytes: a binary file or a lone CR is no decode error
        r.stdout, r.stderr = (x.decode("utf-8", "surrogateescape") for x in (r.stdout, r.stderr))
        return r
    try:
        if pr:
            n, b = pr["number"], pr["baseRefName"]
            have = git("rev-parse", "-q", "--verify", "refs/remotes/pr/head").stdout.strip()  # CI fetches it (a private repo needs its token)
            head = pr["headRefOid"]
            if have == head:  # the head is local: the base is origin's copy, refreshed when it can be
                git("fetch", "-q", "origin", b)
                base = git("rev-parse", "-q", "--verify", f"refs/remotes/origin/{b}").stdout.strip()
                if not base:
                    return f"the base {b} is not in this clone (origin/{b})"
            else:
                if git("fetch", "-q", "origin", f"pull/{n}/head").returncode or git("fetch", "-q", "origin", b).returncode:
                    return f"cannot fetch PR #{n} and its base {b} from origin"
                base = git("rev-parse", "FETCH_HEAD").stdout.strip()
        else:
            head = "HEAD"
        rng = ["--end-of-options", f"{base}...{head}"]
        names = git("diff", "--name-only", "-z", "--no-renames", "--ignore-submodules=none", *rng)
        r = git("diff", "-W", "--text", "--no-textconv", "--ignore-submodules=none", "--no-color", "--no-ext-diff", "--no-renames",
                "--src-prefix=a/", "--dst-prefix=b/", *rng)
    except FileNotFoundError:
        return "git not found"
    if names.returncode or r.returncode:
        return f"git diff {base}...{head} failed: {(names.stderr or r.stderr).strip()[:200]}"
    counts, lines = parse_diff(r.stdout)
    return {f: counts.get(f, 0) for f in names.stdout.split("\0") if f}, lines


def risk_problems(level: str, diff, cfg: dict) -> list[str]:
    """What R0 and R1 may not do: pass the repo's R2 paths or patterns, and (R0) change more than 50 lines.
    `diff` is read_diff's answer; an unreadable one fails."""
    if isinstance(diff, str):
        return [f"cannot read the diff to check {level}: {diff}"]
    counts, lines = diff
    out = [f'{level} changes {f}, which matches risk_r2 "{g}": it is R2' for f in counts for g in cfg["risk_r2"] if fnmatch.fnmatch(f, g)]
    seen = set()
    for f, text in lines:
        for rx in cfg["risk_r2_diff"]:
            if (f, rx) not in seen and re.search(rx, text):
                seen.add((f, rx))
                out.append(f'{level} changes {f}, whose hunk holds "{text.strip()[:80]}" matching risk_r2_diff "{rx}": it is R2')
    if level == "R0" and sum(counts.values()) > 50:
        out.append(f"R0 changes {sum(counts.values())} lines (additions plus deletions); above 50 it is R1 at least")
    return out


def main() -> None:
    args = sys.argv[1:]
    want_ready, want_closed = "--ready" in args, "--closed" in args
    args = [a for a in args if a not in ("--ready", "--closed")]
    base = "origin/main"
    if "--base" in args:
        i = args.index("--base")
        if i + 1 >= len(args):
            sys.exit("--base needs a ref")
        base = args[i + 1]
        del args[i:i + 2]
    master = ""
    if "--master" in args:
        i = args.index("--master")
        if i + 1 >= len(args) or not os.path.isfile(args[i + 1]):
            sys.exit("--master needs the master plan's path")
        master = os.path.abspath(args[i + 1])
        del args[i:i + 2]
    if len(args) != 1:
        sys.exit(__doc__)
    arg = os.path.abspath(args[0]) if os.path.isfile(args[0]) else args[0]
    config.to_top()
    cfg = config.load()
    ucs = master_surfaces(open(master).read()) if master else {}
    head = ""
    if os.path.isfile(arg):
        if want_ready:
            sys.exit("--ready needs a PR number or URL: a file has no conflicts or reviews")
        body, files = open(arg).read(), []
    elif re.fullmatch(r"\d+|https://\S+/pull/\d+", arg):
        fields = "body,files,headRefOid,number,baseRefName" + (",mergeable,reviewDecision,reviews" if want_ready else "")
        try:
            r = subprocess.run(["gh", "pr", "view", arg, "--json", fields], capture_output=True, text=True)
        except FileNotFoundError:
            sys.exit("gh not found: install it, or pass the evidence file")
        if r.returncode:
            sys.exit(r.stderr.strip())
        pr = json.loads(r.stdout)
        body, files = pr["body"] or "", [f["path"] for f in pr["files"]]
        head = pr["headRefOid"]
        if len(files) >= 100:
            print("warning: gh lists at most 100 changed files; the surface check may miss some")
    else:
        sys.exit(f"no such file, and not a PR number or URL: {args[0]}")
    # A step's evidence file is a piece of a deliverable; a PR, a body file and the goal's whole are deliverables.
    step = (os.path.isfile(arg) and os.path.basename(arg).lower() != "goal.md"
            and any(d.endswith("-evidence") for d in os.path.dirname(arg).split(os.sep)))
    if step and not master:  # a step's file sits in <date>-<slug>-evidence/, beside <date>-<slug>-master.md
        parts = os.path.dirname(arg).split(os.sep)
        ev = max(i for i, d in enumerate(parts) if d.endswith("-evidence"))
        sibling = os.sep.join(parts[:ev] + [parts[ev][:-len("-evidence")] + "-master.md"])
        master = sibling if os.path.isfile(sibling) else ""
    owner = step and (owner_rules(open(master).read()) if master else True)
    live = owner_rules(open(master).read(), LIVE) if step and master else True  # a goal's steps finish on its own kit's rules
    ladder = owner_rules(open(master).read(), LADDER) if step and master else True
    level, risk_fails = ("", []) if step or want_closed else risk_level(body)  # a step's evidence file and a closed step carry no Risk line
    # The diff is read only when a rule needs it: R0's size, or R1 against the repo's R2 lists. R2 is never loosened by it.
    if level == "R0" or (level == "R1" and (cfg["risk_r2"] or cfg["risk_r2_diff"])):
        risk_fails += risk_problems(level, read_diff(pr if head else None, base), cfg)
    fails = (risk_fails + problems(body, files, cfg["surfaces"], cfg["assurance"], ucs, deliverable=not step, step=owner, live=live, ladder=ladder, risk=level)
             + (stale(body, head, git_changed, cfg["plans_dir"], tuple(cfg["not_code"]), git_commits) if head else [])
             + (ready(pr) if want_ready else []))
    if want_closed:
        shut, notes = closed(body)
        fails += shut
        for n in notes:
            print(f"note: {n}")
    for f in fails:
        print(f"FAIL {f}")
    print("ok" if not fails else f"{len(fails)} failure(s)")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
