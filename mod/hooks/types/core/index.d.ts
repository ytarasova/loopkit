import { type StatusFacts, type Screen } from "./screen";
import { type ReportFormat } from "./report";
import { type State } from "./derive";
import { type Doctor } from "./connectors";
import { type Delivery } from "./deliver";
import type { Fired } from "./module";
import type { Change } from "./outcome";
import { type Page, type PageCounts } from "./page";
import type { Focus, Ports } from "./ports";
import type { Close, Decision, Evidence, Iteration, Judgement, LkRecord, Outcome, Report } from "./records";
export type Loopkit = {
    newItem(ask: string, lines: string[], id?: string, parent?: string, session?: string): Promise<Outcome>;
    outcome(): Promise<Outcome>;
    approve(version?: string): Promise<Outcome>;
    changeOutcome(change: Change, why: string, decision?: string): Promise<Outcome>;
    decide(about: string, what: string, why: string): Promise<Decision>;
    send(what: string, text: string, opts?: {
        to?: string;
        merged?: string;
        answers?: string;
        none?: boolean;
    }): Promise<Report & {
        unpaged?: string;
    }>;
    page(opts?: {
        session?: string;
        published?: string;
    }): Promise<{
        page: Page;
        failures: string[];
    }>;
    pageCheck(session?: string, html?: string): Promise<string[]>;
    pageNotes(session?: string, html?: string): Promise<string[]>;
    pageCounts(): Promise<PageCounts | undefined>;
    pageGate(finish: boolean): Promise<string[]>;
    focus(f?: Focus): Promise<Focus>;
    at(f: Focus): Loopkit;
    startIteration(title: string, opts?: {
        parents?: string[];
        alternativeTo?: string;
    }): Promise<Iteration>;
    closeIteration(as: "done" | "not-used", why: string, id?: string): Promise<{
        closed?: Close;
        findings: string[];
    }>;
    iterations(): Promise<{
        iteration: Iteration;
        closed?: Close;
        used: boolean;
    }[]>;
    addEvidence(address: string, note?: string): Promise<Evidence>;
    doctor(): Promise<Doctor>;
    check(): Promise<Judgement[]>;
    run(row: string): Promise<Judgement[]>;
    fire(f: Omit<Fired, "at" | "asked">): Promise<{
        judged: Judgement[];
        deliver: Delivery[];
        ran: boolean;
        unread?: string[];
    }>;
    orchestrate(told: Pick<Delivery, "iteration" | "row">[]): Promise<string[]>;
    turnEnd(): Promise<{
        deliver?: Delivery[];
        ran?: boolean;
        status?: StatusFacts;
    }>;
    noteUsage(u: {
        tokens: number;
        costUsd: number;
        corrects?: string;
        why?: string;
    }): Promise<void>;
    modelReview(): Promise<Judgement>;
    personReview(findings: string[], delivered: string[], contradicted?: string[]): Promise<Judgement>;
    state(): Promise<State>;
    trace(): Promise<string>;
    brief(): Promise<string>;
    report(format: ReportFormat | "html", to?: string): Promise<string>;
    screen(of: "item" | "brief" | "trace" | "report" | "iterations"): Promise<Screen>;
    open(path: string): Promise<{
        text: string;
        screen: Screen;
    }>;
    shown<T>(x: T): Promise<T>;
    status(): Promise<StatusFacts>;
};
/** What the facade's parts (modules/outcome.ts, graph.ts, evidence.ts) share: the ports, the focus, the focused item, and an input read as a path or a stored id. */
export type Here = {
    ports: Ports;
    where(): Promise<Focus>;
    item(): Promise<string>;
    named(records: LkRecord[], x: string): string;
};
/** The facade: orchestration only. Each module's operations live with the module; checks and reviews go through the runner. */
export declare function createLoopkit(ports: Ports, over?: Focus): Loopkit;
