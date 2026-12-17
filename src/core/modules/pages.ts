import type { Here, Loopkit } from "../index";
import { stateOf } from "../now";
import { eventsOf, pageCheck, pageCounts, pageNameOf, pageOf, type Own, type Page } from "../page";
import type { Ports } from "../ports";
import { NAME } from "../records";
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

/** Why `session`'s page is not whole or not current (page.ts pageCheck); none with no pages folder wired. */
export async function checkPage(ports: Ports, session: string): Promise<string[]> {
  if (!ports.pages) return [];
  const folder = await ports.pages.read(), kept = folder.find(p => p.session === session);
  const { own } = await ownOf(ports, session);
  const worked = await isHere(ports, session) ? await ports.pages.worked() : undefined;
  return pageCheck(session, kept, folder, eventsOf(session, own, folder, worked), ports.now(), ports.pages.lagMs);
}

/** Refuses a session that is not the terminal session this process runs in, when the host names it; none known allows it. */
export async function requireHost(ports: Ports, session: string): Promise<void> {
  const host = await ports.host?.();
  if (host === undefined || host === session) return;
  let focused: string | undefined;
  try {
    const item = (await ports.store.focus()).item;
    if (item !== undefined) focused = pageNameOf(item, (await ports.store.read(item)).records).session;
  } catch { /* no focused item read: no fix is suggested */ }
  throw new Error(PAGES.notHost(session, host, focused === session));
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

export function pagesOps(h: Here): Pick<Loopkit, "page" | "pageCheck" | "pageCounts"> {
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
    async pageCheck(session) {
      if (!ports.pages) throw new Error(PAGES.noFolder);
      return checkPage(ports, await sessionFor(session));
    },
    async pageCounts() {
      if (!ports.pages) return undefined;
      const session = await sessionFor(), folder = await ports.pages.read();
      if (!folder.some(p => p.session === session)) return undefined;   // no page of its own: nothing to count
      const near = [session, ...folder.filter(p => p.parent === session && p.session !== session).map(p => p.session)];
      const failing: string[] = [];
      for (const s of near) if ((await checkPage(ports, s)).length) failing.push(s);
      return pageCounts(session, folder, failing);
    },
  };
}
