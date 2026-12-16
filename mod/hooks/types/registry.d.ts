import type { Host } from "./core/host";
import type { Connector, Ports, Proc } from "./core/ports";
import type { Style } from "./core/style";
/** A timer from the host's own clock, for the runner to bound a module's run with. */
export declare const deadline: NonNullable<Ports["deadline"]>;
/** The styles shipped with loopkit (styles/), for a blueprint to opt into. */
export declare const STYLES: Style[];
/** The CLI as a host: it fires nothing of its own (the core's ask and close; `loopkit fire` for any name), to stdout. */
export declare const CLI_HOST: Host;
/** The hosts in use here: the CLI, and each host that registered itself in this repo. One that cannot be read is left out. */
export declare function hostsIn(proc: Proc): Promise<Host[]>;
/** Says a host is in use in this repo, for `doctor` (hostsIn). */
export declare const registerHost: (proc: Proc, h: Host) => Promise<import("./mod-entry").ProcResult>;
/** The ports and connectors for a git working folder. `runner` is the connector of the Proc given. */
export declare function registry(proc: Proc, runner: Connector): Pick<Ports, "store" | "artifacts" | "model" | "connectors" | "modules" | "styles" | "hosts" | "deadline" | "testRun"> & {
    page: NonNullable<Ports["page"]>;
};
