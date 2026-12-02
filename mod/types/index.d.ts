// The session's whole cost, in USD, when the mod last asked, and the id of the session it was; a turn is charged what
// was spent since, and nothing when the session is another one or its cost is lower now.
export type LoopkitModCostSeen = { session: string; usd: number }
// What the status line draws: loopkit's StatusFacts (core.js), opaque here since a contract imports nothing, or the
// error a hook met, and the report page's URL its parts link into.
export type LoopkitShown = { status?: object; error?: string; page?: string } | null;
// One agent's queue in the host: lines for its next tool result (worker), lines for its turn end (orchestrator), its
// tool calls so far (the steps trigger's count), and the top of the git working folder it last wrote in, where it works.
// orchestrator: which (folder top, iteration path, row) it was told is clean again; the core words it when carried.
export type LoopkitQueue = { worker: string[]; orchestrator: { top: string; iteration: string; row: string }[]; steps: number; folder?: string };
export type LoopkitQueues = Record<string, LoopkitQueue>;

declare module 'claude-code' {
  interface PluginState {
    // queues: by agent id ("" for the session's own loop), what waits for that agent: the host's one queue per agent
    'loopkit-mod': { costSeenUsd: LoopkitModCostSeen; status: LoopkitShown; queues: LoopkitQueues }
  }
}
