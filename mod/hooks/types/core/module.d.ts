import type { Ports } from "./ports";
import type { Judgement, LkRecord, Says } from "./records";
/** The kinds of judge, with what derive needs to know of each. Adding a kind is adding a row. */
export declare const JUDGES: {
    readonly check: {
        readonly delivers: false;
        readonly rank: 0;
    };
    readonly model: {
        readonly delivers: true;
        readonly rank: 1;
    };
    readonly person: {
        readonly delivers: true;
        readonly rank: 3;
    };
};
export type JudgeKind = keyof typeof JUDGES;
export type Severity = "important" | "nit" | "pre-existing";
export type Finding = {
    text: string;
    severity?: Severity;
    to?: "worker" | "person";
    tag?: string;
    about?: string;
};
/** Evidence a result judged: a record already stored (its id), or one for the runner to store. */
export type Seen = string | {
    what: string;
    address: string;
    hash: string;
    version?: string;
};
/** What a module returns. loopkit writes the record; the module does not. */
export type Result = {
    status: Judgement["status"];
    findings: Finding[];
    evidence: Seen[];
    lines?: Says[];
    extras?: string[];
    unpinned?: string;
    costUsd?: number;
    unnamed?: true;
};
/**
 * What starts a row. Names are open strings. The core fires ask and close; a host fires turn-end, change, steps and
 * any name of its own (host.ts).
 */
export type Trigger = {
    on: string;
    every?: number | string;
    cron?: string;
    debounceMs?: number;
    minGap?: string;
};
export type Fired = {
    on: string;
    paths?: string[];
    steps?: number;
    at: Date;
    asked?: {
        row?: string;
        uses?: string;
        as?: string;
        with?: Record<string, unknown>;
    };
};
/** One blueprint row: a module, engaged. `name` is the judge name on every record the row writes. */
export type Row = {
    name: string;
    uses: string;
    when?: string[];
    on: Trigger[];
    mode: "off" | "observe" | "enforce";
    with?: Record<string, unknown>;
};
export type Scope = {
    item: string;
    iteration: string;
    records: LkRecord[];
    changed: string[];
    fired: Fired;
};
export interface Module {
    name: string;
    job: string;
    useWhen: string;
    judge?: JudgeKind;
    /** Connector kinds, or one named connector, this row cannot run without. Unmet: unchecked, with the reason. */
    needs(row: Row): (string | {
        kind: string;
        name: string;
    })[];
    /** Why the row's settings are not usable, else undefined. A bad row is unchecked; the other rows still run. */
    refuse?(row: Row): string | undefined;
    /**
     * What a run now would judge. The runner skips the run when the row's last judgement saw exactly this. An empty list
     * means "run every time": there is nothing to compare (a clock row, an outside service).
     */
    sees(ports: Ports, scope: Scope, row: Row): Promise<Seen[]>;
    run(ports: Ports, scope: Scope, row: Row): Promise<Result>;
}
