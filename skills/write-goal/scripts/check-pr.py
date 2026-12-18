"""Check that a changeset (a PR, or a goal step's evidence file) carries its complete evidence.

    python3 check-pr.py <PR number or URL | evidence file> [--master <master plan>] [--ready] [--closed] [--base <ref>]

A PR body (not a step's evidence file) carries "Risk: R0|R1|R2 because <reason>". R0 or R1 is refused when a changed
file matches a `risk_r2` glob, or a line of a changed hunk (git diff -W: context and changed lines, so the
whole enclosing function; never the @@ header, and the +/-/space prefix is stripped so `^` anchors work) matches a
`risk_r2_diff` regex (in a file matched by `not_code` or under plans_dir, only its changed lines count, not the context); a change to `.claude/loopkit.json` (the repo's own settings) is R2, built in (skipped for R1 with no lists when the diff cannot be read); R0 also
above 50 changed lines, or when a changed file is not matched by `not_code` (nor under plans_dir): R0 is text and docs
only. R0 needs no mutation result and
one Review line; a level in `mutation_levels` (default R1, R2) needs one; R1 may write "mutation: not-applicable, <why>", but at R2 (and at every
level a repo lists in `mutation_levels`) it passes only for a diff with no code (every changed file matched by `not_code`); R2's Review names opus, fable or gemini-4-neon-xhigh. The diff is HEAD against
--base (origin/main) for a body file, or the PR's head against its base, fetched; unreadable, it fails (R1 with no lists only skips the settings check).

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
                or "mutation: not-applicable, <why>"; a run the time box cut reads "N of M killed, K not run
                (time box)" with a "Not run: <mutant>" line per cut mutant (a run that cut all of them is
                refused; an R1 diff above the `evidence` setting's r1_lines is a warning, not a failure; with the
                `mutation` setting "none" no mutation result is asked at any level, and one note says so),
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
Settings: .claude/loopkit.json (see the write-goal skill). `test_commands`: regexes on a command line, extra test
runners (e.g. "make test-db") counted beside the built-in ones. A repo whose CI reads another PR-body shape (its evidence
under one "## Verification", a "**Signal**" or "**Docs**" line, its own review list) names it in "pr_body"; see PR_BODY below.
"""

import fnmatch
import json
import os
import re
import subprocess
import sys
import urllib.parse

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
EXTRA_RUNNERS: list = []  # the repo's `test_commands`, compiled by main(); added to TEST_COMMAND, never replacing it
TEST_OUTPUT = re.compile(
    r"^[ \t=]*\d+ (?:passed|passing|pass)\b|^Ran \d+ tests?\b|^test result: |^(?:PASS|FAIL)\s+\S|^Tests?:?\s+\d+ passed"
    r"|^ok\s+\S+\s+[\d.]+m?s\b", re.M | re.I)
_N = r"(?<![\d,])(\d{1,7}(?:,\d{3}){0,3})"  # bounded: the scan stays linear on long digit runs
KILLED = re.compile(rf"{_N}\s*(?:/|of|out\s+of)\s*(?:the\s+)?{_N}\s+(?:mutants?\s+)?(?:were\s+)?killed\b"
                    rf"|\bkilled\s+{_N}\s*(?:/|of|out\s+of)\s*{_N}\b", re.I)
NOT_RUN = re.compile(r"[,;(\s]\s{0,8}(?<!\d)(?<!\d,)(\d{1,7}(?:,\d{3}){0,3})\s+not\s+run\s*\(\s*time\s+box\s*\)", re.I)  # "8 of 10 killed, 2 not run (time box)"
# "Not run: <mutant>", one line per mutant the box cut; "none" is no mutant
CUT = re.compile(r"^[^\w\n]*(?:\d+[.)]\s*)?not\s+run:[ \t]*(?!(?:none|n/?a|0)\b)\w", re.M | re.I)
WARNINGS: list = []  # what the checks found that is no failure; reset by problems(), printed by main() as "warning: ..."
# "Survivor: <mutant>, <why it stands>", one line per mutant that lived; "none" or a bare name is no reason
SURVIVOR = re.compile(r"^[^\w\n]*(?:\d+[.)]\s*)?survivors?\b[^\w\n]*(?!(?:none|n/?a|0)\b)\w[^\n]*?[,;:]\s*\w", re.M | re.I)
DOCS = re.compile(r"^\*\*Docs:?\*\*:?[ \t]+(updated|not-applicable)\b([^\n]*)", re.M | re.I)  # pr_body docs_line
UI_OPTOUT = re.compile(r"^\*\*UI:?\*\*:?[ \t]+not-applicable[,\s]+\S", re.M | re.I)  # pr_body ui_optout
GUIDE = re.compile(r"https://\S+|(?<![\w./-])[\w./-]{0,255}\w\.(?:md|mdx|rst|adoc|txt|html?|pdf)\b", re.I)  # bounded: linear
PICTURE = re.compile(r"!\[[^\][\n]{0,512}\]\([^)\n]{0,2048}\)")  # an image is not a guide
REVIEW = {"simplify": r"simplif\w*", "a self-review": r"(?:lead[- ]review\w*|self-review\w*)", "a security review": r"security review\w*",
          "the constitution cross-check": r"constitution\w*"}
BUILT_BY = re.compile(r"^[^\w\n]*Built by:[ \t]*(\S[^\n]*)$", re.M | re.I)
LEAD_REVIEW = re.compile(r"\b(?:project\s+)?lead\b|\borchestrator\b", re.I)
# The PR-body shape, one place. `.claude/loopkit.json` "pr_body" overrides any key (config.py validates them); with none
# set, this is the shape the doc above describes. A repo whose CI reads another shape names it here:
#   verification  a heading ("Verification") holding the Assurance, then the "### UC<n>" use cases, in place of
#                 "## Assurance" and "## Evidence"
#   review        the Review section's heading;  review_lines  {what: regex}, a line each;  own_review  the regex of
#                 the line that names the model that reviewed it in a fresh context
#   signal_bold   the Signal is a "**Signal**" line, then its Success and Failure lines, not a "## Signal" section
#   docs_line     the guide is a "**Docs** updated, <path or URL>" or "**Docs** not-applicable, <why>" line, not "## User guide"
#   quiet         regexes that REPLACE the built-in "no user-visible change(s)" spellings (the whole notes section)
#   notes_h3      the Release notes heading may be "##" or "###", and ends at the next "#", "##" or "###" line
#   ui_optout     a "**UI:** not-applicable, <why>" line excludes the UI surface check of the changed files
PR_BODY = {"verification": "", "review": "Review", "review_lines": REVIEW, "own_review": r"(?:lead[- ]review\w*|self-review\w*)", "signal_bold": False,
           "docs_line": False, "quiet": [], "notes_h3": False, "ui_optout": False}


def quiet_re(lay: dict) -> re.Pattern:
    """The whole release-notes section saying nothing changed for a user, nothing beside it."""
    return re.compile(r"[\W_]*(?:" + "|".join(lay["quiet"] or ["no user[- ]visible changes?"]) + r")[\W_]*", re.I)
# Shapes of credentials that evidence (a curl exchange, a CLI run, a screenshot's caption) must never carry.
# A value that is wholly a placeholder, or names itself one, is not a credential.
_PLACEHOLDER = (r"(?!(?:x+|X+|\*+|\.+|<[^>\s]{0,64}>|\[?redacted\]?|\$\{?\w+\}?)(?![\w.~+/=-]))"
                r"(?![\w-]{0,64}(?i:example|dummy|fake|sample|your_|placeholder|changeme))")
# A keyword's value counts only when it mixes letters and digits, as real secrets do ("hunter2..."), so test names,
# resource names ("app-db-credentials-prod") and calls ("make_test_token()") pass.
_MIXED = r"(?=[^\s\"'<>]{0,256}\d)(?=[^\s\"'<>]{0,256}[A-Za-z])"  # bounded: the scan stays linear on large bodies
NOT_MORE = r"(?![\w/:-]|\.\w)"  # the token ends here: no "-x", "/low", ":low" or ".5" after it; a full stop may follow
GEMINI = rf"gemini-4-neon-xhigh{NOT_MORE}"  # the only gemini model that reviews (the owner's ruling), at every risk level
ANY_MODEL = rf"\b(?:haiku|sonnet|opus|fable)\b|\b{GEMINI}"
R2_MODEL = rf"\b(?:opus|fable)\b|\b{GEMINI}"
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
RISK_STEPS = (0, 14, 36)  # the kit whose open master-plan steps carry "Risk: R0|R1|R2 because <reason>"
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


def section(body: str, name: str, head: str = "##", end: str = "## ", exact: bool = False) -> str:
    """The section under `## name` (any case, an optional colon); `exact`: a configured heading, matched as written."""
    body = uncommented(body.replace("\r\n", "\n"))  # a body edited in the browser comes back with CRLF
    name = re.escape(name) if exact else f"(?i:{name}):?"
    m = re.search(rf"^{head} {name}[ \t]*\n(.*?)(?=^{end}|\Z)", masked(body), re.M | re.S)
    return body[m.start(1):m.end(1)].strip() if m else ""


def layout(cfg: dict) -> dict:
    """The PR-body shape: PR_BODY, with the repo's `pr_body` over it."""
    return {**PR_BODY, **cfg.get("pr_body", {})}


def parts(body: str, lay: dict = PR_BODY) -> tuple[str, str]:
    """(assurance, evidence): their own sections, or the layout's `verification` section split at its first "### UC<n>"."""
    if not lay["verification"]:
        return section(body, "Assurance"), section(body, "Evidence")
    v = section(body, lay["verification"], exact=True)
    first = re.search(r"^### (?:Supports )?UC\d", masked(v), re.M)
    return (v[:first.start()], v[first.start():]) if first else (v, "")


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
    pick = (lambda p: p.match) if anchored else (lambda p: p.search)
    return bool(segs) and all(any(pick(p)(c.strip()) for p in (TEST_COMMAND, *EXTRA_RUNNERS)) for c in segs)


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


def stale(body: str, head: str, changed=lambda a, b: None, plans_dir: str = "docs/plans",
          not_code: tuple[str, ...] = (r"\.md$",), lay: dict = PR_BODY) -> list[str]:
    """The Assurance must name the commit it ran on: the PR's head, or one since which no code changed.

    `changed(a, b)` lists the files changed between two commits, or None when it cannot tell. Evidence is
    written once: a commit that touches only the goal's own files or `not_code` (Markdown, by default) never
    makes it be taken again.
    """
    plans = os.path.normpath(plans_dir) + "/"  # "./docs/plans/" and "docs/plans" alike
    shas = re.findall(r"\b[0-9a-f]{7,40}\b", parts(body, lay)[0])
    if not shas:
        return [f'Assurance names no commit: say what it ran on ("on {head[:9]}"), so a reader can tell it is current']
    if any(head.startswith(s) for s in shas):
        return []
    for s in shas:
        files = changed(s, head)
        if files is not None and all(f.startswith(plans) or any(re.search(r, f) for r in not_code) for f in files):
            return []
    return [f"Assurance ran on {', '.join(sorted(set(s[:9] for s in shas)))}, not the PR head {head[:9]}, and code changed "
            "since (or the commits are not fetched): run it again on the head"]


def git_changed(a: str, b: str) -> list[str] | None:
    """Every path changed between two commits; a rename lists both names. None when either is not fetched."""
    r = subprocess.run(["git", "diff", "--name-only", "--no-renames", "-z", a, b], capture_output=True, text=True)
    return None if r.returncode else [f for f in r.stdout.split("\0") if f]


def notes_and_guide(body: str, files: list[str], lay: dict = PR_BODY) -> list[str]:
    """What a deliverable tells its users: the release notes, and the guide they follow."""
    out = []
    notes = section(body, "Release notes", *((r"#{2,3}", r"#{1,3}[ \t]") if lay["notes_h3"] else ()))  # pyright: ignore[reportArgumentType]  # the tuple is (head, end) or empty; pyright reads its length as open
    if lay["docs_line"]:  # the guide is one line: its "updated, <path>" or "not-applicable, <why>" is read as the section would be
        docs = DOCS.search(masked(uncommented(body.replace("\r\n", "\n"))))
        guide, head, name = (docs.group(1) + docs.group(2)) if docs else "", '"**Docs**" line', "Docs"
    else:
        guide, head, name = section(body, "User guide"), '"## User guide"', "User guide"
    quiet = quiet_re(lay).fullmatch(notes)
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
        out.append(f'no {head}: the guide that walks users through the change, by repo path or https URL, '
                   'or "not-applicable, <why>" for no user-visible change')
    elif named:
        if files and len(paths) == len(named) and not set(paths) & set(files):
            out.append(f"{name} names {', '.join(paths[:3])}, which this PR does not change: update the guide in the same change")
    elif re.search(r"^[^\w\n]*not-applicable[^\w\n]+\w", guide, re.M | re.I):
        if notes and not quiet:
            out.append(f"{name} is not-applicable, but the Release notes describe a change: update the guide users follow")
    else:
        out.append(f'{name} names no guide: its repo path or https URL and what this change added to it; or '
                   '"not-applicable, <why>" beside "No user-visible change."')
    return out


def problems(body: str, files: list[str], surfaces: dict[str, list[str]], checks: list[str],
             ucs: dict[str, str] | None = None, deliverable: bool = False, step: bool = False,
             live: bool = True, ladder: bool = True, risk: str = "", lay: dict = PR_BODY, code: list[str] | None = None) -> list[str]:
    """`code`: the changed files a mutator can touch; "mutation: not-applicable" passes only with none (None: not asked)."""
    out = []
    WARNINGS.clear()
    if risk == "R0":  # R0 needs no mutation result (main drops it for any level outside `mutation_levels`)
        checks = [c for c in checks if c.lower() != "mutation"]
    assurance, evidence = parts(body, lay)
    review_name = lay["review"]
    review = section(body, review_name, exact=review_name != PR_BODY["review"])
    if lay["signal_bold"]:  # the Signal is a bold line, then its Success and Failure lines, to the next section
        shown = comments(body.replace("\r\n", "\n"))[0]
        m = re.search(r"^\*\*Signal:?\*\*:?[ \t]*(.*?)(?=^## |\Z)", masked(shown), re.M | re.S | re.I)
        signal = shown[m.start(1):m.end(1)] if m else ""
    else:
        signal = section(body, "Signal")

    fences = FENCE.findall(assurance)
    if not fences:
        out.append(f'no "## {lay["verification"]}" with "### Assurance": each check\'s output in a fenced block' if lay["verification"]
                   else 'no "## Assurance" with each check\'s output in a fenced block')
    else:
        named = "\n".join(fences + re.findall(r"^[ \t]*(?:#+|[-*]|\*\*)[^\n]*", masked(assurance), re.M)).lower()
        out += [f"Assurance does not show {c} (in a heading, a bullet or a fenced block)"
                for c in checks if not re.search(rf"\b{re.escape(c.lower())}\b", named)]

    if ("mutation" in (c.lower() for c in checks) and assurance
            and not any(x.startswith("Assurance does not show mutation") for x in out)):
        num = lambda x: int((x or "0").replace(",", ""))
        output = "\n".join(FENCE.findall(assurance))
        runs = []  # (killed, total, cut by the time box)
        hits = list(KILLED.finditer(output))
        for i, hit in enumerate(hits):
            a, b, c, d = hit.groups()
            end = output.find("\n", hit.end())
            bound = min(len(output) if end < 0 else end, hits[i + 1].start() if i + 1 < len(hits) else len(output))
            cut = NOT_RUN.search(output, hit.end(), bound)  # after this count, before the next count or the line's end
            runs.append((num(a or c), num(b or d), num(cut.group(1)) if cut else 0))
        runs = [(k, m, x) for k, m, x in runs if 1 <= m and x < m and k <= m - x]  # 0 of 0, and a run the box cut whole (x = m), claim nothing ran
        na = re.search(r"^[^\w\n]*mutation\w*\b[^\n]*?\bnot-applicable[^\w\n]+\w", assurance, re.M | re.I)
        if na and code and not runs:
            out.append(f'"mutation: not-applicable" is refused: the diff has code a mutator can touch ({code[0]}'
                       + (f" and {len(code) - 1} more" if len(code) > 1 else "") + '); give "N of M killed"')
        elif not runs and not na:
            out.append('Assurance shows no mutation result: "N of M killed" in the fenced output (each new rule or branch '
                       'disabled in turn, its tests run each time; a run the time box cut whole shows nothing), '
                       'or "mutation: not-applicable, <why>" for a change with no logic')
        lived = max((m - k - x for k, m, x in runs), default=0)
        cut = max((x for _, _, x in runs), default=0)
        named = len(SURVIVOR.findall(masked(assurance)))
        if lived > named:
            out.append(f"{lived} mutant(s) survived and {named} named: give each its own \"Survivor: <mutant>, <why it stands>\" "
                       "line (equivalent to the original, or the test that now kills it)")
        listed = len(CUT.findall(masked(assurance)))
        if cut > listed:
            out.append(f"{cut} mutant(s) not run (time box) and {listed} named: give each its own \"Not run: <mutant>\" line")
    cases = use_cases(evidence)
    if not evidence and lay["verification"]:
        out.append(f'Evidence is not told by use case: no "### UC<n> <who does what>" heading under "## {lay["verification"]}"')
    elif not evidence:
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
    if lay["ui_optout"] and UI_OPTOUT.search(masked(comments(body.replace("\r\n", "\n"))[0])) and "ui" not in set((ucs or {}).values()):
        hit.discard("ui")  # the UI line opts the files out; a master-plan UI use case still owes its flow
    out += [f"changes {kind} files, so Evidence needs {NEED[kind]}" for kind in sorted(hit) if not proof(evidence, kind, live, ladder)]

    found = {w: re.search(rf"^[^\w\n]*{w}\b[^\w\n]*\w", signal, re.M | re.I) for w in ("Success", "Failure")}
    if not signal:
        out.append(f'no "{"**Signal**" if lay["signal_bold"] else "## Signal"}" {"line" if lay["signal_bold"] else "section"}: '
                   'a Success and a Failure line for the rollout, or not-applicable and why')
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
    wanted = list(lay["review_lines"])
    if not review:
        out.append(f'no "## {review_name}" section: {", ".join(wanted[:-1])} and {wanted[-1]}, each with its result')
    elif risk == "R0":  # one line with its result is enough
        if not re.search(r"\w[^\n]*\s\w", review):
            out.append(f"{review_name} has no line with its result")
    else:
        out += [f"{review_name} has no line for {what} with its result" for what, pat in lay["review_lines"].items()
                if not re.search(rf"^[^\w\n]*{pat}\b[^\w\n]*\w", review, re.M | re.I)]
        built = BUILT_BY.search(uncommented(body.replace("\r\n", "\n")))
        if deliverable and not built:
            WARNINGS.append('no "Built by: <builder>" line; new PRs name who built the change and require lead review at R2 and R1-batched')
        r1_batched = (risk == "R1") and bool(re.search(r"\b(?:R1[- ]batched|batched)\b", body, re.I))
        if built and (risk == "R2" or r1_batched):
            if not LEAD_REVIEW.search(review):
                out.append(f'{risk} change needs a {review_name} line naming the lead (not the builder\'s own self-review)')
        elif risk == "R2" and not re.search(R2_MODEL, review, re.I):
            out.append(f"an R2 change needs a {review_name} line naming opus, fable or gemini-4-neon-xhigh, the model that reviewed it")
        own = re.search(rf"^[^\w\n]*{lay['own_review']}\b[^\n]*", review, re.M | re.I)
        if own and not re.search(ANY_MODEL, own.group(0), re.I):
            what = "Self-review" if lay["own_review"] == PR_BODY["own_review"] else re.search(lay["own_review"], own.group(0), re.I).group(0).capitalize()  # pyright: ignore[reportOptionalMemberAccess]  # own matched this pattern
            out.append(f'the {what} line names no model: say which ran it, in a context that did not write the change ("{what}, by a fresh opus context: ...")')
    if deliverable:
        out += notes_and_guide(body, files, lay)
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


def parse_diff(text: str) -> tuple[dict[str, int], list[tuple[str, str, bool]]]:
    """({path: changed lines (added plus removed)}, [(path, line, changed)]): every context and changed line of every hunk
    (never its @@ header; the +, - or space dropped, so `^` anchors work), so a change carries the whole function it sits in (git diff -W)."""
    counts: dict[str, int] = {}
    lines: list[tuple[str, str, bool]] = []
    path, hunk = "", False
    for ln in text.split("\n"):  # "\n" only: a lone "\r" is part of its line; one trailing "\r" (CRLF) is not
        ln = ln[:-1] if ln.endswith("\r") else ln
        if ln.startswith("diff --git "):  # no renames: both sides name one path, so its length is known
            rest = ln[11:]
            if rest.startswith('"'):  # git quotes a path holding a tab, quote, backslash or newline
                path = re.sub(r"\\([0-7]{3}|.)", lambda m: UNQUOTE.get(m.group(1)) or chr(int(m.group(1), 8)),
                              rest[3:3 + (len(rest) - 9) // 2])
            else:
                path = rest[2:2 + (len(rest) - 5) // 2]
            hunk = False
            counts.setdefault(path, 0)
        elif ln.startswith("@@"):  # not matched: -W names the function before; the enclosing def is a context line
            hunk = True
        elif hunk and ln[:1] in ("+", "-", " "):
            counts[path] += ln[0] in "+-"
            lines.append((path, ln[1:], ln[0] in "+-"))
    return counts, lines


def read_diff(pr: dict | None = None, base: str = "origin/main"):
    """parse_diff of the change: a PR's head against its base (both fetched here, gh pr diff has no -W), or HEAD
    against `base`. (counts, lines), or an error string when it cannot be read."""
    def git(*a: str) -> subprocess.CompletedProcess:
        r = subprocess.run(["git", "-c", "core.quotePath=false", *a], capture_output=True)  # bytes: a binary file or a lone CR is no decode error
        r.stdout, r.stderr = (x.decode("utf-8", "surrogateescape") for x in (r.stdout, r.stderr))  # pyright: ignore[reportAttributeAccessIssue]  # bytes in, str out: callers read text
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
        r = git(
            "diff", "-W", "--text", "--no-textconv", "--ignore-submodules=none", "--no-color", "--no-ext-diff", "--no-renames",
            "--src-prefix=a/", "--dst-prefix=b/", *rng)
    except FileNotFoundError:
        return "git not found"
    if names.returncode or r.returncode:
        return f"git diff {base}...{head} failed: {(names.stderr or r.stderr).strip()[:200]}"
    counts, lines = parse_diff(r.stdout)
    return {f: counts.get(f, 0) for f in names.stdout.split("\0") if f}, lines


def code_files(counts: dict, cfg: dict) -> list[str]:
    """The changed files not matched by `not_code` (and not under plans_dir): the ones a mutator can touch."""
    plans = os.path.normpath(cfg["plans_dir"]) + "/"
    return [f for f in counts if not (f.startswith(plans) or any(re.search(r, f) for r in cfg["not_code"]))]


def risk_problems(level: str, diff, cfg: dict) -> list[str]:
    """What R0 and R1 may not do: pass the repo's R2 paths or patterns, and (R0) change more than 50 lines
    or a file not matched by `not_code` (files under plans_dir count as text).
    `diff` is read_diff's answer; an unreadable one fails."""
    if isinstance(diff, str):
        return [f"cannot read the diff to check {level}: {diff}"]
    counts, lines = diff
    out = [f'{level} changes {f}, which matches risk_r2 "{g}": it is R2' for f in counts for g in cfg["risk_r2"] if fnmatch.fnmatch(f, g)]
    # built in: a PR could drop a pattern from its own config and grade itself R1
    out += [f"{level} changes {f}, the repo's own settings: it is R2" for f in counts if f.lower() == ".claude/loopkit.json"]
    seen = set()
    texts = set(counts) - set(code_files(counts, cfg))  # text and docs files
    for f, text, changed in lines:
        if not changed and f in texts:
            continue  # a docs file: its unchanged context lines (a whole section under -W) are not what the PR changed
        for rx in cfg["risk_r2_diff"]:
            if (f, rx) not in seen and re.search(rx, text):
                seen.add((f, rx))
                out.append(f'{level} changes {f}, whose hunk holds "{text.strip()[:80]}" matching risk_r2_diff "{rx}": it is R2')
    if level == "R0":  # text and docs only: the same not_code and plans_dir rule as stale()
        code = code_files(counts, cfg)
        if code:
            out.append(f"R0 is text and docs only (files matched by not_code): {code[0]} is not; claim R1 or R2" + (f" and {len(code) - 1} more" if len(code) > 1 else ""))
    if level == "R0" and sum(counts.values()) > 50:
        out.append(f"R0 changes {sum(counts.values())} lines (additions plus deletions); above 50 it is R1 at least")
    size = sum(n for f, n in counts.items() if f != "CHANGELOG.md" and not any(re.search(p, f) for p in cfg["not_code"]))
    if level == "R1" and size > cfg["evidence"]["r1_lines"]:  # a size to split at, not a failure; tests count, the changelog and not_code do not
        WARNINGS.append(f"R1 changes {size} lines; at most about {cfg['evidence']['r1_lines']} is one ask: split it")
    return out


PR_URL = re.compile(r"^https?://[^/]+/([^/]+)/([^/]+)/pull/(\d+)(?:[/?#].*)?$")
MAX_PR_FILES = 3000


def pr_files(url: str, expected: int | None = None) -> tuple[list[str], list[str]]:
    """Every changed file of a PR via `gh api --paginate`; never returns a truncated list without failing."""
    m = PR_URL.fullmatch(url or "")
    try:
        host = urllib.parse.urlsplit(url or "").hostname or ""
    except ValueError:
        host = ""
    if not m or not host or host.startswith("-"):
        return [], [f"cannot list PR files: unexpected PR url {url!r}"]
    owner, repo, number = m.groups()
    try:
        r = subprocess.run(
            ["gh", "api", f"repos/{owner}/{repo}/pulls/{number}/files?per_page=100", "--hostname", host, "--paginate"],
            capture_output=True,
            text=True,
        )
    except FileNotFoundError:
        return [], ["cannot list PR files: gh not found"]
    if r.returncode:
        return [], [f"cannot list PR files: {r.stderr.strip() or f'gh api exited {r.returncode}'}"]
    decoder, paths, i, n, pages = json.JSONDecoder(), [], 0, len(r.stdout), 0
    while i < n:
        while i < n and r.stdout[i].isspace():
            i += 1
        if i >= n:
            break
        try:
            page, i = decoder.raw_decode(r.stdout, i)
        except json.JSONDecodeError as e:
            return [], [f"cannot list PR files: invalid JSON from gh api ({e})"]
        if not isinstance(page, list):
            return [], ["cannot list PR files: unexpected JSON from gh api"]
        for item in page:
            if not isinstance(item, dict) or not isinstance(item.get("filename"), str):
                return [], ["cannot list PR files: unexpected item from gh api"]
            paths.append(item["filename"])
        pages += 1
    if not pages:
        return [], ["cannot list PR files: empty response from gh api"]
    count = expected if isinstance(expected, int) and not isinstance(expected, bool) and expected >= 0 else None
    if count is not None and len(paths) < count:
        return [], [f"PR changed file list is incomplete: expected {count} files, got {len(paths)}"]
    if len(paths) >= MAX_PR_FILES and count is None:
        return [], [f"PR changed file list is incomplete: GitHub returns at most {MAX_PR_FILES} files (got {len(paths)})"]
    return paths, []


def main() -> None:
    args = sys.argv[1:]
    if "-h" in args or "--help" in args:
        print(__doc__ or "", end="")
        sys.exit(0)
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
    EXTRA_RUNNERS[:] = [re.compile(p, re.I) for p in cfg["test_commands"]]
    ucs = master_surfaces(open(master).read()) if master else {}
    head = ""
    file_fails: list[str] = []
    if os.path.isfile(arg):
        if want_ready:
            sys.exit("--ready needs a PR number or URL: a file has no conflicts or reviews")
        body, files = open(arg).read(), []
    elif re.fullmatch(r"\d+|https://\S+/pull/\d+", arg):
        fields = "body,headRefOid,number,baseRefName,url,changedFiles" + (",mergeable,reviewDecision,reviews" if want_ready else "")
        try:
            r = subprocess.run(["gh", "pr", "view", arg, "--json", fields], capture_output=True, text=True)
        except FileNotFoundError:
            sys.exit("gh not found: install it, or pass the evidence file")
        if r.returncode:
            sys.exit(r.stderr.strip())
        pr = json.loads(r.stdout)
        body = pr["body"] or ""
        head = pr["headRefOid"]
        files, file_fails = pr_files(pr.get("url") or "", pr.get("changedFiles"))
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
    # a step's evidence file and a closed step carry no Risk line
    level, risk_fails = ("", []) if step or want_closed else risk_level(body)
    lay = layout(cfg)
    needs = bool(level) and level in cfg["mutation_levels"]  # a step has no level and keeps asking for mutation
    checks = cfg["assurance"] if needs or not level else [c for c in cfg["assurance"] if str(c).lower() != "mutation"]
    # The diff is read when a rule needs it: R0's size, R1 against the repo's R2 lists, or a mutation result a level asks for.
    diff = read_diff(pr if head else None, base) if level in ("R0", "R1") or needs else None
    code = None
    if needs and level in cfg["na_refused"] and "mutation" in (str(c).lower() for c in checks):  # "not-applicable" passes only for a diff with no code
        code = ["the diff cannot be read"] if isinstance(diff, str) or diff is None else code_files(diff[0], cfg)
    found = problems(body, files, cfg["surfaces"], checks, ucs, deliverable=not step, step=owner, live=live, ladder=ladder, risk=level, lay=lay, code=code)  # resets WARNINGS: before risk_problems adds its own
    # R2 is never loosened by the diff.
    if level == "R0" or (level == "R1" and (cfg["risk_r2"] or cfg["risk_r2_diff"])):
        risk_fails += risk_problems(level, diff, cfg)
    elif level == "R1":  # no lists: the built-in settings rule and the size warning; unreadable, it is skipped
        risk_fails += [] if isinstance(diff, str) or diff is None else risk_problems(level, diff, cfg)
    fails = (file_fails + risk_fails + found
             + (stale(body, head, git_changed, cfg["plans_dir"], tuple(cfg["not_code"]), lay) if head else [])
             + (ready(pr) if want_ready else []))
    if want_closed:
        shut, notes = closed(body)
        fails += shut
        for n in notes:
            print(f"note: {n}")
    if cfg["mutation"] == "none":
        print('note: mutation not checked: this repo\'s "mutation" setting is none')
    for w in WARNINGS:
        print(f"warning: {w}")
    for f in fails:
        print(f"FAIL {f}")
    print("ok" if not fails else f"{len(fails)} failure(s)")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
