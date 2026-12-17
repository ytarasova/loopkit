import { doctorText } from "./connectors";
import type { Loopkit } from "./index";
import { show } from "./outcome";
import { doctorScreen, judgementsScreen, outcomeScreen, type Screen } from "./screen";
import { counts, findingsOf, type Judgement, type Outcome } from "./records";
import { saysWord } from "./derive";
import { STORED } from "./paths";
import { plain } from "./said";
import { PAGES, SEND, reportedAs, approveCommand, quoted, said, subject, asFeedback, closedAs, judgeName, PATH_WORD, UNUSED, VERIFIED, weight } from "./words";

const USAGE = `loopkit commands. A <${PATH_WORD.word}> is ${PATH_WORD.means}:
1 the root, 1.2 a part, 1.2.e1 its evidence, o1 the outcome version, d1 a done-when line. Every prefix of a path opens.
  show <path>                  (the thing, the path up to its parent, its parts)
  item new --ask <text> --done <text>... [--id <item>] [--parent <session>] [--session <session>]
  item show
  item approve --version <path>   (the outcome version, o1)
  item change [--add <text>]... [--remove <d1>]... [--reword <d1>=<text>]... [--needs person|any <d1>]... --why <text> [--decision <path>]
                               (--needs person: only a person's review delivers the line; --needs any clears it, with a decision)
  decide <path or subject> <what> --why <text>   (decide parent <session>: moves the parent)
  send blocker|decision|finish|live|signal <text> [--to <session>] [--merged <n>]   (to the parent, through the host's
                               transport; finish, live and signal need --merged, the change landed; live and signal
                               follow the finish of the same change; exits 1 refused or undelivered)
  send live|signal --none <reason> --merged <n>   (the merge never went live, or has no signal to read: says why)
  send correction|feedback <text> --to <session>   (a correction to a child, feedback to anyone)
  send ack <text> --answers <page>/<item>/<path>   (to the sender of the report it answers)
  page [<session>] [--published <url>] [--check [--html <file>]]   (builds the session's page in the pages folder, rolled up from
                               its children, then checks it is whole and current; --check only checks; exits 1 on a failure)
  plan --check <master plan file>   (exits 1 naming each build step whose Model is opus or fable)
  focus [<item> [<path>]]
  iter start <title> [--parent <path>]... [--alt-of <path>]
  iter close [<path>] --done | --not-used --why <text>   (--done first runs check and review --model)
  iter list
  evidence add <address> [--note <text>]
  check                        (exits 1 any findings, else 2 any no verdict, else 0)
  run <module>                 (one blueprint module, asked for; exits as check does)
  fire <trigger> [--paths <a,b>] [--steps <n>]   (what a host reports: turn-end, change, steps or any name; prints
                               the judgements and what goes to whom as JSON, { judged, deliver }; exits 0 once fired)
  review --model               (exits 1 findings, 2 no verdict, else 0)
  review --person [--findings <text>]... [--delivered <ids>] [--contradicted <ids>]   (ids: d1,d2)
  trace                        (the ask, each line, the iterations, judgements and evidence behind it)
  brief                        (what a fresh agent needs to continue the focused work item)
  report [--html [<path>] | --summary | --json]   (the whole picture; --html writes a page, by default
                               .loopkit/report.html; --summary: the first three sections and the numbers; --json: the
                               view the page is drawn from)
  doctor                       (always exits 0)
  any command: [--item <item>] [--iter <path>]`;

// Each command's flags, beside --item and --iter, and how many words it takes after its name.
const COMMANDS: Record<string, { flags: string[]; words: [number, number] }> = {
  "item new": { flags: ["ask", "done", "id", "parent", "session"], words: [0, 0] },
  "item show": { flags: [], words: [0, 0] },
  "item approve": { flags: ["version"], words: [0, 0] },
  "item change": { flags: ["add", "remove", "reword", "why", "decision", "needs"], words: [0, Infinity] },   // the words: --needs's lines
  decide: { flags: ["why"], words: [2, 2] },
  send: { flags: ["to", "merged", "answers", "none"], words: [1, 2] },   // one word with --none <reason>, else the kind and its text
  page: { flags: ["published", "check", "html"], words: [0, 1] },
  focus: { flags: [], words: [0, 2] },
  show: { flags: [], words: [1, 1] },
  "iter start": { flags: ["parent", "alt-of"], words: [1, 1] },
  "iter close": { flags: ["done", "not-used", "why"], words: [0, 1] },
  "iter list": { flags: [], words: [0, 0] },
  "evidence add": { flags: ["note"], words: [1, 1] },
  check: { flags: [], words: [0, 0] },
  run: { flags: [], words: [1, 1] },
  fire: { flags: ["paths", "steps"], words: [1, 1] },
  review: { flags: ["model", "person", "findings", "delivered", "contradicted"], words: [0, 0] },
  trace: { flags: [], words: [0, 0] },
  brief: { flags: [], words: [0, 0] },
  report: { flags: ["html", "summary", "json"], words: [0, 0] },
  doctor: { flags: [], words: [0, 0] },
};

/** Splits argv into words and flags; `--x <value>` repeats into a list, a flag with no value holds "". */
function parse(argv: string[]) {
  const words: string[] = [], flags: Record<string, string[]> = {};
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i]!;
    if (!a.startsWith("--")) { words.push(a); continue; }
    const v = argv[i + 1] !== undefined && !argv[i + 1]!.startsWith("--") ? argv[++i]! : "";
    (flags[a.slice(2)] ??= []).push(v);
  }
  return { words, flags };
}

const pending = (o: Outcome) => ({ text: show(o) + (o.approved ? "" : `\nthe owner approves this version from their own terminal: ${said(approveCommand(o.id))}`),
  code: 0, screen: outcomeScreen(o) });

/** The command's name: one word, or two for item, iter and evidence. */
const nameOf = (words: string[]) => ["item", "iter", "evidence"].includes(words[0]!) ? `${words[0]} ${words[1] ?? ""}` : words[0] ?? "";

// Commands that add no record in the actor's name, so they never need to know the actor's name. check's and run's
// records are loopkit's; they keep only the kind of actor that started the run.
const RECORDS_NOTHING = ["item show", "iter list", "focus", "doctor", "check", "run", "fire", "trace", "brief", "report", "show", "page"];
/** Whether argv names a command that adds no record in the actor's name: its run needs no actor's name. */
// review --model's record is loopkit's too; review --person's is the person's.
export const recordsNothing = (argv: string[]) => {
  const { words, flags } = parse(argv);
  return RECORDS_NOTHING.includes(nameOf(words)) || (nameOf(words) === "review" && !flags.person);
};

/**
 * A judgement as the commands print it, and its exit code: 1 findings, 2 unchecked, else 0. Only important findings
 * count; a nit or a pre-existing one is printed under its word. `fed`: the judgements that are feedback of a working
 * blueprint not yet accepted (derive's `unaccepted`): named so, beside the module of the same name that counts, and
 * left out of the exit code, which says only what counts.
 */
const judged = (js: Judgement[], fed: Set<string> = new Set()) => {
  const counting = js.filter(j => !fed.has(j.id));
  return { screen: judgementsScreen(js, fed),
    text: js.map(j => [`${fed.has(j.id) ? asFeedback(judgeName(j)) : judgeName(j)}: ${VERIFIED[counts(j)].word}${j.unpinned ? ` (on ${quoted(j.unpinned)})` : ""}`, ...findingsOf(j).map(f => `  ${weight(f.severity)}${quoted(f.text)}`),
      ...j.lines.map(l => `  ${l.id} ${saysWord(l.says)}`), ...j.extras.map(x => `  extra: ${quoted(x)}`)].join("\n")).join("\n"),
    code: counting.some(j => counts(j) === "findings") ? 1 : counting.some(j => j.status === "unchecked") ? 2 : 0,
  };
};
/** The judgements of `js` that are feedback of a working blueprint not yet accepted, from the state after the run. */
const feedbackIn = async (lk: Loopkit, js: Judgement[]) => {
  const fed = new Set((await lk.state()).unaccepted);
  return new Set(js.filter(j => fed.has(j.id)).map(j => j.id));
};

type Out = { text: string; code: number; screen?: Screen };

/**
 * The one command parser. 0 ok, 1 refused or findings, 2 unchecked. doctor diagnoses and never fails: always 0. `text`
 * is the plain output a program or an agent reads; `screen`, where a command has one, is the same for a person to read.
 * Both name every record by its path, never its stored id.
 */
export async function runCommand(lk: Loopkit, argv: string[]): Promise<Out> {
  const { flags } = parse(argv);
  const at = { ...(flags.item && { item: flags.item.at(-1) }), ...(flags.iter && { iteration: flags.iter.at(-1) }) };
  const out = await command(lk, argv);
  // An --iter that names nothing (the command said so) leaves the focused item's paths. Past that, output that names no
  // record (doctor with the store unreadable) goes out as it is; output that does is never shown with stored ids.
  const shown = Object.keys(at).length ? lk.at(at).shown(out).catch(() => lk.shown(out)) : lk.shown(out);
  const o = await shown.catch(e => { if (JSON.stringify(out).match(STORED)) throw e; return out; });
  return { ...o, text: plain(o.text) };   // the plain text: record text in quotes; the screen keeps it marked for its renderer
}

async function command(lk: Loopkit, argv: string[]): Promise<Out> {
  const { words, flags } = parse(argv);
  const name = nameOf(words);
  const args = words.slice(name.split(" ").length);
  const spec = COMMANDS[name];
  if (!spec) return { text: USAGE, code: 1 };
  const unknown = Object.keys(flags).filter(f => !["item", "iter", ...spec.flags].includes(f));
  if (unknown.length) return { text: `unknown flag --${unknown[0]}\n${USAGE}`, code: 1 };
  if (args.length < spec.words[0] || args.length > spec.words[1])
    return { text: `unexpected words for ${name}: ${args.join(" ") || "(none)"}; quote a text that has spaces\n${USAGE}`, code: 1 };
  const one = (f: string) => {
    const v = flags[f]?.at(-1);
    if (!v) throw new Error(`--${f} <text> is needed`);
    return v;
  };
  const at = { ...(flags.item && { item: flags.item.at(-1) }), ...(flags.iter && { iteration: flags.iter.at(-1) }) };
  const here = Object.keys(at).length ? lk.at(at) : lk;
  try {
    switch (name) {
      case "item new": return pending(await here.newItem(one("ask"), flags.done ?? [], flags.id?.at(-1), flags.parent && one("parent"), flags.session && one("session")));
      case "item show": return { ...pending(await here.outcome()), screen: await here.screen("item") };
      case "item approve": {
        const o = await here.approve(flags.version?.at(-1));
        return { text: show(o), code: 0, screen: outcomeScreen(o) };
      }
      case "item change": {
        const reword = Object.fromEntries((flags.reword ?? []).map(r => {
          const eq = r.indexOf("=");
          if (eq < 1) throw new Error(`--reword takes <id>=<text>, not ${r}`);
          return [r.slice(0, eq), r.slice(eq + 1)];
        }));
        // --needs <degree> <line>: the line is the word after the degree, and the only words this command takes.
        const needs = argv.flatMap((a, i) => a === "--needs" ? [[argv[i + 2] ?? "", argv[i + 1] ?? ""] as const] : []);
        if (needs.some(([l]) => !l || l.startsWith("--"))) return { text: `--needs takes person or any, then a done-when line: --needs person d1\n${USAGE}`, code: 1 };
        const extra = args.filter((w, i) => w !== needs[i]?.[0]);
        if (extra.length || args.length !== needs.length) return { text: `unexpected words for ${name}: ${extra.join(" ") || args.join(" ")}; quote a text that has spaces\n${USAGE}`, code: 1 };
        return pending(await here.changeOutcome({ add: flags.add, remove: flags.remove, reword,
          ...(needs.length && { needs: Object.fromEntries(needs) as Record<string, "person" | "any"> }) }, one("why"), flags.decision?.at(-1)));
      }
      case "decide": {
        const d = await here.decide(args[0]!, args[1]!, one("why"));
        return { text: `${d.id}: ${subject(d.about)}: ${quoted(d.what)}`, code: 0 };
      }
      case "send": {
        const none = flags.none?.at(-1);
        if (none !== undefined ? args.length !== 1 : args.length !== 2) throw new Error(none !== undefined ? SEND.noneAlone : SEND.needsText);
        const r = await here.send(args[0]!, none ?? args[1]!, { ...(none !== undefined && { none: true }), ...(flags.to && { to: one("to") }), ...(flags.merged && { merged: one("merged") }), ...(flags.answers && { answers: one("answers") }) });
        return { text: [`${r.id} ${reportedAs(r)}`, ...r.unpaged ? [PAGES.unpaged(r.unpaged)] : []].join("\n"), code: r.delivered ? 0 : 1 };
      }
      case "page": {
        if (flags.check) {   // the parser reads `--check <session>` as the flag's value: it is the session
          const session = args[0] ?? (flags.check.at(-1) || undefined), html = flags.html && one("html");
          const failures = await here.pageCheck(session, html || undefined), notes = await here.pageNotes(session, html || undefined);
          return { text: [...failures.length ? failures : ["page whole and current"], ...notes].join("\n"), code: failures.length ? 1 : 0 };
        }
        const { page, failures } = await here.page({ ...(args[0] && { session: args[0] }), ...(flags.published && { published: one("published") }) });
        return { text: [`page ${page.session} as of ${page.asOf}${page.last ? `, last ${page.last.kind} ${page.last.ref} at ${page.last.at}` : ""}: ${page.items.length} own, ${page.children.length} children`, ...failures].join("\n"),
          code: failures.length ? 1 : 0 };
      }
      case "iter start": {
        const it = await here.startIteration(args[0]!, { parents: flags.parent, alternativeTo: flags["alt-of"]?.at(-1) });
        return { text: `${it.id} ${quoted(it.title)}`, code: 0 };
      }
      case "iter close": {
        const as = [flags.done && "done" as const, flags["not-used"] && "not-used" as const].filter(x => !!x);
        if (as.length !== 1) throw new Error("iter close takes one of --done or --not-used");
        if ([...flags.done ?? [], ...flags["not-used"] ?? []].some(Boolean)) throw new Error("--done and --not-used take no value; put the id before them");
        const { closed, findings } = await here.closeIteration(as[0]!, one("why"), args[0]);
        if (!closed) return { text: ["not closed:", ...findings.map(f => `  ${f}`)].join("\n"), code: 1 };
        return { text: `${closed.iteration} ${closedAs(closed.as)}`, code: 0 };
      }
      case "iter list":
        return { text: (await here.iterations()).map(({ iteration: i, closed, used }) =>
          `${i.id} ${closed ? closedAs(closed.as) : "open"}${used || closed?.as === "not-used" ? "" : `, ${UNUSED}`}: ${quoted(i.title)}`
          + (i.parents.length ? ` (under ${i.parents.join(", ")}${i.alternativeTo ? `; alternative to ${i.alternativeTo}` : ""})` : "")).join("\n"), code: 0,
          screen: await here.screen("iterations") };
      case "evidence add": {
        const e = await here.addEvidence(args[0]!, flags.note && one("note"));
        const from = e.provenance === undefined ? "" : `; provenance ${e.provenance === "unchecked" ? "unchecked" : quoted(e.provenance.source)}`;
        return { text: `${e.id}: ${quoted(e.what)} ${quoted(e.address)} at ${e.version === undefined ? e.hash : quoted(e.version)}${from}`, code: 0 };
      }
      case "check": {
        const js = await here.check();
        return js.length ? judged(js, await feedbackIn(here, js)) : { text: "no check to run", code: 0 };
      }
      case "run": {
        const js = await here.run(args[0]!);
        return js.length ? judged(js, await feedbackIn(here, js)) : { text: `no module ${args[0]} ran: none has that name, it is off, or its when matches no changed path`, code: 1 };
      }
      case "fire": {
        const on = args[0]!, steps = flags.steps?.at(-1);
        if (on === "ask" || on === "close") throw new Error(`fire ${on}: the core fires it; use run <module>, check, review or iter close`);
        if (steps !== undefined && !/^[1-9]\d*$/.test(steps)) throw new Error("--steps takes a count, 1 or more");
        const paths = flags.paths?.flatMap(p => p.split(",")).map(p => p.trim()).filter(Boolean);
        const { judged, deliver } = await here.fire({ on, ...(paths && { paths }), ...(steps && { steps: Number(steps) }) });
        return { text: JSON.stringify({ judged, deliver }, null, 2), code: 0 };
      }
      case "review": {
        if (!flags.model === !flags.person) throw new Error("review takes one of --model or --person");
        if ([...flags.model ?? [], ...flags.person ?? []].some(Boolean)) throw new Error("--model and --person take no value");
        if (flags.model) return judged([await here.modelReview()]);
        const ids = (f: string) => (flags[f] ?? []).flatMap(v => v.split(/[\s,]+/)).filter(Boolean);
        return judged([await here.personReview(flags.findings ?? [], ids("delivered"), ids("contradicted"))]);
      }
      case "trace": return { text: await here.trace(), code: 0, screen: await here.screen("trace") };
      case "show": return { ...await here.open(args[0]!), code: 0 };
      case "brief": {
        const text = await here.brief();
        return (await here.focus()).item ? { text, code: 0, screen: await here.screen("brief") } : { text, code: 0 };
      }
      case "report": {
        if ([flags.html, flags.summary, flags.json].filter(Boolean).length > 1) throw new Error("report takes one of --html, --summary or --json");
        if ([...flags.summary ?? [], ...flags.json ?? []].some(Boolean)) throw new Error("--summary and --json take no value");
        if (flags.summary || flags.json) return { text: await here.report(flags.summary ? "summary" : "json"), code: 0 };
        if (!flags.html) return { text: await here.report("md"), code: 0, screen: await here.screen("report") };
        const to = flags.html.at(-1) || ".loopkit/report.html";
        await here.report("html", to);
        return { text: `wrote ${to}`, code: 0 };
      }
      case "doctor": {
        const d = await here.doctor().catch((e: Error) => e);
        return d instanceof Error ? { text: `doctor could not finish: ${d.message}`, code: 0 } : { text: doctorText(d), code: 0, screen: doctorScreen(d) };
      }
      default: {   // focus
        const f = args.length ? await here.focus({ item: args[0], iteration: args[1] }) : await here.focus();
        if (!f.item) return { text: "no work item", code: 0 };
        return { text: `${[f.item, f.iteration].filter(Boolean).join(" ")}\noutcome version ${(await here.at({ item: f.item }).outcome()).id}`, code: 0 };
      }
    }
  } catch (e) {
    return { text: (e as Error).message, code: 1 };
  }
}
