// The session's whole cost, in USD, when the mod last asked, and the id of the session it was; a turn is charged what
// was spent since, and nothing when the session is another one or its cost is lower now.
export type LoopkitModCostSeen = { session: string; usd: number }

declare module 'claude-code' {
  interface PluginState {
    'loopkit-mod': { costSeenUsd: LoopkitModCostSeen }
  }
}
