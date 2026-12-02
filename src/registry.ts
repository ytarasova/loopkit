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
import type { Connector, Ports, Proc } from "./core/ports";

/** The ports and connectors for a git working folder. `runner` is the connector of the Proc given. */
// The model is the agent CLI the floor config's model.argv names, read at each use.
export function registry(proc: Proc, runner: Connector): Pick<Ports, "store" | "artifacts" | "model" | "connectors" | "modules"> & { page: NonNullable<Ports["page"]> } {
  const artifacts = gitArtifacts(proc, v => noteFor(proc, v));
  const model = agentCliModel(proc, async () => parseConfig((await artifacts.config())?.text ?? null).model.argv);
  return {
    store: gitRefsStore(proc),
    artifacts,
    model,
    connectors: [gitRefsConnector(proc), gitConnector(proc), gitAiConnector(proc), runner, ...toolConnectors(proc), model],
    modules: CORE_MODULES,
    page: reportPage,
  };
}
