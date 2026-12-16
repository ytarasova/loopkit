import { evidenceUnder, partsOf } from "../evidence";
import { onEvidence, readReview, REVIEW_CHARS, reviewPrompt } from "../judge";
import type { Module, Result } from "../module";
import { current } from "../outcome";
import { rowName, type Decision, type Iteration } from "../records";
import { raw } from "../said";

/**
 * How much of each text fits a shared budget of `budget` characters. Each first gets its head: for a change shown as a
 * diff, everything before its first line starting `diff ` (its header and the files it changes, with their counts); for
 * any other text, nothing. What is left of the budget is then shared equally among the rest of each text, a short one
 * giving back what it does not need, so no piece gets more of its diff before every piece has had an equal share. The
 * heads are sent even past the budget.
 */
export function shares(texts: string[], budget: number): number[] {
  const head = texts.map(t => { const at = t.indexOf("\ndiff "); return at < 0 ? 0 : at + 1; });
  const sizes = [...head];
  let left = budget - head.reduce((n, h) => n + h, 0);
  const rest = texts.map((t, i) => ({ i, more: t.length - head[i]! })).filter(x => x.more > 0).sort((a, b) => a.more - b.more);
  rest.forEach((x, k) => {
    const share = Math.max(0, Math.floor(left / (rest.length - k))), given = Math.min(x.more, share);
    sizes[x.i]! += given; left -= given;
  });
  return sizes;
}
/** What a cut piece of evidence says where it was cut. */
const cutNote = (sent: number, of: number) => `(cut here: ${sent} of ${of} characters sent, to share the evidence budget of ${REVIEW_CHARS})`;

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
    const ids = await Promise.all(evidenceUnder(records, on).filter(e => raw(e.what) !== "tree").map(async e => {
      const now = e.version === undefined ? await ports.artifacts.hash(raw(e.address)).catch(() => null) : e.hash;
      return now === e.hash ? e.id : { what: raw(e.what), address: raw(e.address), hash: now ?? "" };
    }));
    const last = records.findLastIndex(r => r.kind === "judgement" && r.iteration === on && r.judge.kind === "model" && rowName(r) === row.name);
    const o = current(records), parts = partsOf(records, on), at = (id: string) => records.findIndex(r => r.id === id);
    const newer = last >= 0 && (o.lines.some(l => at(l.set) > last)
      || records.slice(last + 1).some(r => r.kind === "decision" && [raw(r.about), ...r.links].some(x => parts.has(x))));
    return newer ? [...ids, o.id] : ids;
  },
  async run(ports, { records, iteration: on }) {
    const o = current(records);
    // The whole working state is left out: the parts' own evidence is what is judged. Evidence at a fixed version
    // comes first, then the rest, newest first in each; the budget is shared (`shares`), so every piece is sent.
    const pos = new Map(records.map((r, i) => [r.id, i]));
    const evidence = evidenceUnder(records, on).filter(e => raw(e.what) !== "tree")
      .sort((a, b) => Number(b.version !== undefined) - Number(a.version !== undefined) || pos.get(b.id)! - pos.get(a.id)!);
    const sent: string[] = [];
    const unchecked = (text: string) => ({ status: "unchecked" as const, findings: [{ text }] });
    let v: Omit<Result, "evidence" | "unpinned">;
    if (!evidence.length) v = unchecked("nothing to review");
    else {
      try {
        const read = await Promise.all(evidence.map(e => ports.artifacts.read(raw(e.address), REVIEW_CHARS).catch((x: Error) => `(cannot be read: ${x.message})`)));
        const sizes = shares(read, REVIEW_CHARS);
        const texts = evidence.map((e, i) => ({ e, text: sizes[i]! < read[i]!.length ? `${read[i]!.slice(0, sizes[i])}\n${cutNote(sizes[i]!, read[i]!.length)}` : read[i]!,
          cut: sizes[i]! < read[i]!.length }));
        sent.push(...evidence.map(e => e.id));   // every piece is sent, its head at least; a cut one is named so in the prompt
        const title = records.find((r): r is Iteration => r.kind === "iteration" && r.id === on)!.title;
        const parts = partsOf(records, on);
        const decisions = records.filter((r): r is Decision => r.kind === "decision" && [raw(r.about), ...r.links].some(x => parts.has(x)));
        const a = await ports.model.ask(reviewPrompt(o, raw(title), decisions, texts));
        // Each piece is classified whole as read, not as cut for the prompt: a run past the cut still counts.
        const r = onEvidence(readReview(a.text, o), evidence.map((e, i) => ({ e, text: read[i]! })), ports.proof ?? (() => "other"),
          o.lines.map(l => ({ id: l.id, text: raw(l.text) })));   // a line no live run shows is not delivered
        v = { ...r, ...(a.costUsd !== undefined && { costUsd: a.costUsd }) };
      } catch (e) {
        v = unchecked((e as Error).message);
      }
    }
    const whole = await ports.artifacts.whole();
    return { ...v, evidence: sent, ...(whole.unpinned !== undefined && { unpinned: whole.unpinned }) };
  },
};
