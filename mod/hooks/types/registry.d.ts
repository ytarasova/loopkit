import type { Connector, Ports, Proc } from "./core/ports";
/** A timer from the host's own clock, for the runner to bound a module's run with. */
export declare const deadline: NonNullable<Ports["deadline"]>;
/** The ports and connectors for a git working folder. `runner` is the connector of the Proc given. */
export declare function registry(proc: Proc, runner: Connector): Pick<Ports, "store" | "artifacts" | "model" | "connectors" | "modules" | "deadline"> & {
    page: NonNullable<Ports["page"]>;
};
