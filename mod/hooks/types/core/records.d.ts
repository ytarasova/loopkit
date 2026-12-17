import type { Finding, JudgeKind } from "./module";
import type { Ports } from "./ports";
import { type Said, type Unsaid } from "./said";
/** A path: 1, 1.12, 1.12.e20.k1, o1, o1.k1, d7, d7.k1 (paths.ts derives them; defined here, where records are checked). */
export declare const PATH: RegExp;
export type Actor = {
    kind: "agent" | "person" | "loopkit";
    name: Said;
    model?: string;
    session?: string;
};
/** Who writes a record, as the CLI and the mod know them: an actor before it is read. */
export type Writer = Unsaid<Actor>;
type Base = {
    id: string;
    at: string;
    by: Actor;
    why?: Said;
    links: string[];
};
export type Line = {
    id: string;
    text: Said;
    set: string;
    needs?: "person";
};
export type Outcome = Base & {
    kind: "outcome";
    item: string;
    ask: Said;
    lines: Line[];
    approved: boolean;
    parent?: Said;
    session?: Said;
};
export type Iteration = Base & {
    kind: "iteration";
    item: string;
    title: Said;
    parents: string[];
    alternativeTo?: string;
};
export type Close = Base & {
    kind: "close";
    iteration: string;
    as: "done" | "not-used";
};
export type Evidence = Base & {
    kind: "evidence";
    iteration: string;
    what: Said;
    address: Said;
    hash: string;
    version?: Said;
    provenance?: {
        source: Said;
        note: Said;
        wrote?: "agent" | "human";
    } | "unchecked";
};
export type Says = {
    id: string;
    says: "delivered" | "not-yet" | "contradicted";
};
/** A finding as read: its text and tag are theirs. */
export type ReadFinding = Omit<Finding, "text" | "tag"> & {
    text: Said;
    tag?: Said;
};
export type Judgement = Base & {
    kind: "judgement";
    iteration: string;
    judge: {
        kind: JudgeKind;
        name: string;
    };
    status: "clean" | "findings" | "unchecked";
    findings: (Said | ReadFinding)[];
    evidence: string[];
    lines: Says[];
    extras: Said[];
    unpinned?: Said;
    blueprint?: string;
    floor?: string;
    startedBy?: "agent" | "person" | "loopkit";
    trigger?: string;
    mode?: "observe";
    ms: number;
    costUsd?: number;
};
/** A judgement's findings, each as a Finding: an old one, stored as text, is `{ text }`. */
export declare const findingsOf: (j: Pick<Judgement, "findings">) => ReadFinding[];
/** The blueprint row a judgement answers: its judge's name; a person's review recorded as "person review" answers "review". */
export declare const rowName: (j: Pick<Judgement, "judge">) => string;
/** The hash of the blueprint a judgement ran under: new records say `blueprint`, old ones `floor`. */
export declare const blueprintOf: (j: Pick<Judgement, "blueprint" | "floor">) => string | undefined;
type Taken = Pick<Judgement, "mode" | "blueprint" | "floor">;
/**
 * Two judgements of one module's runs: both taken in observe under one blueprint, or neither in observe. A working
 * blueprint's module runs in observe beside the one in use of the same name; neither is the other's previous run.
 */
export declare const alike: (a: Taken, b: Taken) => boolean;
/** A judgement of a working blueprint no person has accepted (§8.15): taken in observe under a blueprint not the one in use. */
export declare const unaccepted: (j: Taken, inUse?: string) => boolean;
/** The subject of a decision as read: an old record about `floor` is about `blueprint`; records are never rewritten. */
export declare const subjectOf: (about: Said | string) => string;
/**
 * A judgement's status as it counts for status, the close and rework (spec §8 rule 6): findings of which none is
 * important count as clean. An old finding, with no severity, is important.
 */
export declare const counts: (j: Pick<Judgement, "status" | "findings">) => Judgement["status"];
/** The address of the base tree: the evidence of a baseline run, a row run once on the base to tell a pre-existing finding. */
export declare const BASE = "base:";
/** The ids of the baseline runs among these records: judgements of the base tree. They judge no iteration and reach no one. */
export declare function baselines(records: LkRecord[]): Set<string>;
/**
 * The standing subjects (spec §8 rule 7): a decision about one by anyone but a person stays under Needs you until a
 * person's decision about the same subject follows it, whatever its iteration's state.
 */
export declare const STANDING: string[];
export type Decision = Base & {
    kind: "decision";
    about: Said;
    what: Said;
};
export type Usage = Base & {
    kind: "usage";
    item: string;
    tokens: number;
    costUsd: number;
    corrects?: string;
};
/** What a work item reports to its parent (loopkit send). */
export declare const REPORTS: readonly ["blocker", "decision", "finish", "live", "signal", "correction", "feedback", "ack"];
/**
 * The kinds that go to the parent alone: a blocker, a decision, and a merge (its finish, its go-live, its signal
 * reading). A correction goes to a child, feedback to anyone, an ack to whoever sent what it answers.
 */
export declare const UP: readonly ["blocker", "decision", "finish", "live", "signal"];
/** The kinds that name the merge they are about (`change`). */
export declare const OF_MERGE: readonly ["finish", "live", "signal"];
/** A report as another page names it: `<page>/<item>/<path>`, the page being the sender's session. */
export declare const REPORT_REF: RegExp;
/** A change as the code host names it: a number or a link. */
export declare const CHANGE: RegExp;
export type Report = Base & {
    kind: "report";
    to: Said;
    what: typeof REPORTS[number];
    text: Said;
    delivered: boolean;
    answers?: string;
    change?: string;
    none?: boolean;
};
export type LkRecord = Outcome | Iteration | Close | Evidence | Judgement | Decision | Usage | Report;
/** A stored id as newId makes it, whole; the first records had no random part. */
export declare const ID: RegExp;
/**
 * Who a record is by, as the actor adapter writes it (Task 10d): an agent's name (agent, a host's name, an agent id) or a
 * person's from their login or LOOPKIT_NAME: letters of any script, digits, spaces and - ' . _, at most 64. No control,
 * bidi or format character, and none of ; | ` $ < > [ ] or any other mark a command or Markdown acts on.
 */
export declare const NAME: RegExp;
/** A judge's name: a blueprint module's (blueprint.ts refuses a module named otherwise), or an old "person review". */
export declare const MODULE_NAME: RegExp;
/**
 * One field of a record as the reader checks it: whether a value is of its shape, values that are not (a forgery for
 * each way the field can be wrong, which the schema's test writes into a record to see it refused), and its own fields
 * or its elements' where it holds more.
 */
export type Field = {
    ok: (x: unknown) => boolean;
    forged: unknown[];
    fields?: Record<string, Field>;
    each?: Field;
    optional?: true;
};
/** A cost in US dollars, one record's: at most $10,000. */
export declare const USD_MAX = 10000;
/** The fields every record has, whatever its kind. */
export declare const COMMON: Record<string, Field>;
/**
 * Every field of every kind, each checked (Task 10d, security review): not only ids and text, but every value whose
 * type is a closed set (a status, a severity, what a judgement says of a line, a kind of actor), every time and every
 * number, so no forged value reaches a surface as loopkit's own word and none crashes one. A field not listed (an old
 * record's `baselineUsd`) is ignored; a record whose listed field fails is unreadable.
 */
export declare const SCHEMA: Record<LkRecord["kind"], Record<string, Field>>;
/** The session a work item reports to. */
export declare const parentOf: (records: LkRecord[]) => Said | undefined;
/** The session that works a work item, which names its page. */
export declare const sessionOf: (records: LkRecord[]) => Said | undefined;
/**
 * Why a record cannot be read, or undefined when it can: the first field, of its kind's schema and the fields every
 * record has, that is not of its shape. A record that fails is unreadable: skipped and counted, which Needs you shows.
 * `append` refuses to write one.
 */
export declare function unreadable(x: unknown): string | undefined;
export declare const isRecord: (x: unknown) => x is LkRecord;
/**
 * `${kind[0]}-${base36 ms}-${n}-${two random base36}`; n = records already in the store + the record's index in its batch.
 * The random part keeps two writers in the same instant (two items, same n) from sharing an id.
 */
export declare function newId(kind: LkRecord["kind"], now: Date, n: number): string;
/** A record as written before it is stamped: no id, time or links yet; `by` only when not the batch's. */
export type Draft<R extends LkRecord> = R extends LkRecord ? Unsaid<Omit<R, "id" | "at" | "by" | "links">> & {
    links?: string[];
    by?: Writer;
} : never;
/**
 * The one place records are stamped and appended: one batch, its ids numbered from the store as it is now, one time.
 * `make` gets the new ids first, for records that name each other. Each record is by `by`, unless its draft names one.
 * A record the reader would refuse is never written: the batch is refused, saying why.
 */
export declare function append<R extends LkRecord>(ports: Pick<Ports, "store" | "now" | "actor">, to: string, kinds: R["kind"][], make: (ids: string[]) => Draft<R>[], by?: Writer): Promise<R[]>;
export {};
