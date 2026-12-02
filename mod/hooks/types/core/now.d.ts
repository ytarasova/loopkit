import { type State } from "./derive";
import { type Used } from "./blueprint";
import type { Ports } from "./ports";
import { type LkRecord } from "./records";
/**
 * The state of these records now: each evidence a judgement of an open iteration names is hashed again, once per
 * address; evidence at a fixed version does not move and is not. A hash that cannot be taken is gone. The rows that
 * count are the effective blueprint's that bear on the paths changed. With the vcs need unmet (`blind`, else asked here) nothing is read: no hash is
 * current, and the blueprint, unreadable, is taken as the one last checked rather than claimed changed. The blueprint is the one in use (blueprint.ts used; `inUse` when the caller read it already).
 */
export declare function stateOf(ports: Ports, records: LkRecord[], skipped: number, blind?: boolean, inUse?: Used): Promise<State>;
