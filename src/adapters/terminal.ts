// The terminal renderer: a core screen as styled lines, laid out for a width. No globals: the caller says how wide, the
// time and the charset, so the CLI and the mod draw the same lines; ansi() writes them for a terminal (SGR only when
// coloring), and the mod maps each span's style onto its own Text and Link elements. Every word shown comes from the
// core's words; color is never the only signal: every colored part has its word.
import { verification, type Block, type Chip, type Mark, type Row, type Screen, type StatusFacts } from "../core/screen";
import { BRAND, done, left, LINE, MARK, needYou, PAGE_COUNT, VERIFIED, type Shown } from "../core/words";
import { PATH } from "../core/paths";
import { parts, plain } from "../core/said";

export type Style = "bold" | "dim" | "green" | "red" | "yellow" | "magenta" | "cyan";
export type Span = { text: string; style?: Style[]; href?: string };   // href: where the span links, where the surface draws links
export type Line = Span[];
/** unicode: box drawing and status glyphs, no private-use (font) code points. ascii: seven-bit only. */
export type Charset = "unicode" | "ascii";
// page: the report page's URL, where the surface draws links (statusLine, and each segment of a path in a screen's columns)
export type Opts = { width: number; now: number; charset?: Charset; page?: string };

const SHOWN: Record<Mark, Shown> = { delivered: LINE.delivered, "not-yet": LINE["not-yet"], findings: LINE.findings, stale: LINE.stale,
  unchecked: VERIFIED.unchecked, "needs-you": MARK["needs-you"], "not-used": MARK["not-used"], ok: MARK.ok, info: MARK.info };
const STYLE: Record<Mark, Style[]> = { delivered: ["green"], ok: ["green"], "not-yet": ["dim"], findings: ["red"], stale: ["yellow"],
  unchecked: ["magenta"], "needs-you": ["yellow", "bold"], "not-used": ["dim"], info: ["dim"] };
const CHARS = {
  unicode: { sep: " · ", ell: "…", rule: "─", tee: "├─ ", elbow: "└─ ", pipe: "│  ", full: "▰", empty: "▱" },
  ascii: { sep: " | ", ell: "...", rule: "-", tee: "|- ", elbow: "`- ", pipe: "|  ", full: "#", empty: "." },
};
const SGR: Record<Style, string> = { bold: "1", dim: "2", green: "32", red: "31", yellow: "33", magenta: "35", cyan: "36" };
const COL_MAX = 40, RULE_MAX = 100;

/** A mark's glyph and its style, in a charset. */
export const glyph = (m: Mark, charset: Charset = "unicode") => ({ glyph: charset === "ascii" ? SHOWN[m].ascii : SHOWN[m].mark, style: STYLE[m] });
const markOf = (m: Mark, c: Charset) => glyph(m, c).glyph;
// ponytail: one cell a code point; wide (CJK, emoji) text misaligns by its extra cells. A wcwidth table fixes it.
export const width = (s: string) => [...s].length;
const lineWidth = (l: Line) => l.reduce((n, s) => n + width(s.text), 0);
const pad = (s: string, n: number) => s + " ".repeat(Math.max(0, n - width(s)));
/**
 * Text made safe for a terminal: record text in it in quotes (said.ts), tabs as spaces, every other control character
 * (C0 but the newline, DEL, C1) and every bidi, zero-width or other format character dropped, so no escape sequence,
 * bell or reordering in an ask, a finding or a note reaches the screen. Newlines stay for wrap.
 */
export const clean = (s: string) => plain(s).replace(/\t/g, " ").replace(/[\x00-\x09\x0b-\x1f\x7f-\x9f\p{Cf}]/gu, "");
/** A span: every span is made here, so every text is cleaned before it is measured. */
const sp = (text: string, ...style: Style[]): Span => style.length ? { text: clean(text), style } : { text: clean(text) };
/** Text as spans: loopkit's own words in `style`; record text in it (said.ts) dim, in quotes, so it never reads as loopkit's. */
const say = (text: string, ...style: Style[]): Span[] => parts(text).map(p => p.said ? sp(`“${p.text}”`, "dim") : sp(p.text, ...style));
/**
 * A local file as a file:// URL, each path segment percent-encoded (spaces, brackets, '#', '?'); undefined past the
 * 2048 characters a terminal link takes.
 */
export const fileUrl = (path: string) => {
  const u = `file://${clean(path).split("/").map(encodeURIComponent).join("/")}`;
  return u.length + 64 <= 2048 ? u : undefined;   // 64: room for the anchor
};
/**
 * A cell as spans; a path's segments each link to their own prefix's anchor on the page (1.12.e20: 1 to #1, 12 to
 * #1.12, e20 to #1.12.e20), where there is a page. The dots between are not links.
 */
const linked = (x: string, page: string | undefined, style: Style[]): Span[] => !page || !PATH.test(x) ? [sp(x, ...style)]
  : x.split(".").flatMap((seg, i, all) => [...(i ? [sp(".", ...style)] : []), { ...sp(seg, ...style), href: `${page}#${encodeURIComponent(all.slice(0, i + 1).join("."))}` }]);

/** Words with their style, filled greedily into rows of `room` cells; the first row gets `first` cells. A word too long is cut. */
function wrap(words: Span[], room: number, first = room): Line[] {
  const out: Line[] = [[]];
  let used = 0;
  for (const w of words.flatMap(s => s.text.replace(/\s*\n\s*/g, " / ").split(/(?<= )/).filter(Boolean).map(t => ({ ...s, text: t })))) {
    let t = w.text;
    for (;;) {
      const max = out.length === 1 ? first : room;
      if (used + width(t.trimEnd()) <= max) { out.at(-1)!.push({ ...w, text: t }); used += width(t); break; }
      if (used === 0) {   // longer than a whole row: cut it
        out.at(-1)!.push({ ...w, text: [...t].slice(0, max).join("") });
        t = [...t].slice(max).join("");
      }
      out.push([]); used = 0;
      if (!t) break;
    }
  }
  return out.map(l => { const last = l.at(-1); if (last) l[l.length - 1] = { ...last, text: last.text.trimEnd() }; return l; });
}

const chips = (cs: Chip[], c: Charset): Line => cs.flatMap((x, i) => [...(i ? [sp(CHARS[c].sep, "dim")] : []),
  ...(x.mark && x.mark !== "info" && x.mark !== "not-yet" ? [sp(markOf(x.mark, c), ...STYLE[x.mark]), sp(" ")] : []),
  ...say(x.text, ...(x.mark === "findings" || x.mark === "needs-you" || x.mark === "stale" ? STYLE[x.mark] : !x.mark || x.mark === "info" ? ["dim" as const] : []))]);

/** Tree guides per row: for each ancestor level whether a later sibling follows, and whether the row is its parent's last. */
function guides(rows: Row[]): { anc: boolean[]; last: boolean }[] {
  const lastAt = (i: number) => {
    const d = rows[i]!.depth ?? 0;
    for (let j = i + 1; j < rows.length; j++) { const e = rows[j]!.depth ?? 0; if (e < d) return true; if (e === d) return false; }
    return true;
  };
  const open: boolean[] = [];   // open[k]: the row at depth k still has siblings to come
  return rows.map((r, i) => {
    const d = r.depth ?? 0, last = lastAt(i);
    open.length = d + 1; open[d] = !last;
    return { anc: open.slice(1, d), last };
  });
}

function block(b: Block, w: number, c: Charset, page?: string): Line[] {
  const ch = CHARS[c];
  const title = [sp(b.title, "bold"), sp(` ${ch.rule.repeat(Math.max(2, Math.min(w, RULE_MAX) - width(b.title) - 1))}`, "dim")];
  const marked = b.rows.some(r => r.mark);
  const cols: number[] = [];
  if (!b.tree) for (const r of b.rows) (r.cols ?? []).forEach((x, i) => { cols[i] = Math.min(COL_MAX, Math.max(cols[i] ?? 0, width(x))); });
  const g = b.tree ? guides(b.rows) : [];
  const out: Line[] = [title];
  b.rows.forEach((r, i) => {
    const lead: Span[] = [sp("  ")], cont: Span[] = [sp("  ")];
    if (b.tree && (r.depth ?? 0) > 0) {
      const guide = g[i]!.anc.map(a => a ? ch.pipe : "   ").join("");
      lead.push(sp(`${guide}${g[i]!.last ? ch.elbow : ch.tee}`, "dim"));
      cont.push(sp(`${guide}${g[i]!.last ? "   " : ch.pipe}`, "dim"));
    }
    if (marked) {
      lead.push(r.mark ? sp(markOf(r.mark, c), ...STYLE[r.mark]) : sp(" "), sp(" "));
      cont.push(sp("  "));
    }
    const cellStyle: Style[] = r.mark === "not-used" || !r.mark ? ["dim"] : [];
    (r.cols ?? []).forEach((x, k) => lead.push(...linked(x, page, cellStyle), sp(" ".repeat(b.tree ? 1 : Math.max(1, cols[k]! - width(x) + 1)))));
    // The text hangs under itself; with too little room left it starts on the next row, under the mark.
    const at = lineWidth(lead), roomy = w - at >= 24, hang = roomy ? at : lineWidth(cont) + 2;
    const words = [...say(r.text, ...(r.mark === "not-used" || (!r.mark && b.tree) ? ["dim" as const] : [])), ...(r.note ? [sp("  "), ...say(r.note, "dim")] : [])];
    const rows = wrap(words, Math.max(8, w - hang));
    const under = (l: Line) => [...cont, sp(" ".repeat(Math.max(0, hang - lineWidth(cont)))), ...l];
    out.push(...roomy ? [[...lead, ...rows[0]!], ...rows.slice(1).map(under)] : [lead, ...rows.map(under)]);
  });
  return out;
}

/**
 * A screen laid out: its status line as the header, the title and meta, each block that has rows (a blank line apart),
 * and the counts as the footer. Nothing is wider than `width`.
 */
export function render(v: Screen, o: Opts): Line[] {
  const w = Math.max(30, o.width), c = o.charset ?? "unicode";
  const head: Line[] = [
    ...(v.status ? [...statusLine(v.status, o), []] : []),
    ...(v.title ? wrap(say(v.title, "bold"), w) : []),
    ...(v.meta.length ? wrap(chips(v.meta, c), w) : []),
  ];
  const blocks = v.blocks.filter(b => b.rows.length).map(b => block(b, w, c, o.page));
  const foot: Line[] = v.counts.length ? [[], ...wrap(chips(v.counts, c), w)] : [];
  return [...head, ...blocks.flatMap((b, i) => [...(i || head.length ? [[]] : []), ...b]), ...foot];
}

/** The line with no trailing blanks, styled or not. */
const trimEnd = (l: Line): Line => {
  const out = [...l];
  while (out.length && !out.at(-1)!.text.trim()) out.pop();
  if (out.length) out[out.length - 1] = { ...out.at(-1)!, text: out.at(-1)!.text.trimEnd() };
  return out;
};

/**
 * The lines as text: SGR styles when `color`, else none at all; with color, a span's link as an OSC 8 hyperlink (a
 * terminal without them shows the text alone).
 */
export function ansi(lines: Line[], color: boolean): string {
  const styled = (s: Span) => color && s.style?.length && s.text ? `\x1b[${s.style.map(x => SGR[x]).join(";")}m${s.text}\x1b[0m` : s.text;
  return lines.map(trimEnd).map(l => l.map(s => color && s.href && s.text ? `\x1b]8;;${clean(s.href)}\x1b\\${styled(s)}\x1b]8;;\x1b\\` : styled(s)).join("").trimEnd()).join("\n");
}

const TONE: Record<ReturnType<typeof verification>["state"], Style> = { verified: "green", verifying: "yellow", "not-verified": "red" };

/**
 * The status line: two rows. The first, "↻ loopkit  ▰▰▰▰▱ 8/10 done · ETA ~2h · not verified · 1 needs you", drops
 * the verification first, then the time left, then the bar, when it does not fit; the time left shows only when known;
 * what needs the owner stays, and the row is cut, never wrapped.
 * The second is the focused iteration's title, dim plain text under the name, whole, cut with an ellipsis only past
 * the width. With `page`, each part's words in the first row (only the words: no bar, separator or space) link into the
 * report page; a link changes no width.
 */
export function statusLine(s: StatusFacts, o: Opts & { page?: string }): Line[] {
  const c = o.charset ?? "unicode", mark = c === "ascii" ? BRAND.ascii : BRAND.mark, sep = CHARS[c].sep;
  const at = (anchor: string, x: Span): Span => o.page ? { ...x, href: `${o.page}#${encodeURIComponent(anchor)}` } : x;
  let bar = true, verify = true, eta = s.etaMs !== undefined && s.delivered < s.total;
  const row = (): Line => {
    const full = s.total ? Math.round(5 * s.delivered / s.total) : 0;
    const v = verification(s, o.now);
    const parts: Span[][] = [
      [...(bar ? [sp(CHARS[c].full.repeat(full), "green"), sp(CHARS[c].empty.repeat(5 - full), "dim"), sp(" ")] : []), at("done-when", sp(done(s.delivered, s.total), "bold"))],
      ...(eta ? [[at("numbers", sp(left(s.etaMs!), "cyan"))]] : []),
      ...(verify ? [[at(s.check?.status === "findings" ? "attention" : "verification", sp(v.text, TONE[v.state]))]] : []),
      ...(s.needsYou ? [[at("needs-you", sp(needYou(s.needsYou), "yellow"))]] : []),
      ...(["outOfDate", "decisions", "handedOff"] as const).flatMap(k => s.pages?.[k] ? [[at("pages", sp(PAGE_COUNT[k](s.pages[k]), "yellow"))]] : []),
    ];
    // The mark, a space of its own, the name: "↻ loopkit", the mark one column wide.
    return [sp(mark, "bold"), sp(" "), sp(BRAND.name, "bold"), sp("  "), ...parts.flatMap((p, i) => [...(i ? [sp(sep, "dim")] : []), ...p])];
  };
  for (const narrow of [() => verify = false, () => eta = false, () => bar = false]) { if (lineWidth(row()) <= o.width) break; narrow(); }
  const first = clip(row(), o.width, CHARS[c].ell);
  if (!s.focus) return [first];
  // Under the name: indented by the mark and its space.
  const indent = " ".repeat(width(mark) + 1);
  // The title alone on its row, on no command line: dim plain text, no quotes (status-line spec), every control, bidi and
  // invisible character taken out as the terminal takes them out (`clean`, through `sp`).
  return [first, clip([sp(indent), sp(s.focus.title.replace(/\s*\n\s*/g, " / "), "dim")], o.width, CHARS[c].ell)];
}

/** The line cut to `w` cells, an ellipsis last where it was cut. */
function clip(l: Line, w: number, ell: string): Line {
  if (lineWidth(l) <= w) return l;
  const out: Line = [];
  let left = Math.max(0, w - width(ell));
  for (const s of l) {
    const whole = width(s.text) <= left, t = whole ? s.text : [...s.text].slice(0, left).join("").trimEnd();   // no space before the ellipsis
    if (t) out.push({ ...s, text: t });
    left -= width(t);
    if (!whole || left <= 0) break;
  }
  return [...out, sp(ell, "dim")];
}
