import type { Connector, Model, Proc } from "../core/ports";
/**
 * A model reached through an agent CLI run non-interactively: the argv the ask (or the check) gives, the blueprint in use's, else `argv`
 * (read at each use), with the prompt appended as the last argument, or on stdin when it is too long for one. Empty
 * argv: no model configured. A connector of kind "model": healthy when that program runs.
 */
export declare function agentCliModel(proc: Proc, argv: () => Promise<string[]>): Model & Connector;
