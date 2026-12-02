import type { Artifacts, Connector, Model, Proc, Store } from "./core/ports";
/** The ports and connectors for a git working folder. `runner` is the connector of the Proc given. */
export declare function registry(proc: Proc, runner: Connector): {
    store: Store;
    artifacts: Artifacts;
    model: Model;
    connectors: Connector[];
};
