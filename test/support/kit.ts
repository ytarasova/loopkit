import { createLoopkit } from "../../src/core/index";
import type { LkRecord, Writer } from "../../src/core/records";
import type { Artifacts, Captured, Connector, Ports, Proc, ProcResult } from "../../src/core/ports";
import { memoryStore, memoryStoreConnector } from "../../src/adapters/store-memory";
import type { Host } from "../../src/core/host";
import type { Module } from "../../src/core/module";
import { CORE_MODULES } from "../../src/core/modules/index";
import { CLI_HOST, deadline, STYLES } from "../../src/registry";
import { proofOf, readers } from "../../src/adapters/checks";
import { plain, type Unsaid } from "../../src/core/said";

/** Any value as plain text shows it: record text in it in quotes (said.ts). */
export const plainly = <T>(x: T): T => JSON.parse(plain(JSON.stringify(x)));
/** A record as a test writes it straight to a store or hands it to the core, as the reader would hand it on. */
export const stored = <T>(x: Unsaid<T>): T => x as unknown as T;
/** Record text as a test compares it with a literal: the plain strings the record holds. */
export const unsaid = <T>(x: T): Unsaid<T> => x as unknown as Unsaid<T>;

export const PERSON: Writer = { kind: "person", name: "fixture" };
export const AGENT: Writer = { kind: "agent", name: "fixture-agent" };
export const PASS: ProcResult = { code: 0, stdout: " 1 pass\n 0 fail\n", stderr: "", timedOut: false };
export const BLUEPRINT = JSON.stringify({ checks: [{ name: "tests", tool: "fake", run: ["fake-test"], when: ["src/**"] }], model: { argv: [] } });
export const says = (lines: Record<string, "delivered" | "not-yet" | "contradicted">, more: { extras?: string[]; findings?: string[] } = {}) =>
  JSON.stringify({ lines: Object.entries(lines).map(([id, says]) => ({ id, says, note: "" })), extras: more.extras ?? [], findings: more.findings ?? [] });
const h = (s: string) => new Bun.CryptoHasher("sha1").update(s).digest("hex");   // a full object id, as git gives
const healthy = (name: string, kind: string): Connector => ({ name, kind, check: async () => ({ ok: true, detail: "fake" }) });
/** A host in use beside the CLI in these tests: it fires what the mod fires. */
export const FIXTURE_HOST: Host = { name: "fixture-host", fires: ["turn-end", "change", "steps", "commit"], channels: ["worker", "orchestrator"] };

// An in-memory loopkit. files is the fake working folder; world is what the fake tools answer. page: the report page
// renderer, given only where a test draws a page. modules: what a blueprint row can use (the core's, unless a test registers more).
// deadline: the runner's timer (the registry's, unless a test drives the clock itself). interactive: whether a person
// drives this host, as the mod and a terminal do (the default here); false for loopkit tick or CI.
// send, merged: the host's transport to a parent and the code host's word on a pull request (none: not wired).
export function kit(opts: { page?: Ports["page"]; modules?: Module[]; deadline?: Ports["deadline"]; hosts?: Ports["hosts"]; interactive?: boolean;
  send?: Ports["send"]; merged?: Ports["merged"]; pages?: Ports["pages"]; session?: string; host?: Ports["host"]; place?: Ports["place"] } = {}) {
  const files = new Map<string, string>();
  const world = { unpinned: undefined as string | undefined, run: PASS, answer: says({}) as string | Error, note: undefined as string | undefined,
    wrote: undefined as "agent" | "human" | undefined, written: new Map<string, string>(), prompts: [] as string[], models: [] as string[][],   // models: the argv each ask was given (the blueprint in use's)
    // The work's base: its files (undefined: its blueprint is the working folder's, as when the blueprint was merged, and no
    // run on it is made; null: no base is known, so none is in use and the working blueprint gives feedback only), what a
    // run on it answers, and how many runs it has had.
    base: undefined as Map<string, string> | undefined | null, baseRun: PASS, baseRuns: 0, connectors: [memoryStoreConnector(), healthy("fake", "process"), healthy("fake", "vcs"), healthy("fake", "tool"), healthy("fake", "model")] as Connector[] };
  const store = memoryStore(), blobs = new Map<string, string>();
  let t = Date.parse("2026-12-01T00:00:00Z");
  const whole = () => h([...files].sort().join("\n"));
  const capture = async (a: string): Promise<Captured | null> =>
    a === "tree:" ? { what: "tree", hash: whole() }
    : a.startsWith("commit:") ? { what: "commit", hash: a.slice(7), version: a.slice(7),
        provenance: world.note ? { source: "git-ai", note: world.note, ...(world.wrote && { wrote: world.wrote }) } : "unchecked" }
    : files.has(a) ? { what: "file", hash: h(files.get(a)!) }
    : a.includes("://") ? { what: "link", hash: h(a) } : null;
  const artifacts: Artifacts = { capture,
    hash: async a => (await capture(a))?.hash ?? null,
    read: async (a, max) => (files.get(a) ?? a).slice(0, max),
    changed: async () => [...files.keys()],
    whole: async () => ({ address: "tree:", hash: whole(), unpinned: world.unpinned }),
    // By hash: any blueprint read before (git keeps the blob of the working one it reads).
    config: async from => {
      if (typeof from === "object") { const text = blobs.get(from.hash); return text === undefined ? undefined : { text, hash: from.hash }; }
      const at = from === "base" ? world.base === undefined ? files : world.base ?? undefined : files;
      const fresh = at?.get(".loopkit/blueprint.json"), old = at?.get(".loopkit/config.json"), text = fresh ?? old;
      const note = fresh !== undefined && old !== undefined ? "both files exist" : fresh === undefined && old !== undefined ? "old file name" : undefined;
      if (text !== undefined) blobs.set(h(text), text);
      return at === undefined ? undefined : text === undefined ? null : { text, hash: h(text), ...(note && { note }) };
    },
    base: async () => world.base ? "the fixture base" : undefined,
    text: async p => (world.base ?? files).get(p) ?? null,
    baseline: async () => !world.base ? null : { hash: h([...world.base].sort().join("\n")), done: async () => {},
      proc: { run: async () => (world.baseRuns++, world.baseRun) } },
    write: async (p, text) => void world.written.set(p, text) };
  const proc: Proc = { run: async () => world.run };
  const ports = (actor: Writer): Ports => ({ store, artifacts, actor, now: () => new Date((t += 1000)), proc, model: { ask: async (prompt, model) => { world.prompts.push(prompt); world.models.push(model?.argv ?? []); if (world.answer instanceof Error) throw world.answer; return { text: world.answer, costUsd: 0.01 }; } },
    connectors: world.connectors, modules: opts.modules ?? CORE_MODULES, interactive: async () => opts.interactive ?? true, styles: STYLES, hosts: opts.hosts ?? (async () => [CLI_HOST, FIXTURE_HOST]), deadline: opts.deadline ?? deadline, proof: proofOf, ...(opts.page && { page: opts.page }), ...(opts.send && { send: opts.send }), ...(opts.merged && { merged: opts.merged }), ...(opts.pages && { pages: opts.pages }), ...(opts.session && { session: opts.session }), ...(opts.host && { host: opts.host }), ...(opts.place && { place: opts.place }), readers: { fake: r => ({ status: r.code === 0 ? "clean" : "findings", findings: r.code === 0 ? [] : r.stdout.split("\n").filter(Boolean) }), "exit-code": readers["exit-code"] } });
  const records = async (): Promise<LkRecord[]> => (await store.read((await store.focus()).item!)).records;
  // advance: moves the clock on by `ms`, as time passing between records does.
  return { lk: createLoopkit(ports(AGENT)), person: createLoopkit(ports(PERSON)), as: (session: string) => createLoopkit({ ...ports(AGENT), session }), files, world, store, records, artifacts, proc, blobs,
    advance: (ms: number) => void (t += ms), now: () => new Date(t) };
}
