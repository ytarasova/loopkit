import type { Actor } from "../core/records";
/**
 * Who is acting. An agent's shell (CLAUDECODE set), LOOPKIT_ACTOR=agent, or no terminal is an agent; only a terminal
 * with neither is the person `name`. Nothing in the environment turns an agent into a person.
 */
export declare function actorFrom(env: Record<string, string | undefined>, isTerminal: boolean, name: string): Actor;
/** What CI services set in the environment, one name each: any of them set, no person drives the run. The one table. */
export declare const CI_MARKERS: string[];
/**
 * Whether a person drives this run of the CLI (Ports.interactive): a terminal, no CI marker set, and never `tick`, which
 * an outside schedule calls.
 */
export declare const interactiveFrom: (env: Record<string, string | undefined>, isTerminal: boolean, command: string | undefined) => boolean;
