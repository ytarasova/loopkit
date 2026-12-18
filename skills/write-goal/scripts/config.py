"""The repo's loopkit settings: `.claude/loopkit.json` at the git top level, over these defaults."""

import glob
import json
import os
import re
import shlex
import subprocess
import sys

KIT = "0.14.73"  # this kit's version; new-goal.py writes it into each master plan, and check-goal holds the goal to it


def session_name(s: str) -> bool:
    """One session name: letters, digits, ".", "_" and "-", not ending in "." and not "none" (the L0's no-parent word)."""
    return s != "none" and bool(re.fullmatch(r"[\w.-]*[\w-]", s))


PARENT = re.compile(r"^Level: L[0-3]\. Parent: (.+?)\.?$", re.M)  # the master plan header's one line; check-goal and page both read it


RISKS = ("R0", "R1", "R2")
_CMD_TOKEN_RX = re.compile(r"[A-Za-z0-9._/=:@+-]+")
_MODEL_ID_RX = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:@/-]*")
SKILL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILE = ".claude/loopkit.json"
DEFAULTS = {
    "owner": "the owner",
    "plans_dir": "docs/plans",
    "intent_dir": "docs/specs",  # read by the intent skill
    "ends_at": "pr",  # "pr": the goal ends at an open PR; "production": it ends on gates read after deploy
    "orchestrator": "Opus 5.5",  # the default; the intent recommends Opus 5.5 or Fable 5.2 per goal (models.md)
    "subagents": "claude",  # "claude": today's rules (sonnet builds, haiku mechanical, opus/fable design/review/diagnosis); "agy": everything below L3
    "subagent_command": "agy --dangerously-skip-permissions",  # start command for an agy subagent, without -p or --model
    "subagent_models": {"build": "", "review": ""},  # model id or {"R0": id, "R1": id, "R2": id} per kind; both required when subagents is "agy"
    "subagent_models_allowed": [],  # regexes each named subagent model must match when non-empty
    "review_model_differs": False,  # true refuses build equal to review at any risk level
    "max_parallel": 5,
    "runner": "",  # the one entry point for commands, e.g. "make", "rake", "./bin/dev"
    "bypass": [],  # backticked commands that skip the runner, e.g. ["npx", "bundle exec"]
    "goal_rules": {},  # {"text the goal must keep": "the rule it stands for"}
    "assurance": ["tests", "coverage", "mutation", "lint", "typecheck", "violations", "security"],  # what every changeset shows run, by name
    "surfaces": {},  # {"ui"|"service"|"cli": [regex on changed files]}: what evidence a PR needs, check-pr.py
    "view": "",  # a live view the owner reads (e.g. "Claude Doc"); then the progress file stamps "<view> updated: <time>"
    "rollback_pattern": "",  # regex every plan's Rollback must match, e.g. "[a-z-]+:\\d+"
    "ban_em_dash": True,
    "lessons": ".claude/loopkit/lessons.md",  # the repo's lessons file; a row only on a run's branch is caught like a kit file
    "test_commands": [],  # regexes on a command line: repo test runners added to check-pr.py's own, e.g. ["make test-db"]
    "push_state": True,  # progress.py tells the run to push its state branch after a stamp; false: commit only, state stays local
    "not_code": ["\\.md$"],  # regexes on changed paths that never stale assurance; narrow it where Markdown runs (prompts, agents)
    "risk_r2": [],  # fnmatch globs on changed paths: R0 or R1 touching one is refused, check-pr.py
    # regexes on the context and changed lines of a hunk (git diff -W; not its @@ header; prefix stripped, `^` works)
    "risk_r2_diff": [],  # R0 or R1 matching one is refused
    "clauses": {},  # {"<rule name>": "§<clause>"}: the repo's own numbers for CLAUSES, merged over them in load()
    "evidence": {"r1_lines": 200},  # the most changed lines an R1 diff has before check-pr.py warns
    "mutation": "required",  # "none": a repo that is not mission critical; check-pr.py asks for no mutation result at any level
}
CLAUSES = {  # every constitution clause the kit cites, by stable name, at this kit's own numbering; the one place a number is written
    "people_data": "§VIII.4",  # a choice about people or their data is asked, not ruled
    "irreversible": "§VIII.2",  # what cannot be taken back is a human step
    "file_edit": "§VI.11",  # files change only with Read, Edit and Write
    "no_hacks": "§III",
    "root_cause": "§V.2",
    "three_fixes": "§III.4",
    "evidence_from": "§II.4",  # the evidence range, evidence_from to evidence_to
    "evidence_to": "§II.9",
    "authority": "§VII.3",
    "owner_correction": "§VI.10",  # an owner's correction ships as a kit change
}


def _check_subagent_command(cmd: object) -> tuple[list[str], str]:
    """Validate `subagent_command` via `shlex.split`, token allowlist, leading-dash, and reserved-flag rules."""
    if not isinstance(cmd, str):
        return [], "subagent_command must be a non-empty string"
    bad_ws = re.search(r"[^\S ]|[\x00-\x1f\x7f]", cmd)
    if bad_ws:
        return [], f"subagent_command cannot contain {bad_ws.group(0)!r} in {cmd!r}"
    try:
        tokens = shlex.split(cmd)
    except ValueError as e:
        return [], f"subagent_command has invalid quoting ({e}): {cmd!r}"
    if not tokens:
        return [], "subagent_command must be a non-empty string"
    for i, tok in enumerate(tokens):
        if not _CMD_TOKEN_RX.fullmatch(tok):
            return [], f"subagent_command has disallowed token {tok!r}"
        if i == 0 and tok.startswith("-"):
            return [], f"subagent_command must start with a command, not {tok!r}"
        if tok in ("-p", "--print", "--model") or tok.startswith(("--print=", "--model=")):
            return [], f"subagent_command has disallowed token {tok!r}; omit -p, --print, and --model because the kit adds --model <id> -p itself"
    return tokens, ""


def _check_model_id(val: object, where: str) -> tuple[str, str]:
    """Validate a model id against `_MODEL_ID_RX`; return `(model_id, error)`."""
    if not isinstance(val, str) or not _MODEL_ID_RX.fullmatch(val):
        return "", f"{where} has invalid model id {val!r} (must match {_MODEL_ID_RX.pattern})"
    return val, ""


def _check_subagent_models(sm_raw, subagents: str) -> tuple[dict, bool, list[str]]:
    """Validate `subagent_models` shape, model ids, and agy non-empty rules; return `(normalized, ok, errors)`."""
    errs: list[str] = []
    if not isinstance(sm_raw, dict) or set(sm_raw) - {"build", "review"}:
        return {"build": "", "review": ""}, False, ['subagent_models must be {"build": <model or table>, "review": <model or table>}']
    sm: dict = {"build": "", "review": "", **sm_raw}
    ok = True
    missing_roles: list[str] = []
    for role in ("build", "review"):
        val = sm[role]
        if isinstance(val, str):
            if val == "":
                if subagents == "agy":
                    missing_roles.append(role)
            else:
                _, err = _check_model_id(val, f"subagent_models.{role}")
                if err:
                    ok = False
                    errs.append(err)
        elif isinstance(val, dict):
            missing_lvls = [r for r in RISKS if r not in val]
            extra_lvls = sorted(set(val) - set(RISKS))
            if missing_lvls:
                ok = False
                errs.append(f"subagent_models.{role} is missing level {', '.join(missing_lvls)} (must have R0, R1, R2)")
            if extra_lvls:
                ok = False
                errs.append(f"subagent_models.{role} has extra level {', '.join(extra_lvls)} (must have R0, R1, R2)")
            for r in RISKS:
                if r in val:
                    _, err = _check_model_id(val[r], f"subagent_models.{role}.{r}")
                    if err:
                        ok = False
                        errs.append(err)
        else:
            ok = False
            errs.append(f'subagent_models.{role} must be a non-empty string or {{"R0": "<id>", "R1": "<id>", "R2": "<id>"}}')
    if missing_roles:
        ok = False
        errs.append(f'subagents is "agy", so subagent_models must name non-empty {", ".join(missing_roles)} (never rely on the agent\'s default model)')
    return sm, ok, errs


def _model_entries(sm: dict) -> list[tuple[str, str]]:
    """Return `(dotted_name, model_id)` pairs for every non-empty string id in `sm`."""
    out: list[tuple[str, str]] = []
    for role in ("build", "review"):
        val = sm[role]
        if isinstance(val, str) and val.strip():
            out.append((role, val))
        elif isinstance(val, dict):
            for risk in RISKS:
                m = val.get(risk)
                if isinstance(m, str) and m.strip():
                    out.append((f"{role}.{risk}", m))
    return out


def to_top() -> None:
    top = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    os.chdir(top.stdout.strip() or ".")


def load() -> dict:
    cfg = dict(DEFAULTS)
    if os.path.exists(FILE):
        try:
            with open(FILE) as f:
                cfg.update(json.load(f))
        except json.JSONDecodeError as e:
            sys.exit(f"{FILE} is not valid JSON: {e}")
    bad = []
    if cfg["ends_at"] not in ("pr", "production"):
        bad.append(f'ends_at is {cfg["ends_at"]!r}; use "pr" or "production"')
    if "builder" in cfg:
        bad.append('builder is now subagents; rename "builder" to "subagents" ("claude" or "agy")')
    if cfg["subagents"] not in ("claude", "agy"):
        bad.append(f'subagents is {cfg["subagents"]!r}; use "claude" or "agy"')
    _, cmd_err = _check_subagent_command(cfg["subagent_command"])
    if cmd_err:
        bad.append(cmd_err)
    sm, sm_ok, sm_errs = _check_subagent_models(cfg["subagent_models"], cfg["subagents"])
    bad.extend(sm_errs)
    if not isinstance(cfg["review_model_differs"], bool):
        bad.append("review_model_differs must be true or false")
    elif cfg["review_model_differs"] and sm_ok:
        if isinstance(sm["build"], dict) or isinstance(sm["review"], dict):
            for risk in RISKS:
                b = (sm["build"][risk] if isinstance(sm["build"], dict) else sm["build"]).strip()
                r = (sm["review"][risk] if isinstance(sm["review"], dict) else sm["review"]).strip()
                if b and b == r:
                    bad.append(f'review_model_differs is true, so subagent_models.build and subagent_models.review cannot both be {b!r} at {risk}')
        else:
            b = sm["build"].strip()
            if b and b == sm["review"].strip():
                bad.append(f'review_model_differs is true, so subagent_models.build and subagent_models.review cannot both be {b!r}')
    if not isinstance(cfg["bypass"], list):
        bad.append("bypass must be a list of commands")
    if not isinstance(cfg["assurance"], list):
        bad.append("assurance must be a list of check names")
    if not isinstance(cfg["surfaces"], dict) or set(cfg["surfaces"]) - {"ui", "service", "cli"}:
        bad.append('surfaces must be {"ui"|"service"|"cli": [regex, ...]}')
    if not isinstance(cfg["push_state"], bool):
        bad.append("push_state must be true or false")
    if not isinstance(cfg["not_code"], list):
        bad.append("not_code must be a list of regexes")
    for key in ("risk_r2", "risk_r2_diff", "test_commands", "subagent_models_allowed"):
        if not isinstance(cfg[key], list) or not all(isinstance(x, str) for x in cfg[key]):
            bad.append(f"{key} must be a list of strings")
    allowed_rx: list[re.Pattern[str]] = []
    allowed_ok = isinstance(cfg["subagent_models_allowed"], list) and all(isinstance(x, str) for x in cfg["subagent_models_allowed"])
    for rx in cfg["subagent_models_allowed"] if isinstance(cfg["subagent_models_allowed"], list) else []:
        try:
            if isinstance(rx, str):  # a non-string is already reported above
                if not rx:
                    allowed_ok = False
                    bad.append("subagent_models_allowed cannot contain an empty regex")
                else:
                    allowed_rx.append(re.compile(rx))
        except re.error as e:
            allowed_ok = False
            bad.append(f"subagent_models_allowed has {rx!r}, which is not a regex: {e}")
    if allowed_ok and allowed_rx:
        for name, model in _model_entries(sm):
            if not any(p.fullmatch(model) for p in allowed_rx):
                bad.append(f"subagent_models.{name} is {model!r}, which matches no regex in subagent_models_allowed")
    for rx in cfg["test_commands"] if isinstance(cfg["test_commands"], list) else []:
        try:
            if isinstance(rx, str):  # a non-string is already reported above
                re.compile(rx)
        except re.error as e:
            bad.append(f"test_commands has {rx!r}, which is not a regex: {e}")
    for rx in cfg["risk_r2_diff"] if isinstance(cfg["risk_r2_diff"], list) else []:
        try:
            re.compile(rx)  # pyright: ignore[reportCallIssue, reportArgumentType]  # a non-string raises TypeError, caught below
        except (re.error, TypeError) as e:
            bad.append(f"risk_r2_diff has {rx!r}, which is not a regex: {e}")
    if not isinstance(cfg["lessons"], str) or not cfg["lessons"].strip():
        bad.append("lessons must be a path")
    elif os.path.isabs(cfg["lessons"]) or ".." in cfg["lessons"].replace("\\", "/").split("/"):
        bad.append(f'lessons is {cfg["lessons"]!r}; give a path inside the repo, relative to its top')
    tr = cfg.get("tracker")  # optional: a repo with no "tracker" key has no tracker, and its goals carry no Issue line
    if tr is not None:
        ok = (isinstance(tr, dict) and not set(tr) - {"parents", "week_label", "handoff", "maintenance_track", "maintenance_parent"}
              and isinstance(tr.get("parents", {}), dict) and all(isinstance(k, str) and isinstance(v, str) for k, v in tr.get("parents", {}).items())
              and all(isinstance(tr.get(k, ""), str) for k in ("week_label", "handoff", "maintenance_track", "maintenance_parent")))
        if not ok:
            bad.append('tracker must be {"parents": {"<kind>": "<issue id>"}, "week_label": "<label>", "handoff": "<how a tracker write is made>", "maintenance_track": "<track>", "maintenance_parent": "<parent issue>"}')
    if "merge_label" in cfg and (not isinstance(cfg["merge_label"], str) or not cfg["merge_label"].strip() or "," in cfg["merge_label"]):
        bad.append('merge_label must be one non-empty label name without a comma, e.g. "ready-to-merge"')  # land-stack.py: land by label, not gh pr merge
    pb = cfg.get("pr_body", {})  # optional: another PR-body shape, named in check-pr.py's PR_BODY
    kinds = {"verification": str, "review": str, "own_review": str, "signal_bold": bool, "docs_line": bool, "notes_h3": bool,
             "ui_optout": bool, "quiet": list, "review_lines": dict}

    def rx(x) -> bool:  # a non-empty regex
        try:
            return isinstance(x, str) and bool(x.strip()) and bool(re.compile(x))
        except re.error:
            return False
    ok = isinstance(pb, dict) and not set(pb) - set(kinds) and all(isinstance(v, kinds[k]) for k, v in pb.items())
    if ok:  # headings and regexes, when given, are non-empty; a heading is one line
        ok = all(pb[k].strip() and "\n" not in pb[k] for k in ("verification", "review") if k in pb) and rx(pb.get("own_review", "x")) \
            and all(rx(x) for x in pb.get("quiet", [])) \
            and all(isinstance(k, str) and k.strip() and rx(v) for k, v in pb.get("review_lines", {}).items()) and pb.get("review_lines", {"x": 1}) != {}
    if not ok:
        bad.append('pr_body must be {"verification": "<heading>", "review": "<heading>", "review_lines": {"<what>": "<regex>"}, '
                   '"own_review": "<regex>", "quiet": ["<regex>"], "signal_bold"|"docs_line"|"notes_h3"|"ui_optout": true|false}')
    if not isinstance(cfg["goal_rules"], dict):
        bad.append('goal_rules must be {"text": "rule"}')
    try:
        re.compile(cfg["rollback_pattern"])
    except re.error as e:
        bad.append(f"rollback_pattern is not a regex: {e}")
    cl = cfg["clauses"]
    if not isinstance(cl, dict) or not all(k in CLAUSES and isinstance(v, str) and re.fullmatch(r"§[IVXLC]+(\.\d+)?", v) for k, v in cl.items()):
        bad.append(f'clauses must be {{"<name>": "§<clause>"}} with names from {sorted(CLAUSES)}')
    ev = cfg["evidence"]
    if not isinstance(ev, dict) or set(ev) - set(DEFAULTS["evidence"]) or not all(type(v) is int and v > 0 for v in ev.values()):
        bad.append(f'evidence must be {json.dumps(DEFAULTS["evidence"])}: any of those keys, each a positive whole number')
    if cfg["mutation"] not in ("required", "none"):
        bad.append(f'mutation is {cfg["mutation"]!r}; use "required" or "none"')
    if bad:
        sys.exit(f"{FILE}: " + "; ".join(bad))
    cfg["subagent_models"] = sm
    cfg["evidence"] = {**DEFAULTS["evidence"], **ev}
    if cfg["mutation"] == "none":  # check-pr.py then neither asks for nor reads a mutation result
        cfg["assurance"] = [c for c in cfg["assurance"] if str(c).lower() != "mutation"]  # a partial map keeps the default for each key it leaves out
    cfg["clauses"] = {**CLAUSES, **cl}  # a partial map keeps the kit's number for every rule it leaves out
    return cfg


def subagent_start(cfg: dict, kind: str, risk: str) -> str:
    """Return `<subagent_command> --model <id> -p` for an agy subagent of `kind` at `risk`."""
    if cfg.get("subagents") != "agy":
        raise ValueError(f'subagent_start requires subagents="agy", got {cfg.get("subagents")!r}')
    if kind not in ("build", "review"):
        raise ValueError(f'kind must be "build" or "review", got {kind!r}')
    if risk not in RISKS:
        raise ValueError(f'risk must be "R0", "R1", or "R2", got {risk!r}')
    tokens, cmd_err = _check_subagent_command(cfg.get("subagent_command", ""))
    if cmd_err:
        raise ValueError(cmd_err)
    models = cfg.get("subagent_models")
    if not isinstance(models, dict) or kind not in models:
        raise ValueError(f"subagent_models.{kind} is missing")
    entry = models[kind]
    if isinstance(entry, dict):
        if risk not in entry:
            raise ValueError(f"subagent_models.{kind} has no model for {risk}")
        raw_model, where = entry[risk], f"subagent_models.{kind}.{risk}"
    else:
        raw_model, where = entry, f"subagent_models.{kind}"
    model, model_err = _check_model_id(raw_model, where)
    if model_err:
        raise ValueError(model_err)
    return f"{' '.join(tokens)} --model {model} -p"


def goal_base(cfg: dict, slug: str, date: str = "") -> str:
    """<plans_dir>/<date>-<slug>, the prefix of a goal's files; exits when the slug names no single goal."""
    plans = cfg["plans_dir"]
    dates = [date] if date else sorted({
        os.path.basename(p)[:10]
        for p in glob.glob(f"{plans}/????-??-??-{slug}-*.md")
        if re.fullmatch(rf"\d{{4}}-\d\d-\d\d-{re.escape(slug)}-(goal|master|progress)\.md", os.path.basename(p))
    })
    if len(dates) != 1:
        sys.exit(f'no single goal for "{slug}" in {plans} (found {dates or "none"}); give its date')
    return f"{plans}/{dates[0]}-{slug}"


def template(kind: str, cfg: dict, ends_at: str = "") -> str:
    """The repo's own copy in .claude/loopkit/ wins over the plugin's.

    A goal's ending may differ from the repo's (`ends_at`), when the intent grants shipping: then the
    repo's `goal-<ending>.md` is used, and its plain `goal.md` only for the repo's own ending.
    """
    ends = ends_at or cfg["ends_at"]
    name = f"goal-{ends}" if kind == "goal" else kind
    locals_ = [f".claude/loopkit/{name}.md"] + ([".claude/loopkit/goal.md"] if kind == "goal" and ends == cfg["ends_at"] else [])
    local = next((p for p in locals_ if os.path.exists(p)), "")
    return local or os.path.join(SKILL, "templates", f"{name}.md")
