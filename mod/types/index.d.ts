// The session's whole cost, in USD, when the mod last asked, and the id of the session it was; a turn is charged what
// was spent since, and nothing when the session is another one or its cost is lower now.
export type LoopkitModCostSeen = { session: string; usd: number }
// What the status line draws: loopkit's StatusFacts (core.js), opaque here since a contract imports nothing, or the
// error a hook met, and the report page's URL its parts link into.
export type LoopkitShown = { status?: object; error?: string; page?: string } | null;

declare module 'claude-code' {
  interface PluginState {
    // lastSent: a digest of the findings last sent this session, so the same findings are not sent again
    'loopkit-mod': { costSeenUsd: LoopkitModCostSeen; status: LoopkitShown; lastSent: string | null }
  }
}
