// The words loopkit shows a person, in one place: the vocabulary of the concepts' Words table, its "Shown as" column.
// The status line, the terminal screens, the md report and brief, the summary, the page (through the view) and the
// mod read them here and nowhere else. A status is always a word with its mark beside it, never a mark alone.

import { ID, PATH, rowName, STANDING, subjectOf, type Judgement } from "./records";
import { quoted, raw, reword, type Said } from "./said";
export { quoted } from "./said";

/**
 * The one builder of every `loopkit …` command a person may run or copy, on any surface (security review, Task 10c).
 * Its words are code; each value put in it must be a checked token (a stored id, a path, a line's id, an outcome
 * version o<n>, a full object hash), or there is no command: undefined. Record text never stands in a command; the
 * `--why <text>` placeholder is never filled from records.
 */
export const run = (words: TemplateStringsArray, ...values: string[]): string | undefined =>
  values.every(v => ID.test(v) || PATH.test(v) || /^o\d+$/.test(v) || /^[0-9a-f]{40}$|^[0-9a-f]{64}$/.test(v))
    ? words.reduce((out, w, i) => out + w + (values[i] ?? ""), "") : undefined;
/** A command in a sentence: the command, or the words that say its record text is malformed and there is none. */
export const said = (command: string | undefined) => command ?? MALFORMED;
// Text an agent or a person wrote reaches these words only through `quoted` (said.ts): marked as theirs, so no surface
// shows it as loopkit's own words, and never beside a command.

/** A status as shown: its word and its mark (with an ascii mark for terminals without the glyphs). */
export type Shown = { word: string; mark: string; ascii: string };
const as = (word: string, mark: string, ascii: string): Shown => ({ word, mark, ascii });

/**
 * What a judgement judged moved since: "out of date" (owner, 2026-12-02), always with its cause. The stored status
 * stays `stale`; a person never reads that word.
 */
export const OUT_OF_DATE = "out of date";
/** A done-when line's status. */
export const LINE = {
  delivered: as("delivered", "✓", "+"), "not-yet": as("not yet", "○", "o"),
  findings: as("contradicted", "✗", "x"), stale: as(OUT_OF_DATE, "⟳", "~"),
} as const;
/** A judgement's, or an iteration's, verification. */
export const VERIFIED = {
  clean: as("verified", "✓", "+"), findings: as("not verified", "✗", "x"), stale: as(OUT_OF_DATE, "⟳", "~"),
  unchecked: as("not verified: no verdict", "?", "?"), "not-yet": as("not yet", "○", "o"),
} as const;
/**
 * Why a judgement is out of date, said after the word: what it judged changed, is gone, or new work came after it; a
 * person's review that saw no evidence judged nothing. A check was checked, any other judgement reviewed.
 */
export const outOfDateBecause = (why: "changed" | "gone" | "added" | "nothing", check: boolean) => {
  const was = check ? "checked" : "reviewed";
  return { changed: `the work changed since it was ${was}`, gone: `evidence it ${was} is gone`, added: `new work was added since it was ${was}`,
    nothing: "the review saw no evidence" }[why];
};
/** A status word with its cause where it has one: "out of date: the work changed since it was reviewed". */
export const withCause = (word: string, cause?: string) => cause ? `${word}: ${cause}` : word;
/** Other marks a screen draws beside a word. */
export const MARK = {
  "needs-you": as("needs you", "⚑", "!"), "not-used": as("closed, not used", "–", "-"), ok: as("ok", "✓", "+"), info: as("", "•", "*"),
} as const;

/**
 * Section titles, the same on every surface. The brief alone says NEEDS_OWNER: its reader is the agent, for whom
 * "Needs you" would name the wrong one.
 */
export const TITLE = { ask: "Ask", done: "Done when", needs: "Needs you", agents: "Decided by agents", offCourse: "Off course", where: "Where work is",
  findings: "Open findings", unaccepted: "Feedback, not yet accepted", look: "Look again", decisions: "Decisions", recent: "Recently closed", notUsed: "Closed, not used",
  progress: "Progress", numbers: "Numbers", continue: "To continue", reports: "Reports to the parent" } as const;
export const NEEDS_OWNER = "Needs the owner";
/** Whether the work item is done. */
export const isDone = (yes: boolean) => yes ? "done" : "not done";
/** An outcome version as a person names it: "outcome version 5" for the path o5; any other id as it is. */
export const outcomeName = (id: string) => `outcome version ${/^o\d+$/.test(id) ? id.slice(1) : id}`;
/** Where an iteration sits, as "Where work is" says it. */
export const PLACE = { focused: "focused", focusedNext: "focused, next", under: "under", next: "next", also: "also open" } as const;

/** An iteration left open under one closed not used: it no longer counts, but it is not closed. */
export const UNUSED = "not used";
/** How an iteration closed, in words: "closed done" or "closed, not used". */
export const closedAs = (as: "done" | "not-used") => as === "done" ? "closed done" : MARK["not-used"].word;

/** loopkit's own mark and name: a loop. */
export const BRAND = { mark: "↻", ascii: "@", name: "loopkit" } as const;

export const plural =(n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
export const approved = (yes: boolean) => yes ? "approved" : "not approved";
export const done = (delivered: number, total: number) => `${delivered}/${total} done`;
/** The status line's page counts, each drawn only when not zero. */
export const PAGE_COUNT = {
  outOfDate: (n: number) => `${n} pages out of date`,
  decisions: (n: number) => `${n} decisions wait on the owner`,
  handedOff: (n: number) => `${n} finished not cleaned`,
} as const;
export const needYou = (n: number) => `${n} need${n === 1 ? "s" : ""} you`;
export const findings = (n: number) => plural(n, "finding");
export const NOT_VERIFIED = "not verified";
/** What a judgement says when it could not judge (its tool missing, the model failing, nothing to read): a word that fits every judge, a review included. The stored status stays `unchecked`. */
export const NO_VERDICT = "no verdict";
/**
 * A stored reason as a person reads it: records are never rewritten, so a reason an older loopkit stored with an
 * internal name is put in plain words when shown. An entry is added only when a person can see an internal name.
 */
const REASONS: [string, string][] = [["model: agent-cli: no model configured", "no model is set"]];
export const plainReason = (text: Said) => reword(text, s => REASONS.reduce((t, [stored, plain]) => t.split(stored).join(plain), s));
/** A judgement of a working blueprint a person has not accepted: feedback that counts for nothing (§8.15). */
export const NOT_ACCEPTED = "not yet accepted";
/** Why a model module gives no verdict before any blueprint is accepted: the model is the accepted blueprint's alone. */
export const NO_ACCEPTED_MODEL = "no blueprint accepted yet, so no model is set";
/** A module of a working blueprint whose program no person accepted, listed and not run where no person drives loopkit. */
export const wouldRun = (name: string, program: string) =>
  `module ${name} (${NOT_ACCEPTED}) would run ${program ? `\`${program}\`` : "its program"}; accept the blueprint to run it`;
/** What a person's decision about an agent's decision says to undo it. */
export const OVERTURN = "overturn";
/** A module whose judgement is feedback of a working blueprint not yet accepted, as `check` and `run` name it beside the one that counts. */
export const asFeedback = (name: string) => `${name} (${NOT_ACCEPTED}, counts for nothing)`;
/** What a person's overturn of an agent's decision undoes (derive's Decided effect), never more than it does. */
export type Undoes = { charge: number } | { unasked: number } | "line" | "none";
export const overturnDoes = (e: Undoes) => typeof e === "object"
  ? "charge" in e ? `overturning it charges ${usd(e.charge)} again` : `overturning it puts ${plural(e.unasked, "piece")} of unasked work back under Off course`
  : "overturning it only notes that you disagree; nothing is undone";
/** What a person does instead when an overturn undoes nothing, said after the command. */
const instead = (e: Undoes) => e === "line" ? "; to undo it, change the line back with loopkit item change" : "";
/**
 * An agent's decision as Decided by agents lists it (owner, 2026-12-02), on two lines: what was decided and why, in the
 * agent's own words, quoted and marked as theirs, then when and its path; below, alone, the command that overturns it
 * and what that undoes.
 */
export const decidedByAgent = (d: { id: string; about: string; what: string; why?: string; by: string; at: string; effect: Undoes }) =>   // each as shown (derive's Decided)
  `by ${d.by}: ${d.what}; why: ${d.why ?? "(none given)"}; ${when(d.at)} (${d.id}${aboutPart(d.id, d.about)})\n`
  + `${said(overturnCommand(d.id))}: ${overturnDoes(d.effect)}${instead(d.effect)}`;
/** The one command that overturns a decision, or a cost taken back; none for an id that is not a checked token. */
export const overturnCommand = (id: string) => run`loopkit decide ${id} overturn --why <text>`;
/** The command that approves an outcome version, and the one that starts an iteration under the root. */
export const approveCommand = (version: string) => run`loopkit item approve --version ${version}`;
export const iterStartCommand = (root: string) => run`loopkit iter start <title> --parent ${root}`;
/** A cost an agent took back, as Decided by agents says what was decided. */
export const removesCharge = (usd: string) => `removes a ${usd} charge`;
/** Why a close waits when the working blueprint is not accepted: its modules gave feedback only, and the command that accepts it. */
export const blueprintToAccept = (hash: string) => {
  const accept = run`loopkit decide blueprint accept:${hash} --why <text>`;
  return `the working blueprint is ${NOT_ACCEPTED}, so its modules gave feedback that counts for nothing here; a person accepts it: ${said(accept)}`;
};
/** Who wrote the work, as doctor says it: each count, what conflicting and unknown mean, and the provenance source it read (`source`). */
export const authorship = (c: { agent: number; human: number; conflict: number; none: number }, source = "the provenance source") =>
  `lines written: by agents ${c.agent}, by people ${c.human}; conflicting ${c.conflict} (${source} says a person wrote them, loopkit's records say an agent); unknown ${c.none} (no author recorded)`;
/** What a module's mode means to a person: enforce stops a done, observe only reports. */
export const MODE = { enforce: "blocks done", observe: "reports only", off: "off" } as const;
/**
 * The blueprint lists modules, each by its own name (engine-tests, review); `check`, `review` and the others are the
 * kinds of module (owner, 2026-12-02). A person reads "module <name>" for an entry and "kind <kind>" for what it is.
 */
export const kindOf = (kind: string) => `kind ${kind}`;
export const KINDS = "kinds";
/** A module whose kind no code provides. */
export const noKind = (kind: string) => `no kind of module named ${kind}`;
/** A module's reason that is its kind's, said once under kinds. */
export const sameKind = (kind: string) => `the same as ${kindOf(kind)} above`;
/** A module of the blueprint as doctor shows it engaged: its kind, its triggers, its mode in words. */
export const engagedAs = (kind: string, on: string[], mode: keyof typeof MODE) => `(${kindOf(kind)}), on ${on.join(", ")}, ${MODE[mode]}`;
export const verified = (when: string) => `verified ${when}`;
export const VERIFYING = "verifying…";
/** Rework as the page says it, in words (owner, 2026-12-02): "88 rounds of findings sent back; 1 approach dropped". */
export const reworkSaid = (rounds: number, notUsed: number) => [...rounds ? [`${plural(rounds, "round")} of findings sent back`] : [],
  ...notUsed ? [`${plural(notUsed, "approach", "approaches")} dropped`] : []].join("; ") || "none";
/**
 * Where the time went, the Timeline's blocks (owner, Task 10d): agents working; waiting on you, from a Needs you item
 * to a person's answer; blocked, a refused close, a judge with no verdict or a blueprint not accepted until resolved;
 * idle, a gap with no records longer than 30 minutes outside those.
 */
export const SPENT = { working: "working", waiting: "waiting on you", blocked: "blocked", idle: "idle" } as const;
export type Spent = keyof typeof SPENT;
/** The Timeline's totals, each bucket that holds any time: "working 15h20m · waiting on you 2h10m · blocked 40m · idle 10h". */
export const spentSaid = (totals: Record<Spent, number>) =>
  (Object.keys(SPENT) as Spent[]).filter(k => totals[k] > 0).map(k => `${SPENT[k]} ${dur(totals[k])}`).join(" · ") || "no time recorded";
export const ERROR = "error (see /loopkit report)";

/** A judge's name: its row of the blueprint ("review" for the done-when review); a person's as theirs: "your review". */
export const judgeName = (j: Pick<Judgement, "judge">) => j.judge.kind === "person" ? `your ${rowName(j)}` : rowName(j);

/** A duration, coarse: "<1m", "12m", "1h40m", "3d4h". */
export const dur = (ms: number) => {
  const m = Math.round(ms / 60000);
  return m < 1 ? "<1m" : m < 60 ? `${m}m` : m < 2880 ? `${Math.floor(m / 60)}h${m % 60 ? `${m % 60}m` : ""}`
    : `${Math.floor(m / 1440)}d${Math.floor(m % 1440 / 60) ? `${Math.floor(m % 1440 / 60)}h` : ""}`;
};
export const ago = (ms: number) => ms < 60000 ? "just now" : `${dur(ms)} ago`;
/**
 * Time left (the Words table's "Left"), as "ETA ~2h" (owner, 2026-12-02), never more precise than it is: to 5 minutes
 * under an hour, 10 under two days, else the hour; never under 5 minutes.
 */
export const left = (ms: number) => {
  const step = ms < 3600000 ? 300000 : ms < 172800000 ? 600000 : 3600000;
  return `ETA ~${dur(Math.max(step, Math.round(ms / step) * step))}`;
};
/** A done-when line only a person's judgement delivers, as the outcome shows it. */
export const NEEDS_PERSON = "needs a person";
/** A line a model says is delivered that only a person's judgement delivers, for Needs you, with the command that answers it. */
export const waitsOnPerson = (line: string, text: Said) => {
  const deliver = run`loopkit review --person --delivered ${line}`;
  return `${line} waits on a person: a model's review says delivered, and only a person's delivers it: ${said(deliver)}\n${line} reads: ${quoted(text)}`;
};
/** Dollars as a person reads them: "$1,302.32". */
export const usd = (n: number) => `$${n.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
/** A record's time as a person reads it, in UTC: "2 Dec 01:31". */
export const when = (at: string) => { const d = new Date(at); return `${d.getUTCDate()} ${MONTHS[d.getUTCMonth()]} ${d.toISOString().slice(11, 16)}`; };
/** A removed charge in plain words: the charge, why, by whom, when. */
export const removedCharge = (w: { usd: number; why: Said; by: Said; at: string }) => `Removed a ${usd(w.usd)} charge: ${quoted(w.why)} — by ${quoted(w.by)}, ${when(w.at)}`;
/** A turn charged over the limit, for Needs you. */
export const overLimit = (charged: number, limit: number) => `A turn was charged ${usd(charged)} — more than the ${usd(limit)} limit; check it`;
/**
 * What a decision is about, said only where its path does not already say it: "" for 1.12.e20.k1 about 1.12.e20,
 * " about blueprint" for 1.k1 about the blueprint. The one place a decision names what it is about.
 */
export const aboutPart = (id: string, about: string) => id.startsWith(`${about}.`) ? "" : ` about ${about}`;
/**
 * What a decision is about, as shown: a record, a path, a line or a standing subject as it is (each a checked token);
 * a subject in words, quoted as theirs.
 */
export const subject = (about: Said) => { const s = subjectOf(about); return ID.test(s) || PATH.test(s) || STANDING.includes(s) ? s : quoted(about); };
/** A decision as the brief and the report list it: its path, what it is about where the path does not say, why, by whom. */
export const decisionLine = (d: { id: string; about: Said; what: Said; why?: Said; by: { name: Said } }) =>
  `${d.id}${aboutPart(d.id, subject(d.about))}: ${quoted(d.what)}; why: ${d.why === undefined ? "(none given)" : quoted(d.why)} (by ${quoted(d.by.name)})`;   // their words, quoted
/**
 * The hash a decision about the blueprint says it accepts (what reads accept:<hash>): record text, which a command takes
 * only when it is a full object hash (ACCEPT, run).
 */
const accepts = (about: Said, what: Said): Said | undefined =>
  subjectOf(about) === SUBJECT && raw(what).startsWith(acceptBlueprint("")) ? reword(what, w => w.slice(acceptBlueprint("").length)) : undefined;
/** A hash as one plain line names it: shortened when it is a full object hash (a checked token), else quoted as theirs. */
const hashShown = (hash: Said) => SAFE.hash(raw(hash)) ? shortHash(raw(hash)) : quoted(hash);
/**
 * A decision about a standing subject (the blueprint, the store, who is a person, who approves) by anyone but a person,
 * for Needs you: the command the owner answers it with comes first, alone on its line, since the line may be cut; who
 * decided and what, quoted as theirs, on the line under it. One that accepts the blueprint is answered by the command
 * that accepts it: confirming the decision would accept nothing.
 */
export const agentDecision = (id: string, by: Said, about: Said, what: Said) => {
  const hash = accepts(about, what);
  const answer = (hash !== undefined ? run`loopkit decide blueprint accept:${raw(hash)} --why <text>` : undefined) ?? run`loopkit decide ${id} confirm --why <text>`;
  return `decision ${id}${aboutPart(id, subject(about))}, for the owner to confirm or overturn: ${said(answer)}\nby ${quoted(by)}: ${quoted(what)}`;
};
/** The subject a decision about the blueprint names; old records say "floor" (records.ts subjectOf reads it as this). */
export const SUBJECT = "blueprint";
/** The blueprint file changed since its modules last judged, for Needs you, with the command that answers it. */
const ACCEPT_WHAT = run`loopkit decide blueprint <what> --why <text>`;
export const BLUEPRINT_CHANGED = `the blueprint changed; it takes effect once a person accepts it: ${ACCEPT_WHAT}`;
/** What a person's decision about the blueprint says to accept a working blueprint: its hash, named. */
export const acceptBlueprint = (hash: string) => `accept:${hash}`;
/** What a working blueprint changes against the one in use, in one line. */
export const blueprintChange = (added: string[], dropped: string[], changed: string[]) => [
  ...added.length ? [`adds ${added.join(", ")}`] : [], ...dropped.length ? [`drops ${dropped.join(", ")}`] : [],
  ...changed.length ? [`changes ${changed.join(", ")}`] : []].join("; ") || "the modules are the same; other settings differ";
/**
 * What judges instead when the blueprint accepted last cannot be read, by where the blueprint in use comes from: with no
 * base known, none does (the working blueprint gives feedback only).
 */
export const LOST_JUDGES = { accepted: "an earlier accepted blueprint", base: "the base's blueprint", none: "no blueprint" } as const;
/** An accepted blueprint that cannot be read any more, for Needs you: what judges instead, until a person accepts again. */
export const blueprintLost = (hash: string, judges: (typeof LOST_JUDGES)[keyof typeof LOST_JUDGES]) =>
  `the blueprint a person accepted last (hash ${hash}) cannot be read any more, so ${judges} judges; a person accepts the blueprint to use: ${ACCEPT_ANY}`;
/** Where the blueprint in use was accepted: its work item and the decision's path there. */
export const acceptedAt = (a: { item: string; path: string }) => `accepted in ${a.item} as ${a.path}`;
/**
 * A working blueprint that is not the blueprint in use, for Needs you: the command that accepts it (by its hash) first,
 * since a line may be cut; then what its modules do until then, what it changes, and where the one in use was accepted.
 */
export const blueprintDiffers = (what: string, hash: string, accepted?: { item: string; path: string }) => {
  const accept = run`loopkit decide blueprint accept:${hash} --why <text>`;
  return `the working blueprint differs from the blueprint in use; a person accepts it with ${said(accept)}; until then its modules give feedback and count for nothing (${what}${accepted ? `; the one in use was ${acceptedAt(accepted)}` : ""})`;
};
/** Where the blueprint in use comes from, as doctor says it, with what the base is (`base`, the adapter's words). */
export const blueprintFrom = (u: { from: "base" | "accepted" | "none"; config: { hash: string } | null; differs?: { hash: string }; lost?: string;
  accepted?: { item: string; path: string }; unread?: string[] }, base?: string) =>
  (u.from === "none" ? `none: no base is known and none was accepted${u.differs ? `; the working one (${u.differs.hash}) gives feedback only, until a person accepts it` : ""}`
  : `${u.from === "accepted" ? `the blueprint a person accepted last, ${u.config?.hash ?? "none"}${u.accepted ? `, ${acceptedAt(u.accepted)}` : ""}${u.differs ? `; the working one (${u.differs.hash}) differs and is not accepted` : ""}`
    : `the base's blueprint ${u.config?.hash ?? "(none: the base has no blueprint)"}${u.differs ? `; the working one (${u.differs.hash}) differs and is not accepted` : ""}`}${base ? `; base: ${base}` : ""}`)
  + (u.lost ? `; the blueprint accepted last (${u.lost}) cannot be read` : "")
  + (u.unread?.length ? `; work items not read for their acceptances: ${u.unread.join("; ")}` : "");
/**
 * The terms the other words rest on, each one meaning. The blueprint is the project's file of activated modules; the
 * required verification is the judgement modules it activates; a check is only the tool-decided kind of judgement,
 * never a review.
 */
export const TERMS = {
  module: "one entry of the blueprint, by its own name (engine-tests, review): a kind of module, engaged, with its triggers and settings",
  kind: "what a module is and the code behind it: check runs a program, review asks a model, person-review takes a person's",
  blueprint: "the project's file of activated modules: their evidence, their judgements and their triggers; a change to it takes effect once a person accepts it",
  "required verification": "the judgement modules the accepted blueprint activates: what every change must pass, with their limits",
  verification: "what the judgements say about the work; it covers checks, model reviews, person reviews and proofs",
  check: "a judgement a tool decides, pass or fail: a test run, a linter; a review is never a check",
  "model review": "a model reads the work and judges it against what was asked",
  "person review": "a person reads the work and judges it",
} as const;
/** A finding's weight (spec §10): important blocks; nit and pre-existing are shown under their word and block nothing. */
export const SEVERITY = { important: "important", nit: "nit", "pre-existing": "pre-existing" } as const;
/** A finding's weight as shown: nothing for important, else its word. */
export const weight = (severity?: string) => severity && severity !== SEVERITY.important ? `${severity}: ` : "";
/** What the worker is told when a row's findings change: the row, then each finding with its weight. */
export const deliverFindings = (row: string, fs: { text: Said; severity?: string }[]) =>
  [`${row}: not clean:`, ...fs.map(f => `  ${weight(f.severity)}${quoted(f.text)}`)].join("\n");
/** What the worker is told when a row with findings judges clean. */
export const cleanAgain = (row: string) => `${row}: clean again`;
/** What the orchestrator is told: whose work (the iteration, by its path and title, quoted as theirs: it reaches an agent) and which row is clean again. */
export const cleanAgainAt = (iteration: string, title: Said | undefined, row: string) => `${iteration}${title === undefined ? "" : ` ${quoted(title)}`}: ${row} clean again`;
/** What the worker is told when a row could not judge, for a reason not given last time. */
export const deliverUnchecked = (row: string, why: Said[]) => [`${row}: could not judge:`, ...why.map(w => `  ${quoted(w)}`)].join("\n");
/** A finding the row's angle addresses to the person, with its tag. */
export const deliverToPerson = (row: string, f: { text: Said; tag?: Said }) => `${row}: ${f.tag === undefined ? "" : `${quoted(f.tag)}: `}${quoted(f.text)}`;
/** A trigger a row lists that no host in use fires, as doctor marks it. */
export const NO_HOST = "fired by no host here";
/** A style opted into whose row found nothing to apply to, as doctor says it: "tdd: no modules of kind check". */
export const styleIdle = (style: string, uses: string) => `${style}: no modules of ${kindOf(uses)}`;
/** A host in use, as doctor lists it: what it fires of its own and the roles it carries to. */
export const hostSays = (h: { fires: string[]; channels: string[] }) =>
  `fires ${h.fires.join(", ") || "nothing of its own (loopkit fire reports any trigger)"}; carries to ${h.channels.join(", ") || "stdout"}`;

/** The same findings three judgements running, as off course says it. */
export const sameFailure = (where: string, judge: string) => `${where}: ${judge}: the same findings three times running`;

/** Where a thing sits in the work item, and how to open it: a record's id as a person sees it (paths.ts derives it). */
export const PATH_WORD = { word: "path", means: "where a thing sits in the work item, and how to open it", shownAs: "1.12.e20" } as const;
/** A path that names nothing, with the nearest prefix that does (or the root when none does). */
export const noPath = (path: string, near?: string, root?: string) =>
  `no ${path} in this work item; the nearest that exists is ${near ?? `none: the root is ${root ?? "not recorded"}`}`;
/** An input to `show` that is not a path at all. */
export const notAPath = (x: string) => `${x} is not a ${PATH_WORD.word}: try 1, 1.2, 1.2.e1, o1 or d1`;
/** What a thing is, as `loopkit show` names it. */
export const KIND = { outcome: "outcome version", iteration: "iteration", close: "close", evidence: "evidence", judgement: "judgement",
  decision: "decision", usage: "usage record", report: "report", line: "done-when line" } as const;
/** A report to the parent as every surface says it: what kind, to whom, when, and delivered or why not. */
export const reportedAs = (r: { what: string; to: Said; delivered: boolean; why?: Said }) =>
  `${r.what} to ${quoted(r.to)}: ${r.delivered ? "delivered" : `undelivered${r.why === undefined ? "" : `: ${quoted(r.why)}`}`}`;
/** What loopkit send says when it refuses, and what it sends at a finish. */
export const SEND = {
  kinds: (w: string) => `send takes blocker, decision, finish, live, signal, correction, feedback or ack, not ${w}`,
  badName: (n: string) => `refused: ${JSON.stringify(n)} is not a session name: letters, digits, spaces and - ' . _, at most 64, starting with a letter or digit`,
  notParent: (to: string, parent: string) => `refused, nothing sent: ${JSON.stringify(to)} is not this work item's parent; a report goes to its parent, ${parent}, alone (loopkit decide parent <session> --why <text> moves it)`,
  empty: "send needs a text",
  needsMerged: (what: string) => `send ${what} needs --merged <number or link>: the merged change, as the code host names it`,
  badChange: (c: string) => `refused, nothing sent: ${JSON.stringify(c)} is not a change: a number or an https link`,
  notAMerge: (what: string) => `send ${what} takes no --merged: only finish, live and signal name a merged change`,
  notAnAck: (what: string) => `send ${what} takes no --answers: only ack answers a report`,
  chainOpen: (change: string, lacks: string[]) => `merge ${change}: ${lacks.join(", ")}; a step's close waits for them: loopkit send live|signal <text> --merged ${change}; `
    + `a merge that never goes live, or has no signal to read, says why: loopkit send live --none <reason> --merged ${change}, loopkit send signal --none <reason> --merged ${change}`,
  noneAlone: "send --none takes the kind and the reason alone: send live|signal --none <reason> --merged <n>, no other text",
  needsText: "send takes a kind and its text: send <kind> <text>",
  noneNeedsReason: "send --none needs a reason: why the merge never went live, or has no signal to read",
  noneOnly: (what: string) => `send ${what} takes no --none: only a live or a signal says it did not happen`,
  notLive: (why: string) => `not live: ${why}`,
  noSignalWhy: (why: string) => `no signal: ${why}`,
  noLive: "no go-live",
  noSignal: "no signal reading",
  noFinish: (what: string, c: string) => `send ${what} refused, nothing sent: a go-live or a signal reading follows the finish of the same merge, and this work item has sent none for ${JSON.stringify(c)}`,
  noCodeHost: "send finish: no code host is wired here to read the change",
  notMerged: (why: string) => `send finish refused, nothing sent: ${why}`,
  unsafe: (why: string) => `send refused, nothing sent: the text ${why}`,
  noPlace: (what: string, why: string) => `send ${what} refused, nothing sent: ${why}`,
  handedOffTail: "is yours to remove",
  handedOff: (place: string) => `${place} ${SEND.handedOffTail}`,
  stays: (place: string) => `${place} stays with this goal: it goes on`,
  noTransport: "no transport is set here: the CLI reads LOOPKIT_SEND, a JSON list of words such as [\"ade\",\"send\"]",
  noDetail: "the transport did not say why",
  notKept: (held: string) => `the transport's answer ${held}; not kept`,
  undelivered: "not delivered; recorded as undelivered",
} as const;
/** The master plan check: a build step on a model that does not build. */
export const PLAN = {
  opusBuild: (step: string, line: number, model: string) => `line ${line}: step ${step} is a build step on ${model}; opus and fable design, diagnose and review, a sonnet (or haiku) builds: write its design first, then build it on sonnet`,
  ok: "master plan follows the model rule",
  usage: "plan --check <master plan file>",
} as const;
/** A session's page, and why its check fails. */
export const PAGES = {
  done: "done", needsYou: "needs you", findings: "findings", working: "working",
  noPage: (s: string) => `page ${JSON.stringify(s)} is missing: build it with loopkit page`,
  missing: (s: string, child: string) => `page ${JSON.stringify(s)} does not list its child ${JSON.stringify(child)}: rebuild it with loopkit page`,
  nowhere: (s: string, child: string) => `page ${JSON.stringify(s)} links its child ${JSON.stringify(child)}, which has no page`,
  stale: (s: string, asOf: string, e: { kind: string; at: string; ref: string }) =>
    `page ${JSON.stringify(s)} is out of date: as of ${asOf}, but ${e.kind} ${e.ref} at ${e.at} is newer by more than the lag; rebuild it with loopkit page`,
  unpublished: (s: string, published: string, asOf: string) =>
    `page ${JSON.stringify(s)} was published ${published}, older than the page (${asOf}) by more than the lag; publish it and run loopkit page --published <url>`,
  unparsed: (s: string, n: number, id: string | undefined, why: string) => `page ${JSON.stringify(s)} does not render: its script ${n}${id ? ` (${JSON.stringify(id)})` : ""} does not parse: ${why}.`,
  lacks: (s: string, what: string) => `page ${JSON.stringify(s)} lacks its ${what} section; rebuild it with loopkit page.`,
  noHtml: (s: string) => `page ${JSON.stringify(s)} has no HTML.`,
  emptyHtml: (s: string) => `page ${JSON.stringify(s)} has an empty HTML.`,
  unmarked: (s: string) => `page ${JSON.stringify(s)} has no data-loopkit marks: only its scripts were checked, not its sections`,
  oldPage: (s: string) => `page ${JSON.stringify(s)} has no data-loopkit marks, and was built before they existed: rebuild it with loopkit page`,
  otherType: (s: string, n: number, type: string) => `page ${JSON.stringify(s)}: script ${n} of type ${type} not checked`,
  notHere: (s: string, n: number) => `page ${JSON.stringify(s)}: script ${n} not checked here`,
  moduleUnchecked: (s: string, n: number) => `page ${JSON.stringify(s)}: module script ${n} not checked`,
  noFolder: "no pages folder is wired here",
  notYours: (s: string) => `only a session rebuilds its own page; this store holds none of ${JSON.stringify(s)}'s work items`,
  notOwnStore: (s: string) => `a page is built only by its own session, from a store holding its work, or by a session with no work items of its own in a store that holds none: this store holds work, none of it ${JSON.stringify(s)}'s; make your standing item first`,
  // fix: what the caller can do. decide: the refused session is the focused work item's (or the caller names its own), so move the item to the
  // terminal's session; new: item new names the terminal's session itself; none: the session is another's, no fix is named.
  notHost: (s: string, host: string, fix?: "decide" | "new") => `refused: ${JSON.stringify(s)} is not the terminal session ${JSON.stringify(host)}; a session's name is its ade (tmux) session's name, and only that session builds its page or is set on a work item; `
    + (fix === "decide" ? `to make this work item's session the terminal's, run: loopkit decide session ${host} --why <text>`
      : fix === "new" ? `name the terminal's session: --session ${host} (or leave --session out)` : `${JSON.stringify(s)} is claimed by another session`),
  notThisSession: (s: string, mine: string) => `only a session rebuilds its own page; ${JSON.stringify(s)} is not this session's (${JSON.stringify(mine)})`,
  notChild: (to: string) => `refused, nothing sent: ${JSON.stringify(to)} is not a child of this session; a correction goes to a child`,
  needsTo: (what: string) => `send ${what} needs --to <session>`,
  needsAnswers: "send ack needs --answers <page>/<item>/<path>: the report it answers",
  ackNotSender: (to: string, sender: string) => `refused, nothing sent: ${JSON.stringify(to)} did not send the report this answers; an ack goes to its sender, ${sender}`,
  unpaged: (why: string) => `page not rebuilt: ${why}`,
  answersNothing: (ref: string) => `refused, nothing sent: ${JSON.stringify(ref)} names no report sent to this session`,
  blocked: (why: string[]) => `refused, nothing sent: ${why.join("; ")}`,
} as const;
/** The parent and the last report, as the brief and the report show them. */
export const PARENT = { parent: "parent", last: "last report", none: "no parent: set one with loopkit decide parent <session> --why <text>", never: "none sent" };
/** `loopkit show`'s blocks, and the labels of a thing's details. */
export const SHOW = { up: "Up", details: "Details", parts: "Parts", setBy: "set by", under: "under", alternativeTo: "alternative to",
  started: "started", address: "address", hash: "hash", version: "version", note: "note", provenance: "provenance", unchecked: "unchecked",
  extra: "extra", evidence: "evidence", by: "by", about: "about", why: "why", links: "links", corrects: "corrects", ask: "ask", token: "token" } as const;

/**
 * A Needs you item as fields (Task 10c): what it is about (its kind, a chip), one plain line of what to do, the one
 * command that answers it, why, and the path it opens. `text` is the same row as one sentence, for the brief, the md
 * report and the terminal, and is what the status line counts.
 */
export type Need = { kind: keyof typeof NEED_KIND; what: string; command?: string; why: string; path?: string; text: string };
/** The chip a Needs you item wears. */
export const NEED_KIND = { approve: "approve", review: "review", decision: "decision", blueprint: "blueprint", records: "records", charge: "charge" } as const;
/**
 * The tokens a command a person copies may carry, each checked (security review, Task 10c): an agent writes decision
 * text, and the owner trusts Copy, so a command is never built from text that fails these. A hash is a full object id;
 * a path is the path grammar (paths.ts); an outcome version is o<n>. Anything else may only stand in the `--why <text>`
 * placeholder, which is never filled from records.
 */
export const SAFE = {
  hash: (x: string) => /^[0-9a-f]{40}$|^[0-9a-f]{64}$/.test(x),
  path: (x: string) => PATH.test(x),
  version: (x: string) => /^o\d+$/.test(x),
};
/** Said of a Needs you item whose record text fails those checks: it has no command, and why. */
export const MALFORMED = "its text is malformed, so there is no command to copy; read it, then answer it from your own terminal";
/** The command that accepts a blueprint by its hash; none for a hash that is not a full object id. */
const ACCEPT = (hash: string) => SAFE.hash(hash) ? run`loopkit decide blueprint accept:${hash} --why <text>` : undefined;
/** The same command with the hash left for the person to fill, said in a why, never copied. */
const ACCEPT_ANY = run`loopkit decide blueprint accept:<hash> --why <text>`;
/** A Needs you item's command, only when every token in it checked out; else its why says so. */
const withCommand = (n: Omit<Need, "command">, command: string | undefined): Need => command === "" ? n :   // "": none to give, nothing wrong
  command ? { ...n, command } : { ...n, why: `${n.why}; ${MALFORMED}` };
/** A long hash as one plain line names it, shortened in the middle: "8d68…f344"; the command carries it whole. */
export const shortHash = (h: string) => h.length > 12 ? `${h.slice(0, 4)}…${h.slice(-4)}` : h;
/** Each kind of Needs you item, in fields and as its sentence. */
export const NEED = {
  approve: (version: string): Need => {
    const approve = run`loopkit item approve --version ${version}`;
    return withCommand({ kind: "approve", what: `Approve ${outcomeName(version)}`,
      why: "done is judged against an approved outcome; only a person approves it, an agent cannot", path: version,
      text: `the outcome is not approved (version ${version}): the owner runs ${said(approve)}; an agent cannot` }, approve);
  },
  person: (line: string, text: Said): Need => withCommand({ kind: "review", what: `Review ${line} yourself: ${quoted(text)}`,
    why: "a model's review says it is delivered; only a person's review delivers this line", path: line, text: waitsOnPerson(line, text) },
    run`loopkit review --person --delivered ${line}`),
  decision: (id: string, by: Said, about: Said, what: Said): Need => {
    const hash = accepts(about, what);
    return hash !== undefined
      ? withCommand({ kind: "blueprint", what: `Accept the blueprint (hash ${hashShown(hash)})`, why: `${quoted(by)} decided to accept it (${id}); only a person accepts the blueprint`,
        path: id, text: agentDecision(id, by, about, what) }, run`${id}` && ACCEPT(raw(hash)))
      : withCommand({ kind: "decision", what: `Confirm or overturn a decision about ${subject(about)} by ${quoted(by)}: ${quoted(what)}`,
        why: `a decision about the ${subject(about)} waits on a person; one by ${quoted(by)} decides nothing there`, path: id, text: agentDecision(id, by, about, what) },
        run`loopkit decide ${id} confirm --why <text>`);
  },
  lost: (hash: string, judges: (typeof LOST_JUDGES)[keyof typeof LOST_JUDGES]): Need => ({ kind: "blueprint", what: `Accept a blueprint: the one accepted last (hash ${shortHash(hash)}) cannot be read`,
    why: `until a person accepts one, ${judges} judges; accept the blueprint to use by its hash: ${ACCEPT_ANY}`, text: blueprintLost(hash, judges) }),
  differs: (what: string, hash: string, accepted?: { item: string; path: string }): Need => withCommand({ kind: "blueprint", what: `Accept the blueprint (hash ${shortHash(hash)})`,
    why: `the working blueprint differs from the blueprint in use (${what}); until a person accepts it, its modules give feedback that counts for nothing${accepted ? `; the one in use was ${acceptedAt(accepted)}` : ""}`,
    text: blueprintDiffers(what, hash, accepted) }, ACCEPT(hash)),
  changed: (hash?: string): Need => withCommand({ kind: "blueprint", what: `Accept the changed blueprint${hash ? ` (hash ${shortHash(hash)})` : ""}`,
    why: "the blueprint changed; it takes effect once a person accepts it", text: BLUEPRINT_CHANGED }, hash === undefined ? "" : ACCEPT(hash)),   // no hash known: no command, and nothing malformed
  unreadable: (n: number): Need => ({ kind: "records", what: `${plural(n, "record")} cannot be read`, why: "they are in a shape this loopkit cannot read, so it leaves them out of everything it shows",
    text: `${n} unreadable records` }),
  charge: (id: string, charged: number, limit: number): Need => ({ kind: "charge", what: `Check a turn charged ${usd(charged)}`, why: `more than the ${usd(limit)} limit a turn may cost`,
    path: id, text: overLimit(charged, limit) }),
};

/**
 * An iteration's title as a phrase names it: the part before its first ": " ("Task 18" of "Task 18: 'required
 * checks' replaces ..."), or the whole title when it has none or that part is long.
 */
export const shortTitle = (title: Said) => reword(title, t => { const head = t.split(": ")[0]!; return head.length <= 24 ? head : t; });
/**
 * Who found a piece of unasked work, in words, for Off course: "found by the model review of Task 18" (owner, Task 19),
 * the iteration by its short title, quoted, or by its path when it has none.
 */
export const foundBy = (j: Pick<Judgement, "judge" | "iteration">, iterationTitle?: Said) =>
  `found by ${j.judge.kind === "person" ? `your ${rowName(j)}` : `the model review${rowName(j) === "review" ? "" : ` ${rowName(j)}`}`} of ${iterationTitle === undefined ? j.iteration : quoted(shortTitle(iterationTitle))}`;
/** Work judged while it could still change (uncommitted, say), for Look again. */
export const judgedMoving = (judge: string, why: Said) => `${judge} judged work that could still change (${quoted(why)})`;
/** Evidence whose author is in doubt, for Look again. */
export const authorInDoubt = (address: Said) => `${quoted(address)}: who wrote it is in doubt: its history says a person, loopkit's records say an agent`;

/**
 * Every sentence and label the report page shows of its own, so the page writes none (Task 10c review). `{x}` marks
 * where the page puts a value.
 */
export const PAGE = {
  skip: "Skip to the done-when lines", updated: "Updated {when} UTC", brand: BRAND.name,
  noscript: "This page draws the report with its script, which is off here. The same report as text: loopkit report",
  done: isDone(true), notDone: isDone(false), approved: approved(true), notApproved: approved(false),
  theme: { label: "Switch light or dark", title: "Theme: {theme}. Select to change.", system: "Auto", light: "Light", dark: "Dark" },
  outcome: "{version}, {approved}", workingOn: "Working on {path} {title}", etaTitle: "Time left for the work agents can do now",
  meter: "Done-when lines by state", filterLines: "Show lines by state", all: "All", noJudgement: "not judged yet", noLines: "No done-when lines yet.",
  judgedBy: "{judge}, {when}",
  needsSub: "Copy the command that answers each item. Open an item to see why.", nothingNeeds: "Nothing needs you",
  nothingNeedsSub: "No approval, decision or change is waiting on you.", opens: "Opens {path}",
  timeLeft: "Time left", etaSub: "For the work agents can do now", noEta: "No estimate yet", cost: "Cost", time: "Time", rework: "Rework",
  agentsSub: "These already count toward done. Overturn any of them with one command.", noAgents: "No agent decision is waiting to be looked at.",
  overturn: "Overturn", decidedBy: "By {by}, {when}", about: "about {about}", why: "Why: {why}",
  open: "Open", lastClosed: "Last closed", lastJudged: "{status}. Last: {judge}, {said}", notJudged: "{status}. Not judged yet",
  closedDone: "Closed done {when}: {why}", moreOpen: "{n} more open iterations are under Timeline.", onlyRoot: "Only the work item itself is open.",
  happened: "Timeline", happenedSub: "{iterations}; {judgements}, {sent} of them sent work back.", legendSpent: "Where the time went",
  legendIteration: "Iteration, open to closed", legendClean: "Verified ({n})", legendFindings: "With findings ({n})", legendCost: "Model cost, running total",
  costRising: "Model cost rising to {usd}", total: "total", openNow: "open", doneAt: "done {time}", noIterations: "No iteration below the work item yet.",
  records: "Records", filter: "Filter", nothingHere: "Nothing here yet.", noFindings: "No findings", workingTree: "working tree", removed: "removed", removes: "removes {path}",
  showAll: "Show all ({n})", showFewer: "Show fewer", copy: "Copy", copied: "Copied", copyFailed: "Select and copy", copyAria: "Copy: {text}", close: "Close",
  tabs: {
    attention: { label: "Open findings", intro: "Findings still open, newest first; then what to look at again.", head: ["Iteration", "Finding", "Judgement"] },
    verification: { label: "Verification", intro: "Every judgement, newest first: a check, a model review or a person review, and what it said.",
      head: ["Path", "Judge", "Result", "What it said", "When"], findings: "With findings" },
    evidence: { label: "Evidence", intro: "What was handed in to be judged, each at a fixed version where it has one.",
      head: ["Path", "Kind", "Address", "Version", "Note", "When"] },
    decisions: { label: "Decisions", intro: "Choices made along the way, newest first, with who made them.", head: ["Path", "Decision", "By", "When"] },
    offCourse: { label: "Off course", intro: "Work nobody asked for, lines a review contradicted, and the same findings three times running; by iteration, newest first." },
    cost: { label: "Cost", intro: "Each turn's model cost, newest first.", head: ["Path", "By", "Tokens", "Cost", "When"] },
  },
  kv: { state: "State", decidedBy: "Decided by", status: "Status", opened: "Opened", closed: "Closed", why: "Why", partOf: "Part of", parts: "Parts",
    alternatives: "Alternatives", judge: "Judge", result: "Result", iteration: "Iteration", when: "When", took: "Took", cost: "Cost", startedBy: "Started by",
    moving: "Could still change", says: "Says", kind: "Kind", address: "Address", version: "Version", added: "Added", note: "Note", wrote: "Who wrote it",
    provenance: "Lines written", tokens: "Tokens", removedBy: "Taken back by", removes: "Takes back", approved: "Approved", written: "Written" },
  kinds: { root: "The work item", close: "Close of iteration" },
  trace: { onLine: "Judgements on this line ({n})", seen: "Evidence these judgements saw ({n})", judgements: "Judgements ({n})", evidence: "Evidence ({n})",
    findings: "Findings ({n})", unasked: "Unasked work it saw ({n})", judged: "Evidence it judged ({n})", byFile: "Lines written, by file", judgedBy: "Judged by ({n})",
    versions: "All versions", noneYet: "None yet.", lineNoneYet: "None yet. A line is judged once evidence for it is handed in.",
    older: "{n} older ones are under Records.", unseen: "No judgement saw this evidence.", unreadable: "{path}: cannot be read", history: "no longer counts",
    says: "says {line} {word}", inIteration: "{judge} in {path}, {when}", openedBy: "{when} by {who}", closedAs: "{when}, {as} ({path})",
    linesBy: "{agent} in agent sessions, {people} named", yes: "yes", notYet: "not yet", noneGiven: "(none given)", authorConflict: "in doubt: its history says a person, loopkit's records say an agent",
    movingWhy: "the address does not name the version", takenBack: "yes, by {path}: {why}" },
  footer: "Drawn from the work item's records by loopkit report. Every path opens its record, for example {path}.",
} as const;

/** The status words the page draws its labels from, through the view. */
export const VOCABULARY = { line: LINE, verified: VERIFIED, mark: MARK, path: PATH_WORD, notAccepted: NOT_ACCEPTED, agents: TITLE.agents,
  title: TITLE, needKind: NEED_KIND, terms: TERMS, noVerdict: NO_VERDICT, kind: KIND, page: PAGE, spent: SPENT } as const;
