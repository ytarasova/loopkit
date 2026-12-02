import { type Mark, type Screen, type StatusFacts } from "../core/screen";
export type Style = "bold" | "dim" | "green" | "red" | "yellow" | "magenta" | "cyan";
export type Span = {
    text: string;
    style?: Style[];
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
 * A view laid out: its status line as the header, the title and meta, each block that has rows (a blank line apart),
 * and the counts as the footer. Nothing is wider than `width`.
 */
export declare function render(v: Screen, o: Opts): Line[];
/** The lines as text: SGR styles when `color`, else none at all. */
export declare function ansi(lines: Line[], color: boolean): string;
/** A duration, coarse: "<1m", "12m", "1h40m", "3d4h". */
export declare const dur: (ms: number) => string;
/** Time left, never more precise than it is: to 5 minutes under an hour, 10 under two days, else the hour. */
export declare const rough: (ms: number) => string;
/**
 * The status line in `width` cells, never wrapped. Quiet while healthy: a count at zero is left out, and color shows
 * only where something asks for attention. Unknown is "--", never an old value. Parts are drawn in this order; when
 * they do not fit, whole parts go, the least kept first: pace, cost, focus, check, time left (or stuck), findings,
 * then the bar narrows to its count, then the count; the name, so the row is known, and what needs the owner go last.
 */
export declare function statusLine(s: StatusFacts, o: Opts): Line;
