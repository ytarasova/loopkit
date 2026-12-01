import type { Captured } from "./ports";
import type { Evidence, LkRecord } from "./records";

/**
 * The evidence record for what the adapter captured at `address`, on iteration `id` of these records.
 * Refuses an address with nothing at it and an iteration that is not there. The note goes in `why`; what, version and
 * provenance are the adapter's.
 */
export function evidenceFor(records: LkRecord[], id: string | undefined, address: string, c: Captured | null, note?: string):
  Omit<Evidence, "id" | "at" | "by" | "links"> {
  if (!id) throw new Error("no iteration focused");
  if (!records.some(r => r.kind === "iteration" && r.id === id)) throw new Error(`no iteration ${id}`);
  if (!c) throw new Error(`nothing at ${address}`);
  return { kind: "evidence", iteration: id, what: c.what, address, hash: c.hash,
    ...(c.version !== undefined && { version: c.version }), ...(c.provenance !== undefined && { provenance: c.provenance }),
    ...(note !== undefined && { why: note }) };
}
