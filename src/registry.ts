// The registry: the one place that picks the connector for each need. A config switch can pick another store here later.
import { toolConnectors } from "./adapters/checks";
import { gitArtifacts, gitConnector } from "./adapters/git";
import { gitAiConnector, noteFor } from "./adapters/git-ai";
import { gitRefsConnector, gitRefsStore } from "./adapters/store-git-refs";
import type { Artifacts, Connector, Proc, Store } from "./core/ports";

/** The ports and connectors for a git working folder. `runner` is the connector of the Proc given. */
export function registry(proc: Proc, runner: Connector): { store: Store; artifacts: Artifacts; connectors: Connector[] } {
  return {
    store: gitRefsStore(proc),
    artifacts: gitArtifacts(proc, v => noteFor(proc, v)),
    connectors: [gitRefsConnector(proc), gitConnector(proc), gitAiConnector(proc), runner, ...toolConnectors(proc)],
  };
}
