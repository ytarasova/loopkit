// A master plan checked against the model rule: opus and fable orchestrate, design, diagnose and review; they do not build.
import { PLAN } from "./words";

const NOT_BUILD = /\b(?:design|review|diagnos|orchestrat)/i;

/** Why `text` (a master plan) breaks the rule, one line per step: a build step, in a `**Steps**` list, whose `Model:` is opus or fable. */
export function planCheck(text: string): string[] {
  const out: string[] = [];
  let inSteps = false, step: { n: string; line: number; text: string } | undefined;
  const close = () => { if (step && /\bModel:\s*(?:opus|fable)\b/i.test(step.text) && !NOT_BUILD.test(step.text)) out.push(PLAN.opusBuild(step.n, step.line, step.text.match(/\bModel:\s*(\w+)/i)![1]!.toLowerCase())); step = undefined; };
  text.split("\n").forEach((l, i) => {
    if (/^\*\*Steps\*\*/.test(l)) { close(); inSteps = true; return; }
    if (inSteps && (/^\*\*\S/.test(l) || /^#{1,6} /.test(l))) { close(); inSteps = false; return; }
    if (!inSteps) return;
    const m = /^(\d+[a-z]?)\.\s/.exec(l);
    if (m) { close(); step = { n: m[1]!, line: i + 1, text: l }; } else if (step) step.text += `\n${l}`;
  });
  close();
  return out;
}
