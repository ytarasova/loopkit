// The model rule: opus and fable orchestrate, design, diagnose and review; they do not build.
import { PLAN } from "./words";

const PREFIX = /^(?:(?:fresh-context|whole-\w+|final|ux|security)\s+)*/i;
const NOT_BUILD = /^(?:design|review|diagnose|diagnosis|orchestrate)\b/i;
// A second, build verb in an exempt head: the exempt word then fixes/and/then, or a build verb right after a separator.
const BUILDS = /^\w+\s+(?:fixes|and|then)\b|(?:[,;]|\band\b|\bthen\b)\s*(?:then\s+)?(?:fix(?!es)|build|implement|port)\w*\b/i;
const MODEL = /\bModel:\s*(?:[a-z]+-)?(opus|fable)\b/i;

/** Why `text` (a master plan) breaks the rule, one line per step: a build step, in a Steps list, whose `Model:` is opus or fable. */
export function planCheck(text: string): string[] {
  const out: string[] = [];
  let inSteps = false, step: { n: string; line: number; text: string } | undefined;
  const close = () => {
    if (step) {
      const plain = step.text.replace(/\*\*|`/g, ""), model = MODEL.exec(plain)?.[1];
      const head = plain.split(/[:.]/)[0]!.trim(), title = head.replace(PREFIX, "");
      // A step is a build step unless it opens as design or review and has no second, build verb.
      if (model && (!NOT_BUILD.test(title) || BUILDS.test(title))) out.push(PLAN.opusBuild(step.n, step.line, model.toLowerCase()));
    }
    step = undefined;
  };
  text.split("\n").forEach((l, i) => {
    const heading = /^#{1,6}\s+(.*?)\s*#*$/.exec(l)?.[1] ?? /^\*\*([^:]+?)\*\*\s*$/.exec(l)?.[1];
    if (heading !== undefined) { close(); inSteps = heading !== undefined && /^steps$/i.test(heading.trim()); return; }
    if (!inSteps) return;
    const m = /^(?:(\d+[a-z]?)\.|-)\s+(.*)$/.exec(l);
    if (m) { close(); step = { n: m[1] ?? String(i + 1), line: i + 1, text: m[2]! }; } else if (step) step.text += `\n${l}`;
  });
  close();
  return out;
}
