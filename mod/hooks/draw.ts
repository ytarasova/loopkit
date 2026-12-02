import { atom, read, update, type EngineInterface, type On } from "claude-code";
import { ansi, render, statusLine, type Line, type Screen, type StatusFacts, type Style } from "./core.js";
import type { LoopkitShown } from "../types/index";

// How loopkit draws in Claude Code: /loopkit's output row from its screen, and loopkit's own status line row, both with
// the surface's Text elements. The hooks module (loopkit.ts) says what to draw; this file draws it.
type $ = EngineInterface;
// What the status line draws from: the last status, or the error a hook met. Written on events, read while drawing.
export type Shown = { status?: StatusFacts; error?: string } | null;
const STATUS = atom({ plugin: "loopkit-mod", key: "status" } as const, null as LoopkitShown);

// Per load of the module: a reload starts them again.
let charset: "unicode" | "ascii" = "unicode";            // the `charset` option
let terminal = true;                                     // the session's surface draws the StatusLine; else $.ui.status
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

// Theme keys where the theme has one, so the colors follow the person's theme.
const COLOR: Partial<Record<Style, string>> = { green: "success", red: "error", yellow: "warning", magenta: "magenta", cyan: "suggestion" };
/** Styled lines as Text elements: one Text a row, a nested Text a span, cut (never wrapped) at the row's edge. */
const draw = (T: (p: Record<string, unknown>) => unknown, lines: Line[]) => lines.map(l => T({ wrap: "truncate-end",
  children: l.length ? l.map(s => T({ children: s.text, ...(s.style?.includes("bold") && { bold: true }), ...(s.style?.includes("dim") && { dimColor: true }),
    ...(s.style?.map(x => COLOR[x]).find(Boolean) && { color: s.style.map(x => COLOR[x]).find(Boolean) }) })) : " " }));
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
  await update($, STATUS, () => s as LoopkitShown);
  const text = s?.error ? `loopkit: ${s.error}` : s?.status
    ? ansi([statusLine(s.status, { width: 120, now: Date.now(), charset })], false).replace(/^(◆ )?loopkit( · | \| )/, "") : "";
  if (!terminal) $.ui.status(text || undefined);
  return text;
}
/** While the turn end's check runs, the status line says so. */
export async function checking($: $) {
  const before = (await shown($))?.status;
  if (before) await publish($, { status: { ...before, check: { status: "running", at: new Date().toISOString() } } });
}
/** A hook failed: the status line says so. */
export function failed($: $) { return publish($, { error: "error (see /loopkit report)" }); }

/** The drawing hooks, with the `charset` option. */
export function drawHooks(on: On, options: Record<string, unknown>) {
  charset = options.charset === "ascii" ? "ascii" : "unicode";

  // /loopkit's output row, drawn from its screen: colored, aligned, wrapped to the transcript's width. The text stays
  // what the model reads. A row with no screen here (another command, or one from before a reload) draws as it was.
  on("ui.render", { component: "CommandOutput" }, async ($, e, next) => {
    const screen = e.props.command === "loopkit" ? screens.get(e.props.text) : undefined;
    if (!screen) return next(e);
    const { Box, Text } = $.ui.resolve(e);
    const lines = render(screen, { width: Math.max(40, (e.viewport?.columns ?? 100) - 6), now: await $.clock.now(), charset });
    return Box({ flexDirection: "column", children: draw(Text as never, lines) as never });
  });

  // loopkit's own row in the status line, above whatever the person's statusLine command prints.
  on("ui.render", { component: "StatusLine" }, async ($, e, next) => {
    const s = await shown($);
    if (!s || e.props.maxRows < 1) return next(e);
    const { Box, Text } = $.ui.resolve(e);
    const line: Line = s.error ? [{ text: "◆ loopkit", style: ["bold"] }, { text: ` ${s.error}`, style: ["red"] }]
      : statusLine(s.status!, { width: e.props.columns, now: await $.clock.now(), charset });
    // One row to spare: loopkit's alone. More: loopkit's, then whatever the person's statusLine command prints.
    return Box({ flexDirection: "column", children: [...draw(Text as never, [line]), ...(e.props.maxRows > 1 ? [await next(e)] : [])] as never });
  });
}
