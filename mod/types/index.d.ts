// The session's whole cost, in USD, when the mod last asked; a turn is charged what was spent since.
export type LoopkitModCostUsd = number

declare module 'claude-code' {
  interface PluginState {
    'loopkit-mod': { costSeenUsd: LoopkitModCostUsd }
  }
}
