import type { Host } from "./core/host";
import type { Connector, Ports, Proc } from "./core/ports";
import type { Style } from "./core/style";
/** A timer from the host's own clock, for the runner to bound a module's run with. */
export declare const deadline: NonNullable<Ports["deadline"]>;
/** The styles shipped with loopkit (styles/), for a blueprint to opt into. */
export declare const STYLES: Style[];
/**
 * The hosts that ship with loopkit, and what each fires on its own: the CLI (the core's ask and close; `fire` for any
 * name) and the Claude Code mod (mod/hooks/host.ts).
 */
export declare const HOSTS: Host[];
/** The ports and connectors for a git working folder. `runner` is the connector of the Proc given. */
export declare function registry(proc: Proc, runner: Connector): Pick<Ports, "store" | "artifacts" | "model" | "connectors" | "modules" | "styles" | "hosts" | "deadline"> & {
    page: NonNullable<Ports["page"]>;
};
