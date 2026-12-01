import type { Loopkit } from "./index";
import { show } from "./outcome";
import type { Outcome } from "./records";

const USAGE = `loopkit commands:
  item new --ask <text> --done <text>... [--id <id>]
  item show
  item approve --version <outcome id>
  item change [--add <text>]... [--remove <id>]... [--reword <id>=<text>]... --why <text> [--decision <id>]
  decide <about> <what> --why <text>
  focus [<item> [<iteration>]]
  any command: [--item <id>] [--iter <id>]`;

// Each command's flags, beside --item and --iter, and how many words it takes after its name.
const COMMANDS: Record<string, { flags: string[]; words: [number, number] }> = {
  "item new": { flags: ["ask", "done", "id"], words: [0, 0] },
  "item show": { flags: [], words: [0, 0] },
  "item approve": { flags: ["version"], words: [0, 0] },
  "item change": { flags: ["add", "remove", "reword", "why", "decision"], words: [0, 0] },
  decide: { flags: ["why"], words: [2, 2] },
  focus: { flags: [], words: [0, 2] },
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

const pending = (o: Outcome) => show(o) + (o.approved ? "" : `\nthe owner approves this version from their own terminal: loopkit item approve --version ${o.id}`);

/** The one command parser. 0 ok, 1 refused or findings, 2 unchecked. */
export async function runCommand(lk: Loopkit, argv: string[]): Promise<{ text: string; code: number }> {
  const { words, flags } = parse(argv);
  const name = words[0] === "item" ? `item ${words[1] ?? ""}` : words[0] ?? "";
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
      case "item new": return { text: pending(await here.newItem(one("ask"), flags.done ?? [], flags.id?.at(-1))), code: 0 };
      case "item show": return { text: pending(await here.outcome()), code: 0 };
      case "item approve": return { text: show(await here.approve(flags.version?.at(-1))), code: 0 };
      case "item change": {
        const reword = Object.fromEntries((flags.reword ?? []).map(r => {
          const eq = r.indexOf("=");
          if (eq < 1) throw new Error(`--reword takes <id>=<text>, not ${r}`);
          return [r.slice(0, eq), r.slice(eq + 1)];
        }));
        return { text: pending(await here.changeOutcome({ add: flags.add, remove: flags.remove, reword }, one("why"), flags.decision?.at(-1))), code: 0 };
      }
      case "decide": {
        const d = await here.decide(args[0]!, args[1]!, one("why"));
        return { text: `${d.id}: ${d.about}: ${d.what}`, code: 0 };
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
