import { evidenceUnder, partsOf } from "../evidence";
import { readReview, REVIEW_CHARS, reviewPrompt } from "../judge";
import type { Module, Result } from "../module";
import { current } from "../outcome";
import { rowName, type Decision, type Evidence, type Iteration } from "../records";

/**
 * The model's review of the evidence of the iteration and of every used iteration under it, judged against the ask and
 * the done-when lines. Nothing to review, a failed model or an answer not as asked: unchecked.
 */
export const review: Module = {
  name: "review",
  job: "asks a model whether the iteration's evidence delivers its done-when lines, against the ask",
  useWhen: "a part or the whole is about to close: the judgement of what was asked",
  judge: "model",
  needs: () => ["store", "vcs", "model"],
  // What it reads: the evidence under the iteration, each by its id while it holds what was recorded, else by what it
  // holds now (moved, so the review runs again). It reads the done-when lines and the decisions on its parts too; one
  // set or recorded since the row's last judgement adds the outcome version, which no judgement's evidence names.
  async sees(ports, { records, iteration: on }, row) {
    const ids = await Promise.all(evidenceUnder(records, on).filter(e => e.what !== "tree").map(async e => {
      const now = e.version === undefined ? await ports.artifacts.hash(e.address).catch(() => null) : e.hash;
      return now === e.hash ? e.id : { what: e.what, address: e.address, hash: now ?? "" };
    }));
    const last = records.findLastIndex(r => r.kind === "judgement" && r.iteration === on && r.judge.kind === "model" && rowName(r) === row.name);
    const o = current(records), parts = partsOf(records, on), at = (id: string) => records.findIndex(r => r.id === id);
    const newer = last >= 0 && (o.lines.some(l => at(l.set) > last)
      || records.slice(last + 1).some(r => r.kind === "decision" && [r.about, ...r.links].some(x => parts.has(x))));
    return newer ? [...ids, o.id] : ids;
  },
  async run(ports, { records, iteration: on }) {
    const o = current(records);
    // The whole working state is left out: the parts' own evidence is what is judged. Evidence at a fixed version
    // comes first, then the rest, newest first in each, until the shared budget is spent.
    const pos = new Map(records.map((r, i) => [r.id, i]));
    const evidence = evidenceUnder(records, on).filter(e => e.what !== "tree")
      .sort((a, b) => Number(b.version !== undefined) - Number(a.version !== undefined) || pos.get(b.id)! - pos.get(a.id)!);
    const sent: string[] = [];
    const unchecked = (text: string) => ({ status: "unchecked" as const, findings: [{ text }] });
    let v: Omit<Result, "evidence" | "unpinned">;
    if (!evidence.length) v = unchecked("nothing to review");
    else {
      try {
        const texts: { e: Evidence; text: string }[] = [];
        let left = REVIEW_CHARS;
        for (const e of evidence) {
          if (left <= 0) { texts.push({ e, text: `(not sent: the evidence budget of ${REVIEW_CHARS} characters is spent)` }); continue; }
          const text = await ports.artifacts.read(e.address, left).catch((x: Error) => `(cannot be read: ${x.message})`);
          texts.push({ e, text });
          sent.push(e.id);
          left -= text.length;
        }
        const title = records.find((r): r is Iteration => r.kind === "iteration" && r.id === on)!.title;
        const parts = partsOf(records, on);
        const decisions = records.filter((r): r is Decision => r.kind === "decision" && [r.about, ...r.links].some(x => parts.has(x)));
        const a = await ports.model.ask(reviewPrompt(o, title, decisions, texts));
        const r = readReview(a.text, o);
        v = { ...r, findings: r.findings.map(text => ({ text })), ...(a.costUsd !== undefined && { costUsd: a.costUsd }) };
      } catch (e) {
        v = unchecked((e as Error).message);
      }
    }
    const whole = await ports.artifacts.whole();
    return { ...v, evidence: sent, ...(whole.unpinned !== undefined && { unpinned: whole.unpinned }) };
  },
};
