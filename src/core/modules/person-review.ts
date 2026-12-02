import { evidenceUnder } from "../evidence";
import type { Module, Row } from "../module";
import { current, requirePerson } from "../outcome";
import type { Actor, LkRecord } from "../records";

type Said = { findings: string[]; delivered: string[]; contradicted: string[] };

/**
 * A person's judgement of the same evidence a review reads, and of the working state as it is now (recorded as a
 * check records it, so a check on the same state reuses that record). It delivers and contradicts the lines named.
 */
export const personReview: Module = {
  name: "person-review",
  job: "records a person's judgement of the iteration's evidence: what it delivers, what it contradicts, what to fix",
  useWhen: "a person has read the work and answers the review row with their own judgement",
  judge: "person",
  needs: () => ["store", "vcs"],
  sees: async () => [],   // a person's word is taken each time it is given
  async run(ports, { records, iteration }, row) {
    const { findings, delivered, contradicted } = row.with as Said;
    const found = [...findings.filter(f => f.trim()), ...contradicted.map(l => `${l} contradicted`)];
    const whole = await ports.artifacts.whole();
    const ids = evidenceUnder(records, iteration).filter(e => e.what !== "tree").map(e => e.id);
    return { status: found.length ? "findings" : "clean", findings: found.map(text => ({ text })),
      evidence: [...ids, { what: "tree", address: whole.address, hash: whole.hash }], extras: [],
      lines: [...delivered.map(id => ({ id, says: "delivered" as const })), ...contradicted.map(id => ({ id, says: "contradicted" as const }))],
      ...(whole.unpinned !== undefined && { unpinned: whole.unpinned }) };
  },
};

/**
 * What a person said, as the one row it answers: the `review` row, through this module. Throws when it cannot be
 * recorded: not a person, a line the outcome does not have, or one line both delivered and contradicted.
 */
export function answering(actor: Actor, records: LkRecord[], said: Said): Row {
  requirePerson(actor);
  const o = current(records);
  for (const l of [...said.delivered, ...said.contradicted]) if (!o.lines.some(x => x.id === l)) throw new Error(`no done-when line ${l}`);
  const both = said.delivered.find(l => said.contradicted.includes(l));
  if (both) throw new Error(`${both} cannot be both delivered and contradicted`);
  return { name: "review", uses: personReview.name, on: [{ on: "ask" }], mode: "enforce", with: said };
}
