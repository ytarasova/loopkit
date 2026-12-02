import type { Connector, Store } from "../core/ports";
/** A Store held in memory, for tests and the in-memory kit. */
export declare function memoryStore(): Store;
/** The memory store as a connector: always healthy; its records end when the program does. */
export declare const memoryStoreConnector: () => Connector;
