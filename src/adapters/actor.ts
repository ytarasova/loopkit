import type { Actor } from "../core/records";

/**
 * Who is acting. An agent's shell (CLAUDECODE set), LOOPKIT_ACTOR=agent, or no terminal is an agent; only a terminal
 * with neither is the person `name`. Nothing in the environment turns an agent into a person.
 */
export function actorFrom(env: Record<string, string | undefined>, isTerminal: boolean, name: string): Actor {
  const agent = env.CLAUDECODE !== undefined || env.LOOPKIT_ACTOR === "agent" || !isTerminal;
  return agent ? { kind: "agent", name: "agent" } : { kind: "person", name };
}
