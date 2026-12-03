import type { Connector, Focus, Store } from "../core/ports";
import { isRecord, type LkRecord } from "../core/records";

/** A Store held in memory, for tests and the in-memory kit. */
export function memoryStore(): Store {
  const items = new Map<string, LkRecord[]>();
  let focus: Focus = {};
  return {
    append: async (item, records) => void items.set(item, [...(items.get(item) ?? []), ...structuredClone(records)]),
    // Read as the git store reads: a line that is not a record (a forged id among them) is skipped and counted.
    read: async item => { const all = structuredClone(items.get(item) ?? []), records = all.filter(isRecord); return { records, skipped: all.length - records.length }; },
    items: async () => [...items.keys()],
    // In memory there is nothing to save: each item's pick, from its records as they are.
    each: async (_key, pick) => [...items].map(([item, records]) => ({ item, value: pick(structuredClone(records)) })),
    focus: async () => ({ ...focus }),
    setFocus: async f => void (focus = { ...f }),
  };
}

/** The memory store as a connector: always healthy; its records end when the program does. */
export const memoryStoreConnector = (): Connector =>
  ({ name: "memory", kind: "store", check: async () => ({ ok: true, detail: "records held in this process only" }) });
