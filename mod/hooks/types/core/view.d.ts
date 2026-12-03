import { type State, type Status } from "./derive";
import { type Author, type Facts } from "./evidence";
import { type Actor, type Judgement, type LkRecord, type Says } from "./records";
import { type Said } from "./said";
import { VOCABULARY, type Need } from "./words";
type Who = {
    kind: Actor["kind"];
    name: Said;
};
export type ViewProvenance = ({
    source: Said;
} & Facts) | {
    source: Said;
    note: Said;
} | "unchecked";
export type ViewEvidence = {
    id: string;
    iteration: string;
    at: string;
    by: Who;
    what: Said;
    address: Said;
    hash: string;
    version?: Said;
    note?: Said;
    author: Author;
    unpinned: boolean;
    provenance?: ViewProvenance;
    copyable: boolean;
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
    extras: Said[];
    lines: Says[];
    evidence: string[];
    ms: number;
    costUsd?: number;
    unpinned?: Said;
    startedBy?: Judgement["startedBy"];
    counted: boolean;
    unaccepted: boolean;
    stale: boolean;
    cause?: string;
};
export type ViewIteration = {
    id: string;
    title: Said;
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
        why?: Said;
        at: string;
        by: Who;
    };
    judgements: string[];
    evidence: string[];
    cause?: string;
};
export type View = {
    outcome: {
        item: string;
        version: string;
        name: string;
        ask: Said;
        approved: boolean;
        done: boolean;
        delivered: number;
        total: number;
        versions: {
            id: string;
            at: string;
            by: Who;
            approved: boolean;
            why?: Said;
        }[];
    };
    lines: {
        id: string;
        text: Said;
        status: State["lines"][number]["status"];
        by?: string;
        judgements: string[];
        cause?: string;
    }[];
    iterations: ViewIteration[];
    judgements: ViewJudgement[];
    evidence: ViewEvidence[];
    decisions: {
        id: string;
        at: string;
        by: Who;
        about: Said;
        what: Said;
        why?: Said;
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
        why?: Said;
        withdrawn: boolean;
    }[];
    needsYou: string[];
    needs: Need[];
    offCourse: State["offCourse"];
    findings: State["findings"];
    agents: (State["agents"][number] & {
        overturn?: string;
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
            activeHours: number;
            from?: string;
            to?: string;
            label: string;
            said: string;
        };
        cost: {
            usd: number;
            withdrawnUsd: number;
            overBound: State["overBound"];
        };
        rework: {
            findings: number;
            notUsed: number;
            label: string;
        };
        eta?: string;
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
 * Everything the report shows, as data: the outcome, each line and the judgements that decide it, the iteration graph,
 * every judgement and evidence with its provenance, decisions, what needs the owner, what went off course, open
 * findings, what to look at again, the four numbers with what each counts, and a timeline of the records. It is data a
 * program reads (report --json, the page): every string in it is plain and cleaned (said.ts `asData`), record text in a
 * sentence in quotes; the brand lives in its types and in the renderers, never as a mark in the data.
 */
export declare function view(state: State, records: LkRecord[]): View;
export {};
