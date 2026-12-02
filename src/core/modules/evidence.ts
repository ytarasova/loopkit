import { evidenceFor, iterationFor } from "../evidence";
import type { Here, Loopkit } from "../index";
import { append, type Evidence } from "../records";
import { listed } from "./listed";

export const evidence = listed("evidence", "captures what the work points at, with its hash and who wrote it", ["store", "vcs", "provenance"]);

/** Evidence on the focused iteration, captured through the artifacts port. */
export const evidenceOps = ({ ports, where, item }: Here): Pick<Loopkit, "addEvidence"> => ({
  async addEvidence(address, note) {
    const to = await item();
    const { records } = await ports.store.read(to);
    const on = iterationFor(records, (await where()).iteration);
    const draft = evidenceFor(on, address, await ports.artifacts.capture(address), note);
    const [e] = await append<Evidence>(ports, to, ["evidence"], () => [draft]);
    return e!;
  },
});
