// The registry: the one place that picks the connector for each need, and the modules a floor row can use. A config
// switch can pick another store here later; a module in TypeScript is one more entry in `modules`.
import { toolConnectors } from "./adapters/checks";
import { gitArtifacts, gitConnector } from "./adapters/git";
import { gitAiConnector, noteFor } from "./adapters/git-ai";
import { agentCliModel } from "./adapters/model-agent-cli";
import { reportPage } from "./adapters/report-page";
import { gitRefsConnector, gitRefsStore } from "./adapters/store-git-refs";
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
/**
 * The hosts that ship with loopkit, and what each fires on its own: the CLI (the core's ask and close; `fire` for any
 * name) and the Claude Code mod (mod/hooks/host.ts).
 */
export const HOSTS: Host[] = [
  { name: "cli", fires: [], channels: [] },
  { name: "claude-code", fires: ["turn-end", "change", "steps", "commit"], channels: ["worker", "orchestrator", "person"] },
];

/** The ports and connectors for a git working folder. `runner` is the connector of the Proc given. */
// The model is the agent CLI the floor config's model.argv names, read at each use.
export function registry(proc: Proc, runner: Connector): Pick<Ports, "store" | "artifacts" | "model" | "connectors" | "modules" | "styles" | "hosts" | "deadline"> & { page: NonNullable<Ports["page"]> } {
  const artifacts = gitArtifacts(proc, v => noteFor(proc, v));
  const model = agentCliModel(proc, async () => parseConfig((await artifacts.config())?.text ?? null).model.argv);
  return {
    store: gitRefsStore(proc),
    artifacts,
    model,
    connectors: [gitRefsConnector(proc), gitConnector(proc), gitAiConnector(proc), runner, ...toolConnectors(proc), model],
    modules: CORE_MODULES,
    styles: STYLES,
    hosts: HOSTS,
    deadline,
    page: reportPage,
  };
}
