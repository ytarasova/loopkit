import type { Loopkit } from "./index";
import type { Outcome } from "./records";

const USAGE = `loopkit commands:
  item new --ask <text> --done <text>... [--id <id>]
  item approve
  item change [--add <text>]... [--remove <id>]... [--reword <id>=<text>]... --why <text> [--decision <id>]
  decide <about> <what> --why <text>
  focus [<item> [<iteration>]]
  any command: [--item <id>] [--iter <id>]`;

// The flags each command takes, beside --item and --iter.
const FLAGS: Record<string, string[]> = {
  "item new": ["ask", "done", "id"], "item approve": [], "item change": ["add", "remove", "reword", "why", "decision"],
  decide: ["why"], focus: [],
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

const show = (o: Outcome) => [o.item, `  ${o.ask.split("\n").join("\n  ")}`, ...o.lines.map(l => `${l.id} ${l.text}`),
  o.approved ? "approved" : "not approved: the owner runs `loopkit item approve` from their own terminal"].join("\n");

/** The one command parser. 0 ok, 1 refused or findings, 2 unchecked. */
export async function runCommand(lk: Loopkit, argv: string[]): Promise<{ text: string; code: number }> {
  const { words, flags } = parse(argv);
  const name = words[0] === "item" ? `item ${words[1] ?? ""}` : words[0] ?? "";
  const args = words.slice(name.split(" ").length);
  const allowed = FLAGS[name];
  const unknown = Object.keys(flags).filter(f => !["item", "iter", ...(allowed ?? [])].includes(f));
  if (!allowed || unknown.length) return { text: (unknown.length ? `unknown flag --${unknown[0]}\n` : "") + USAGE, code: 1 };
  const one = (f: string) => {
    const v = flags[f]?.at(-1);
    if (!v) throw new Error(`--${f} <text> is needed`);
    return v;
  };
  const here = flags.item || flags.iter ? lk.at({ item: flags.item?.at(-1), iteration: flags.iter?.at(-1) }) : lk;
  try {
    switch (name) {
      case "item new": return { text: show(await here.newItem(one("ask"), flags.done ?? [], flags.id?.at(-1))), code: 0 };
      case "item approve": return { text: show(await here.approve()), code: 0 };
      case "item change": {
        const reword = Object.fromEntries((flags.reword ?? []).map(r => {
          const at = r.indexOf("=");
          if (at < 1) throw new Error(`--reword takes <id>=<text>, not ${r}`);
          return [r.slice(0, at), r.slice(at + 1)];
        }));
        return { text: show(await here.changeOutcome({ add: flags.add, remove: flags.remove, reword }, one("why"), flags.decision?.at(-1))), code: 0 };
      }
      case "decide": {
        if (args.length !== 2) throw new Error("decide <about> <what> --why <text>");
        const d = await here.decide(args[0]!, args[1]!, one("why"));
        return { text: `${d.id}: ${d.about}: ${d.what}`, code: 0 };
      }
      default: {   // focus
        const f = args.length ? await here.focus({ item: args[0], iteration: args[1] }) : await here.focus();
        return { text: f.item ? [f.item, f.iteration].filter(Boolean).join(" ") : "no work item", code: 0 };
      }
    }
  } catch (e) {
    return { text: (e as Error).message, code: 1 };
  }
}
