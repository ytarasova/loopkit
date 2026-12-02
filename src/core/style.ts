// A style: a named set of rows and guidance a project opts into (spec §7). Shipped as data under styles/; the registry
// hands the known ones to the core as ports.styles.
import type { Row, Trigger } from "./module";

export type Style = { name: string; form?: "light" | "full"; guidance: string[]; rows: Partial<Row>[] };

/**
 * The rows with each opted-in style laid over them, in order. A style row naming a row merges into it; one naming none
 * merges into every row of its module (`uses`). Either adds the triggers the row lacks. A style row naming no row the
 * floor has is a new row, in observe. A style not known, or a row of it that is none of these, is refused by name.
 */
export function styled(rows: Row[], names: string[], known: Style[]): { rows: Row[]; refused: { name: string; why: string }[] } {
  const refused: { name: string; why: string }[] = [];
  const add = (r: Row, on: Trigger[] = []): Row => ({ ...r, on: [...r.on, ...on.filter(t => !r.on.some(o => o.on === t.on))] });
  for (const n of names) {
    const s = known.find(k => k.name === n);
    if (!s) { refused.push({ name: `style ${n}`, why: `style ${n}: no such style` }); continue; }
    for (const x of s.rows) {
      if (x.name === undefined && x.uses) rows = rows.map(r => r.uses === x.uses ? add(r, x.on) : r);
      else if (x.name !== undefined && rows.some(r => r.name === x.name)) rows = rows.map(r => r.name === x.name ? add(r, x.on) : r);
      else if (x.name && x.uses && x.on?.length) rows = [...rows, { ...x, name: x.name, uses: x.uses, on: x.on, mode: "observe" }];
      else refused.push({ name: `style ${n}`, why: `style ${n}: a row needs a name or uses, and a new row its triggers` });
    }
  }
  return { rows, refused };
}
