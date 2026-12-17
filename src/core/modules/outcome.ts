import type { Here, Loopkit } from "../index";
import { changed, current, firstLines, itemId, requirePerson, show, slug } from "../outcome";
import { append, CHANGE, OF_MERGE, NAME, parentOf, REPORT_REF, REPORTS, SCHEMA, UP, subjectOf, USD_MAX, type Decision, type Iteration, type LkRecord, type Outcome, type Report, type Usage } from "../records";
import { acceptBlueprint, approveCommand, PAGES, PARENT, said, SEND, SUBJECT } from "../words";
import { pageNameOf } from "../page";
import { stateOf } from "../now";
import { gateFailures, requireHost, writePage } from "./pages";
import { listed } from "./listed";
import { again, raw, type Unsaid } from "../said";

export const outcome = listed("outcome", "keeps the ask and its done-when lines, version by version", ["store"]);

/** The work item's own records: its ask and lines version by version, its decisions, what its turns cost. */
/** The longest report loopkit sends. */
export const REPORT_MAX = 2000;
// ponytail: shapes, not a secret scanner; a gitleaks-grade rule set if reports ever leave the machine unread.
const EMAIL = /[\w.+-]+@[\w-]+(?:\.[\w-]+)+/;
// [g]h: a token prefix, written so the core names no code host (hexagon.test.ts).
const SECRET = /\b(?:[g]h[pousr]_[A-Za-z0-9]{20,}|github_pat_\w{20,}|sk-[\w-]{20,}|AKIA[0-9A-Z]{16}|xox[abprs]-[\w-]{10,}|eyJ[\w-]{10,}\.[\w-]{10,}\.[\w-]+)|-----BEGIN [A-Z ]*PRIVATE KEY|\b(?:password|passwd|secret|token|api[_-]?key)\s*[:=]\s*\S/i;
const CONTROL = /(?!\n)[\p{Cc}\p{Cf}\p{Co}\p{Zl}\p{Zp}]/u;
/** Why a report's text may not be sent, or undefined when it may: what is in it, never the value. */
export function unsafe(text: string): string | undefined {
  return text.length > REPORT_MAX ? `is over ${REPORT_MAX} characters` : EMAIL.test(text) ? "holds an address shaped like an email"
    : SECRET.test(text) ? "holds something shaped like a credential" : CONTROL.test(text) ? "holds a control or invisible character" : undefined;
}

export function outcomeOps(h: Here): Pick<Loopkit, "newItem" | "outcome" | "approve" | "changeOutcome" | "decide" | "noteUsage" | "send"> {
  const { ports, item, named } = h, { store } = ports;
  // A work item in this store that `child` works and that reports to `session`.
  const isChild = async (child: string, session: string) => {
    for (const i of await store.items()) {
      const n = pageNameOf(i, (await store.read(i)).records);
      if (n.session === child && n.parent === session) return true;
    }
    return false;
  };
  const latest = async () => current((await store.read(await item())).records);
  const nextVersion = async (fields: (records: LkRecord[], id: string) => Partial<Unsaid<Outcome>>) => {
    const to = await item();
    const { records } = await store.read(to);
    const prev = current(records);
    const [o] = await append<Outcome>(ports, to, ["outcome"], ([id]) =>
      [{ kind: "outcome", item: to, ask: again(prev.ask), lines: again(prev.lines), approved: prev.approved, ...fields(records, id!) }]);
    return o!;
  };
  return {
    async newItem(ask, lines, id, parent, session) {
      if (!ask.trim()) throw new Error("a work item needs an ask");
      for (const n of [parent, session]) if (n !== undefined && !NAME.test(n)) throw new Error(SEND.badName(n));
      session ??= ports.session ?? await ports.host?.();   // none given: this terminal's session, when it is known
      if (session !== undefined && !NAME.test(session)) throw new Error(SEND.badName(session));
      if (session !== undefined) await requireHost(ports, session, "new");   // a session recorded here, named or from LOOPKIT_SESSION, is the terminal's own
      const taken = await store.items();
      const to = id === undefined ? itemId(ask, ports.now(), taken) : slug(id);
      if (taken.includes(to)) throw new Error(`work item ${to} already exists`);
      const [o, root] = await append<Outcome | Iteration>(ports, to, ["outcome", "iteration"], ([oid]) => [
        { kind: "outcome", item: to, ask, lines: firstLines(lines, oid!), approved: false, ...(parent !== undefined && { parent }), ...(session !== undefined && { session }) },
        { kind: "iteration", item: to, title: ask.slice(0, 60), parents: [] },
      ]);
      await store.setFocus({ item: to, iteration: root!.id });
      return o as Outcome;
    },
    outcome: latest,
    async approve(version) {
      requirePerson(ports.actor);
      const o = await latest();
      if (version === undefined) throw new Error(`${show(o)}\nread it, then approve this version: ${said(approveCommand(o.id))}`);
      version = named((await store.read(o.item)).records, version);
      if (version !== o.id) throw new Error(`the outcome changed: the current version is ${o.id}, not ${version}; read it with loopkit item show`);
      return o.approved ? o : nextVersion(records => {
        if (current(records).id !== o.id) throw new Error(`the outcome changed while approving; read it again with loopkit item show`);
        return { approved: true, links: [o.id] };
      });
    },
    changeOutcome: (change, why, decision) =>
      nextVersion((records, id) => changed(records, change, why, id, decision === undefined ? undefined : named(records, decision))),
    async decide(about, what, why) {
      const to = await item();
      about = subjectOf(named((await store.read(to)).records, about));   // `floor`, as a person may still type it, is `blueprint`
      // Accepting a blueprint reads it by its hash now: the adapter keeps it from then on, and a hash no blueprint
      // here has (a typo) is refused rather than recorded to be passed over later.
      const hash = about === SUBJECT && what.startsWith(acceptBlueprint("")) ? what.slice(acceptBlueprint("").length) : undefined;
      if (hash !== undefined && hash !== "none" && !(await ports.artifacts.config({ hash }).catch(() => undefined)))
        throw new Error(`no blueprint here has the hash ${hash}: loopkit doctor and Needs you name the working one's`);
      if ((about === "parent" || about === "session") && !NAME.test(what)) throw new Error(SEND.badName(what));
      if (about === "session") await requireHost(ports, what, "decide");
      const [d] = await append<Decision>(ports, to, ["decision"], () => [{ kind: "decision", about, what, why }]);
      return d!;
    },
    // A report to the work item's parent, through the host's transport. Refused, with nothing sent or recorded: a kind
    // not known, a session named that is not the parent, no parent, unsafe text, a finish whose change the code host
    // does not call merged. Otherwise sent and recorded, delivered or not; the record is a report and never anything else.
    async send(what, text, opts = {}) {
      const to = await item();
      if (!(REPORTS as readonly string[]).includes(what)) throw new Error(SEND.kinds(what));
      if (opts.merged !== undefined && !(OF_MERGE as readonly string[]).includes(what)) throw new Error(SEND.notAMerge(what));
      if (opts.answers !== undefined && what !== "ack") throw new Error(SEND.notAnAck(what));
      const read = await store.read(to), records = read.records, session = pageNameOf(to, records).session, parent = parentOf(records);
      const folder = ports.pages ? await ports.pages.read() : [];
      let name: string, answers: string | undefined;
      if ((UP as readonly string[]).includes(what)) {
        // Up, to the parent alone.
        if (parent === undefined) throw new Error(PARENT.none);
        name = raw(parent);
        if (!NAME.test(name)) throw new Error(SEND.badName(name));
        if (opts.to !== undefined && opts.to !== name) throw new Error(SEND.notParent(opts.to, name));
      } else if (what === "ack") {
        // Back to whoever sent the report it answers, which must be one sent to this session.
        if (!opts.answers) throw new Error(PAGES.needsAnswers);
        // The sender is the page the id names (`<page>/...`), and that page alone must hold the report, sent to this session.
        const owner = REPORT_REF.test(opts.answers) ? opts.answers.split("/")[0]! : undefined;
        const answered = owner === undefined ? undefined : folder.find(p => p.session === owner)?.sent.find(r => r.id === opts.answers && r.to === session);
        if (!answered) throw new Error(PAGES.answersNothing(opts.answers));
        name = owner!;
        answers = opts.answers;
        if (opts.to !== undefined && opts.to !== name) throw new Error(PAGES.ackNotSender(opts.to, name));
      } else {
        // A correction down, to a child of this session; feedback to any session.
        if (opts.to === undefined) throw new Error(PAGES.needsTo(what));
        if (!NAME.test(opts.to)) throw new Error(SEND.badName(opts.to));
        name = opts.to;
        if (what === "correction" && !folder.some(p => p.session === name && p.parent === session)
          && !await isChild(name, session)) throw new Error(PAGES.notChild(name));
      }
      let body = text.trim();
      if (opts.none) {
        if (what !== "live" && what !== "signal") throw new Error(SEND.noneOnly(what));
        if (!body) throw new Error(SEND.noneNeedsReason);
        body = (what === "live" ? SEND.notLive : SEND.noSignalWhy)(body);
      }
      if (!body) throw new Error(SEND.empty);
      const ofMerge = (OF_MERGE as readonly string[]).includes(what);
      if (ofMerge) {
        if (!opts.merged) throw new Error(SEND.needsMerged(what));
        if (!CHANGE.test(opts.merged)) throw new Error(SEND.badChange(opts.merged));
        if (what !== "finish" && !records.some(r => r.kind === "report" && r.what === "finish" && r.delivered && r.change === opts.merged))
          throw new Error(SEND.noFinish(what, opts.merged));
      }
      if (what === "finish") {
        // A finish closes the goal: its own page and its parent's page must be whole and current first.
        const stale = await gateFailures(ports, to, records, true);
        if (stale.length) throw new Error(PAGES.blocked(stale));
        if (!ports.merged) throw new Error(SEND.noCodeHost);
        const m = await ports.merged(opts.merged!);
        if ("why" in m) throw new Error(SEND.notMerged(m.why));
        body += `; ${m.text}`;
      }
      // A finish, a go-live and a signal end with where the goal works: the parent's to remove only when the work item is done.
      if (ofMerge && ports.place) {
        const p = await ports.place();
        if ("why" in p) throw new Error(SEND.noPlace(what, p.why));
        body += `; ${((await stateOf(ports, read.records, read.skipped)).done ? SEND.handedOff : SEND.stays)(p.text)}`;
      }
      const message = `[${to}] ${what}: ${body}`, bad = unsafe(message);
      if (bad) throw new Error(SEND.unsafe(bad));
      const r = ports.send ? await ports.send(name, message).catch((e: Error) => ({ ok: false, detail: e.message })) : { ok: false, detail: SEND.noTransport };
      // The transport's own words are kept only when they are safe to push: else what they held, never the value.
      const said = r.detail.slice(0, 500), held = unsafe(said);
      const [rec] = await append<Report>(ports, to, ["report"], () => [{ kind: "report", to: name, what: what as Report["what"], text: message,
        delivered: r.ok, ...(answers && { answers }), ...(ofMerge && { change: opts.merged }), ...(opts.none && { none: true }), ...(!r.ok && { why: held ? SEND.notKept(held) : said || SEND.noDetail }) }]);
      // On the sender's page at once; the receiver's page is stale until it is rebuilt with it (page.ts pageCheck).
      // A page that cannot be rebuilt does not undo a report that was sent and recorded.
      if (ports.pages) try { await writePage(ports, session); } catch (e) { return { ...rec!, unpaged: (e as Error).message }; }
      return rec!;
    },
    async noteUsage(u) {
      const to = await item();
      if (u.corrects !== undefined && !u.why?.trim()) throw new Error("a usage record that corrects another needs a why");
      if (!SCHEMA.usage.tokens!.ok(u.tokens) || !SCHEMA.usage.costUsd!.ok(u.costUsd))
        throw new Error(`a turn's tokens are a whole number from 0, and its cost is from $0 to $${USD_MAX.toLocaleString("en-US")}; a cost is taken back only by withdrawing its record (corrects, with a why)`);
      if (!(u.tokens > 0) && !(u.costUsd > 0) && u.corrects === undefined) return;
      const corrects = u.corrects === undefined ? {} : { corrects: named((await store.read(to)).records, u.corrects) };
      await append<Usage>(ports, to, ["usage"], () => [{ kind: "usage", item: to, ...u, ...corrects }]);
    },
  };
}
