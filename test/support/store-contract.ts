import { expect, test } from "bun:test";
import type { Store } from "../../src/core/ports";
import type { LkRecord } from "../../src/core/records";

const rec = (id: string): LkRecord =>
  ({ id, at: "2026-12-01T00:00:00Z", by: { kind: "agent", name: "fixture-agent" }, links: [], kind: "decision", about: "x", what: id });

/** The behaviour every Store keeps. make() gives a new instance over the same backing within one test. */
export function storeContract(make: () => Promise<Store>) {
  const a = rec("d-a"), b = rec("d-b");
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
  test("storeContract: focus round-trips and survives a new store instance", async () => {
    await (await make()).setFocus({ item: "x", iteration: "i-1" });
    expect(await (await make()).focus()).toEqual({ item: "x", iteration: "i-1" });
  });
}
