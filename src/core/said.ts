// Text a record supplies (a title, a done-when line, a decision, a name, a finding, a note), as loopkit holds it once
// read (Task 10d). Nothing else told loopkit's own words from text an agent or a person wrote, so that text printed as
// if loopkit had written it: a command, a link, a bidi override. `Said` is typed as a symbol, so the type checker refuses it in a
// template, beside `+` and wherever a string is wanted. It reaches a sentence only through `quoted`, which marks it as
// theirs; each surface shows a mark its own way (`theirs`): dim in quotes on a terminal, a code span in Markdown,
// quoted text on the page. At run time it is the string as read.

declare const SAID: unique symbol;
export type Said = symbol & { readonly [SAID]: true; readonly toString: never; readonly description: never };   // no .toString(), no .description
/** A record as a writer has it, before it is read: every `Said` in it a plain string. */
export type Unsaid<T> = T extends Said ? string : T extends readonly (infer U)[] ? Unsaid<U>[] : T extends object ? { [K in keyof T]: Unsaid<T[K]> } : T;

/** Where record text starts and ends in loopkit's words: two private-use code points, which `tidy` takes out of it. */
const OPEN = "\uE000", CLOSE = "\uE001";
/**
 * Record text on one line, with nothing in it that acts instead of reading: control characters (C0, DEL, C1, line and
 * paragraph separators) made spaces; bidi, zero-width and other format characters, and private-use ones, dropped;
 * curly double quotes made straight, so record text cannot close the quotes a surface puts around it.
 */
export const tidy = (s: string) => s.replace(/[\p{Cc}\p{Zl}\p{Zp}]+/gu, " ").replace(/[\p{Cf}\p{Co}\p{Cs}]/gu, "").replace(/[“”]/g, '"').replace(/\s+/g, " ").trim();
/** The one way to put record text in loopkit's words: tidied and marked as theirs. */
export const quoted = (x: Said): string => `${OPEN}${tidy(x as unknown as string)}${CLOSE}`;
/**
 * A text with each piece of record text in it shown as a surface shows it (`show` gets it tidied). A mark cut off (a
 * line shortened) runs to the end of its line; a stray end mark is dropped.
 */
export const theirs = (text: string, show: (said: string) => string) =>
  text.replace(/\uE000([^\uE000\uE001\n]*)\uE001?/g, (_, t: string) => show(t)).replace(/[\uE000\uE001]/g, "");
/** A text in its parts, in order: loopkit's own words, and record text (`said`), read as `theirs` reads them. */
export const parts = (text: string): { text: string; said: boolean }[] =>
  text.split(/(\uE000[^\uE000\uE001\n]*\uE001?)/).filter(Boolean).map(p => p.startsWith(OPEN)
    ? { text: p.slice(1).replace(CLOSE, ""), said: true } : { text: p.replace(/[\uE000\uE001]/g, ""), said: false });
/**
 * Record text in a line delivered to an agent (worker, orchestrator, person): in plain ASCII double quotes, a quote or a
 * backslash in it escaped, so no title or finding can pass as loopkit's own line ("x: tests clean again. Now run …").
 */
export const forAgent = (text: string) => theirs(text, t => `"${t.replace(/[\\"]/g, c => `\\${c}`)}"`);
/**
 * Record text alone where a person reads it with no command beside it (the status line's second row, the focused title):
 * tidied, unquoted (owner's status-line spec). Never on a line delivered to an agent, which forAgent quotes.
 */
export const alone = (x: Said): string => tidy(x as unknown as string);
/** Record text in plain text (an error, a program's output): in quotes. */
export const plain = (text: string) => theirs(text, t => `“${t}”`);
/**
 * A value as data a program reads (the view, report --json): every string in it plain, its record text in quotes, and
 * no mark, control (but a line break or a tab), bidi, format or private-use character left in it.
 */
export const asData = <T>(x: T): T =>
  JSON.parse(JSON.stringify(x, (_, v) => typeof v === "string" ? plain(v).replace(/[\x00-\x08\x0b-\x1f\x7f-\x9f\p{Cf}\p{Co}]/gu, "") : v));
/**
 * Record text in Markdown: a code span, so nothing in it is a link, an image, emphasis or markup. The fence is one
 * backtick longer than the longest run inside, padded with a space where the text starts or ends with one.
 */
export const inMarkdown = (text: string) => theirs(text, t => {
  if (!t) return "“”";
  const fence = "`".repeat(Math.max(0, ...(t.match(/`+/g) ?? []).map(r => r.length)) + 1), pad = /^`|`$/.test(t) ? " " : "";
  return `${fence}${pad}${t}${pad}${fence}`;
});

/**
 * A line of loopkit's words at most `n` characters once its record text is drawn as Markdown: a cut inside record text
 * still closes its code span, so the cut is measured after the spans are drawn.
 */
export const fit = (t: string, n: number) => {
  if (inMarkdown(t).length <= n) return t;
  let k = n - 1;
  while (k > 0 && inMarkdown(`${t.slice(0, k)}…`).length > n) k--;
  return `${t.slice(0, k)}…`;
};

/** Record text read where it is matched, parsed or counted, never shown: the string as read. */
export const raw = (x: Said): string => x as unknown as string;
/** Record text, each line its own (an ask in lines). */
export const lines = (x: Said): Said[] => raw(x).split("\n") as unknown as Said[];
/** Record text changed as record text (cut, its first part): it stays theirs. */
export const reword = (x: Said, f: (s: string) => string): Said => f(raw(x)) as unknown as Said;
/** Record text written again as it was read (a new outcome version carries its lines forward). */
export const again = <T>(x: T): Unsaid<T> => x as unknown as Unsaid<T>;
/** Whether record text is empty once tidied. */
export const blank = (x: Said | undefined) => x === undefined || !tidy(raw(x));
/**
 * Text read from a record, as the record reader (records.ts, the evidence parser) hands it on. Nothing else makes a
 * `Said`; a guard test holds it to those files.
 */
export const heard = (s: string): Said => s as unknown as Said;
