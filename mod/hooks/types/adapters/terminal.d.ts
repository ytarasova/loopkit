import type { Mark, Screen, StatusFacts } from "../core/screen";
export type Style = "bold" | "dim" | "green" | "red" | "yellow" | "magenta" | "cyan";
export type Span = {
    text: string;
    style?: Style[];
    href?: string;
};
export type Line = Span[];
/** unicode: box drawing and status glyphs, no private-use (font) code points. ascii: seven-bit only. */
export type Charset = "unicode" | "ascii";
export type Opts = {
    width: number;
    now: number;
    charset?: Charset;
};
/** A mark's glyph and its style, in a charset. */
export declare const glyph: (m: Mark, charset?: Charset) => {
    glyph: string;
    style: Style[];
};
export declare const width: (s: string) => number;
/**
 * Record text made safe for a terminal: tabs as spaces, every other control character (C0 but the newline, DEL, C1)
 * dropped, so no escape sequence or bell in an ask, a finding or a note reaches the screen. Newlines stay for wrap.
 */
export declare const clean: (s: string) => string;
/**
 * A local file as a file:// URL, each path segment percent-encoded (spaces, brackets, '#', '?'); undefined past the
 * 2048 characters a terminal link takes.
 */
export declare const fileUrl: (path: string) => string | undefined;
/**
 * A screen laid out: its status line as the header, the title and meta, each block that has rows (a blank line apart),
 * and the counts as the footer. Nothing is wider than `width`.
 */
export declare function render(v: Screen, o: Opts): Line[];
/** The lines as text: SGR styles when `color`, else none at all. */
export declare function ansi(lines: Line[], color: boolean): string;
/** Where verification stands, as the status line says it: verified 2m ago, verifying…, or not verified. */
export declare function verification(s: StatusFacts, now: number): {
    text: string;
    style: Style[];
};
/**
 * The status line: two rows. The first, "↻ loopkit  ▰▰▰▰▱ 8/10 done · ~2h left · not verified · 1 needs you", drops
 * the verification first, then the time left, then the bar, when it does not fit; the time left shows only when known;
 * what needs the owner stays, and the row is cut, never wrapped.
 * The second is the focused iteration's title, dim plain text under the name, whole, cut with an ellipsis only past
 * the width. With `page`, each part's words in the first row (only the words: no bar, separator or space) link into the
 * report page; a link changes no width.
 */
export declare function statusLine(s: StatusFacts, o: Opts & {
    page?: string;
}): Line[];
