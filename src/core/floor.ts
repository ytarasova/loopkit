import { parseConfig, strings } from "./judge";
import type { Row, Trigger } from "./module";

/** The effective floor: its rows, each row refused alone with why, and the hash of the blueprint it was read from. */
export type Floor = { rows: Row[]; refused: { name: string; why: string }[]; hash?: string };

/** The name a judgement on the floor itself takes, when no row can be told apart: the blueprint unreadable or unread. */
export const FLOOR_ROW = "floor";
const MODES = ["off", "observe", "enforce"];
/** When a check row runs unless it says otherwise; a refused row is judged on the same. */
export const CHECK_ON: Trigger[] = [{ on: "turn-end" }, { on: "close" }];
/** The review row a blueprint implies when it names none: the done-when review, at the close. */
const REVIEW: Row = { name: "review", uses: "review", on: [{ on: "close" }], mode: "enforce" };

const trigger = (t: unknown): Trigger | undefined => typeof t === "string" ? { on: t }
  : typeof t === "object" && t !== null && typeof (t as Trigger).on === "string" ? t as Trigger : undefined;

/** One row of the blueprint's `floor` list as written, or why it is not one. */
function read(x: unknown, i: number): Row | { name: string; why: string } {
  const r = (typeof x === "object" && x !== null && !Array.isArray(x) ? x : {}) as Record<string, unknown>;
  const name = typeof r.name === "string" && r.name ? r.name : `row ${i + 1}`;
  const bad = (why: string) => ({ name, why: `${name}: ${why}` });
  if (typeof r.name !== "string" || !r.name) return bad("needs a name");
  if (typeof r.uses !== "string" || !r.uses) return bad("needs uses, the name of a module");
  const on = r.on === undefined ? (r.uses === "check" ? CHECK_ON : [{ on: "close" }]) : Array.isArray(r.on) ? r.on.map(trigger) : [];
  if (!on.length || on.some(t => !t)) return bad("on is a list of triggers, each a name or { on: <name> }");
  if (r.when !== undefined && !strings(r.when)) return bad("when is not a list of path patterns");
  if (r.mode !== undefined && !MODES.includes(r.mode as string)) return bad("mode is off, observe or enforce");
  if (r.with !== undefined && (typeof r.with !== "object" || r.with === null || Array.isArray(r.with))) return bad("with is not an object");
  // ponytail: a row with no mode is enforce; reading the base blueprint (a new row starts in observe) comes with it.
  return { name: r.name, uses: r.uses, on: on as Trigger[], mode: (r.mode as Row["mode"] | undefined) ?? "enforce",
    ...(r.when !== undefined && { when: r.when as string[] }), ...(r.with !== undefined && { with: r.with as Record<string, unknown> }) };
}

/**
 * The blueprint as rows. The old `checks` list reads as `check` rows on turn-end and close; the `floor` list's rows
 * follow; one `review` row on close is implied unless a row has that name. A malformed row is refused alone. Text that
 * cannot be read at all refuses the floor as a whole, under FLOOR_ROW; no blueprint is the implied review row alone.
 */
export function floor(config: { text: string; hash: string } | null): Floor {
  if (!config) return { rows: [REVIEW], refused: [] };
  const c = parseConfig(config.text);
  if (c.unreadable !== undefined) return { rows: [REVIEW], refused: [{ name: FLOOR_ROW, why: `config unreadable: ${c.unreadable}` }], hash: config.hash };
  const rows: Row[] = c.checks.map(r => ({ name: r.name, uses: "check", when: r.when, on: CHECK_ON, mode: "enforce",
    with: { tool: r.tool, run: r.run, ...(r.timeoutMs !== undefined && { timeoutMs: r.timeoutMs }) } }));
  const refused = [...c.refused ?? []];
  (c.floor ?? []).forEach((x, i) => {
    const r = read(x, i);
    if ("why" in r) refused.push(r);
    else if (rows.some(o => o.name === r.name)) refused.push({ name: r.name, why: `${r.name}: an earlier row has this name` });
    else rows.push(r);
  });
  if (!rows.some(r => r.name === REVIEW.name)) rows.push(REVIEW);
  return { rows, refused, hash: config.hash };
}

/** The floor when the blueprint cannot be read (`why`): the implied review row, and the floor refused as a whole. */
export const unread = (why: string): Floor => ({ rows: [REVIEW], refused: [{ name: FLOOR_ROW, why }] });
/** Every row name of the floor, refused ones too: the rows whose judgements count. */
export const names = (f: Floor) => [...f.rows, ...f.refused].map(r => r.name);
