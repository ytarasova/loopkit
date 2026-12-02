import { needs } from "./connectors";
import { derive, type State } from "./derive";
import { acceptancesIn, activeBlueprint, names, used, type Used } from "./blueprint";
import { listed } from "./graph";
import { parseConfig } from "./judge";
import type { Ports } from "./ports";
import { blueprintOf, type Judgement, type LkRecord } from "./records";

/**
 * The state of these records now: each evidence a judgement of an open iteration names is hashed again, once per
 * address; evidence at a fixed version does not move and is not. A hash that cannot be taken is gone. The rows that
 * count are the effective blueprint's that bear on the paths changed. With the vcs need unmet (`blind`, else asked here) nothing is read: no hash is
 * current, and the blueprint, unreadable, is taken as the one last checked rather than claimed changed. The blueprint is the one in use (blueprint.ts used; `inUse` when the caller read it already).
 */
export async function stateOf(ports: Ports, records: LkRecord[], skipped: number, blind?: boolean, inUse?: Used): Promise<State> {
  if (blind ?? !!(await needs(ports.connectors, ["vcs"]))) {
    const last = records.findLast((r): r is Judgement => r.kind === "judgement" && r.judge.kind === "check" && blueprintOf(r) !== undefined && r.mode !== "observe"), blueprint = last && blueprintOf(last);
    return derive(records, { hashes: new Map(), ...(blueprint !== undefined && { blueprint }), skipped, at: ports.now() });
  }
  const open = new Set(listed(records).filter(i => !i.closed).map(i => i.iteration.id));
  const named = new Set(records.flatMap(r => r.kind === "judgement" && open.has(r.iteration) ? r.evidence : []));
  const byAddress = new Map<string, Promise<string | null>>(), hashes = new Map<string, string | null>();
  for (const r of records) if (r.kind === "evidence" && named.has(r.id) && r.version === undefined) {
    if (!byAddress.has(r.address)) byAddress.set(r.address, ports.artifacts.hash(r.address).catch(() => null));
    hashes.set(r.id, await byAddress.get(r.address)!);
  }
  const u = inUse ?? await used(ports.artifacts, acceptancesIn(ports.store), ports.styles).catch(() => undefined);
  const f = u && activeBlueprint(u.config, ports.styles);
  const changed = f?.rows.some(r => r.when) ? await ports.artifacts.changed().catch(() => undefined) : undefined;
  const bound = parseConfig(u?.config?.text ?? null).turnCostBoundUsd;
  return derive(records, { hashes, ...(f?.hash !== undefined && { blueprint: f.hash }), ...(f && { rows: names(f, changed) }),
    ...(u?.differs && { differs: u.differs }), ...(u?.accepted && { accepted: u.accepted }),
    ...(u?.lost && { lost: { hash: u.lost, judges: u.from === "accepted" ? "an earlier accepted blueprint" as const : u.from === "base" ? "the base's blueprint" as const : "the working blueprint" as const } }), ...(bound !== undefined && { turnCostBoundUsd: bound }), skipped, at: ports.now() });
}
