import type { Connector, ConnectorCheck } from "./ports";
/** The connector kinds each core module reaches the outside world through. */
export declare const MODULES: Record<string, string[]>;
/** A connector's check; a check that throws is unhealthy, with its message as the detail. */
export declare function checked(c: Connector): Promise<ConnectorCheck>;
/** Why a module needing these connector kinds cannot run: the first kind with no healthy connector. Undefined when all have one. */
export declare function needs(connectors: Connector[], kinds: string[]): Promise<string | undefined>;
/** The connectors with each check run at most once, however many times it is asked. */
export declare const once: (connectors: Connector[]) => Connector[];
/** One line per connector (its kind, health and the modules using it), then one per module with its status. Each check runs once. */
export declare function doctorLines(connectors: Connector[]): Promise<{
    lines: string[];
    once: Connector[];
}>;
