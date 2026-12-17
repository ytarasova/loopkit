// A session's page: what each level reads of the level below, rolled up from the child pages, never copied by hand,
// and the check that it is whole and current. A page is named by its session; the pages port keeps them in one folder.
import { paths } from "./paths";
import { sessionOf, parentOf, type LkRecord, type Report } from "./records";
import type { State } from "./derive";
import { raw } from "./said";
import { eta } from "./screen";
import { left, PAGES as PAGE, SEND } from "./words";

/** What reading a page's HTML found (the adapter's word): scripts that do not parse (`n` from 1), sections it lacks, whether it has no marks at all, module scripts not checked. */
export type Render = { scripts: { n: number; id?: string; error: string }[]; missing: string[]; unmarked: boolean; unchecked: number[]; noHtml?: true;
  /** The HTML is blank. */ empty?: true; /** No marks, and loopkit's own title: built before the marks existed. */ old?: true;
  /** Scripts passed over: of a type nothing here parses (`type`), or that could not be compiled here (no `type`). */ skipped?: { n: number; type?: string }[] };

/** An event a page reflects: what kind, when, and where (`<page>/<item>/<path>`, or the page itself). */
export type PageEvent = { kind: string; at: string; ref: string };
/** A report as pages carry it: `id` is `<page>/<item>/<path>`; acked when an ack its receiver sent answers it. */
export type PageReport = { id: string; from: string; to: string; what: Report["what"]; text: string; at: string; delivered: boolean;
  answers?: string; change?: string; acked?: boolean; none?: boolean };
/** One merge of a work item, by the change it names: the finish (link, where it landed), its go-live and its signal reading. */
export type PageMerge = { change: string; merged?: string; live?: string; signal?: string };
/**
 * One work item as its page shows it: its evidence by address (links, and evidence at a fixed version; newest first, at
 * most five), and each merge with its go-live and signal, or their absence.
 */
export type PageItem = { item: string; ask: string; delivered: number; total: number; status: string; eta?: string; evidence: string[]; merges: PageMerge[] };
/** A child as its parent's page lists it: read from the child's page as it was at the parent's build. */
export type PageChild = { session: string; asOf: string; url?: string; last?: PageEvent; items: PageItem[] };
export type Page = { session: string; parent?: string; asOf: string; last?: PageEvent;
  url?: string; published?: string;   // the page's published copy (an artifact), and when it was last published
  items: PageItem[]; children: PageChild[]; sent: PageReport[]; received: PageReport[] };

/** One work item of the session, with its records and the state derived from them. */
export type Own = { item: string; records: LkRecord[]; state: State };

const at = (e: PageEvent) => Date.parse(e.at);
const newest = (es: PageEvent[]) => [...es].sort((a, b) => at(b) - at(a))[0];
const kindOf = (what: Report["what"]) => what === "finish" ? "merge" : what;

/** The event a record is, as a page says it; none for records that move no page (usage). */
function eventOf(r: LkRecord, ref: string): PageEvent | undefined {
  const kind = r.kind === "report" ? kindOf(r.what) : r.kind === "evidence" ? "evidence" : r.kind === "usage" ? undefined : "status";
  return kind && { kind, at: r.at, ref };
}

/** The session's own work items: each one's line in its page, the reports it sent, and its events. */
function ownPart(session: string, own: Own[]) {
  const items: PageItem[] = [], sent: PageReport[] = [], events: PageEvent[] = [];
  for (const o of own) {
    const map = paths(o.records), s = o.state, ms = s.numbers.delivered < s.numbers.total ? eta(s, o.records) : undefined;
    const merges = new Map<string, PageMerge>();
    for (const r of o.records) {
      const ref = `${session}/${o.item}/${map.get(r.id) ?? r.id}`, e = eventOf(r, ref);
      if (e) events.push(e);
      if (r.kind !== "report") continue;
      sent.push({ id: ref, from: session, to: raw(r.to), what: r.what, text: raw(r.text), at: r.at, delivered: r.delivered,
        ...(r.answers && { answers: r.answers }), ...(r.change && { change: r.change }), ...(r.none && { none: true }) });
      const field = r.what === "finish" ? "merged" : r.what === "live" ? "live" : r.what === "signal" ? "signal" : undefined;
      if (field && r.change) merges.set(r.change, { ...merges.get(r.change) ?? { change: r.change }, [field]: raw(r.text) });
    }
    items.push({ item: o.item, ask: raw(s.outcome.ask).split("\n")[0]!, delivered: s.numbers.delivered, total: s.numbers.total,
      status: s.done ? PAGE.done : s.needsYou.length ? PAGE.needsYou : s.findings.some(f => !f.severity) ? PAGE.findings : PAGE.working,
      ...(ms !== undefined && { eta: left(ms) }),
      evidence: o.records.flatMap(r => r.kind === "evidence" && (r.version !== undefined || /^https:\/\/\S+$/.test(raw(r.address))) ? [raw(r.address)] : []).reverse().slice(0, 5),
      merges: [...merges.values()] });
  }
  return { items, sent, events };
}

/**
 * What the folder holds for `session`: its children (pages whose parent it is) and the reports sent to it, each read
 * as from the page that holds it (a page speaks only for its own session), an ack counting only when the receiver of
 * the report it answers sent it.
 */
function around(session: string, folder: Page[], mine: PageReport[]) {
  const others = folder.filter(p => p.session !== session);
  const all = [...others.flatMap(p => p.sent.filter(r => r.id.startsWith(`${p.session}/`)).map(r => ({ ...r, from: p.session }))), ...mine];
  const byId = new Map(all.map(r => [r.id, r]));
  const acked = new Set(all.filter(r => r.what === "ack" && r.answers && byId.get(r.answers)?.to === r.from).map(r => r.answers!));
  const mark = (r: PageReport): PageReport => ({ ...r, ...(acked.has(r.id) && { acked: true }) });
  return { others, mark, received: all.filter(r => r.from !== session && r.to === session).map(mark) };
}

/**
 * Every event the page of `session` reflects: its own records' events, when its working folder last moved (`worked`,
 * given only for the session this host works for), each child page's last event, and each report sent to it.
 */
export function eventsOf(session: string, own: Own[], folder: Page[], worked?: string): PageEvent[] {
  const { others, received } = around(session, folder, []);
  return [...ownPart(session, own).events, ...(worked ? [{ kind: "work", at: worked, ref: session }] : []),
    ...others.filter(p => p.parent === session && p.last).map(p => p.last!),
    ...received.map(r => ({ kind: kindOf(r.what), at: r.at, ref: r.id }))];
}

/**
 * The page of `session` now: its own items with their merges, every page in the folder whose parent is this session as
 * a child (with its as-of, link, last event and items, so the evidence stays on the child's page and the parent links
 * to it), what it sent and what was sent to it, each marked acknowledged once answered; `last`, the newest event.
 */
export function pageOf(session: string, parent: string | undefined, own: Own[], folder: Page[], now: Date, worked?: string, kept?: Pick<Page, "url" | "published">): Page {
  const mine = ownPart(session, own), { others, mark, received } = around(session, folder, mine.sent);
  const children: PageChild[] = others.filter(p => p.parent === session)
    .map(p => ({ session: p.session, asOf: p.asOf, ...(p.url && { url: p.url }), ...(p.last && { last: p.last }), items: p.items }));
  const last = newest(eventsOf(session, own, folder, worked));
  return { session, ...(parent && { parent }), asOf: now.toISOString(), ...(last && { last }), ...kept,
    items: mine.items, children, sent: mine.sent.map(mark), received };
}

/**
 * Why the page of `session` is not whole or not current, one line each; none when it is. Whole: every page in the
 * folder whose parent is this session is among its children, and every child it lists has a page. Current: no event it
 * reflects (`events`, as now) is newer than its as-of and older than `lagMs`; no child has an event past what it
 * lists for it that is older than `lagMs`; and its published copy has not trailed its last event for longer than `lagMs`.
 */
export function pageCheck(session: string, page: Page | undefined, folder: Page[], events: PageEvent[], now: Date, lagMs: number): string[] {
  if (!page) return [PAGE.noPage(session)];
  const asOf = Date.parse(page.asOf), overdue = (t: number) => now.getTime() - t > lagMs;
  const listed = new Map(page.children.map(c => [c.session, c])), there = new Map(folder.map(p => [p.session, p]));
  const missed = events.filter(e => at(e) > asOf && overdue(at(e))).sort((a, b) => at(a) - at(b))[0];
  const moved = folder.filter(p => p.parent === session && listed.has(p.session) && p.last && overdue(at(p.last))
    && (!listed.get(p.session)!.last || at(p.last) > at(listed.get(p.session)!.last!)));
  return [
    ...folder.filter(p => p.parent === session && p.session !== session && !listed.has(p.session)).map(p => PAGE.missing(session, p.session)),
    ...page.children.filter(c => !there.has(c.session)).map(c => PAGE.nowhere(session, c.session)),
    ...(missed ? [PAGE.stale(session, page.asOf, missed)] : []),
    ...moved.filter(p => !missed || p.last!.ref !== missed.ref).map(p => PAGE.stale(session, page.asOf, p.last!)),
    ...(page.url && page.published && page.last && at(page.last) > Date.parse(page.published) && overdue(at(page.last))
      ? [PAGE.unpublished(session, page.published, page.asOf)] : []),
  ];
}

/** What the status line counts of the pages: pages out of date, decisions waiting on the owner, finished worktrees not yet cleaned up. */
export type PageCounts = { outOfDate: number; decisions: number; handedOff: number };

/**
 * The counts of `session`'s page and its children's: `failing` names the sessions whose page check fails; decisions are
 * the received decisions on this page and the children's with no ack; handed off, the received finish, live and signal
 * reports on this page whose text hands the worktree to this session, with no ack.
 */
export function pageCounts(session: string, folder: Page[], failing: string[]): PageCounts {
  const mine = folder.filter(p => p.session === session), near = [...mine, ...folder.filter(p => p.parent === session && p.session !== session)];
  const open = (p: Page, what: Report["what"][], tail?: string) =>
    p.received.filter(r => what.includes(r.what) && !r.acked && (!tail || r.text.endsWith(tail))).length;
  return { outOfDate: near.filter(p => failing.includes(p.session)).length,
    decisions: near.reduce((n, p) => n + open(p, ["decision"]), 0),
    handedOff: mine.reduce((n, p) => n + open(p, ["finish", "live", "signal"], SEND.handedOffTail), 0) };
}

/**
 * Why the step `iteration` may not close: each change with a delivered finish since the step was opened and no delivered
 * go-live or signal reading (or a `none`, which says why there is none), with what it lacks. An earlier step's finish never blocks it.
 */
export function chainOpen(records: LkRecord[], iteration: string): string[] {
  const opened = Date.parse(records.find(r => r.id === iteration)?.at ?? "");
  const sent = records.filter((r): r is Report => r.kind === "report" && r.delivered && r.change !== undefined);
  const has = (what: Report["what"], change: string) => sent.some(r => r.what === what && r.change === change);
  return [...new Set(sent.filter(r => r.what === "finish" && !(Date.parse(r.at) < opened)).map(r => r.change!))].flatMap(c => {
    const lacks = [...has("live", c) ? [] : [SEND.noLive], ...has("signal", c) ? [] : [SEND.noSignal]];
    return lacks.length ? [SEND.chainOpen(c, lacks)] : [];
  });
}

/** The page name and parent of a work item's records: its session (else its id) and its parent. */
export const pageNameOf = (item: string, records: LkRecord[]) => {
  const s = sessionOf(records), p = parentOf(records);
  return { session: s === undefined ? item : raw(s), ...(p !== undefined && { parent: raw(p) }) };
};
