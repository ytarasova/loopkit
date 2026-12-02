import { type StatusFacts, type Screen } from "./screen";
import { type ReportFormat } from "./report";
import { type State } from "./derive";
import { type Doctor } from "./connectors";
import { type Change } from "./outcome";
import type { Focus, Ports } from "./ports";
import { type Close, type Decision, type Evidence, type Iteration, type Judgement, type Outcome } from "./records";
export type Loopkit = {
    newItem(ask: string, lines: string[], id?: string): Promise<Outcome>;
    outcome(): Promise<Outcome>;
    approve(version?: string): Promise<Outcome>;
    changeOutcome(change: Change, why: string, decision?: string): Promise<Outcome>;
    decide(about: string, what: string, why: string): Promise<Decision>;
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
    turnEnd(): Promise<{
        send?: string;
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
export declare function createLoopkit(ports: Ports, over?: Focus): Loopkit;
