// The registry: the one place that picks the connector for each need, and the modules a floor row can use. A config
// switch can pick another store here later; a module in TypeScript is one more entry in `modules`.
import { toolConnectors } from "./adapters/checks";
import { gitArtifacts, gitConnector } from "./adapters/git";
import { gitAiConnector, noteFor } from "./adapters/git-ai";
import { agentCliModel } from "./adapters/model-agent-cli";
import { reportPage } from "./adapters/report-page";
import { gitRefsConnector, gitRefsStore } from "./adapters/store-git-refs";
import { used } from "./core/floor";
import { parseConfig } from "./core/judge";
import { CORE_MODULES } from "./core/modules/index";
import type { Host } from "./core/host";
import type { Connector, Ports, Proc } from "./core/ports";
import type { Style } from "./core/style";
import tdd from "../styles/tdd.json";

/** A timer from the host's own clock, for the runner to bound a module's run with. */
export const deadline: NonNullable<Ports["deadline"]> = ms => {
  let t: ReturnType<typeof setTimeout> | undefined;
  return { expired: new Promise<void>(r => { t = setTimeout(r, ms); }), cancel: () => clearTimeout(t) };
};

/** The styles shipped with loopkit (styles/), for a blueprint to opt into. */
export const STYLES: Style[] = [tdd as Style];
/** The CLI as a host: it fires nothing of its own (the core's ask and close; `loopkit fire` for any name), to stdout. */
export const CLI_HOST: Host = { name: "cli", fires: [], channels: [] };
// Where a host in use in this repo says so: <git common dir>/loopkit/host-<name>.json, one JSON line (the mod writes its
// own at each session's start).
const HOSTS_AT = 'g="$(git rev-parse --path-format=absolute --git-common-dir)" && d="$g/loopkit" && ';
const isHost = (h: unknown): h is Host => typeof h === "object" && h !== null && typeof (h as Host).name === "string"
  && Array.isArray((h as Host).fires) && (h as Host).fires.every(f => typeof f === "string") && Array.isArray((h as Host).channels);
/** The hosts in use here: the CLI, and each host that registered itself in this repo. One that cannot be read is left out. */
export async function hostsIn(proc: Proc): Promise<Host[]> {
  const r = await proc.run(["sh", "-c", `${HOSTS_AT}cat "$d"/host-*.json 2>/dev/null; true`]);
  const read = r.stdout.split("\n").filter(Boolean).map(l => { try { return JSON.parse(l) as unknown; } catch { return undefined; } });
  return [CLI_HOST, ...read.filter(isHost).filter(h => h.name !== CLI_HOST.name)];
}
/** Says a host is in use in this repo, for `doctor` (hostsIn). */
export const registerHost = (proc: Proc, h: Host) =>
  proc.run(["sh", "-c", `${HOSTS_AT}mkdir -p "$d" && cat > "$d/host-${h.name.replace(/[^a-z0-9-]/gi, "")}.json"`], { input: `${JSON.stringify(h)}\n` });

/** The ports and connectors for a git working folder. `runner` is the connector of the Proc given. */
// The model is the agent CLI the model.argv of the floor in use names (the base's blueprint, unless a person accepted
// the working one: core/floor.ts used, from the focused work item's records), read at each use.
export function registry(proc: Proc, runner: Connector): Pick<Ports, "store" | "artifacts" | "model" | "connectors" | "modules" | "styles" | "hosts" | "deadline"> & { page: NonNullable<Ports["page"]> } {
  const artifacts = gitArtifacts(proc, v => noteFor(proc, v)), store = gitRefsStore(proc);
  const focused = async () => { const f = await store.focus(); return f.item ? (await store.read(f.item)).records : []; };
  const model = agentCliModel(proc, async () => parseConfig((await used(artifacts, focused)).config?.text ?? null).model.argv);
  return {
    store,
    artifacts,
    model,
    connectors: [gitRefsConnector(proc), gitConnector(proc), gitAiConnector(proc), runner, ...toolConnectors(proc), model],
    modules: CORE_MODULES,
    styles: STYLES,
    hosts: () => hostsIn(proc),
    deadline,
    page: reportPage,
  };
}
