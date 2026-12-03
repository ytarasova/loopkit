import { createLoopkit, type Loopkit } from "../../src/core/index";
import type { Writer } from "../../src/core/records";
import { AGENT, says } from "./kit";
import { gitRefsConnector, gitRefsStore } from "../../src/adapters/store-git-refs";
import { gitArtifacts, gitConnector } from "../../src/adapters/git";
import { noteFor } from "../../src/adapters/git-ai";
import { bunProc, bunProcConnector } from "../../src/adapters/proc-bun";
import { readers, toolConnectors } from "../../src/adapters/checks";
import { CORE_MODULES } from "../../src/core/modules/index";

// A real loopkit on a temp repo, with a stub model. A new call is a new process as far as loopkit can tell. By default no
// person drives it, as an agent's shell or CI; `interactive`: the mod in the owner's session, or a person at a terminal.
export function repoKit(cwd: string, actor: Writer = AGENT, answer = says({}), interactive = false): Loopkit {
  const proc = bunProc(cwd);
  return createLoopkit({ store: gitRefsStore(proc), artifacts: gitArtifacts(proc, v => noteFor(proc, v)), proc, actor, interactive: async () => interactive,
    now: () => new Date(), model: { ask: async () => ({ text: answer }) }, readers, modules: CORE_MODULES,
    connectors: [gitRefsConnector(proc), gitConnector(proc), bunProcConnector(proc), ...toolConnectors(proc), { name: "stub", kind: "model", check: async () => ({ ok: true, detail: "stub" }) }] });
}
