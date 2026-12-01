import type { Connector, Focus, Store } from "../core/ports";
import type { LkRecord } from "../core/records";

/** A Store held in memory, for tests and the in-memory kit. */
export function memoryStore(): Store {
  const items = new Map<string, LkRecord[]>();
  let focus: Focus = {};
  return {
    append: async (item, records) => void items.set(item, [...(items.get(item) ?? []), ...structuredClone(records)]),
    read: async item => ({ records: structuredClone(items.get(item) ?? []), skipped: 0 }),
    items: async () => [...items.keys()],
    focus: async () => ({ ...focus }),
    setFocus: async f => void (focus = { ...f }),
  };
}

/** The memory store as a connector: always healthy; its records end when the program does. */
export const memoryStoreConnector = (): Connector =>
  ({ name: "memory", kind: "store", check: async () => ({ ok: true, detail: "records held in this process only" }) });
