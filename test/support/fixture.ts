import type { Ports } from "../../src/core/ports";
import { BLUEPRINT, kit, says } from "./kit";

const NOTE = (lines: string[], humans = 0) =>
  JSON.stringify({ sessions: [{ id: "s_a1", tool: "agent-x", model: "m-1" }], lines: lines.map(l => l.replace(" ", " s_a1::t_1 ")), humans });

/**
 * A work item in every state the report shows: not approved, an agent's decision and unasked work (needs you), a part closed done
 * with agent provenance, an alternative closed not used beside the one kept, provenance in conflict, open findings with
 * a contradicted line and unasked work, a stale line, work judged unpinned, a join and recorded cost.
 */
export async function everyState(opts: { page?: Ports["page"] } = {}) {
  const k = kit(opts);
  await k.lk.newItem("Let a user reset a forgotten password <safely>", [
    "a user can ask for a reset link from the sign-in page",
    "the link expires after 30 minutes and works once",
    "the reset is logged for audit",
    "the docs say how to turn resets off",
  ]);
  const root = (await k.lk.state()).iterations[0]!.iteration;
  k.files.set(".loopkit/blueprint.json", BLUEPRINT);

  await k.lk.startIteration("The reset form", { parents: [root.id] });
  k.world.note = NOTE(["src/reset/form.ts 1-80", "test/reset/form.test.ts 1-42"]); k.world.wrote = "agent";
  await k.lk.addEvidence("commit:1f0c2a9");
  k.world.answer = says({ d1: "delivered" });
  await k.lk.closeIteration("done", "the form sends a link and is tested");

  const tokens = await k.lk.startIteration("Signed tokens in the link", { parents: [root.id] });
  k.world.note = undefined;
  await k.lk.addEvidence("commit:7b2e4d1");
  await k.lk.closeIteration("not-used", "a signed token cannot be used only once without a store");
  await k.lk.startIteration("Tokens stored with a used flag", { alternativeTo: tokens.id });
  k.world.note = NOTE(["src/reset/token.ts 1-64"]); k.world.wrote = "human";
  await k.lk.addEvidence("commit:9c4d8e2");
  await k.lk.decide("token store", "keep reset tokens in the sessions table", "it already expires rows");
  k.world.answer = says({ d2: "contradicted" }, { findings: ["the link still works after it is used once", "<script>alert('x')</script> in a finding renders as text"], extras: ["a rate limit on reset requests"] });
  await k.lk.modelReview();

  await k.lk.startIteration("Audit log", { parents: [root.id] });
  k.world.note = undefined;
  k.files.set("src/audit.ts", "v1"); await k.lk.addEvidence("src/audit.ts");
  k.world.unpinned = "uncommitted changes";
  k.world.answer = says({ d3: "delivered" });
  await k.lk.modelReview();
  await k.lk.check();
  k.world.unpinned = undefined;
  k.files.set("src/audit.ts", "v2");                                   // changed after it was judged: stale
  return k;
}
