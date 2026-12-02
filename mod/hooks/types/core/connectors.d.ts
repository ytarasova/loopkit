import type { Connector, ConnectorCheck } from "./ports";
/** The connector kinds each core module reaches the outside world through. */
export declare const MODULES: Record<string, string[]>;
/** A connector's check; a check that throws is unhealthy, with its message as the detail. */
export declare function checked(c: Connector): Promise<ConnectorCheck>;
/** Why a module needing these connector kinds cannot run: the first kind with no healthy connector. Undefined when all have one. */
export declare function needs(connectors: Connector[], kinds: string[]): Promise<string | undefined>;
/** The connectors with each check run at most once, however many times it is asked. */
export declare const once: (connectors: Connector[]) => Connector[];
export type Doctor = {
    connectors: {
        kind: string;
        name: string;
        ok: boolean;
        version?: string;
        detail: string;
        users: string[];
    }[];
    modules: {
        name: string;
        why?: string;
    }[];
    authorship: string;
};
/** Each connector (its kind, health and the modules using it), then each module with its status. Each check runs once. */
export declare function doctorRows(connectors: Connector[]): Promise<Omit<Doctor, "authorship"> & {
    once: Connector[];
}>;
/** One line per connector, then one per module, then the authorship counts. */
export declare const doctorText: (d: Doctor) => string;
