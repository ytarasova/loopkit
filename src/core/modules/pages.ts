import type { Here, Loopkit } from "../index";
import { stateOf } from "../now";
import { eventsOf, pageCheck, pageCounts, pageNameOf, pageOf, type Own, type Page } from "../page";
import type { Ports } from "../ports";
import { NAME, parentOf, type LkRecord } from "../records";
import { raw } from "../said";
import { PAGES, SEND } from "../words";

/** The work items of the store that `session` works, each with its state. */
async function ownOf(ports: Ports, session: string): Promise<{ own: Own[]; parent?: string }> {
  const own: Own[] = [];
  let parent: string | undefined;
  for (const item of await ports.store.items()) {
    const { records, skipped } = await ports.store.read(item);
    if (!records.some(r => r.kind === "outcome")) continue;
    const n = pageNameOf(item, records);
    if (n.session !== session) continue;
    own.push({ item, records, state: await stateOf(ports, records, skipped) });
    parent ??= n.parent;
  }
  return { own, ...(parent !== undefined && { parent }) };
}

/** Whether this host works for `session`: the one it names, else the focused work item's. */
async function isHere(ports: Ports, session: string): Promise<boolean> {
  if (ports.session !== undefined) return ports.session === session;
  try {
    const item = (await ports.store.focus()).item;
    if (item === undefined) return false;
    return pageNameOf(item, (await ports.store.read(item)).records).session === session;
  } catch { return false; }
}

/** The page of `session` as it would be built now, and the folder it was built from. The working folder's work time counts only for the session this host works for. */
export async function freshPage(ports: Ports, session: string, here?: boolean) {
  const pages = ports.pages!, folder = await pages.read(), kept = folder.find(p => p.session === session);
  const { own, parent } = await ownOf(ports, session);
  const worked = (here ?? await isHere(ports, session)) ? await pages.worked() : undefined;
  const fresh = pageOf(session, parent, own, folder, ports.now(), worked,
    kept && { ...(kept.url && { url: kept.url }), ...(kept.published && { published: kept.published }) });
  return { fresh, kept, own };
}

/** Why `session`'s page is not whole or not current (page.ts pageCheck); none with no pages folder wired. `folder`: the pages as already read. */
export async function checkPage(ports: Ports, session: string, read?: Page[], html?: string): Promise<string[]> {
  if (!ports.pages) return [];
  const folder = read ?? await ports.pages.read(), kept = folder.find(p => p.session === session);
  const { own } = await ownOf(ports, session);
  const worked = await isHere(ports, session) ? await ports.pages.worked() : undefined;
  const failed = pageCheck(session, kept, folder, eventsOf(session, own, folder, worked), ports.now(), ports.pages.lagMs);
  const r = kept && await ports.pages.renders?.(session, html);
  if (!r) return failed;
  return [...failed, ...r.noHtml ? [PAGES.noHtml(session)] : [], ...r.empty ? [PAGES.emptyHtml(session)] : [],
    ...r.scripts.map(s => PAGES.unparsed(session, s.n, s.id, s.error.replace(/\.$/, ""))), ...r.missing.map(m => PAGES.lacks(session, m))];
}

/** What a page check passed over without failing: no marks to check sections by, module scripts nothing could parse. */
export async function pageNotes(ports: Ports, session: string, html?: string): Promise<string[]> {
  const r = ports.pages && await ports.pages.renders?.(session, html);
  return !r || r.noHtml || r.empty ? [] : [...r.unmarked ? [r.old ? PAGES.oldPage(session) : PAGES.unmarked(session)] : [],
    ...r.unchecked.map(n => PAGES.moduleUnchecked(session, n)), ...(r.skipped ?? []).map(s => s.type ? PAGES.otherType(session, s.n, s.type) : PAGES.notHere(session, s.n))];
}

/**
 * The page failures that stop a work item's step from closing, or its finish from being sent (`finish`: its parent's page
 * too). Pages apply only to an item with a parent, in a repo that has pages (the folder holds at least one); a root item
 * and a repo without pages close and finish normally.
 */
export async function gateFailures(ports: Ports, item: string, records: LkRecord[], finish = false): Promise<string[]> {
  const parent = parentOf(records);
  if (!ports.pages || parent === undefined) return [];
  const folder = await ports.pages.read();
  if (!folder.length) return [];
  return [...await checkPage(ports, pageNameOf(item, records).session, folder), ...finish ? await checkPage(ports, raw(parent), folder) : []];
}

/**
 * Refuses a session that is not the terminal session this process runs in, when the host names it; none known allows it.
 * `own`: the caller names its own session (item new, decide session), so a mismatch is a mistake and the fix is named
 * (`decide`: loopkit decide session <terminal>; `new`: --session <terminal>). Else the fix is named only when the
 * refused session is the focused work item's.
 */
export async function requireHost(ports: Ports, session: string, own?: "decide" | "new"): Promise<void> {
  const host = await ports.host?.();
  if (host === undefined || host === session) return;
  let fix = own;
  if (!fix) try {
    const item = (await ports.store.focus()).item;
    if (item !== undefined && pageNameOf(item, (await ports.store.read(item)).records).session === session) fix = "decide";
  } catch { /* no focused item read: no fix is suggested */ }
  throw new Error(PAGES.notHost(session, host, fix));
}

/** Builds and keeps `session`'s page; `published`, the link its copy was just published at. */
export async function writePage(ports: Ports, session: string, published?: string): Promise<Page> {
  if (!ports.pages) throw new Error(PAGES.noFolder);
  if (ports.session !== undefined && ports.session !== session) throw new Error(PAGES.notThisSession(session, ports.session));
  const { fresh, kept, own } = await freshPage(ports, session);
  // A shared store holds other sessions' items too, so the terminal's name alone decides (none known: allowed, the stated ceiling).
  await requireHost(ports, session);
  if (!own.length && kept?.items.length) throw new Error(PAGES.notYours(session));
  // A store that holds work, none of it this session's, is another session's: refuse (an empty store is a session with none of its own).
  if (!own.length && (await ports.store.items()).length) throw new Error(PAGES.notOwnStore(session));
  const page = published === undefined ? fresh : { ...fresh, url: published, published: fresh.asOf };
  await ports.pages.write(page, ports.pages.html(page));
  return page;
}

/** The session that names the focused work item's page. */
export async function focusedSession(h: Here): Promise<string> {
  const item = await h.item();
  return pageNameOf(item, (await h.ports.store.read(item)).records).session;
}

export function pagesOps(h: Here): Pick<Loopkit, "page" | "pageCheck" | "pageNotes" | "pageCounts" | "pageGate"> {
  const { ports } = h;
  const sessionFor = async (session?: string) => {
    const s = session ?? ports.session ?? await focusedSession(h);
    if (!NAME.test(s)) throw new Error(SEND.badName(s));
    return s;
  };
  return {
    async page(opts = {}) {
      const session = await sessionFor(opts.session);
      if (opts.published !== undefined && !/^https:\/\/\S+$/.test(opts.published)) throw new Error(`--published takes an https link, not ${JSON.stringify(opts.published)}`);
      const page = await writePage(ports, session, opts.published);
      return { page, failures: await checkPage(ports, session) };
    },
    async pageCheck(session, html) {
      if (!ports.pages) throw new Error(PAGES.noFolder);
      return checkPage(ports, await sessionFor(session), undefined, html);
    },
    async pageNotes(session, html) {
      return pageNotes(ports, await sessionFor(session), html);
    },
    async pageCounts() {
      if (!ports.pages) return undefined;
      const session = await sessionFor(), folder = await ports.pages.read();
      if (!folder.some(p => p.session === session)) return undefined;   // no page of its own: nothing to count
      const near = [session, ...folder.filter(p => p.parent === session && p.session !== session).map(p => p.session)];
      const failing: string[] = [];
      for (const s of near) if ((await checkPage(ports, s, folder)).length) failing.push(s);
      return pageCounts(session, folder, failing);
    },
    async pageGate(finish) {
      const item = await h.item();
      return gateFailures(ports, item, (await ports.store.read(item)).records, finish);
    },
  };
}
