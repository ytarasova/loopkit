import { type Judgement } from "./records";
import { type Said } from "./said";
export { quoted } from "./said";
/**
 * The one builder of every `loopkit …` command a person may run or copy, on any surface (security review, Task 10c).
 * Its words are code; each value put in it must be a checked token (a stored id, a path, a line's id, an outcome
 * version o<n>, a full object hash), or there is no command: undefined. Record text never stands in a command; the
 * `--why <text>` placeholder is never filled from records.
 */
export declare const run: (words: TemplateStringsArray, ...values: string[]) => string | undefined;
/** A command in a sentence: the command, or the words that say its record text is malformed and there is none. */
export declare const said: (command: string | undefined) => string;
/** A status as shown: its word and its mark (with an ascii mark for terminals without the glyphs). */
export type Shown = {
    word: string;
    mark: string;
    ascii: string;
};
/**
 * What a judgement judged moved since: "out of date" (owner, 2026-12-02), always with its cause. The stored status
 * stays `stale`; a person never reads that word.
 */
export declare const OUT_OF_DATE = "out of date";
/** A done-when line's status. */
export declare const LINE: {
    readonly delivered: Shown;
    readonly "not-yet": Shown;
    readonly findings: Shown;
    readonly stale: Shown;
};
/** A judgement's, or an iteration's, verification. */
export declare const VERIFIED: {
    readonly clean: Shown;
    readonly findings: Shown;
    readonly stale: Shown;
    readonly unchecked: Shown;
    readonly "not-yet": Shown;
};
/**
 * Why a judgement is out of date, said after the word: what it judged changed, is gone, or new work came after it; a
 * person's review that saw no evidence judged nothing. A check was checked, any other judgement reviewed.
 */
export declare const outOfDateBecause: (why: "changed" | "gone" | "added" | "nothing", check: boolean) => string;
/** A status word with its cause where it has one: "out of date: the work changed since it was reviewed". */
export declare const withCause: (word: string, cause?: string) => string;
/** Other marks a screen draws beside a word. */
export declare const MARK: {
    readonly "needs-you": Shown;
    readonly "not-used": Shown;
    readonly ok: Shown;
    readonly info: Shown;
};
/**
 * Section titles, the same on every surface. The brief alone says NEEDS_OWNER: its reader is the agent, for whom
 * "Needs you" would name the wrong one.
 */
export declare const TITLE: {
    readonly ask: "Ask";
    readonly done: "Done when";
    readonly needs: "Needs you";
    readonly agents: "Decided by agents";
    readonly offCourse: "Off course";
    readonly where: "Where work is";
    readonly findings: "Open findings";
    readonly unaccepted: "Feedback, not yet accepted";
    readonly look: "Look again";
    readonly decisions: "Decisions";
    readonly recent: "Recently closed";
    readonly notUsed: "Closed, not used";
    readonly progress: "Progress";
    readonly numbers: "Numbers";
    readonly continue: "To continue";
    readonly reports: "Reports to the parent";
};
export declare const NEEDS_OWNER = "Needs the owner";
/** Whether the work item is done. */
export declare const isDone: (yes: boolean) => "done" | "not done";
/** An outcome version as a person names it: "outcome version 5" for the path o5; any other id as it is. */
export declare const outcomeName: (id: string) => string;
/** Where an iteration sits, as "Where work is" says it. */
export declare const PLACE: {
    readonly focused: "focused";
    readonly focusedNext: "focused, next";
    readonly under: "under";
    readonly next: "next";
    readonly also: "also open";
};
/** An iteration left open under one closed not used: it no longer counts, but it is not closed. */
export declare const UNUSED = "not used";
/** How an iteration closed, in words: "closed done" or "closed, not used". */
export declare const closedAs: (as: "done" | "not-used") => string;
/** loopkit's own mark and name: a loop. */
export declare const BRAND: {
    readonly mark: "↻";
    readonly ascii: "@";
    readonly name: "loopkit";
};
export declare const plural: (n: number, one: string, many?: string) => string;
export declare const approved: (yes: boolean) => "approved" | "not approved";
export declare const done: (delivered: number, total: number) => string;
/** The status line's page counts, each drawn only when not zero. */
export declare const PAGE_COUNT: {
    readonly outOfDate: (n: number) => string;
    readonly decisions: (n: number) => string;
    readonly handedOff: (n: number) => string;
};
export declare const needYou: (n: number) => string;
export declare const findings: (n: number) => string;
export declare const NOT_VERIFIED = "not verified";
/** What a judgement says when it could not judge (its tool missing, the model failing, nothing to read): a word that fits every judge, a review included. The stored status stays `unchecked`. */
export declare const NO_VERDICT = "no verdict";
export declare const plainReason: (text: Said) => Said;
/** A judgement of a working blueprint a person has not accepted: feedback that counts for nothing (§8.15). */
export declare const NOT_ACCEPTED = "not yet accepted";
/** Why a model module gives no verdict before any blueprint is accepted: the model is the accepted blueprint's alone. */
export declare const NO_ACCEPTED_MODEL = "no blueprint accepted yet, so no model is set";
/** A module of a working blueprint whose program no person accepted, listed and not run where no person drives loopkit. */
export declare const wouldRun: (name: string, program: string) => string;
/** What a person's decision about an agent's decision says to undo it. */
export declare const OVERTURN = "overturn";
/** A module whose judgement is feedback of a working blueprint not yet accepted, as `check` and `run` name it beside the one that counts. */
export declare const asFeedback: (name: string) => string;
/** What a person's overturn of an agent's decision undoes (derive's Decided effect), never more than it does. */
export type Undoes = {
    charge: number;
} | {
    unasked: number;
} | "line" | "none";
export declare const overturnDoes: (e: Undoes) => string;
/**
 * An agent's decision as Decided by agents lists it (owner, 2026-12-02), on two lines: what was decided and why, in the
 * agent's own words, quoted and marked as theirs, then when and its path; below, alone, the command that overturns it
 * and what that undoes.
 */
export declare const decidedByAgent: (d: {
    id: string;
    about: string;
    what: string;
    why?: string;
    by: string;
    at: string;
    effect: Undoes;
}) => string;
/** The one command that overturns a decision, or a cost taken back; none for an id that is not a checked token. */
export declare const overturnCommand: (id: string) => string | undefined;
/** The command that approves an outcome version, and the one that starts an iteration under the root. */
export declare const approveCommand: (version: string) => string | undefined;
export declare const iterStartCommand: (root: string) => string | undefined;
/** A cost an agent took back, as Decided by agents says what was decided. */
export declare const removesCharge: (usd: string) => string;
/** Why a close waits when the working blueprint is not accepted: its modules gave feedback only, and the command that accepts it. */
export declare const blueprintToAccept: (hash: string) => string;
/** Who wrote the work, as doctor says it: each count, what conflicting and unknown mean, and the provenance source it read (`source`). */
export declare const authorship: (c: {
    agent: number;
    human: number;
    conflict: number;
    none: number;
}, source?: string) => string;
/** What a module's mode means to a person: enforce stops a done, observe only reports. */
export declare const MODE: {
    readonly enforce: "blocks done";
    readonly observe: "reports only";
    readonly off: "off";
};
/**
 * The blueprint lists modules, each by its own name (engine-tests, review); `check`, `review` and the others are the
 * kinds of module (owner, 2026-12-02). A person reads "module <name>" for an entry and "kind <kind>" for what it is.
 */
export declare const kindOf: (kind: string) => string;
export declare const KINDS = "kinds";
/** A module whose kind no code provides. */
export declare const noKind: (kind: string) => string;
/** A module's reason that is its kind's, said once under kinds. */
export declare const sameKind: (kind: string) => string;
/** A module of the blueprint as doctor shows it engaged: its kind, its triggers, its mode in words. */
export declare const engagedAs: (kind: string, on: string[], mode: keyof typeof MODE) => string;
export declare const verified: (when: string) => string;
export declare const VERIFYING = "verifying\u2026";
/** Rework as the page says it, in words (owner, 2026-12-02): "88 rounds of findings sent back; 1 approach dropped". */
export declare const reworkSaid: (rounds: number, notUsed: number) => string;
/**
 * Where the time went, the Timeline's blocks (owner, Task 10d): agents working; waiting on you, from a Needs you item
 * to a person's answer; blocked, a refused close, a judge with no verdict or a blueprint not accepted until resolved;
 * idle, a gap with no records longer than 30 minutes outside those.
 */
export declare const SPENT: {
    readonly working: "working";
    readonly waiting: "waiting on you";
    readonly blocked: "blocked";
    readonly idle: "idle";
};
export type Spent = keyof typeof SPENT;
/** The Timeline's totals, each bucket that holds any time: "working 15h20m · waiting on you 2h10m · blocked 40m · idle 10h". */
export declare const spentSaid: (totals: Record<Spent, number>) => string;
export declare const ERROR = "error (see /loopkit report)";
/** A judge's name: its row of the blueprint ("review" for the done-when review); a person's as theirs: "your review". */
export declare const judgeName: (j: Pick<Judgement, "judge">) => string;
/** A duration, coarse: "<1m", "12m", "1h40m", "3d4h". */
export declare const dur: (ms: number) => string;
export declare const ago: (ms: number) => string;
/**
 * Time left (the Words table's "Left"), as "ETA ~2h" (owner, 2026-12-02), never more precise than it is: to 5 minutes
 * under an hour, 10 under two days, else the hour; never under 5 minutes.
 */
export declare const left: (ms: number) => string;
/** A done-when line only a person's judgement delivers, as the outcome shows it. */
export declare const NEEDS_PERSON = "needs a person";
/** A line a model says is delivered that only a person's judgement delivers, for Needs you, with the command that answers it. */
export declare const waitsOnPerson: (line: string, text: Said) => string;
/** Dollars as a person reads them: "$1,302.32". */
export declare const usd: (n: number) => string;
/** A record's time as a person reads it, in UTC: "2 Dec 01:31". */
export declare const when: (at: string) => string;
/** A removed charge in plain words: the charge, why, by whom, when. */
export declare const removedCharge: (w: {
    usd: number;
    why: Said;
    by: Said;
    at: string;
}) => string;
/** A turn charged over the limit, for Needs you. */
export declare const overLimit: (charged: number, limit: number) => string;
/**
 * What a decision is about, said only where its path does not already say it: "" for 1.12.e20.k1 about 1.12.e20,
 * " about blueprint" for 1.k1 about the blueprint. The one place a decision names what it is about.
 */
export declare const aboutPart: (id: string, about: string) => string;
/**
 * What a decision is about, as shown: a record, a path, a line or a standing subject as it is (each a checked token);
 * a subject in words, quoted as theirs.
 */
export declare const subject: (about: Said) => string;
/** A decision as the brief and the report list it: its path, what it is about where the path does not say, why, by whom. */
export declare const decisionLine: (d: {
    id: string;
    about: Said;
    what: Said;
    why?: Said;
    by: {
        name: Said;
    };
}) => string;
/**
 * A decision about a standing subject (the blueprint, the store, who is a person, who approves) by anyone but a person,
 * for Needs you: the command the owner answers it with comes first, alone on its line, since the line may be cut; who
 * decided and what, quoted as theirs, on the line under it. One that accepts the blueprint is answered by the command
 * that accepts it: confirming the decision would accept nothing.
 */
export declare const agentDecision: (id: string, by: Said, about: Said, what: Said) => string;
/** The subject a decision about the blueprint names; old records say "floor" (records.ts subjectOf reads it as this). */
export declare const SUBJECT = "blueprint";
export declare const BLUEPRINT_CHANGED: string;
/** What a person's decision about the blueprint says to accept a working blueprint: its hash, named. */
export declare const acceptBlueprint: (hash: string) => string;
/** What a working blueprint changes against the one in use, in one line. */
export declare const blueprintChange: (added: string[], dropped: string[], changed: string[]) => string;
/**
 * What judges instead when the blueprint accepted last cannot be read, by where the blueprint in use comes from: with no
 * base known, none does (the working blueprint gives feedback only).
 */
export declare const LOST_JUDGES: {
    readonly accepted: "an earlier accepted blueprint";
    readonly base: "the base's blueprint";
    readonly none: "no blueprint";
};
/** An accepted blueprint that cannot be read any more, for Needs you: what judges instead, until a person accepts again. */
export declare const blueprintLost: (hash: string, judges: (typeof LOST_JUDGES)[keyof typeof LOST_JUDGES]) => string;
/** Where the blueprint in use was accepted: its work item and the decision's path there. */
export declare const acceptedAt: (a: {
    item: string;
    path: string;
}) => string;
/**
 * A working blueprint that is not the blueprint in use, for Needs you: the command that accepts it (by its hash) first,
 * since a line may be cut; then what its modules do until then, what it changes, and where the one in use was accepted.
 */
export declare const blueprintDiffers: (what: string, hash: string, accepted?: {
    item: string;
    path: string;
}) => string;
/** Where the blueprint in use comes from, as doctor says it, with what the base is (`base`, the adapter's words). */
export declare const blueprintFrom: (u: {
    from: "base" | "accepted" | "none";
    config: {
        hash: string;
    } | null;
    differs?: {
        hash: string;
    };
    lost?: string;
    accepted?: {
        item: string;
        path: string;
    };
    unread?: string[];
}, base?: string) => string;
/**
 * The terms the other words rest on, each one meaning. The blueprint is the project's file of activated modules; the
 * required verification is the judgement modules it activates; a check is only the tool-decided kind of judgement,
 * never a review.
 */
export declare const TERMS: {
    readonly module: "one entry of the blueprint, by its own name (engine-tests, review): a kind of module, engaged, with its triggers and settings";
    readonly kind: "what a module is and the code behind it: check runs a program, review asks a model, person-review takes a person's";
    readonly blueprint: "the project's file of activated modules: their evidence, their judgements and their triggers; a change to it takes effect once a person accepts it";
    readonly "required verification": "the judgement modules the accepted blueprint activates: what every change must pass, with their limits";
    readonly verification: "what the judgements say about the work; it covers checks, model reviews, person reviews and proofs";
    readonly check: "a judgement a tool decides, pass or fail: a test run, a linter; a review is never a check";
    readonly "model review": "a model reads the work and judges it against what was asked";
    readonly "person review": "a person reads the work and judges it";
};
/** A finding's weight (spec §10): important blocks; nit and pre-existing are shown under their word and block nothing. */
export declare const SEVERITY: {
    readonly important: "important";
    readonly nit: "nit";
    readonly "pre-existing": "pre-existing";
};
/** A finding's weight as shown: nothing for important, else its word. */
export declare const weight: (severity?: string) => string;
/** What the worker is told when a row's findings change: the row, then each finding with its weight. */
export declare const deliverFindings: (row: string, fs: {
    text: Said;
    severity?: string;
}[]) => string;
/** What the worker is told when a row with findings judges clean. */
export declare const cleanAgain: (row: string) => string;
/** What the orchestrator is told: whose work (the iteration, by its path and title, quoted as theirs: it reaches an agent) and which row is clean again. */
export declare const cleanAgainAt: (iteration: string, title: Said | undefined, row: string) => string;
/** What the worker is told when a row could not judge, for a reason not given last time. */
export declare const deliverUnchecked: (row: string, why: Said[]) => string;
/** A finding the row's angle addresses to the person, with its tag. */
export declare const deliverToPerson: (row: string, f: {
    text: Said;
    tag?: Said;
}) => string;
/** A trigger a row lists that no host in use fires, as doctor marks it. */
export declare const NO_HOST = "fired by no host here";
/** A style opted into whose row found nothing to apply to, as doctor says it: "tdd: no modules of kind check". */
export declare const styleIdle: (style: string, uses: string) => string;
/** A host in use, as doctor lists it: what it fires of its own and the roles it carries to. */
export declare const hostSays: (h: {
    fires: string[];
    channels: string[];
}) => string;
/** The same findings three judgements running, as off course says it. */
export declare const sameFailure: (where: string, judge: string) => string;
/** Where a thing sits in the work item, and how to open it: a record's id as a person sees it (paths.ts derives it). */
export declare const PATH_WORD: {
    readonly word: "path";
    readonly means: "where a thing sits in the work item, and how to open it";
    readonly shownAs: "1.12.e20";
};
/** A path that names nothing, with the nearest prefix that does (or the root when none does). */
export declare const noPath: (path: string, near?: string, root?: string) => string;
/** An input to `show` that is not a path at all. */
export declare const notAPath: (x: string) => string;
/** What a thing is, as `loopkit show` names it. */
export declare const KIND: {
    readonly outcome: "outcome version";
    readonly iteration: "iteration";
    readonly close: "close";
    readonly evidence: "evidence";
    readonly judgement: "judgement";
    readonly decision: "decision";
    readonly usage: "usage record";
    readonly report: "report";
    readonly line: "done-when line";
};
/** A report to the parent as every surface says it: what kind, to whom, when, and delivered or why not. */
export declare const reportedAs: (r: {
    what: string;
    to: Said;
    delivered: boolean;
    why?: Said;
}) => string;
/** What loopkit send says when it refuses, and what it sends at a finish. */
export declare const SEND: {
    readonly kinds: (w: string) => string;
    readonly badName: (n: string) => string;
    readonly notParent: (to: string, parent: string) => string;
    readonly empty: "send needs a text";
    readonly needsMerged: (what: string) => string;
    readonly badChange: (c: string) => string;
    readonly notAMerge: (what: string) => string;
    readonly notAnAck: (what: string) => string;
    readonly chainOpen: (change: string, lacks: string[]) => string;
    readonly noneAlone: "send --none takes the kind and the reason alone: send live|signal --none <reason> --merged <n>, no other text";
    readonly needsText: "send takes a kind and its text: send <kind> <text>";
    readonly noneNeedsReason: "send --none needs a reason: why the merge never went live, or has no signal to read";
    readonly noneOnly: (what: string) => string;
    readonly notLive: (why: string) => string;
    readonly noSignalWhy: (why: string) => string;
    readonly noLive: "no go-live";
    readonly noSignal: "no signal reading";
    readonly noFinish: (what: string, c: string) => string;
    readonly noCodeHost: "send finish: no code host is wired here to read the change";
    readonly notMerged: (why: string) => string;
    readonly unsafe: (why: string) => string;
    readonly noPlace: (what: string, why: string) => string;
    readonly handedOffTail: "is yours to remove";
    readonly handedOff: (place: string) => string;
    readonly stays: (place: string) => string;
    readonly noTransport: "no transport is set here: the CLI reads LOOPKIT_SEND, a JSON list of words such as [\"ade\",\"send\"]";
    readonly noDetail: "the transport did not say why";
    readonly notKept: (held: string) => string;
    readonly undelivered: "not delivered; recorded as undelivered";
};
/** The master plan check: a build step on a model that does not build. */
export declare const PLAN: {
    readonly opusBuild: (step: string, line: number, model: string) => string;
    readonly ok: "master plan follows the model rule";
    readonly usage: "plan --check <master plan file>";
};
/** A session's page, and why its check fails. */
export declare const PAGES: {
    readonly done: "done";
    readonly needsYou: "needs you";
    readonly findings: "findings";
    readonly working: "working";
    readonly noPage: (s: string) => string;
    readonly missing: (s: string, child: string) => string;
    readonly nowhere: (s: string, child: string) => string;
    readonly stale: (s: string, asOf: string, e: {
        kind: string;
        at: string;
        ref: string;
    }) => string;
    readonly unpublished: (s: string, published: string, asOf: string) => string;
    readonly unparsed: (s: string, n: number, id: string | undefined, why: string) => string;
    readonly lacks: (s: string, what: string) => string;
    readonly noHtml: (s: string) => string;
    readonly emptyHtml: (s: string) => string;
    readonly unmarked: (s: string) => string;
    readonly oldPage: (s: string) => string;
    readonly otherType: (s: string, n: number, type: string) => string;
    readonly notHere: (s: string, n: number) => string;
    readonly moduleUnchecked: (s: string, n: number) => string;
    readonly noFolder: "no pages folder is wired here";
    readonly notYours: (s: string) => string;
    readonly notOwnStore: (s: string) => string;
    readonly notHost: (s: string, host: string, fix?: "decide" | "new") => string;
    readonly notThisSession: (s: string, mine: string) => string;
    readonly notChild: (to: string) => string;
    readonly needsTo: (what: string) => string;
    readonly needsAnswers: "send ack needs --answers <page>/<item>/<path>: the report it answers";
    readonly ackNotSender: (to: string, sender: string) => string;
    readonly unpaged: (why: string) => string;
    readonly answersNothing: (ref: string) => string;
    readonly blocked: (why: string[]) => string;
};
/** The parent and the last report, as the brief and the report show them. */
export declare const PARENT: {
    parent: string;
    last: string;
    none: string;
    never: string;
};
/** `loopkit show`'s blocks, and the labels of a thing's details. */
export declare const SHOW: {
    readonly up: "Up";
    readonly details: "Details";
    readonly parts: "Parts";
    readonly setBy: "set by";
    readonly under: "under";
    readonly alternativeTo: "alternative to";
    readonly started: "started";
    readonly address: "address";
    readonly hash: "hash";
    readonly version: "version";
    readonly note: "note";
    readonly provenance: "provenance";
    readonly unchecked: "unchecked";
    readonly extra: "extra";
    readonly evidence: "evidence";
    readonly by: "by";
    readonly about: "about";
    readonly why: "why";
    readonly links: "links";
    readonly corrects: "corrects";
    readonly ask: "ask";
    readonly token: "token";
};
/**
 * A Needs you item as fields (Task 10c): what it is about (its kind, a chip), one plain line of what to do, the one
 * command that answers it, why, and the path it opens. `text` is the same row as one sentence, for the brief, the md
 * report and the terminal, and is what the status line counts.
 */
export type Need = {
    kind: keyof typeof NEED_KIND;
    what: string;
    command?: string;
    why: string;
    path?: string;
    text: string;
};
/** The chip a Needs you item wears. */
export declare const NEED_KIND: {
    readonly approve: "approve";
    readonly review: "review";
    readonly decision: "decision";
    readonly blueprint: "blueprint";
    readonly records: "records";
    readonly charge: "charge";
};
/**
 * The tokens a command a person copies may carry, each checked (security review, Task 10c): an agent writes decision
 * text, and the owner trusts Copy, so a command is never built from text that fails these. A hash is a full object id;
 * a path is the path grammar (paths.ts); an outcome version is o<n>. Anything else may only stand in the `--why <text>`
 * placeholder, which is never filled from records.
 */
export declare const SAFE: {
    hash: (x: string) => boolean;
    path: (x: string) => boolean;
    version: (x: string) => boolean;
};
/** Said of a Needs you item whose record text fails those checks: it has no command, and why. */
export declare const MALFORMED = "its text is malformed, so there is no command to copy; read it, then answer it from your own terminal";
/** A long hash as one plain line names it, shortened in the middle: "8d68…f344"; the command carries it whole. */
export declare const shortHash: (h: string) => string;
/** Each kind of Needs you item, in fields and as its sentence. */
export declare const NEED: {
    approve: (version: string) => Need;
    person: (line: string, text: Said) => Need;
    decision: (id: string, by: Said, about: Said, what: Said) => Need;
    lost: (hash: string, judges: (typeof LOST_JUDGES)[keyof typeof LOST_JUDGES]) => Need;
    differs: (what: string, hash: string, accepted?: {
        item: string;
        path: string;
    }) => Need;
    changed: (hash?: string) => Need;
    unreadable: (n: number) => Need;
    charge: (id: string, charged: number, limit: number) => Need;
};
/**
 * An iteration's title as a phrase names it: the part before its first ": " ("Task 18" of "Task 18: 'required
 * checks' replaces ..."), or the whole title when it has none or that part is long.
 */
export declare const shortTitle: (title: Said) => Said;
/**
 * Who found a piece of unasked work, in words, for Off course: "found by the model review of Task 18" (owner, Task 19),
 * the iteration by its short title, quoted, or by its path when it has none.
 */
export declare const foundBy: (j: Pick<Judgement, "judge" | "iteration">, iterationTitle?: Said) => string;
/** Work judged while it could still change (uncommitted, say), for Look again. */
export declare const judgedMoving: (judge: string, why: Said) => string;
/** Evidence whose author is in doubt, for Look again. */
export declare const authorInDoubt: (address: Said) => string;
/**
 * Every sentence and label the report page shows of its own, so the page writes none (Task 10c review). `{x}` marks
 * where the page puts a value.
 */
export declare const PAGE: {
    readonly skip: "Skip to the done-when lines";
    readonly updated: "Updated {when} UTC";
    readonly brand: "loopkit";
    readonly noscript: "This page draws the report with its script, which is off here. The same report as text: loopkit report";
    readonly done: "done" | "not done";
    readonly notDone: "done" | "not done";
    readonly approved: "approved" | "not approved";
    readonly notApproved: "approved" | "not approved";
    readonly theme: {
        readonly label: "Switch light or dark";
        readonly title: "Theme: {theme}. Select to change.";
        readonly system: "Auto";
        readonly light: "Light";
        readonly dark: "Dark";
    };
    readonly outcome: "{version}, {approved}";
    readonly workingOn: "Working on {path} {title}";
    readonly etaTitle: "Time left for the work agents can do now";
    readonly meter: "Done-when lines by state";
    readonly filterLines: "Show lines by state";
    readonly all: "All";
    readonly noJudgement: "not judged yet";
    readonly noLines: "No done-when lines yet.";
    readonly judgedBy: "{judge}, {when}";
    readonly needsSub: "Copy the command that answers each item. Open an item to see why.";
    readonly nothingNeeds: "Nothing needs you";
    readonly nothingNeedsSub: "No approval, decision or change is waiting on you.";
    readonly opens: "Opens {path}";
    readonly timeLeft: "Time left";
    readonly etaSub: "For the work agents can do now";
    readonly noEta: "No estimate yet";
    readonly cost: "Cost";
    readonly time: "Time";
    readonly rework: "Rework";
    readonly agentsSub: "These already count toward done. Overturn any of them with one command.";
    readonly noAgents: "No agent decision is waiting to be looked at.";
    readonly overturn: "Overturn";
    readonly decidedBy: "By {by}, {when}";
    readonly about: "about {about}";
    readonly why: "Why: {why}";
    readonly open: "Open";
    readonly lastClosed: "Last closed";
    readonly lastJudged: "{status}. Last: {judge}, {said}";
    readonly notJudged: "{status}. Not judged yet";
    readonly closedDone: "Closed done {when}: {why}";
    readonly moreOpen: "{n} more open iterations are under Timeline.";
    readonly onlyRoot: "Only the work item itself is open.";
    readonly happened: "Timeline";
    readonly happenedSub: "{iterations}; {judgements}, {sent} of them sent work back.";
    readonly legendSpent: "Where the time went";
    readonly legendIteration: "Iteration, open to closed";
    readonly legendClean: "Verified ({n})";
    readonly legendFindings: "With findings ({n})";
    readonly legendCost: "Model cost, running total";
    readonly costRising: "Model cost rising to {usd}";
    readonly total: "total";
    readonly openNow: "open";
    readonly doneAt: "done {time}";
    readonly noIterations: "No iteration below the work item yet.";
    readonly records: "Records";
    readonly filter: "Filter";
    readonly nothingHere: "Nothing here yet.";
    readonly noFindings: "No findings";
    readonly workingTree: "working tree";
    readonly removed: "removed";
    readonly removes: "removes {path}";
    readonly showAll: "Show all ({n})";
    readonly showFewer: "Show fewer";
    readonly copy: "Copy";
    readonly copied: "Copied";
    readonly copyFailed: "Select and copy";
    readonly copyAria: "Copy: {text}";
    readonly close: "Close";
    readonly tabs: {
        readonly attention: {
            readonly label: "Open findings";
            readonly intro: "Findings still open, newest first; then what to look at again.";
            readonly head: readonly ["Iteration", "Finding", "Judgement"];
        };
        readonly verification: {
            readonly label: "Verification";
            readonly intro: "Every judgement, newest first: a check, a model review or a person review, and what it said.";
            readonly head: readonly ["Path", "Judge", "Result", "What it said", "When"];
            readonly findings: "With findings";
        };
        readonly evidence: {
            readonly label: "Evidence";
            readonly intro: "What was handed in to be judged, each at a fixed version where it has one.";
            readonly head: readonly ["Path", "Kind", "Address", "Version", "Note", "When"];
        };
        readonly decisions: {
            readonly label: "Decisions";
            readonly intro: "Choices made along the way, newest first, with who made them.";
            readonly head: readonly ["Path", "Decision", "By", "When"];
        };
        readonly offCourse: {
            readonly label: "Off course";
            readonly intro: "Work nobody asked for, lines a review contradicted, and the same findings three times running; by iteration, newest first.";
        };
        readonly cost: {
            readonly label: "Cost";
            readonly intro: "Each turn's model cost, newest first.";
            readonly head: readonly ["Path", "By", "Tokens", "Cost", "When"];
        };
    };
    readonly kv: {
        readonly state: "State";
        readonly decidedBy: "Decided by";
        readonly status: "Status";
        readonly opened: "Opened";
        readonly closed: "Closed";
        readonly why: "Why";
        readonly partOf: "Part of";
        readonly parts: "Parts";
        readonly alternatives: "Alternatives";
        readonly judge: "Judge";
        readonly result: "Result";
        readonly iteration: "Iteration";
        readonly when: "When";
        readonly took: "Took";
        readonly cost: "Cost";
        readonly startedBy: "Started by";
        readonly moving: "Could still change";
        readonly says: "Says";
        readonly kind: "Kind";
        readonly address: "Address";
        readonly version: "Version";
        readonly added: "Added";
        readonly note: "Note";
        readonly wrote: "Who wrote it";
        readonly provenance: "Lines written";
        readonly tokens: "Tokens";
        readonly removedBy: "Taken back by";
        readonly removes: "Takes back";
        readonly approved: "Approved";
        readonly written: "Written";
    };
    readonly kinds: {
        readonly root: "The work item";
        readonly close: "Close of iteration";
    };
    readonly trace: {
        readonly onLine: "Judgements on this line ({n})";
        readonly seen: "Evidence these judgements saw ({n})";
        readonly judgements: "Judgements ({n})";
        readonly evidence: "Evidence ({n})";
        readonly findings: "Findings ({n})";
        readonly unasked: "Unasked work it saw ({n})";
        readonly judged: "Evidence it judged ({n})";
        readonly byFile: "Lines written, by file";
        readonly judgedBy: "Judged by ({n})";
        readonly versions: "All versions";
        readonly noneYet: "None yet.";
        readonly lineNoneYet: "None yet. A line is judged once evidence for it is handed in.";
        readonly older: "{n} older ones are under Records.";
        readonly unseen: "No judgement saw this evidence.";
        readonly unreadable: "{path}: cannot be read";
        readonly history: "no longer counts";
        readonly says: "says {line} {word}";
        readonly inIteration: "{judge} in {path}, {when}";
        readonly openedBy: "{when} by {who}";
        readonly closedAs: "{when}, {as} ({path})";
        readonly linesBy: "{agent} in agent sessions, {people} named";
        readonly yes: "yes";
        readonly notYet: "not yet";
        readonly noneGiven: "(none given)";
        readonly authorConflict: "in doubt: its history says a person, loopkit's records say an agent";
        readonly movingWhy: "the address does not name the version";
        readonly takenBack: "yes, by {path}: {why}";
    };
    readonly footer: "Drawn from the work item's records by loopkit report. Every path opens its record, for example {path}.";
};
/** The status words the page draws its labels from, through the view. */
export declare const VOCABULARY: {
    readonly line: {
        readonly delivered: Shown;
        readonly "not-yet": Shown;
        readonly findings: Shown;
        readonly stale: Shown;
    };
    readonly verified: {
        readonly clean: Shown;
        readonly findings: Shown;
        readonly stale: Shown;
        readonly unchecked: Shown;
        readonly "not-yet": Shown;
    };
    readonly mark: {
        readonly "needs-you": Shown;
        readonly "not-used": Shown;
        readonly ok: Shown;
        readonly info: Shown;
    };
    readonly path: {
        readonly word: "path";
        readonly means: "where a thing sits in the work item, and how to open it";
        readonly shownAs: "1.12.e20";
    };
    readonly notAccepted: "not yet accepted";
    readonly agents: "Decided by agents";
    readonly title: {
        readonly ask: "Ask";
        readonly done: "Done when";
        readonly needs: "Needs you";
        readonly agents: "Decided by agents";
        readonly offCourse: "Off course";
        readonly where: "Where work is";
        readonly findings: "Open findings";
        readonly unaccepted: "Feedback, not yet accepted";
        readonly look: "Look again";
        readonly decisions: "Decisions";
        readonly recent: "Recently closed";
        readonly notUsed: "Closed, not used";
        readonly progress: "Progress";
        readonly numbers: "Numbers";
        readonly continue: "To continue";
        readonly reports: "Reports to the parent";
    };
    readonly needKind: {
        readonly approve: "approve";
        readonly review: "review";
        readonly decision: "decision";
        readonly blueprint: "blueprint";
        readonly records: "records";
        readonly charge: "charge";
    };
    readonly terms: {
        readonly module: "one entry of the blueprint, by its own name (engine-tests, review): a kind of module, engaged, with its triggers and settings";
        readonly kind: "what a module is and the code behind it: check runs a program, review asks a model, person-review takes a person's";
        readonly blueprint: "the project's file of activated modules: their evidence, their judgements and their triggers; a change to it takes effect once a person accepts it";
        readonly "required verification": "the judgement modules the accepted blueprint activates: what every change must pass, with their limits";
        readonly verification: "what the judgements say about the work; it covers checks, model reviews, person reviews and proofs";
        readonly check: "a judgement a tool decides, pass or fail: a test run, a linter; a review is never a check";
        readonly "model review": "a model reads the work and judges it against what was asked";
        readonly "person review": "a person reads the work and judges it";
    };
    readonly noVerdict: "no verdict";
    readonly kind: {
        readonly outcome: "outcome version";
        readonly iteration: "iteration";
        readonly close: "close";
        readonly evidence: "evidence";
        readonly judgement: "judgement";
        readonly decision: "decision";
        readonly usage: "usage record";
        readonly report: "report";
        readonly line: "done-when line";
    };
    readonly page: {
        readonly skip: "Skip to the done-when lines";
        readonly updated: "Updated {when} UTC";
        readonly brand: "loopkit";
        readonly noscript: "This page draws the report with its script, which is off here. The same report as text: loopkit report";
        readonly done: "done" | "not done";
        readonly notDone: "done" | "not done";
        readonly approved: "approved" | "not approved";
        readonly notApproved: "approved" | "not approved";
        readonly theme: {
            readonly label: "Switch light or dark";
            readonly title: "Theme: {theme}. Select to change.";
            readonly system: "Auto";
            readonly light: "Light";
            readonly dark: "Dark";
        };
        readonly outcome: "{version}, {approved}";
        readonly workingOn: "Working on {path} {title}";
        readonly etaTitle: "Time left for the work agents can do now";
        readonly meter: "Done-when lines by state";
        readonly filterLines: "Show lines by state";
        readonly all: "All";
        readonly noJudgement: "not judged yet";
        readonly noLines: "No done-when lines yet.";
        readonly judgedBy: "{judge}, {when}";
        readonly needsSub: "Copy the command that answers each item. Open an item to see why.";
        readonly nothingNeeds: "Nothing needs you";
        readonly nothingNeedsSub: "No approval, decision or change is waiting on you.";
        readonly opens: "Opens {path}";
        readonly timeLeft: "Time left";
        readonly etaSub: "For the work agents can do now";
        readonly noEta: "No estimate yet";
        readonly cost: "Cost";
        readonly time: "Time";
        readonly rework: "Rework";
        readonly agentsSub: "These already count toward done. Overturn any of them with one command.";
        readonly noAgents: "No agent decision is waiting to be looked at.";
        readonly overturn: "Overturn";
        readonly decidedBy: "By {by}, {when}";
        readonly about: "about {about}";
        readonly why: "Why: {why}";
        readonly open: "Open";
        readonly lastClosed: "Last closed";
        readonly lastJudged: "{status}. Last: {judge}, {said}";
        readonly notJudged: "{status}. Not judged yet";
        readonly closedDone: "Closed done {when}: {why}";
        readonly moreOpen: "{n} more open iterations are under Timeline.";
        readonly onlyRoot: "Only the work item itself is open.";
        readonly happened: "Timeline";
        readonly happenedSub: "{iterations}; {judgements}, {sent} of them sent work back.";
        readonly legendSpent: "Where the time went";
        readonly legendIteration: "Iteration, open to closed";
        readonly legendClean: "Verified ({n})";
        readonly legendFindings: "With findings ({n})";
        readonly legendCost: "Model cost, running total";
        readonly costRising: "Model cost rising to {usd}";
        readonly total: "total";
        readonly openNow: "open";
        readonly doneAt: "done {time}";
        readonly noIterations: "No iteration below the work item yet.";
        readonly records: "Records";
        readonly filter: "Filter";
        readonly nothingHere: "Nothing here yet.";
        readonly noFindings: "No findings";
        readonly workingTree: "working tree";
        readonly removed: "removed";
        readonly removes: "removes {path}";
        readonly showAll: "Show all ({n})";
        readonly showFewer: "Show fewer";
        readonly copy: "Copy";
        readonly copied: "Copied";
        readonly copyFailed: "Select and copy";
        readonly copyAria: "Copy: {text}";
        readonly close: "Close";
        readonly tabs: {
            readonly attention: {
                readonly label: "Open findings";
                readonly intro: "Findings still open, newest first; then what to look at again.";
                readonly head: readonly ["Iteration", "Finding", "Judgement"];
            };
            readonly verification: {
                readonly label: "Verification";
                readonly intro: "Every judgement, newest first: a check, a model review or a person review, and what it said.";
                readonly head: readonly ["Path", "Judge", "Result", "What it said", "When"];
                readonly findings: "With findings";
            };
            readonly evidence: {
                readonly label: "Evidence";
                readonly intro: "What was handed in to be judged, each at a fixed version where it has one.";
                readonly head: readonly ["Path", "Kind", "Address", "Version", "Note", "When"];
            };
            readonly decisions: {
                readonly label: "Decisions";
                readonly intro: "Choices made along the way, newest first, with who made them.";
                readonly head: readonly ["Path", "Decision", "By", "When"];
            };
            readonly offCourse: {
                readonly label: "Off course";
                readonly intro: "Work nobody asked for, lines a review contradicted, and the same findings three times running; by iteration, newest first.";
            };
            readonly cost: {
                readonly label: "Cost";
                readonly intro: "Each turn's model cost, newest first.";
                readonly head: readonly ["Path", "By", "Tokens", "Cost", "When"];
            };
        };
        readonly kv: {
            readonly state: "State";
            readonly decidedBy: "Decided by";
            readonly status: "Status";
            readonly opened: "Opened";
            readonly closed: "Closed";
            readonly why: "Why";
            readonly partOf: "Part of";
            readonly parts: "Parts";
            readonly alternatives: "Alternatives";
            readonly judge: "Judge";
            readonly result: "Result";
            readonly iteration: "Iteration";
            readonly when: "When";
            readonly took: "Took";
            readonly cost: "Cost";
            readonly startedBy: "Started by";
            readonly moving: "Could still change";
            readonly says: "Says";
            readonly kind: "Kind";
            readonly address: "Address";
            readonly version: "Version";
            readonly added: "Added";
            readonly note: "Note";
            readonly wrote: "Who wrote it";
            readonly provenance: "Lines written";
            readonly tokens: "Tokens";
            readonly removedBy: "Taken back by";
            readonly removes: "Takes back";
            readonly approved: "Approved";
            readonly written: "Written";
        };
        readonly kinds: {
            readonly root: "The work item";
            readonly close: "Close of iteration";
        };
        readonly trace: {
            readonly onLine: "Judgements on this line ({n})";
            readonly seen: "Evidence these judgements saw ({n})";
            readonly judgements: "Judgements ({n})";
            readonly evidence: "Evidence ({n})";
            readonly findings: "Findings ({n})";
            readonly unasked: "Unasked work it saw ({n})";
            readonly judged: "Evidence it judged ({n})";
            readonly byFile: "Lines written, by file";
            readonly judgedBy: "Judged by ({n})";
            readonly versions: "All versions";
            readonly noneYet: "None yet.";
            readonly lineNoneYet: "None yet. A line is judged once evidence for it is handed in.";
            readonly older: "{n} older ones are under Records.";
            readonly unseen: "No judgement saw this evidence.";
            readonly unreadable: "{path}: cannot be read";
            readonly history: "no longer counts";
            readonly says: "says {line} {word}";
            readonly inIteration: "{judge} in {path}, {when}";
            readonly openedBy: "{when} by {who}";
            readonly closedAs: "{when}, {as} ({path})";
            readonly linesBy: "{agent} in agent sessions, {people} named";
            readonly yes: "yes";
            readonly notYet: "not yet";
            readonly noneGiven: "(none given)";
            readonly authorConflict: "in doubt: its history says a person, loopkit's records say an agent";
            readonly movingWhy: "the address does not name the version";
            readonly takenBack: "yes, by {path}: {why}";
        };
        readonly footer: "Drawn from the work item's records by loopkit report. Every path opens its record, for example {path}.";
    };
    readonly spent: {
        readonly working: "working";
        readonly waiting: "waiting on you";
        readonly blocked: "blocked";
        readonly idle: "idle";
    };
};
