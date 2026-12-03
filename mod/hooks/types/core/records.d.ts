import type { Finding, JudgeKind } from "./module";
import type { Ports } from "./ports";
/** A path: 1, 1.12, 1.12.e20.k1, o1, o1.k1, d7, d7.k1 (paths.ts derives them; defined here, where records are checked). */
export declare const PATH: RegExp;
export type Actor = {
    kind: "agent" | "person" | "loopkit";
    name: string;
    model?: string;
    session?: string;
};
type Base = {
    id: string;
    at: string;
    by: Actor;
    why?: string;
    links: string[];
};
export type Line = {
    id: string;
    text: string;
    set: string;
    needs?: "person";
};
export type Outcome = Base & {
    kind: "outcome";
    item: string;
    ask: string;
    lines: Line[];
    approved: boolean;
};
export type Iteration = Base & {
    kind: "iteration";
    item: string;
    title: string;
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
    what: string;
    address: string;
    hash: string;
    version?: string;
    provenance?: {
        source: string;
        note: string;
        wrote?: "agent" | "human";
    } | "unchecked";
};
export type Says = {
    id: string;
    says: "delivered" | "not-yet" | "contradicted";
};
export type Judgement = Base & {
    kind: "judgement";
    iteration: string;
    judge: {
        kind: JudgeKind;
        name: string;
    };
    status: "clean" | "findings" | "unchecked";
    findings: (string | Finding)[];
    evidence: string[];
    lines: Says[];
    extras: string[];
    unpinned?: string;
    blueprint?: string;
    floor?: string;
    startedBy?: "agent" | "person" | "loopkit";
    trigger?: string;
    mode?: "observe";
    ms: number;
    costUsd?: number;
};
/** A judgement's findings, each as a Finding: an old one, stored as text, is `{ text }`. */
export declare const findingsOf: (j: Pick<Judgement, "findings">) => Finding[];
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
export declare const subjectOf: (about: string) => string;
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
    about: string;
    what: string;
};
export type Usage = Base & {
    kind: "usage";
    item: string;
    tokens: number;
    costUsd: number;
    corrects?: string;
};
export type LkRecord = Outcome | Iteration | Close | Evidence | Judgement | Decision | Usage;
/** A stored id as newId makes it, whole; the first records had no random part. */
export declare const ID: RegExp;
/**
 * Has an id of newId's shape, at, by, links[] and a known kind, and every field that names another record names it by
 * a known id shape, a path or a line (a decision's `about` may also be a subject in words): no text an agent forged
 * into an id reaches any surface (security review, Task 10c). A usage record's tokens, costUsd, corrects and why are of
 * their types. A record that fails is unreadable: skipped and counted, which Needs you shows.
 */
export declare function isRecord(x: unknown): x is LkRecord;
/**
 * `${kind[0]}-${base36 ms}-${n}-${two random base36}`; n = records already in the store + the record's index in its batch.
 * The random part keeps two writers in the same instant (two items, same n) from sharing an id.
 */
export declare function newId(kind: LkRecord["kind"], now: Date, n: number): string;
/** A record as written before it is stamped: no id, time or links yet; `by` only when not the batch's. */
export type Draft<R extends LkRecord> = R extends LkRecord ? Omit<R, "id" | "at" | "by" | "links"> & {
    links?: string[];
    by?: Actor;
} : never;
/**
 * The one place records are stamped and appended: one batch, its ids numbered from the store as it is now, one time.
 * `make` gets the new ids first, for records that name each other. Each record is by `by`, unless its draft names one.
 */
export declare function append<R extends LkRecord>(ports: Pick<Ports, "store" | "now" | "actor">, to: string, kinds: R["kind"][], make: (ids: string[]) => Draft<R>[], by?: Actor): Promise<R[]>;
export {};
