import { atom, read, update, type EngineInterface, type On } from "claude-code";
import { ansi, BRAND, ERROR, fileUrl, render, statusLine, type Line, type Loopkit, type Proc, type Screen, type StatusFacts, type Style } from "./core.js";
import type { LoopkitShown } from "../types/index";

// How loopkit draws in Claude Code: /loopkit's output row from its screen, and loopkit's own status line row, both with
// the surface's Text and Link elements; and the session state that drawing reads. The hooks module (loopkit.ts) says
// what to draw; this file draws it.
type $ = EngineInterface;
// What the status line draws from: the last status, or the error a hook met, and the report page's URL its parts link
// into. Written on events, read while drawing.
export type Shown = { status?: StatusFacts; error?: string; page?: string } | null;
const STATUS = atom({ plugin: "loopkit-mod", key: "status" } as const, null as LoopkitShown);
const SENT = atom({ plugin: "loopkit-mod", key: "lastSent" } as const, null as string | null);

// Per load of the module: a reload starts them again.
let charset: "unicode" | "ascii" = "unicode";            // the `charset` option
let terminal = true;                                     // the session's surface draws the StatusLine; else $.ui.status
let cleared = false;                                     // on the terminal, the pinned status text an earlier load left is cleared
let ticking = false;                                     // the status line's minute tick is running
// The screens of /loopkit's recent output rows, by their text: the CommandOutput hook draws the row from its screen.
// ponytail: a module variable, so a reload loses them and those rows draw as plain text; $.state if that matters.
const screens = new Map<string, Screen>();

/** A /loopkit output row's screen, kept for its CommandOutput drawing (the 50 latest); gives the row's text back. */
export function remember(text: string, screen: Screen | undefined) {
  if (screen) screens.set(text, screen);
  if (screens.size > 50) screens.delete(screens.keys().next().value!);
  return text;
}
async function shown($: $) { return await read($, STATUS) as Shown; }

// <git common dir>/loopkit: the mod's own files, outside the working folder, so a turn end changes nothing there.
export const own = async (proc: Proc) => `${(await proc.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"])).stdout.trim()}/loopkit`;
/** Writes the report page there; gives its URL for links into it: http on 127.0.0.1, else file:// (none where too long). */
export async function writePage($: $, lk: Loopkit, proc: Proc) {
  const dir = await own(proc), path = `${dir}/report.html`;
  await lk.report("html", path);
  // Over http on 127.0.0.1 where the mod's one-page server (serve/serve.ts) answers: most embedded terminals open only
  // http links. It starts one when none answers and reuses it across reloads; it prints its port and the token its
  // path needs. Else the file:// URL.
  const r = await proc.run(["bun", `${$.plugin.root}/serve/serve.ts`, dir], { timeoutMs: 8000 });
  const m = r.code === 0 ? /^(\d{2,5}) ([0-9a-f-]{36})$/.exec(r.stdout.trim()) : null;
  return m ? `http://127.0.0.1:${m[1]}/${m[2]}/report.html` : fileUrl(path);
}
/**
 * Feedback delivery, its one home: whether these findings differ from the last sent this session; when they do, they
 * become the last sent. With none (`undefined`: a check run found nothing), the last sent is forgotten, so a failure that
 * comes back is sent again.
 */
export async function unsent($: $, text: string | undefined) {
  if (text === undefined) return void await update($, SENT, () => null);
  let h = 5381;
  for (const c of text) h = (h * 33 + c.charCodeAt(0)) >>> 0;
  const digest = `${text.length}:${h.toString(36)}`;
  if ((await read($, SENT)) === digest) return false;
  await update($, SENT, () => digest);
  return true;
}

// Theme keys where the theme has one, so the colors follow the person's theme.
const COLOR: Partial<Record<Style, string>> = { green: "success", red: "error", yellow: "warning", magenta: "magenta", cyan: "suggestion" };
type El = (p: Record<string, unknown>) => unknown;
/**
 * Styled lines as Text elements: one Text a row, a nested Text a span, cut, never wrapped, at the row's edge. Spans in a
 * row that link to the same place are one Link around their Texts.
 */
const draw = (T: El, L: El, lines: Line[]) => lines.map(l => {
  const text = (s: Line[number]) => T({ children: s.text, ...(s.style?.includes("bold") && { bold: true }), ...(s.style?.includes("dim") && { dimColor: true }),
    ...(s.style?.map(x => COLOR[x]).find(Boolean) && { color: s.style.map(x => COLOR[x]).find(Boolean) }) });
  const runs: Line[] = [];
  for (const s of l) (runs.at(-1)?.[0]?.href === s.href && s.href ? runs.at(-1)! : (runs.push([]), runs.at(-1)!)).push(s);
  return T({ wrap: "truncate-end", children: l.length ? runs.map(r => r[0]!.href ? L({ href: r[0]!.href, children: r.map(text) }) : r.map(text)).flat() : " " });
});
/** On the terminal, once a load: the pinned status text an earlier load of the mod left goes; loopkit's row replaces it. */
function clear($: $) { if (terminal && !cleared) { cleared = true; $.ui.status(undefined); } }
/**
 * The check's age and the time since progress move on: a minute's tick draws the status line again. `every` stops at
 * a reload (the API's word), which also clears `ticking`, so the next publish after a reload starts it again.
 */
function tick($: $) { if (!ticking) { ticking = true; $.clock.every(60000, () => void update($, STATUS, v => v && { ...v })); } }
/**
 * The status as the status line shows it, or the error; on a surface with no StatusLine, as the pinned status text.
 * `surface`, given at the session's start, says which. Gives that text back, for the log.
 */
export async function publish($: $, s: Shown, surface?: string | null): Promise<string> {
  if (surface !== undefined) terminal = surface === "terminal" || surface === null;
  tick($);
  clear($);
  const page = s?.page ?? (await shown($))?.page;   // a status written with no page keeps the page last written
  await update($, STATUS, () => ({ ...s, ...(page && { page }) }) as LoopkitShown);
  // The engine names the plugin before a pinned status: the first row, less loopkit's own mark and name.
  const text = s?.error ? s.error : s?.status
    ? ansi(statusLine(s.status, { width: 120, now: Date.now(), charset }).slice(0, 1), false).replace(/^\S* ?loopkit {2}/, "") : "";
  if (!terminal) $.ui.status(text || undefined);
  return text;
}
/** While the turn end's check runs, the status line says so. */
export async function checking($: $) {
  const before = await shown($);
  if (before?.status) await publish($, { ...before, status: { ...before.status, check: { status: "running", at: new Date().toISOString() } } });
}
/** A hook failed: the status line says so. */
export function failed($: $) { return publish($, { error: ERROR }); }

/** The drawing hooks, with the `charset` option. */
export function drawHooks(on: On, options: Record<string, unknown>) {
  charset = options.charset === "ascii" ? "ascii" : "unicode";

  // /loopkit's output row, drawn from its screen: colored, aligned, wrapped to the transcript's width, each segment of a
  // path a link into the report page where one is written. The text stays what the model reads. A row with no screen
  // here (another command, or one from before a reload) draws as it was.
  on("ui.render", { component: "CommandOutput" }, async ($, e, next) => {
    const screen = e.props.command === "loopkit" ? screens.get(e.props.text) : undefined;
    if (!screen) return next(e);
    const { Box, Text, Link } = $.ui.resolve(e);
    const page = (await shown($))?.page;
    const lines = render(screen, { width: Math.max(40, (e.viewport?.columns ?? 100) - 6), now: await $.clock.now(), charset, ...(page && { page }) });
    return Box({ flexDirection: "column", children: draw(Text as never, Link as never, lines) as never });
  });

  // loopkit's own rows in the status line (the counts, then the focus), above whatever the person's statusLine command
  // prints. Each part links into the report page where one is written; the site takes no keys, so a link is how a part
  // is clicked.
  on("ui.render", { component: "StatusLine" }, async ($, e, next) => {
    const s = await shown($);
    if (!s || e.props.maxRows < 1) return next(e);
    clear($);
    const { Box, Text, Link } = $.ui.resolve(e);
    const mark = charset === "ascii" ? BRAND.ascii : BRAND.mark;
    const rows: Line[] = s.error ? [[{ text: `${mark} ${BRAND.name}  `, style: ["bold"] }, { text: s.error, style: ["red"] }]]
      : statusLine(s.status!, { width: e.props.columns, now: await $.clock.now(), charset, ...(s.page && { page: s.page }) });
    // No more rows than there are to spare; with rows left over, whatever the person's statusLine command prints.
    const ours = rows.slice(0, e.props.maxRows);
    return Box({ flexDirection: "column", children: [...draw(Text as never, Link as never, ours), ...(e.props.maxRows > ours.length ? [await next(e)] : [])] as never });
  });
}
