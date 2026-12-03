import type { Ports } from "../../src/core/ports";
import { BLUEPRINT, kit, says } from "./kit";

const NOTE = (lines: string[], humans = 0) =>
  JSON.stringify({ sessions: [{ id: "s_a1", tool: "agent-x", model: "m-1" }], lines: lines.map(l => l.replace(" ", " s_a1::t_1 ")), humans });

/**
 * The page's worst case for the first screen (Task 10c review): 15 done-when lines long enough to wrap at 1440 px, five
 * of them out of date with their cause, three waiting on a person, a long ask, nine Needs you items and 22 decisions
 * by agents. No line, ask or decision says floor, row or stale, so the page's own words can be guarded on it.
 */
export async function worstCase(opts: { page?: Ports["page"] } = {}) {
  const k = kit(opts);
  const text = (i: number) => `Line ${i + 1}: the owner reads every word of this done-when line on the first screen of the report, `
    + "even when it is long enough to wrap onto a second line of text at fourteen hundred pixels wide";
  await k.lk.newItem("Let the owner see at a glance whether the work is done and what is left, on one screen, without scrolling, whatever the records hold",
    Array.from({ length: 15 }, (_, i) => text(i)));
  await k.lk.changeOutcome({ needs: { d13: "person", d14: "person", d15: "person" } }, "the owner looks at these three");
  const root = (await k.lk.state()).iterations[0]!.iteration;
  // Five lines delivered on work that then changes: out of date, with their cause.
  const moved = await k.lk.startIteration("Task 3: the first part", { parents: [root.id] });
  k.files.set("a.md", "v1"); await k.lk.addEvidence("a.md");
  k.world.answer = says({ d1: "delivered", d2: "delivered", d3: "delivered", d4: "delivered", d5: "delivered" });
  await k.lk.modelReview();
  // Five delivered for good, three a model delivered that only a person delivers, two never judged.
  await k.lk.startIteration("Task 4: the second part", { parents: [root.id] });
  k.files.set("b.md", "v1"); await k.lk.addEvidence("b.md");
  k.world.answer = says({ d6: "delivered", d7: "delivered", d8: "delivered", d9: "delivered", d10: "delivered", d13: "delivered", d14: "delivered", d15: "delivered" });
  await k.lk.modelReview();
  for (let i = 0; i < 22; i++) await k.lk.decide(moved.id, `choice ${i + 1}: keep the second approach for this part of the work, as the review suggested`, "it was the simpler of the two");
  for (const subject of ["store", "identity", "approval"]) await k.lk.decide(subject, `an agent's choice about the ${subject}`, "it seemed right");
  await k.lk.noteUsage({ tokens: 10, costUsd: 40 });
  await k.lk.noteUsage({ tokens: 10, costUsd: 30 });
  k.files.set("a.md", "v2");                                            // the work moves: d1 to d5 are out of date
  return k;
}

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
