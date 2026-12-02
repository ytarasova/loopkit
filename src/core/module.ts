// The module contract: a module does one job and returns results; a blueprint row engages it. Types only; the core still
// imports no adapter.
import type { Ports } from "./ports";
import type { Judgement, LkRecord, Says } from "./records";

/** The kinds of judge, with what derive needs to know of each. Adding a kind is adding a row. */
export const JUDGES = {
  check:  { delivers: false, rank: 0 },   // gates its iteration; speaks to no done-when line
  model:  { delivers: true,  rank: 1 },
  person: { delivers: true,  rank: 3 },   // outranks a model of the same row name, for the version seen
} as const;                               // iteration 2 adds: proof: { delivers: true, rank: 2 }
export type JudgeKind = keyof typeof JUDGES;

export type Severity = "important" | "nit" | "pre-existing";
export type Finding = {
  text: string;
  severity?: Severity;          // absent reads as "important"
  to?: "worker" | "person";     // absent reads as "worker"
  tag?: string;                 // a short label the row's angle gives, e.g. "Heads up"
  about?: string;               // the stored id of the record the finding is about
};

/** Evidence a result judged: a record already stored (its id), or one for the runner to store. */
export type Seen = string | { what: string; address: string; hash: string; version?: string };

/** What a module returns. loopkit writes the record; the module does not. */
export type Result = {
  status: Judgement["status"];              // clean | findings | unchecked
  findings: Finding[];
  evidence: Seen[];
  lines?: Says[];                           // only a judge whose kind delivers may speak to lines
  extras?: string[];
  unpinned?: string;
  costUsd?: number;
  unnamed?: true;                           // the findings speak of the run as a whole, not of each failure: none is pre-existing
};

/**
 * What starts a row. Names are open strings. The core fires ask and close; a host fires turn-end, change, steps and
 * any name of its own (host.ts).
 */
export type Trigger = {
  on: string;               // "ask" | "close" | "turn-end" | "change" | "steps" | "timer" | "schedule" | any a host fires
  every?: number | string;  // steps: a count; timer: "15m", "2h"
  cron?: string;            // schedule: five fields, local time
  debounceMs?: number;      // change: wait this long after the last one
  minGap?: string;          // at most one run per this long, counted from the row's last judgement
};
export type Fired = { on: string; paths?: string[]; steps?: number; at: Date;
  // Not in the spec: what an `ask` asks for. The row of a name, or every row of a module; `as` runs the row through
  // another module (a person answering the `review` row), with `with` laid over the row's settings. Absent: every
  // row the trigger engages.
  asked?: { row?: string; uses?: string; as?: string; with?: Record<string, unknown> } };

/** One blueprint row: a module, engaged. `name` is the judge name on every record the row writes. */
export type Row = {
  name: string;
  uses: string;                             // a Module's name
  when?: string[];                          // path patterns; absent = always
  on: Trigger[];
  mode: "off" | "observe" | "enforce";
  with?: Record<string, unknown>;           // the module's settings; the module validates them
};

export type Scope = {
  item: string; iteration: string;
  records: LkRecord[];                      // of the item, oldest first
  changed: string[];                        // paths this work has changed
  fired: Fired;
};

export interface Module {
  name: string;
  job: string;                              // one line: what it does
  useWhen: string;                          // its use-when line (R100)
  judge?: JudgeKind;                        // absent: it writes no judgement (outcome, graph, evidence)
  /** Connector kinds, or one named connector, this row cannot run without. Unmet: unchecked, with the reason. */
  needs(row: Row): (string | { kind: string; name: string })[];
  /** Why the row's settings are not usable, else undefined. A bad row is unchecked; the other rows still run. */
  refuse?(row: Row): string | undefined;
  /**
   * What a run now would judge. The runner skips the run when the row's last judgement saw exactly this. An empty list
   * means "run every time": there is nothing to compare (a clock row, an outside service).
   */
  sees(ports: Ports, scope: Scope, row: Row): Promise<Seen[]>;
  run(ports: Ports, scope: Scope, row: Row): Promise<Result>;
}
