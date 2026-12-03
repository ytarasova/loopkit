import type { Writer } from "../core/records";
/**
 * Who is acting. An agent's shell (CLAUDECODE set), LOOPKIT_ACTOR=agent, or no terminal is an agent; only a terminal
 * with neither is the person `name`. Nothing in the environment turns an agent into a person.
 */
export declare function actorFrom(env: Record<string, string | undefined>, isTerminal: boolean, name: string): Writer;
/** What CI services set in the environment, one name each: any of them set, no person drives the run. The one table. */
export declare const CI_MARKERS: string[];
/**
 * For a host that cannot read its environment by name (the mod): a program printing the value of each CI marker set,
 * one `printenv` per name (the BSD printenv of macOS reads only its first), the names as arguments, never in the script.
 * `ciIn` reads what it printed: a value, or a run that failed, is CI.
 */
export declare const CI_PROBE: string[];
export declare const ciIn: (r: {
    code: number;
    stdout: string;
}) => boolean;
/** Whether a CI marker is set in `env`. */
export declare const inCI: (env: Record<string, string | undefined>) => boolean;
/**
 * Whether a person drives this run of the CLI (Ports.interactive): a person at a terminal as actorFrom tells one (an
 * agent's shell never is, a terminal or not), no CI marker set, and never `tick`, which an outside schedule calls.
 */
export declare const interactiveFrom: (env: Record<string, string | undefined>, isTerminal: boolean, command: string | undefined) => boolean;
