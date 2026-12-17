import type { EngineInterface } from "claude-code";
import { NAME } from "./core.js";

// Agent levels in the mod: the session's level and the loop it runs on a one-minute clock. No session cron: a reload or
// restart runs session.start, which starts the clock again. Every judgement of the work itself is the skills'.
type $ = EngineInterface;
export type Level = "L0" | "L1" | "L2" | "L3";
export type LevelInfo = { level: Level; session: string; parent?: string; from: "env" | "stored" };
export const LEVELS: readonly Level[] = ["L0", "L1", "L2", "L3"];
// The loop's prompt per level. Not a slash line: the host refuses a prompt.submit text beginning with "/" ("would run a
// command as the user"), and a skill is not a registered command; so the text asks for the skill's run in words.
const LOOPS: Partial<Record<Level, { what: string; skill: string; verb: string }>> = {
  L2: { what: "L2 sweep", skill: "loopkit:orchestrate", verb: "sweep" },
  L1: { what: "L1 roll call", skill: "loopkit:supervise", verb: "roll call" },
};
export const PROMPT: Partial<Record<Level, (slot: string) => string>> = Object.fromEntries(Object.entries(LOOPS).map(([l, p]) =>
  [l, (slot: string) => `Scheduled by the loopkit mod (${p.what}, slot ${slot}): run the ${p.skill} skill's ${p.verb}, as /${p.skill} ${p.verb} would.`]));
const MINUTE: Partial<Record<Level, number>> = { L2: 3, L1: 7 };   // the units digit of the minute a loop's slot starts at
const LATE = 2;                                                     // a tick up to two minutes late still belongs to the slot
const STALE_MS = 60 * 60_000;

/**
 * The slot `date` falls in for the level's loop ("YYYY-MM-DD HH:MM", local, keyed by the slot's own minute), or
 * undefined: no slot now, or no loop. A tick in minutes m..m+2 of each ten (a minute missed under load) is in slot m.
 */
// Slots are local wall-clock: the repeated hour at the end of daylight saving finds its slots already stored and skips them once (accepted).
export function slotOf(level: Level, date: Date): string | undefined {
  const m = MINUTE[level], late = date.getMinutes() % 10 - (m ?? 0);
  if (m === undefined || late < 0 || late > LATE) return undefined;
  const p = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${p(date.getMonth() + 1)}-${p(date.getDate())} ${p(date.getHours())}:${p(date.getMinutes() - late)}`;
}
/** Whether a fire may go: nothing submitted yet, the main loop finished a turn after the last submit, or it is over an hour old. */
export const due = (nowMs: number, submittedAt?: number, ranAt?: number) =>
  submittedAt === undefined || (ranAt !== undefined && ranAt > submittedAt) || nowMs - submittedAt > STALE_MS;

// Per load of the module: a reload starts it again.
let here: string | undefined;                 // the folder the level is kept under
let timer: { cancel: () => void } | undefined;
export const setHere = (f: string | undefined) => { here = f; };
/** The folder the level belongs to, or "" when none is known (an empty answer is never kept: the next call asks again). */
export async function folderOf($: $): Promise<string> {
  if (here) return here;
  const p = (await $.process.run(["pwd"]).catch(() => undefined))?.stdout.trim() ?? "";
  if (p) here = p;
  return p;
}

/**
 * One JSON line in <git common dir>/loopkit/levels.log, else $HOME/.loopkit/levels.log, the last 2000 kept. Only the
 * fields given: no prompt text, email or secret goes in. Never throws.
 */
export async function levelsLog($: $, entry: { kind: string; session?: string; level?: string; [k: string]: unknown }) {
  try {
    const line = JSON.stringify({ at: new Date().toISOString(), session: entry.session ?? null, level: entry.level ?? null, ...entry });
    const sh = 'd="$(git rev-parse --path-format=absolute --git-common-dir 2>/dev/null)"; if [ -n "$d" ]; then d="$d/loopkit"; else d="$HOME/.loopkit"; fi; '
      // Trimmed to the last 2000 only when over 2500, through a temp file of this process's own, so sessions sharing one
      // git common dir rarely trim together. ponytail: a line appended between the tail and the mv of another session's
      // trim is lost (a window of milliseconds, once per 500 lines); upgrade to a lock if the log ever matters more.
      + 'mkdir -p "$d" && cat >> "$d/levels.log" && if [ "$(wc -l < "$d/levels.log")" -gt 2500 ]; then '
      + 'tail -n 2000 "$d/levels.log" > "$d/levels.log.$$" && mv "$d/levels.log.$$" "$d/levels.log"; fi';
    const cwd = await folderOf($);
    await $.process.run(["sh", "-c", sh], { ...(cwd && { cwd }), stdin: `${line}\n` });
  } catch { /* a log that cannot be written never stops a hook */ }
}

type Declared = { level?: string; session?: string; parent?: string };
const valid = (d: Declared): d is { level: Level; session: string; parent?: string } =>
  LEVELS.includes(d.level as Level) && !!d.session && NAME.test(d.session) && (d.parent === undefined || NAME.test(d.parent));
const key = (what: string, folder: string) => `${what}:${folder}`;
async function get($: $, k: string) { try { return await $.store.get(k); } catch { return undefined; } }
async function put($: $, k: string, v: unknown) { try { await (v === undefined ? $.store.delete(k) : $.store.set(k, v as never)); } catch { /* kept nowhere: the next tick tries again */ } }

/** `L0`..`L3` in either case, or a bare digit 0..3, as `L<n>` (the spellings host.ts reads LOOPKIT_LEVEL in); else as given. */
const normLevel = (v: string | undefined) => v?.match(/^l?([0-3])$/i) ? `L${v.slice(-1)}` : v;
// The environment declares a level only when LOOPKIT_LEVEL is set: LOOPKIT_SESSION alone is the pages setting.
async function declaredByEnv($: $): Promise<Declared> {
  const opt = (v: Promise<string | undefined>) => v.then(x => x || undefined, () => undefined);
  return { level: normLevel(await opt($.env.get("LOOPKIT_LEVEL"))), session: await opt($.env.get("LOOPKIT_SESSION")), parent: await opt($.env.get("LOOPKIT_PARENT")) };
}

/** The session's level: the environment wins, else what /loopkit level stored for the folder. An invalid value is ignored and logged. */
export async function levelOf($: $): Promise<LevelInfo | undefined> {
  const e = await declaredByEnv($);
  if (e.level !== undefined) {
    if (valid(e)) return { ...e, from: "env" };
    await levelsLog($, { kind: "refuse", why: "invalid level, session or parent in the environment; ignored" });
  }
  const folder = await folderOf($);
  const s = folder ? await get($, key("level", folder)) as Declared | undefined : undefined;
  if (s === undefined) return undefined;
  if (valid(s)) return { ...s, from: "stored" };
  await levelsLog($, { kind: "refuse", why: "invalid stored level; ignored" });
  return undefined;
}

/** The loop's minute: fires once per slot, and only when the last fire has run (due). */
export async function tick($: $, info: LevelInfo) {
  try {
    const now = await $.clock.now(), slot = slotOf(info.level, new Date(now)), text = PROMPT[info.level];
    if (!slot || !text) return;
    const f = await folderOf($), who = { session: info.session, level: info.level };
    const lastSlot = await get($, key("slot", f)) as string | undefined, submitted = await get($, key("submitted", f)) as number | undefined;
    if (lastSlot === slot) return;
    await put($, key("slot", f), slot);
    if (!due(now, submitted, await get($, key("ran", f)) as number | undefined)) return levelsLog($, { ...who, kind: "skip", slot, why: "last fire has not run" });
    await put($, key("submitted", f), now);
    // The engine holds a submitted prompt until the session is idle (a turn of its own) and the call resolves when it is
    // queued. Only a refusal (a hook's or the engine's: { drop } or a rejection) comes back here and releases the slot; a
    // queued prompt removed later (an Esc) does not, and its fire waits out the 60-minute stale limit.
    const release = async (why: string) => {
      if (await get($, key("slot", f)) === slot) {   // only while no later slot has taken the key
        await put($, key("slot", f), lastSlot ?? "");
        await put($, key("submitted", f), submitted);
      }
      await levelsLog($, { ...who, kind: "skip", slot, why });
    };
    void $.prompt.submit({ text: text(slot) }).then(
      r => (r.drop !== undefined ? release("dropped") : levelsLog($, { ...who, kind: "fire", slot })), () => release("dropped"));
  } catch { /* the next minute tries again */ }
}

/** Reads the level, logs it, and starts the minute clock when it has a loop; the previous clock of this load stops. */
export async function startLevel($: $) {
  timer?.cancel(); timer = undefined;
  const info = await levelOf($);
  if (!info) return;
  await levelsLog($, { kind: "level", level: info.level, session: info.session, ...(info.parent && { parent: info.parent }), from: info.from });
  if (!PROMPT[info.level]) return;
  if (!await folderOf($)) return levelsLog($, { kind: "refuse", session: info.session, level: info.level, why: "no working folder known; no loop" });
  timer = $.clock.every(60_000, () => tick($, info));
}

/** The main loop finished a turn that took `durationMs`: the last fire has run only if that turn started after the submit. */
export async function ran($: $, durationMs?: number) {
  if (!timer || typeof durationMs !== "number") return;   // no duration, no proof the turn began after the submit
  const f = await folderOf($), now = await $.clock.now(), submitted = await get($, key("submitted", f)) as number | undefined;
  if (submitted === undefined || now - durationMs >= submitted) await put($, key("ran", f), now);
}

const flag = (w: string[], n: string) => { const i = w.indexOf(n); return i < 0 ? undefined : w[i + 1] ?? ""; };

/** /loopkit level [L0|L1|L2|L3 --session <name> [--parent <name>] | off]: its text. */
export async function levelCommand($: $, w: string[]): Promise<string> {
  const f = await folderOf($), k = key("level", f), what = w[0];
  if (what !== undefined && valid(await declaredByEnv($))) {
    return "loopkit: the environment (LOOPKIT_LEVEL, LOOPKIT_SESSION) sets this session's level and wins; /loopkit level changes nothing here";
  }
  if (what !== undefined && !f) return "loopkit: no working folder is known, so no level can be kept; nothing changed";
  if (what === undefined) {
    const i = await levelOf($);
    return i ? `level ${i.level}, session ${i.session}${i.parent ? `, parent ${i.parent}` : ""} (from ${i.from === "env" ? "the environment" : "/loopkit level, kept for this folder"})`
      : "no level set: /loopkit level L0|L1|L2|L3 --session <name> [--parent <name>]";
  }
  if (what === "off") {
    try { await $.store.delete(k); } catch { /* none kept */ }
    await startLevel($);
    await levelsLog($, { kind: "level", level: "off" });
    return "level cleared";
  }
  const d: Declared = { level: normLevel(what), session: flag(w, "--session"), parent: flag(w, "--parent") };
  if (!valid(d)) {
    const why = !LEVELS.includes(d.level as Level) ? "the level is L0, L1, L2 or L3" : "--session and --parent take a name (letters, digits, spaces and - ' . _, at most 64)";
    await levelsLog($, { kind: "refuse", why: "level command refused" });
    return `loopkit: ${why}`;
  }
  await put($, k, { level: d.level, session: d.session, ...(d.parent && { parent: d.parent }) });
  await startLevel($);
  return `level ${d.level}, session ${d.session}${d.parent ? `, parent ${d.parent}` : ""}, kept for this folder`;
}
