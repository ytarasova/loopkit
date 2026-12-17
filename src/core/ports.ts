import type { Host } from "./host";
import type { Finding, Module } from "./module";
import type { Style } from "./style";
import type { Evidence, Judgement, LkRecord, Writer } from "./records";
import type { View } from "./view";
import type { Page, Render } from "./page";
import type { Unsaid } from "./said";

export type ProcResult = { code: number; stdout: string; stderr: string; timedOut: boolean };
export interface Proc { run(argv: string[], opts?: { input?: string; timeoutMs?: number }): Promise<ProcResult> }   // bound to one working folder
export type Focus = { item?: string; iteration?: string };
export interface Store {
  append(item: string, records: LkRecord[]): Promise<void>;
  read(item: string): Promise<{ records: LkRecord[]; skipped: number }>;   // oldest first; a line that fails isRecord is skipped and counted
  items(): Promise<string[]>;
  // Each work item's `pick` of its records, kept under `key` by the item's latest write: an item not written since is not
  // read again (records are only added, so every write moves it). `pick` gives JSON. An item that cannot be read is given
  // with why, and the others still are.
  each<T>(key: string, pick: (records: LkRecord[]) => T): Promise<{ item: string; value?: T; why?: string }[]>;
  focus(): Promise<Focus>;                 // one per working folder, never shared between worktrees
  setFocus(f: Focus): Promise<void>;
}
// address: the address resolved to a fixed one (a version for a moving name, a path from the repo's top), when it differs
export type Captured = { what: string; hash: string; address?: string; version?: string; provenance?: Unsaid<Evidence["provenance"]> };
export interface Artifacts {
  capture(address: string): Promise<Captured | null>;         // null: nothing is at that address
  hash(address: string): Promise<string | null>;              // its hash now, for an address as capture stored it; null when gone
  read(address: string, maxChars: number): Promise<string>;   // text for a reviewer, cut at maxChars with a note saying so; a stored address
  changed(): Promise<string[]>;                               // paths this work has changed
  whole(): Promise<{ address: string; hash: string; unpinned?: string }>;   // the whole working state, as one piece of evidence
  // The blueprint file: from the work's base, as the working folder has it now, or one by its hash (one a
  // person accepted). Null when that side has none; undefined from the base when no base is known, and for a hash that
  // cannot be read.
  config(from: "base" | "work" | { hash: string }): Promise<{ text: string; hash: string; note?: string } | null | undefined>;   // note: the adapter's advice about the file it read (an old name, two files), which doctor says
  base(): Promise<string | undefined>;                        // what the base is, in the adapter's words (which ref named it); undefined when none is known
  text(path: string): Promise<string | null>;                 // a blueprint-side text file (an angle, a style), from the base (no base known: the working folder's); null when absent
  // A way to run programs on the base tree, for telling a pre-existing failure: hash names that tree; done() cleans up.
  // Null when there is no base.
  baseline(): Promise<{ proc: Proc; hash: string; done(): Promise<void> } | null>;
  write(path: string, text: string): Promise<void>;           // the report page
}
// Every driven adapter is a connector: an external system or tool loopkit talks to. kind is open ("store", "vcs",
// "provenance", "process", "model", ...). A module needing one that is missing or unhealthy is unchecked, never clean.
export type ConnectorCheck = { ok: boolean; version?: string; detail: string };
// check: a connector's health. A model connector is given the model setting of the blueprint in use (connectors.ts boundTo),
// so its health is that of the model the review will ask.
export interface Connector { name: string; kind: string; check(model?: { argv: string[] }): Promise<ConnectorCheck> }
// model: the setting of the blueprint in use (the model its file names), which the runner gives; absent: the adapter's own
export interface Model { ask(prompt: string, model?: { argv: string[] }): Promise<{ text: string; costUsd?: number }> }
// unnamed: its findings speak of the run as a whole (an exit code and the last lines), not one failure each, so none can
// be told pre-existing by comparing it with a base run.
export type Reader = ((r: ProcResult) => { status: Judgement["status"]; findings: (string | Finding)[] }) & { unnamed?: true };
export type Ports = { store: Store; artifacts: Artifacts; proc: Proc; model: Model; now: () => Date; actor: Writer;
  readers: Record<string, Reader>;                            // one per check tool, from src/adapters/checks.ts
  proof?: (text: string, address: string) => "live" | "tests" | "other";   // what a piece of evidence shows, from src/adapters/checks.ts; none: no review is held
  connectors: Connector[];                                    // the registry, from src/registry.ts
  modules: Module[];                                          // what a blueprint row can use, from src/registry.ts
  styles?: Style[];                                           // the styles a blueprint can opt into; none: no style is known
  hosts?: () => Promise<Host[]>;                              // the hosts in use here, for doctor; none: doctor marks no trigger
  // A timer the runner bounds a module's run with (`cancel` when the run ends first); none: only the ports' own limits hold
  deadline?: (ms: number) => { expired: Promise<void>; cancel(): void };
  // Whether a person drives this host: the mod in the owner's session, the CLI at a terminal, each with no CI marker set.
  // Asked only when it matters. Absent or false: no person does (loopkit tick, CI, a pipe), so a working blueprint's
  // program no person accepted is not run (runner.ts).
  interactive?: () => Promise<boolean>;
  page?: (view: View) => string;                              // the report page drawn from the view; with none, a page is refused
  // The host's transport to a work item's parent: delivers `text` to the session `to` (a NAME), as argv, never a shell
  // string. ok false says why it did not. Absent: no transport is set here, and a report is recorded undelivered.
  send?: (to: string, text: string) => Promise<{ ok: boolean; detail: string }>;
  // The code host's word on a change it holds: merged, said in `text` (where it landed); else why not. Absent: no code
  // host is wired here, and a finish is refused.
  merged?: (change: string) => Promise<{ text: string } | { why: string }>;
  // Where this goal works, as the adapter says it in `text`; else why not. A finish, a go-live and a signal end with it
  // (handed to the parent only when the work item is done). Absent: no place is said.
  place?: () => Promise<{ text: string } | { why: string }>;
  // The pages folder, where every session's page is kept, shared by the sessions of a hierarchy: read gives every page
  // in it (one that cannot be read is left out); write keeps one session's page and its HTML. worked: when the
  // working folder's work last moved (a goal page is behind its own work when that is newer). lagMs: how far a page may
  // trail what it reflects. Absent: no pages here; nothing is rolled up or checked.
  pages?: { read(): Promise<Page[]>; write(page: Page, html: string): Promise<void>; worked(): Promise<string | undefined>; lagMs: number;
    html(page: Page): string;
    // What the page's HTML (`file`, else the session's own) holds: scripts that do not parse, sections it lacks. Absent: not checked.
    renders?(session: string, file?: string): Promise<Render> };
  session?: string;   // the session this host works for (a NAME): a new work item's, and the page built when none is named
  // The name of the terminal session this process runs in, when the host knows it; asked only when it matters (a page
  // built from a store without the session's work, a session set on a work item), never at start.
  host?: () => Promise<string | undefined> };
