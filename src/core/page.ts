// A session's page: what each level reads of the level below, rolled up from the child pages, never copied by hand,
// and the check that it is whole and current. A page is named by its session; the pages port keeps them in one folder.
import { paths } from "./paths";
import { sessionOf, parentOf, type LkRecord, type Report } from "./records";
import type { State } from "./derive";
import { raw } from "./said";
import { eta } from "./screen";
import { left, PAGES as PAGE } from "./words";

/** The newest event a page reflects: what kind, when, and where (`<page>/<path>`, or the page itself). */
export type PageEvent = { kind: string; at: string; ref: string };
/** A report as pages carry it: `id` is `<page>/<path>`; acked when an ack answering it is on any page. */
export type PageReport = { id: string; from: string; to: string; what: Report["what"]; text: string; at: string; delivered: boolean; answers?: string; acked?: boolean };
/** One work item as its page shows it, its evidence by address (links, and evidence at a fixed version; newest first, at most five). */
export type PageItem = { item: string; ask: string; delivered: number; total: number; status: string; eta?: string; evidence: string[] };
/** A child as its parent's page lists it: read from the child's page as it was at the parent's build. */
export type PageChild = { session: string; asOf: string; url?: string; last?: PageEvent; items: PageItem[] };
export type Page = { session: string; parent?: string; asOf: string; last?: PageEvent;
  url?: string; published?: string;   // the page's published copy (an artifact), and when it was last published
  items: PageItem[]; children: PageChild[]; sent: PageReport[]; received: PageReport[] };

/** One work item of the session, with its records and the state derived from them. */
export type Own = { item: string; records: LkRecord[]; state: State };

const newest = (es: (PageEvent | undefined)[]) => es.filter((e): e is PageEvent => !!e).sort((a, b) => Date.parse(b.at) - Date.parse(a.at))[0];

/** The event a record is, as a page says it; none for records that move no page (usage). */
function eventOf(r: LkRecord, ref: string): PageEvent | undefined {
  const kind = r.kind === "report" ? (r.what === "finish" ? "merge" : r.what) : r.kind === "evidence" ? "evidence"
    : r.kind === "usage" ? undefined : "status";
  return kind && { kind, at: r.at, ref };
}

/** The session's own work items: each one's line in its page, and the reports it sent. */
function ownPart(session: string, own: Own[]) {
  const items: PageItem[] = [], sent: PageReport[] = [], events: (PageEvent | undefined)[] = [];
  for (const o of own) {
    const map = paths(o.records), s = o.state, ms = s.numbers.delivered < s.numbers.total ? eta(s, o.records) : undefined;
    items.push({ item: o.item, ask: raw(s.outcome.ask).split("\n")[0]!, delivered: s.numbers.delivered, total: s.numbers.total,
      status: s.done ? PAGE.done : s.needsYou.length ? PAGE.needsYou : s.findings.some(f => !f.severity) ? PAGE.findings : PAGE.working,
      ...(ms !== undefined && { eta: left(ms) }),
      evidence: o.records.flatMap(r => r.kind === "evidence" && (r.version !== undefined || /^https:\/\/\S+$/.test(raw(r.address))) ? [raw(r.address)] : []).reverse().slice(0, 5) });
    for (const r of o.records) {
      const ref = `${session}/${map.get(r.id) ?? r.id}`;
      events.push(eventOf(r, ref));
      if (r.kind === "report") sent.push({ id: ref, from: session, to: raw(r.to), what: r.what, text: raw(r.text), at: r.at, delivered: r.delivered,
        ...(r.answers && { answers: r.answers }) });
    }
  }
  return { items, sent, last: newest(events) };
}

/**
 * The page of `session` now: its own items, every page in the folder whose parent is this session as a child (with its
 * as-of, link, last event and items, so the evidence stays on the child's page and the parent links to it), what it
 * sent and what was sent to it, each marked acknowledged when an ack answers it on any page. `last` is the newest of
 * its own events, when its working folder last moved (`worked`), its children's last events and the reports sent to it.
 */
export function pageOf(session: string, parent: string | undefined, own: Own[], folder: Page[], now: Date, worked?: string, kept?: Pick<Page, "url" | "published">): Page {
  const others = folder.filter(p => p.session !== session);
  const mine = ownPart(session, own);
  const children: PageChild[] = others.filter(p => p.parent === session)
    .map(p => ({ session: p.session, asOf: p.asOf, ...(p.url && { url: p.url }), ...(p.last && { last: p.last }), items: p.items }));
  const all = [...others.flatMap(p => p.sent), ...mine.sent];
  const acked = new Set(all.filter(r => r.what === "ack" && r.answers).map(r => r.answers!));
  const mark = (r: PageReport): PageReport => ({ ...r, ...(acked.has(r.id) && { acked: true }) });
  const received = others.flatMap(p => p.sent).filter(r => r.to === session).map(mark);
  const last = newest([mine.last, worked ? { kind: "work", at: worked, ref: session } : undefined, ...children.map(c => c.last),
    ...received.map(r => ({ kind: r.what === "finish" ? "merge" : r.what, at: r.at, ref: r.id }))]);
  return { session, ...(parent && { parent }), asOf: now.toISOString(), ...(last && { last }), ...kept,
    items: mine.items, children, sent: mine.sent.map(mark), received };
}

/**
 * Why the page of `session` is not whole or not current, one line each; none when it is. Whole: every page in the
 * folder whose parent is this session is among its children, and every child it lists has a page. Current: nothing it
 * reflects is newer than its as-of by more than `lagMs`: its own records and the last move of its work (`fresh`, the page as it would
 * be built now), a child page's last event, a report sent to it; and its published copy is no older than the page.
 */
export function pageCheck(session: string, page: Page | undefined, folder: Page[], fresh: Page, lagMs: number): string[] {
  if (!page) return [PAGE.noPage(session)];
  const asOf = Date.parse(page.asOf), late = (at: string) => Date.parse(at) - asOf > lagMs;
  const listed = new Set(page.children.map(c => c.session)), there = new Map(folder.map(p => [p.session, p]));
  return [
    ...folder.filter(p => p.parent === session && p.session !== session && !listed.has(p.session)).map(p => PAGE.missing(session, p.session)),
    ...page.children.filter(c => !there.has(c.session)).map(c => PAGE.nowhere(session, c.session)),
    ...[fresh.last].filter((e): e is PageEvent => !!e && late(e.at)).map(e => PAGE.stale(session, page.asOf, e)),
    ...(page.url && page.published && Date.parse(page.asOf) - Date.parse(page.published) > lagMs ? [PAGE.unpublished(session, page.published, page.asOf)] : []),
  ];
}

/** The page name and parent of a work item's records: its session (else its id) and its parent. */
export const pageNameOf = (item: string, records: LkRecord[]) => {
  const s = sessionOf(records), p = parentOf(records);
  return { session: s === undefined ? item : raw(s), ...(p !== undefined && { parent: raw(p) }) };
};
