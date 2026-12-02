import type { Actor } from "../core/records";
/**
 * Who is acting. An agent's shell (CLAUDECODE set), LOOPKIT_ACTOR=agent, or no terminal is an agent; only a terminal
 * with neither is the person `name`. Nothing in the environment turns an agent into a person.
 */
export declare function actorFrom(env: Record<string, string | undefined>, isTerminal: boolean, name: string): Actor;
