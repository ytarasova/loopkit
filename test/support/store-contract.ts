import { expect, test } from "bun:test";
import type { Store } from "../../src/core/ports";
import type { LkRecord } from "../../src/core/records";
import { stored } from "./kit";

const rec = (id: string): LkRecord => stored<LkRecord>
  ({ id, at: "2026-12-01T00:00:00Z", by: { kind: "agent", name: "fixture-agent" }, links: [], kind: "decision", about: "x", what: id });

/** The behaviour every Store keeps. make() gives a new instance over the same backing within one test. */
export function storeContract(make: () => Promise<Store>) {
  const a = rec("d-a-0"), b = rec("d-b-0");
  test("storeContract: append then read returns the records oldest first", async () => {
    const s = await make();
    await s.append("x", [a, b]);
    expect((await s.read("x")).records.map(r => r.id)).toEqual([a.id, b.id]);
  });
  test("storeContract: a second append adds; nothing earlier changes", async () => {
    const s = await make();
    await s.append("x", [a]);
    await s.append("x", [b]);
    const { records } = await s.read("x");
    expect(records.map(r => r.id)).toEqual([a.id, b.id]);
    expect(records[0]).toEqual(a);
  });
  test("storeContract: items lists every work item written", async () => {
    const s = await make();
    await s.append("x", [a]);
    await s.append("y", [b]);
    expect((await s.items()).sort()).toEqual(["x", "y"]);
  });
  test("storeContract: each gives every item's pick of its records, as they are now", async () => {
    const s = await make();
    await s.append("x", [a]);
    await s.append("y", [b]);
    await s.each("ids", rs => rs.map(r => r.id));
    await s.append("x", [b]);
    expect((await (await make()).each("ids", rs => rs.map(r => r.id))).sort((p, q) => p.item < q.item ? -1 : 1))
      .toEqual([{ item: "x", value: [a.id, b.id] }, { item: "y", value: [b.id] }]);
  });
  test("storeContract: focus round-trips and survives a new store instance", async () => {
    await (await make()).setFocus({ item: "x", iteration: "i-1" });
    expect(await (await make()).focus()).toEqual({ item: "x", iteration: "i-1" });
  });
}
