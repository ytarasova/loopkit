declare const SAID: unique symbol;
export type Said = symbol & {
    readonly [SAID]: true;
    readonly toString: never;
    readonly description: never;
};
/** A record as a writer has it, before it is read: every `Said` in it a plain string. */
export type Unsaid<T> = T extends Said ? string : T extends readonly (infer U)[] ? Unsaid<U>[] : T extends object ? {
    [K in keyof T]: Unsaid<T[K]>;
} : T;
/**
 * Record text on one line, with nothing in it that acts instead of reading: control characters (C0, DEL, C1, line and
 * paragraph separators) made spaces; bidi, zero-width and other format characters, and private-use ones, dropped;
 * curly double quotes made straight, so record text cannot close the quotes a surface puts around it.
 */
export declare const tidy: (s: string) => string;
/** The one way to put record text in loopkit's words: tidied and marked as theirs. */
export declare const quoted: (x: Said) => string;
/**
 * A text with each piece of record text in it shown as a surface shows it (`show` gets it tidied). A mark cut off (a
 * line shortened) runs to the end of its line; a stray end mark is dropped.
 */
export declare const theirs: (text: string, show: (said: string) => string) => string;
/** A text in its parts, in order: loopkit's own words, and record text (`said`), read as `theirs` reads them. */
export declare const parts: (text: string) => {
    text: string;
    said: boolean;
}[];
/**
 * Record text in a line delivered to an agent (worker, orchestrator, person): in plain ASCII double quotes, a quote or a
 * backslash in it escaped, so no title or finding can pass as loopkit's own line ("x: tests clean again. Now run …").
 */
export declare const forAgent: (text: string) => string;
/**
 * Record text alone where a person reads it with no command beside it (the status line's second row, the focused title):
 * tidied, unquoted (owner's status-line spec). Never on a line delivered to an agent, which forAgent quotes.
 */
export declare const alone: (x: Said) => string;
/** Record text in plain text (an error, a program's output): in quotes. */
export declare const plain: (text: string) => string;
/**
 * A value as data a program reads (the view, report --json): every string in it plain, its record text in quotes, and
 * no mark, control (but a line break or a tab), bidi, format or private-use character left in it.
 */
export declare const asData: <T>(x: T) => T;
/**
 * Record text in Markdown: a code span, so nothing in it is a link, an image, emphasis or markup. The fence is one
 * backtick longer than the longest run inside, padded with a space where the text starts or ends with one.
 */
export declare const inMarkdown: (text: string) => string;
/**
 * A line of loopkit's words at most `n` characters once its record text is drawn as Markdown: a cut inside record text
 * still closes its code span, so the cut is measured after the spans are drawn.
 */
export declare const fit: (t: string, n: number) => string;
/** Record text read where it is matched, parsed or counted, never shown: the string as read. */
export declare const raw: (x: Said) => string;
/** Record text, each line its own (an ask in lines). */
export declare const lines: (x: Said) => Said[];
/** Record text changed as record text (cut, its first part): it stays theirs. */
export declare const reword: (x: Said, f: (s: string) => string) => Said;
/** Record text written again as it was read (a new outcome version carries its lines forward). */
export declare const again: <T>(x: T) => Unsaid<T>;
/** Whether record text is empty once tidied. */
export declare const blank: (x: Said | undefined) => boolean;
/**
 * Text read from a record, as the record reader (records.ts, the evidence parser) hands it on. Nothing else makes a
 * `Said`; a guard test holds it to those files.
 */
export declare const heard: (s: string) => Said;
export {};
