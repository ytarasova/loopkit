// The pages folder: every session's page, `<session>.json` (what a parent reads) and `<session>.html` (what a person
// reads), shared by the sessions of a hierarchy (core/ports.ts pages). Local; never pushed: pages hold record text.
import type { Page, PageReport, Render } from "../core/page";
import type { Ports, Proc } from "../core/ports";
import { NAME } from "../core/records";

/** How far a page may trail what it reflects, by default: 30 minutes. */
export const LAG_MINUTES = 30;
/** A page file's name: the session, with every character but letters, digits, `.`, `_` and `-` encoded. */
const fileOf = (session: string) => encodeURIComponent(session).replace(/'/g, "%27");
const esc = (s: unknown) => String(s).replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const link = (s: string) => /^https:\/\/\S+$/.test(s) ? `<a href="${esc(s)}">${esc(s)}</a>` : `<code>${esc(s)}</code>`;

/** One page as a person reads it: its as-of and last event, its own items, its children, what it sent and received. */
export function pageHtml(p: Page): string {
  const table = (head: string[], rows: string[][]) => rows.length
    ? `<table><tr>${head.map(h => `<th>${h}</th>`).join("")}</tr>${rows.map(r => `<tr>${r.map(c => `<td>${c}</td>`).join("")}</tr>`).join("")}</table>` : "<p>none</p>";
  const merges = (i: Page["items"][number]) => i.merges.map(m => `${link(m.change)}: ${esc(m.merged ?? "not merged")}; ${esc(m.live ?? "not live yet")}; ${esc(m.signal ?? "no signal read yet")}`).join("<br>");
  const items = (is: Page["items"]) => is.map(i => [esc(i.item), esc(i.ask), `${i.delivered}/${i.total}`, esc(i.status), esc(i.eta ?? ""), i.evidence.map(link).join("<br>"), merges(i)]);
  const reports = (rs: PageReport[], who: (r: PageReport) => string) => rs.map(r => [esc(r.at), esc(r.what), esc(who(r)), esc(r.text), r.delivered ? "delivered" : "undelivered",
    r.what === "ack" ? esc(r.answers ?? "") : r.acked ? "acknowledged" : "not acknowledged", esc(r.id)]);
  const kids = p.children.map(c => [c.url ? link(c.url) : `<a href="${esc(encodeURIComponent(fileOf(c.session)))}.html">${esc(c.session)}</a>`, esc(c.asOf),
    c.last ? esc(`${c.last.kind} ${c.last.ref} at ${c.last.at}`) : "", c.items.map(i => esc(`${i.item}: ${i.status}, ${i.delivered}/${i.total}${i.eta ? `, ${i.eta}` : ""}`)).join("<br>"),
    c.items.flatMap(i => i.evidence).slice(0, 5).map(link).join("<br>"), c.items.map(merges).filter(Boolean).join("<br>")]);
  return `<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>${esc(p.session)}: loopkit page</title><style>body{font:15px/1.5 system-ui,sans-serif;margin:16px;max-width:1240px}table{border-collapse:collapse;width:100%}
th,td{border-bottom:1px solid #ccc;padding:4px 6px;text-align:start;vertical-align:top}code{overflow-wrap:anywhere}</style></head><body>
<h1>${esc(p.session)}</h1><p data-loopkit="header">As of ${esc(p.asOf)}${p.parent ? `; reports to ${esc(p.parent)}` : ""}${p.last ? `; last event: ${esc(`${p.last.kind} ${p.last.ref} at ${p.last.at}`)}` : ""}${p.url ? `; published ${esc(p.published ?? "")} at ${link(p.url)}` : ""}</p>
<div data-loopkit="own"><h2>Own work</h2>${table(["Item", "Ask", "Done", "Status", "ETA", "Evidence", "Merges: finish; go-live; signal"], items(p.items))}</div>
<div data-loopkit="children"><h2>Children</h2>${table(["Page", "As of", "Last event", "Items", "Latest evidence", "Merges: finish; go-live; signal"], kids)}</div>
<h2>Sent: reviews, corrections, feedback, reports</h2>${table(["When", "Kind", "To", "Text", "Delivery", "Acknowledged", "Ref"], reports(p.sent, r => r.to))}
<h2>Received</h2>${table(["When", "Kind", "From", "Text", "Delivery", "Acknowledged", "Ref"], reports(p.received, r => r.from))}
</body></html>`;
}

/** The marks `pageHtml` puts on its sections. */
const MARKS = ["header", "own", "children"];
const attr = (tag: string, name: string) => new RegExp(`(?:^|\\s)${name}\\s*=\\s*(?:"([^"]*)"|'([^']*)'|([^\\s>]+))`, "i").exec(tag)?.slice(1).find(x => x !== undefined);
const JS_TYPES = new Set(["", "text/javascript", "application/javascript", "text/ecmascript", "application/ecmascript", "application/x-javascript", "text/jscript", "text/livescript"]);
/** An HTML comment, else a script (its attributes in 1, its text in 2): a comment is skipped, a script is read even if it holds `<!--`. */
const SCAN = /<!--[\s\S]*?-->|<script\b([^>]*)>([\s\S]*?)<\/script\s*>/gi;
/** A parser's message as a person reads it: Bun's AggregateError says "Parse error" and carries the line and the real message. */
const why = (e: unknown) => {
  const first = (e as { errors?: { message?: string; position?: { line?: number } }[] }).errors?.[0];
  const strip = (s: string) => s.replace(/^BuildMessage: /, "");
  const m = strip(e instanceof Error ? e.message : String(e));
  return first?.message ? `${m}${first.position?.line ? ` on line ${first.position.line}` : ""}: ${strip(first.message)}` : m;
};

/**
 * What a page's HTML holds that stops it rendering: each inline script (no `src`, not in a comment) that does not parse, never
 * run (classic JavaScript types: `new Function`; JSON and importmap blocks: `JSON.parse`; module: `parseModule`, which throws
 * on a syntax error, else listed in `unchecked`; any other type, or a compile that is not a SyntaxError: listed in `skipped`),
 * and each `data-loopkit` section mark (an attribute of an element, not text) it lacks (`unmarked`: it has none at all, a page
 * another tool made; `old`: and its title is loopkit's own, built before the marks).
 */
export function renders(html: string, parseModule?: (text: string) => void): Render {
  const out: Render = { scripts: [], missing: [], unmarked: false, unchecked: [] };
  if (!html.trim()) return { ...out, empty: true };
  const skipped: NonNullable<Render["skipped"]> = [];
  let n = 0;
  for (const m of html.matchAll(SCAN)) {
    if (m[1] === undefined || attr(m[1], "src") !== undefined) continue;
    n++;
    const type = (attr(m[1], "type") ?? "").split(";")[0]!.trim().toLowerCase(), text = m[2]!;
    try {
      if (type === "module") { if (parseModule) parseModule(text); else out.unchecked.push(n); }
      else if (["application/json", "application/ld+json", "importmap"].includes(type)) JSON.parse(text);
      else if (JS_TYPES.has(type)) {
        try { new Function(text); } catch (e) { if (e instanceof SyntaxError) throw e; skipped.push({ n }); }   // e.g. a sandbox that forbids it
      } else skipped.push({ n, type });
    } catch (e) { const id = attr(m[1], "id"); out.scripts.push({ n, ...(id && { id }), error: why(e) }); }
  }
  if (skipped.length) out.skipped = skipped;
  const marks = new Set([...html.replace(SCAN, "").matchAll(/<[a-z][^>]*?\sdata-loopkit\s*=\s*["']?([\w-]+)/gi)].map(m => m[1]));
  if (!marks.size) { out.unmarked = true; if (/<title>[^<]*: loopkit page\s*<\/title>/i.test(html)) out.old = true; }
  else out.missing = MARKS.filter(k => !marks.has(k));
  return out;
}

const str = (...v: unknown[]) => v.every(x => typeof x === "string");
const date = (x: unknown) => typeof x === "string" && !Number.isNaN(Date.parse(x));
const opt = (x: unknown) => x === undefined || typeof x === "string";
const arr = (x: unknown, ok: (e: Record<string, unknown>) => boolean) =>
  Array.isArray(x) && x.every(e => typeof e === "object" && e !== null && ok(e as Record<string, unknown>));
const event = (x: unknown) => typeof x === "object" && x !== null && str((x as Record<string, unknown>).kind, (x as Record<string, unknown>).ref) && date((x as Record<string, unknown>).at);
const report = (e: Record<string, unknown>) => str(e.id, e.from, e.to, e.what, e.text) && date(e.at) && typeof e.delivered === "boolean"
  && opt(e.answers) && opt(e.change) && (e.acked === undefined || typeof e.acked === "boolean");
const merge = (e: Record<string, unknown>) => typeof e.change === "string" && opt(e.merged) && opt(e.live) && opt(e.signal);
const item = (e: Record<string, unknown>) => str(e.item, e.ask, e.status) && typeof e.delivered === "number" && typeof e.total === "number"
  && Array.isArray(e.evidence) && e.evidence.every(x => typeof x === "string") && arr(e.merges, merge);
const isPage = (x: unknown): x is Page => {
  const p = x as Page;
  return typeof p === "object" && p !== null && typeof p.session === "string" && NAME.test(p.session) && date(p.asOf)
    && (p.parent === undefined || (typeof p.parent === "string" && NAME.test(p.parent)))
    && opt(p.url) && (p.published === undefined || date(p.published)) && (p.last === undefined || event(p.last))
    && arr(p.items, item) && arr(p.sent, report) && arr(p.received, report)
    && arr(p.children, c => typeof c.session === "string" && NAME.test(c.session) && date(c.asOf) && opt(c.url) && (c.last === undefined || event(c.last)) && arr(c.items, item));
};

/**
 * The terminal session this process runs in: tmux's own name for its pane's session; none when TMUX or TMUX_PANE is
 * unset (tmux would name the most recent session), when tmux takes over 2 s, fails or prints nothing.
 */
export async function hostSession(env: Record<string, string | undefined>, proc: Proc): Promise<string | undefined> {
  if (!env.TMUX || !env.TMUX_PANE) return undefined;
  const r = await proc.run(["tmux", "display-message", "-t", env.TMUX_PANE, "-p", "#S"], { timeoutMs: 2000 });
  return !r.timedOut && r.code === 0 && r.stdout.trim() ? r.stdout.trim() : undefined;
}

/**
 * The folder LOOPKIT_PAGES names, else `<git common dir>/loopkit/pages` (shared by a repo's worktrees), read and written
 * through argv only; the lag is LOOPKIT_PAGE_LAG minutes (default 30). A page that does not read as one is left out.
 */
export function pagesFrom(env: Record<string, string | undefined>, proc: Proc, parseModule?: (text: string) => void): NonNullable<Ports["pages"]> {
  let dir: string | undefined;
  const where = async () => {
    if (dir) return dir;
    if (env.LOOPKIT_PAGES) return dir = env.LOOPKIT_PAGES;
    const g = await proc.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"]);
    if (g.code !== 0) throw new Error("no pages folder: not in a git repository; set LOOPKIT_PAGES");
    return dir = `${g.stdout.trim()}/loopkit/pages`;
  };
  const lag = Number(env.LOOPKIT_PAGE_LAG ?? LAG_MINUTES);
  if (env.LOOPKIT_PAGE_LAG === "" || !(lag >= 0)) throw new Error(`LOOPKIT_PAGE_LAG is minutes, 0 or more, not ${JSON.stringify(env.LOOPKIT_PAGE_LAG)}`);
  return {
    lagMs: lag * 60_000,
    html: pageHtml,
    async read() {
      const d = await where();
      const ls = await proc.run(["sh", "-c", 'cd "$1" 2>/dev/null && for f in *.json; do [ -f "$f" ] && printf "%s\\n" "$f"; done; true', "sh", d]);
      const out: Page[] = [];
      for (const f of ls.stdout.split("\n").filter(Boolean)) {
        const r = await proc.run(["cat", `${d}/${f}`]);
        try { const p = JSON.parse(r.stdout) as unknown; if (isPage(p) && `${fileOf(p.session)}.json` === f) out.push(p); } catch { /* not a page: left out */ }
      }
      return out;
    },
    async write(page, html) {
      const d = await where(), base = `${d}/${fileOf(page.session)}`;
      for (const [file, text] of [[`${base}.json`, JSON.stringify(page, null, 1)], [`${base}.html`, html]] as const) {
        const r = await proc.run(["sh", "-c", 'mkdir -p "$(dirname "$1")" && cat > "$1"', "sh", file], { input: text });
        if (r.code !== 0) throw new Error(`cannot write ${file}: ${r.stderr.trim()}`);
      }
    },
    async renders(session, file) {
      const r = await proc.run(["cat", "--", file === "-" ? "./-" : file ?? `${await where()}/${fileOf(session)}.html`]);   // cat reads stdin for a bare "-"
      return r.code === 0 ? renders(r.stdout, parseModule) : { scripts: [], missing: [], unmarked: false, unchecked: [], noHtml: true };
    },
    async worked() {
      const r = await proc.run(["git", "log", "-1", "--format=%cI"]);
      const at = r.stdout.trim();
      return r.code === 0 && !Number.isNaN(Date.parse(at)) ? new Date(at).toISOString() : undefined;
    },
  };
}
