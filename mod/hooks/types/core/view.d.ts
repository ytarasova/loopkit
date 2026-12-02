import { type State, type Status } from "./derive";
import { type Author, type Facts } from "./evidence";
import { type Actor, type Judgement, type LkRecord, type Says } from "./records";
import { VOCABULARY } from "./words";
type Who = {
    kind: Actor["kind"];
    name: string;
};
export type ViewProvenance = ({
    source: string;
} & Facts) | {
    source: string;
    note: string;
} | "unchecked";
export type ViewEvidence = {
    id: string;
    iteration: string;
    at: string;
    by: Who;
    what: string;
    address: string;
    hash: string;
    version?: string;
    note?: string;
    author: Author;
    unpinned: boolean;
    provenance?: ViewProvenance;
};
export type ViewJudgement = {
    id: string;
    iteration: string;
    at: string;
    by: Who;
    judge: {
        kind: Judgement["judge"]["kind"];
        name: string;
    };
    name: string;
    status: Judgement["status"];
    findings: string[];
    extras: string[];
    lines: Says[];
    evidence: string[];
    ms: number;
    costUsd?: number;
    unpinned?: string;
    startedBy?: Judgement["startedBy"];
    counted: boolean;
    unaccepted: boolean;
    stale: boolean;
};
export type ViewIteration = {
    id: string;
    title: string;
    at: string;
    by: Who;
    parents: string[];
    alternativeTo?: string;
    alternatives: string[];
    children: string[];
    used: boolean;
    own: Status;
    status: Status;
    closed?: {
        id: string;
        as: "done" | "not-used";
        why?: string;
        at: string;
        by: Who;
    };
    judgements: string[];
    evidence: string[];
};
export type View = {
    outcome: {
        item: string;
        version: string;
        ask: string;
        approved: boolean;
        done: boolean;
        delivered: number;
        total: number;
        versions: {
            id: string;
            at: string;
            by: Who;
            approved: boolean;
            why?: string;
        }[];
    };
    lines: {
        id: string;
        text: string;
        status: State["lines"][number]["status"];
        by?: string;
        judgements: string[];
    }[];
    iterations: ViewIteration[];
    judgements: ViewJudgement[];
    evidence: ViewEvidence[];
    decisions: {
        id: string;
        at: string;
        by: Who;
        about: string;
        what: string;
        why?: string;
        links: string[];
    }[];
    withdrawals: State["withdrawals"];
    usage: {
        id: string;
        at: string;
        by: Who;
        tokens: number;
        costUsd: number;
        corrects?: string;
        why?: string;
        withdrawn: boolean;
    }[];
    needsYou: string[];
    offCourse: State["offCourse"];
    findings: State["findings"];
    agents: (State["agents"][number] & {
        overturn: string;
        does: string;
    })[];
    look: string[];
    numbers: {
        outcome: {
            delivered: number;
            total: number;
            label: string;
        };
        time: {
            hours: number;
            from?: string;
            to?: string;
            label: string;
        };
        cost: {
            usd: number;
            withdrawnUsd: number;
            overBound: State["overBound"];
            label: string;
        };
        rework: {
            findings: number;
            notUsed: number;
            label: string;
        };
    };
    timeline: {
        at: string;
        kind: LkRecord["kind"];
        iteration?: string;
        costUsd: number;
        status?: string;
    }[];
    words: typeof VOCABULARY;
};
/**
 * The four numbers as named rows, each saying what it counts: the md report, the summary and the terminal draw these;
 * the page draws `numbers` below, labelled from the same words.
 */
export declare function numberRows(state: State): [string, string][];
/**
 * Everything the report shows, as data: the outcome, each line and the judgements that decide it, the iteration graph,
 * every judgement and evidence with its provenance, decisions, what needs the owner, what went off course, open
 * findings, what to look at again, the four numbers with what each counts, and a timeline of the records.
 */
export declare function view(state: State, records: LkRecord[]): View;
export {};
