import type { Host } from "./host";
import type { Finding, Module } from "./module";
import type { Style } from "./style";
import type { Evidence, Judgement, LkRecord, Writer } from "./records";
import type { View } from "./view";
import type { Page, Render } from "./page";
import type { Unsaid } from "./said";
export type ProcResult = {
    code: number;
    stdout: string;
    stderr: string;
    timedOut: boolean;
};
export interface Proc {
    run(argv: string[], opts?: {
        input?: string;
        timeoutMs?: number;
    }): Promise<ProcResult>;
}
export type Focus = {
    item?: string;
    iteration?: string;
};
export interface Store {
    append(item: string, records: LkRecord[]): Promise<void>;
    read(item: string): Promise<{
        records: LkRecord[];
        skipped: number;
    }>;
    items(): Promise<string[]>;
    each<T>(key: string, pick: (records: LkRecord[]) => T): Promise<{
        item: string;
        value?: T;
        why?: string;
    }[]>;
    focus(): Promise<Focus>;
    setFocus(f: Focus): Promise<void>;
}
export type Captured = {
    what: string;
    hash: string;
    address?: string;
    version?: string;
    provenance?: Unsaid<Evidence["provenance"]>;
};
export interface Artifacts {
    capture(address: string): Promise<Captured | null>;
    hash(address: string): Promise<string | null>;
    read(address: string, maxChars: number): Promise<string>;
    changed(): Promise<string[]>;
    whole(): Promise<{
        address: string;
        hash: string;
        unpinned?: string;
    }>;
    config(from: "base" | "work" | {
        hash: string;
    }): Promise<{
        text: string;
        hash: string;
        note?: string;
    } | null | undefined>;
    base(): Promise<string | undefined>;
    text(path: string): Promise<string | null>;
    baseline(): Promise<{
        proc: Proc;
        hash: string;
        done(): Promise<void>;
    } | null>;
    write(path: string, text: string): Promise<void>;
}
export type ConnectorCheck = {
    ok: boolean;
    version?: string;
    detail: string;
};
export interface Connector {
    name: string;
    kind: string;
    check(model?: {
        argv: string[];
    }): Promise<ConnectorCheck>;
}
export interface Model {
    ask(prompt: string, model?: {
        argv: string[];
    }): Promise<{
        text: string;
        costUsd?: number;
    }>;
}
export type Reader = ((r: ProcResult) => {
    status: Judgement["status"];
    findings: (string | Finding)[];
}) & {
    unnamed?: true;
};
export type Ports = {
    store: Store;
    artifacts: Artifacts;
    proc: Proc;
    model: Model;
    now: () => Date;
    actor: Writer;
    readers: Record<string, Reader>;
    proof?: (text: string, address: string) => "live" | "tests" | "other";
    connectors: Connector[];
    modules: Module[];
    styles?: Style[];
    hosts?: () => Promise<Host[]>;
    deadline?: (ms: number) => {
        expired: Promise<void>;
        cancel(): void;
    };
    interactive?: () => Promise<boolean>;
    page?: (view: View) => string;
    send?: (to: string, text: string) => Promise<{
        ok: boolean;
        detail: string;
    }>;
    merged?: (change: string) => Promise<{
        text: string;
    } | {
        why: string;
    }>;
    place?: () => Promise<{
        text: string;
    } | {
        why: string;
    }>;
    pages?: {
        read(): Promise<Page[]>;
        write(page: Page, html: string): Promise<void>;
        worked(): Promise<string | undefined>;
        lagMs: number;
        html(page: Page): string;
        renders?(session: string, file?: string): Promise<Render>;
    };
    session?: string;
    host?: () => Promise<string | undefined>;
};
