import type { Connector, Ports, Proc } from "./core/ports";
/** The ports and connectors for a git working folder. `runner` is the connector of the Proc given. */
export declare function registry(proc: Proc, runner: Connector): Pick<Ports, "store" | "artifacts" | "model" | "connectors" | "modules"> & {
    page: NonNullable<Ports["page"]>;
};
