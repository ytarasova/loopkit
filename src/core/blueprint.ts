import { matches, parseConfig, strings } from "./judge";
import { acceptBlueprint, SUBJECT, blueprintChange, styleIdle } from "./words";
import type { Row, Trigger } from "./module";
import { paths } from "./paths";
import type { Artifacts, Store } from "./ports";
import { MODULE_NAME, subjectOf, type Decision, type LkRecord } from "./records";
import { raw } from "./said";
import type { Style } from "./style";

/**
 * The effective blueprint: its rows, each row refused alone with why, the hash of the file it was read from, and what a
 * style opted into found nothing to apply to ("tdd: no check rows"): applied to nothing and refused nothing.
 */
// model: the blueprint's model setting, which the review asks (absent: none is set, or the blueprint is unread).
export type Blueprint = { rows: Row[]; refused: { name: string; why: string }[]; hash?: string; idle?: string[]; model?: { argv: string[] } };

/** The name a judgement on the blueprint itself takes, when no row can be told apart: the blueprint unreadable or unread. */
export const BLUEPRINT_ROW = "blueprint";
/** Why a module of another name is refused. */
const NAMED = "a module's name is letters, digits and - . _, at most 64";
const MODES = ["off", "observe", "enforce"];
/** When a check row runs unless it says otherwise; a refused row is judged on the same. */
export const CHECK_ON: Trigger[] = [{ on: "turn-end" }, { on: "close" }];
/** The review row a blueprint implies when it names none: the done-when review, at the close. */
const REVIEW: Row = { name: "review", uses: "review", on: [{ on: "close" }], mode: "enforce" };

// A time a trigger waits: "15m", "2h".
const DURATION = /^[1-9]\d*[smhd]$/;
/**
 * A trigger as written, or why it is not usable (spec §4: a bad trigger refuses its row only). `every` is a count of
 * 1 or more for `steps`, a time such as "15m" for any other; `debounceMs` a number of 0 or more; `minGap` a time;
 * `cron` some text (its fields are read where the clock is, Part C).
 */
function trigger(t: unknown): Trigger | string {
  if (typeof t === "string") return t ? { on: t } : "a trigger needs a name";
  const x = (typeof t === "object" && t !== null ? t : {}) as Record<string, unknown>;
  if (typeof x.on !== "string" || !x.on) return "each trigger is a name or { on: <name> }";
  const { on, every, debounceMs, minGap, cron } = x;
  if (every !== undefined && !(on === "steps" ? Number.isInteger(every) && (every as number) > 0 : typeof every === "string" && DURATION.test(every)))
    return `${on}: every is ${on === "steps" ? "a count of 1 or more" : "a time such as 15m"}`;
  if (debounceMs !== undefined && !(typeof debounceMs === "number" && Number.isFinite(debounceMs) && debounceMs >= 0)) return `${on}: debounceMs is a number of 0 or more`;
  if (minGap !== undefined && !(typeof minGap === "string" && DURATION.test(minGap))) return `${on}: minGap is a time such as 10m`;
  if (cron !== undefined && !(typeof cron === "string" && cron.trim())) return `${on}: cron is five fields`;
  return x as Trigger;
}
/** Triggers as written, or why one is not usable. */
function triggers(on: unknown): Trigger[] | string {
  if (!Array.isArray(on) || !on.length) return "on is a list of triggers, each a name or { on: <name> }";
  const ts = on.map(trigger), bad = ts.find(t => typeof t === "string");
  return typeof bad === "string" ? bad : ts as Trigger[];
}

/** One row of the blueprint's `modules` list (or a style's new row) as written, or why it is not one. */
function read(x: unknown, i: number, mode: Row["mode"] = "enforce"): Row | { name: string; why: string } {
  const r = (typeof x === "object" && x !== null && !Array.isArray(x) ? x : {}) as Record<string, unknown>;
  const name = typeof r.name === "string" && r.name ? r.name : `module ${i + 1}`;
  const bad = (why: string) => ({ name, why: `${name}: ${why}` });
  if (typeof r.name !== "string" || !r.name) return bad("needs a name");
  if (typeof r.uses !== "string" || !r.uses) return bad("needs uses, the kind of module it is");
  const on = r.on === undefined ? (r.uses === "check" ? CHECK_ON : [{ on: "close" }]) : triggers(r.on);
  if (typeof on === "string") return bad(on);
  if (r.when !== undefined && !strings(r.when)) return bad("when is not a list of path patterns");
  if (r.mode !== undefined && !MODES.includes(r.mode as string)) return bad("mode is off, observe or enforce");
  if (r.with !== undefined && (typeof r.with !== "object" || r.with === null || Array.isArray(r.with))) return bad("with is not an object");
  // ponytail: a row with no mode is enforce; "a new row starts in observe" (spec §7) comes with the modes (16c).
  return { name: r.name, uses: r.uses, on, mode: (r.mode as Row["mode"] | undefined) ?? mode,
    ...(r.when !== undefined && { when: r.when as string[] }), ...(r.with !== undefined && { with: r.with as Record<string, unknown> }) };
}

/**
 * The blueprint as rows. The old `checks` list reads as `check` rows on turn-end and close; the `modules` list's rows
 * follow; one `review` row on close is implied unless a row has that name. The done-when review (the review module
 * with no `with.angle`, or the angle `review`) is that row's alone: another row doing it is refused, so one close never
 * asks it twice; a row with another angle (a watch) is its own. A malformed row, or one with a trigger that is not
 * usable, is refused alone. Text that cannot be read at all refuses the blueprint as a whole, under BLUEPRINT_ROW; no
 * blueprint is the implied review row alone. Then each style the blueprint opts into, from `styles` (the styles known
 * here), is laid over the rows, the implied review row among them: a style row naming a row adds its triggers to it;
 * one naming none adds them to every row of its module; any other is a new row, read and refused by the same rules as
 * the blueprint's own, in observe unless it says.
 */
export function activeBlueprint(config: { text: string; hash: string } | null, styles: Style[] = []): Blueprint {
  if (!config) return { rows: [REVIEW], refused: [] };
  const c = parseConfig(config.text);
  if (c.unreadable !== undefined) return { rows: [REVIEW], refused: [{ name: BLUEPRINT_ROW, why: `config unreadable: ${c.unreadable}` }], hash: config.hash };
  let rows: Row[] = c.checks.map(r => ({ name: r.name, uses: "check", when: r.when, on: CHECK_ON, mode: "enforce",
    with: { tool: r.tool, run: r.run, ...(r.timeoutMs !== undefined && { timeoutMs: r.timeoutMs }) } }));
  const refused = [...c.refused ?? []];
  // A row read (from the blueprint, or new from a style) joins the rows unless its name is taken or it would be a second
  // done-when review: the join, review --model and a person's review answer the row named review alone.
  const admit = (r: Row | { name: string; why: string }) => {
    if ("why" in r) refused.push(r);
    else if (rows.some(o => o.name === r.name)) refused.push({ name: r.name, why: `${r.name}: an earlier module has this name` });
    else if (r.uses === REVIEW.uses && r.name !== REVIEW.name && [undefined, "review"].includes(r.with?.angle as string | undefined))
      refused.push({ name: r.name, why: `${r.name}: the done-when review is the module named review; give this module another angle, or that name` });
    else rows.push(r);
  };
  (c.modules ?? []).forEach((x, i) => admit(read(x, i)));
  if (!rows.some(r => r.name === REVIEW.name)) rows.push(REVIEW);
  const idle: string[] = [];
  for (const n of c.styles ?? []) {
    const s = styles.find(k => k.name === n), no = (why: string) => refused.push({ name: `style ${n}`, why: `style ${n}: ${why}` });
    if (!s) { no("no such style"); continue; }
    s.rows.forEach((x, i) => {
      const merged = x.name === undefined ? rows.filter(r => x.uses && r.uses === x.uses) : rows.filter(r => r.name === x.name);
      if (!merged.length && x.name === undefined && x.uses) return void idle.push(styleIdle(n, x.uses));
      if (!merged.length && x.name === undefined) return no(`module ${i + 1} needs a name, or uses naming a module`);
      if (!merged.length) return admit(read(x, i, "observe"));
      const on = x.on === undefined ? [] : triggers(x.on);
      if (typeof on === "string") return no(`module ${i + 1}: ${on}`);
      rows = rows.map(r => merged.includes(r) ? { ...r, on: [...r.on, ...on.filter(t => !r.on.some(o => o.on === t.on))] } : r);
    });
  }
  // A judgement carries its module's name, which is shown as loopkit's word, so a name of another shape (a space, a mark
  // a command or Markdown acts on) is refused, never recorded (Task 10d; records.ts MODULE_NAME reads it so).
  for (const r of rows.filter(r => !MODULE_NAME.test(r.name))) refused.push({ name: r.name, why: `${r.name}: ${NAMED}` });
  rows = rows.filter(r => MODULE_NAME.test(r.name));
  return { rows, refused, hash: config.hash, ...(idle.length && { idle }), ...(c.model.argv.length && { model: c.model }) };
}

type BlueprintText = { text: string; hash: string } | null;
/**
 * The blueprint that judges the work (spec §3, §7) and where it came from. accepted: the last blueprint a person
 * accepted by hash (`decide blueprint accept:<hash>`), in any work item of the repo, that can still be read. base: the
 * base's, when no blueprint was ever accepted (null when the base has none). none: neither is known, so none is in use
 * (config null): the working folder's is never the change's own judge (d14), only feedback. `differs`: the working
 * blueprint when it is not the one used: its hash ("none" when the working folder has none) and what it changes against
 * the one used, in one line; `working`, its modules then, which run in observe
 * (`feedback`). An agent's decision changes nothing.
 * accepted, when the blueprint in use is an accepted one: when and where it was accepted, the item and the decision's path.
 * lost: the newest accepted hash whose blueprint cannot be read, when one was passed over: never silent.
 * unread: each work item whose acceptances could not be read, with why (the others still count): never silent.
 */
export type Used = { config: BlueprintText; from: "base" | "accepted" | "none"; differs?: { hash: string; what: string }; working?: Blueprint;
  accepted?: Accepted & { item: string }; lost?: string; unread?: string[] };
/** A person's acceptance of a blueprint: the hash, when, and the decision's path in its work item. */
export type Accepted = { hash: string; at: string; path: string };

/** A work item's blueprint acceptances, oldest first: each person's decision about the blueprint saying accept:<hash>. */
export function acceptancesOf(records: LkRecord[]): Accepted[] {
  const accepts = records.filter((r): r is Decision => r.kind === "decision" && r.by.kind === "person" && subjectOf(r.about) === SUBJECT
    && raw(r.what).startsWith(acceptBlueprint("")));
  const p = accepts.length ? paths(records) : new Map<string, string>();
  return accepts.map(d => ({ hash: raw(d.what).slice(acceptBlueprint("").length), at: d.at, path: p.get(d.id) ?? d.id }));
}
/**
 * The repo's blueprint acceptances, per work item: the store keeps each item's by its latest write, so a firing reads the
 * records only of the items written since (a trigger no row lists then reads no records). A blueprint accepted in one work
 * item is the blueprint of the others.
 */
export const acceptancesIn = (store: Pick<Store, "each">) => () => store.each("blueprint-accepts", acceptancesOf);

/**
 * The blueprint in use. `accepts` are the repo's acceptances (`acceptancesIn`), records a change cannot edit, so it
 * cannot move its own blueprint. An accepted hash whose blueprint cannot be read is passed over, and the newest such is said.
 * Each accepted blueprint is read by its hash, so the adapter can keep it.
 */
export async function used(artifacts: Pick<Artifacts, "config">, accepts: () => Promise<{ item: string; value?: Accepted[]; why?: string }[]>,
  styles: Style[] = []): Promise<Used> {
  const work = (await artifacts.config("work")) ?? null, hash = work?.hash ?? "none";
  const each = await accepts();
  const unread = each.flatMap(e => e.why !== undefined ? [`${e.item}: ${e.why}`] : []);
  const all = each.flatMap(e => (e.value ?? []).map(a => ({ ...a, item: e.item }))).sort((a, b) => Date.parse(b.at) - Date.parse(a.at));
  let inUse: BlueprintText | undefined, source: "base" | "accepted" | "none" = "accepted", lost: string | undefined, by: Used["accepted"];
  for (const a of all) {
    inUse = a.hash === "none" ? null : await artifacts.config({ hash: a.hash });
    if (inUse !== undefined) { by = a; break; }
    lost ??= a.hash;
  }
  if (inUse === undefined) {
    // No base known either: none is in use. The working file is the change's own, so it gives feedback only (d14).
    const base = await artifacts.config("base");
    [inUse, source] = base === undefined ? [null, "none"] : [base, "base"];
  }
  const said = { from: source, ...(by && { accepted: by }), ...(lost && { lost }), ...(unread.length && { unread }) };
  if (hash === (inUse?.hash ?? "none")) return { config: inUse, ...said };
  const a = activeBlueprint(inUse, styles), b = activeBlueprint(work, styles), names = (f: Blueprint) => f.rows.map(r => r.name);
  return { config: inUse, ...said, working: b, differs: { hash, what: blueprintChange(
    names(b).filter(n => !names(a).includes(n)), names(a).filter(n => !names(b).includes(n)),
    b.rows.filter(r => a.rows.some(o => o.name === r.name && JSON.stringify(o) !== JSON.stringify(r))).map(r => r.name)) } };
}

/**
 * Feedback before acceptance (§8.15): the working blueprint's modules that run beside the blueprint in use until a
 * person accepts it, each in observe (one that is off stays off). A module the blueprint in use has the same, and a
 * refusal it has too, are its own and run once, as its: the working blueprint's model is never asked (runner.ts).
 */
export function feedback(inUse: Blueprint, working: Blueprint): Blueprint {
  const same = (r: Row) => inUse.rows.some(o => JSON.stringify(o) === JSON.stringify(r));
  return { ...working, rows: working.rows.filter(r => !same(r)).map(r => r.mode === "off" ? r : { ...r, mode: "observe" }),
    refused: working.refused.filter(x => !inUse.refused.some(o => o.why === x.why)) };
}

/** Whether a row bears on this work: it has no `when`, or one of its patterns matches a changed path. */
export const applies = (row: Pick<Row, "when">, changed: string[]) => !row.when || row.when.some(p => changed.some(c => matches(p, c)));

/** The blueprint when the blueprint cannot be read (`why`): the implied review row, and the blueprint refused as a whole. */
export const unread = (why: string): Blueprint => ({ rows: [REVIEW], refused: [{ name: BLUEPRINT_ROW, why }] });
/**
 * The rows whose judgements count: every row of the blueprint that bears on the paths changed (all, when they cannot be
 * read), refused ones too. A row whose `when` stopped matching is history, as the runner no longer picks it.
 */
export const names = (f: Blueprint, changed?: string[]) => [...f.rows.filter(r => !changed || applies(r, changed)), ...f.refused].map(r => r.name);
