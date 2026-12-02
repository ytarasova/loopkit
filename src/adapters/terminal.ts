// The terminal renderer: a core view as styled lines, laid out for a width. No globals: the caller says how wide, the
// time and the charset, so the CLI and the mod draw the same lines; ansi() writes them for a terminal (SGR only when
// coloring), and the mod maps each span's style onto its own Text elements. Color is never the only signal: every
// colored part has its glyph or word.
import { stuck, type Block, type Chip, type Mark, type Row, type Screen, type StatusFacts } from "../core/screen";

export type Style = "bold" | "dim" | "green" | "red" | "yellow" | "magenta" | "cyan";
export type Span = { text: string; style?: Style[] };
export type Line = Span[];
/** unicode: box drawing and status glyphs, no private-use (font) code points. ascii: seven-bit only. */
export type Charset = "unicode" | "ascii";
export type Opts = { width: number; now: number; charset?: Charset };

const STYLE: Record<Mark, Style[]> = { delivered: ["green"], ok: ["green"], "not-yet": ["dim"], findings: ["red"], stale: ["yellow"],
  unchecked: ["magenta"], "needs-you": ["yellow", "bold"], "not-used": ["dim"], info: ["dim"] };
const CHARS = {
  unicode: { mark: { delivered: "✓", ok: "✓", "not-yet": "○", findings: "✗", stale: "⟳", unchecked: "?", "needs-you": "⚑", "not-used": "–", info: "•" } as Record<Mark, string>,
    sep: " · ", ell: "…", rule: "─", tee: "├─ ", elbow: "└─ ", pipe: "│  ", full: "▰", empty: "▱", rework: "↻", focus: "▸ " },
  ascii: { mark: { delivered: "+", ok: "+", "not-yet": "o", findings: "x", stale: "~", unchecked: "?", "needs-you": "!", "not-used": "-", info: "*" } as Record<Mark, string>,
    sep: " | ", ell: "...", rule: "-", tee: "|- ", elbow: "`- ", pipe: "|  ", full: "#", empty: ".", rework: "rework ", focus: "" },
};
const SGR: Record<Style, string> = { bold: "1", dim: "2", green: "32", red: "31", yellow: "33", magenta: "35", cyan: "36" };
const COL_MAX = 40, RULE_MAX = 100;

/** A mark's glyph and its style, in a charset. */
export const glyph = (m: Mark, charset: Charset = "unicode") => ({ glyph: CHARS[charset].mark[m], style: STYLE[m] });
// ponytail: one cell a code point; wide (CJK, emoji) text misaligns by its extra cells. A wcwidth table fixes it.
export const width = (s: string) => [...s].length;
const lineWidth = (l: Line) => l.reduce((n, s) => n + width(s.text), 0);
const pad = (s: string, n: number) => s + " ".repeat(Math.max(0, n - width(s)));
/**
 * Record text made safe for a terminal: tabs as spaces, every other control character (C0 but the newline, DEL, C1)
 * dropped, so no escape sequence or bell in an ask, a finding or a note reaches the screen. Newlines stay for wrap.
 */
export const clean = (s: string) => s.replace(/\t/g, " ").replace(/[\x00-\x09\x0b-\x1f\x7f-\x9f]/g, "");
/** A span: every span is made here, so every text is cleaned before it is measured. */
const sp = (text: string, ...style: Style[]): Span => style.length ? { text: clean(text), style } : { text: clean(text) };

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
  ...(x.mark && x.mark !== "info" && x.mark !== "not-yet" ? [sp(CHARS[c].mark[x.mark], ...STYLE[x.mark]), sp(" ")] : []),
  sp(x.text, ...(x.mark === "findings" || x.mark === "needs-you" || x.mark === "stale" ? STYLE[x.mark] : !x.mark || x.mark === "info" ? ["dim" as const] : []))]);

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

function block(b: Block, w: number, c: Charset): Line[] {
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
      lead.push(r.mark ? sp(ch.mark[r.mark], ...STYLE[r.mark]) : sp(" "), sp(" "));
      cont.push(sp("  "));
    }
    const cells = (r.cols ?? []).map((x, k) => b.tree ? `${x} ` : `${pad(x, cols[k]!)} `).join("");
    if (cells) lead.push(sp(cells, ...(r.mark === "not-used" || !r.mark ? ["dim" as const] : [])));
    // The text hangs under itself; with too little room left it starts on the next row, under the mark.
    const at = lineWidth(lead), roomy = w - at >= 24, hang = roomy ? at : lineWidth(cont) + 2;
    const words = [sp(r.text, ...(r.mark === "not-used" || (!r.mark && b.tree) ? ["dim" as const] : [])), ...(r.note ? [sp("  "), sp(r.note, "dim")] : [])];
    const rows = wrap(words, Math.max(8, w - hang));
    const under = (l: Line) => [...cont, sp(" ".repeat(Math.max(0, hang - lineWidth(cont)))), ...l];
    out.push(...roomy ? [[...lead, ...rows[0]!], ...rows.slice(1).map(under)] : [lead, ...rows.map(under)]);
  });
  return out;
}

/**
 * A view laid out: its status line as the header, the title and meta, each block that has rows (a blank line apart),
 * and the counts as the footer. Nothing is wider than `width`.
 */
export function render(v: Screen, o: Opts): Line[] {
  const w = Math.max(30, o.width), c = o.charset ?? "unicode";
  const head: Line[] = [
    ...(v.status ? [statusLine(v.status, o), []] : []),
    ...(v.title ? wrap([sp(v.title, "bold")], w) : []),
    ...(v.meta.length ? wrap(chips(v.meta, c), w) : []),
  ];
  const blocks = v.blocks.filter(b => b.rows.length).map(b => block(b, w, c));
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

/** The lines as text: SGR styles when `color`, else none at all. */
export function ansi(lines: Line[], color: boolean): string {
  return lines.map(trimEnd).map(l => l.map(s => color && s.style?.length && s.text ? `\x1b[${s.style.map(x => SGR[x]).join(";")}m${s.text}\x1b[0m` : s.text).join("").trimEnd()).join("\n");
}

/** A duration, coarse: "<1m", "12m", "1h40m", "3d4h". */
export const dur = (ms: number) => {
  const m = Math.round(ms / 60000);
  return m < 1 ? "<1m" : m < 60 ? `${m}m` : m < 2880 ? `${Math.floor(m / 60)}h${m % 60 ? `${m % 60}m` : ""}`
    : `${Math.floor(m / 1440)}d${Math.floor(m % 1440 / 60) ? `${Math.floor(m % 1440 / 60)}h` : ""}`;
};
/** Time left, never more precise than it is: to 5 minutes under an hour, 10 under two days, else the hour. */
export const rough = (ms: number) => {
  const step = ms < 3600000 ? 300000 : ms < 172800000 ? 600000 : 3600000;
  return dur(Math.max(step, Math.round(ms / step) * step));
};
/** A check older than this is drawn as getting old. */
const CHECK_FRESH_MS = 30 * 60000;

/**
 * The status line in `width` cells, never wrapped. Quiet while healthy: a count at zero is left out, and color shows
 * only where something asks for attention. Unknown is "--", never an old value. Parts are drawn in this order; when
 * they do not fit, whole parts go, the least kept first: pace, cost, focus, check, time left (or stuck), findings,
 * then the bar narrows to its count, then the count; the name, so the row is known, and what needs the owner go last.
 */
export function statusLine(s: StatusFacts, o: Opts): Line {
  const c = o.charset ?? "unicode", ch = CHARS[c], k = s.check;
  let cells = 5;
  const bar = (): Span[] => {
    if (!cells) return [];
    const full = s.total ? Math.round(cells * s.delivered / s.total) : 0;
    const tone: Style[] = stuck(s, o.now) ? ["red"] : ["green"];
    return c === "ascii" ? [sp("["), sp("#".repeat(full), ...tone), sp(".".repeat(cells - full), "dim"), sp("] ")]
      : [sp(ch.full.repeat(full), ...tone), sp(ch.empty.repeat(cells - full), "dim"), sp(" ")];
  };
  const checkAge = k && k.status !== "running" ? o.now - Date.parse(k.at) : 0;
  const t = clean(s.focus?.title ?? "").replace(/\s*\n\s*/g, " / ");
  const title = width(t) > 24 ? `${[...t].slice(0, 24 - width(ch.ell)).join("")}${ch.ell}` : t;
  const parts = (): [number, Span[] | undefined][] => [   // [priority, spans]: 1 is kept longest
    [1.5, [...(c === "unicode" ? [sp("◆ ", "cyan")] : []), sp("loopkit", "bold")]],
    [1, s.needsYou ? [sp(`needs you ${s.needsYou}`, "yellow", "bold")] : undefined],
    [2, [...bar(), sp(`${s.delivered}/${s.total}`, "bold")]],
    [3, s.findings || s.rework.rounds ? [...(s.findings ? [sp(`${s.findings} finding${s.findings === 1 ? "" : "s"}`, "red")] : []),
      ...(s.rework.rounds ? [sp(`${s.findings ? " " : ""}${ch.rework}${s.rework.rounds}${s.rework.repeating ? " repeating!" : ""}`, ...(s.rework.repeating ? ["red" as const] : ["dim" as const]))] : [])] : undefined],
    [4, s.delivered === s.total ? undefined : stuck(s, o.now) ? [sp(`stuck ${dur(o.now - Date.parse(s.progressAt))}`, "red", "bold")]
      : s.etaMs === undefined ? [sp("eta --", "dim")] : [sp(`~${rough(s.etaMs)}`, "cyan")]],
    [5, !k ? [sp("check --", "dim")] : k.status === "running" ? [sp(`check ${ch.mark.stale}`, "yellow")]
      : [sp(`check ${ch.mark[k.status === "clean" ? "ok" : k.status]} ${checkAge < 60000 ? "now" : `${dur(checkAge)} ago`}`,
        ...(k.status === "findings" ? ["red" as const] : k.status === "unchecked" ? ["magenta" as const] : checkAge > CHECK_FRESH_MS ? ["yellow" as const] : ["green" as const]))]],
    [6, s.focus ? [sp(`${ch.focus || "iter "}${title}`, "dim")] : undefined],
    [7, [sp(`$${s.costUsd.toFixed(2)}${s.costPerHour !== undefined ? ` ($${s.costPerHour.toFixed(2)}/h)` : ""}`, "dim")]],
    [8, s.linesPerHour !== undefined ? [sp(`${s.linesPerHour.toFixed(1)} lines/h`, "dim")] : undefined],
  ];
  let keep = 10;
  const line = (): Line => parts().filter((p): p is [number, Span[]] => !!p[1] && p[0] <= keep)
    .flatMap(([, spans], i) => [...(i ? [sp(ch.sep, "dim")] : []), ...spans]);
  while (lineWidth(line()) > o.width) {
    const kept = parts().filter(p => p[1] && p[0] <= keep).map(p => p[0]), top = Math.max(...kept);
    if (top === 2 && cells) cells = 0;   // the bar narrows to its count before the count goes
    else if (kept.length > 1) keep = Math.max(...kept.filter(x => x < top));
    else break;
  }
  return clip(line(), o.width, ch.ell);
}

/** The line cut to `w` cells, an ellipsis last where it was cut. */
function clip(l: Line, w: number, ell: string): Line {
  if (lineWidth(l) <= w) return l;
  const out: Line = [];
  let left = Math.max(0, w - width(ell));
  for (const s of l) { const t = [...s.text].slice(0, left).join(""); if (t) out.push({ ...s, text: t }); left -= width(t); }
  return [...out, sp(ell, "dim")];
}
