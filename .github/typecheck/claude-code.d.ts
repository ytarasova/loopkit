// A stand-in for the types the Claude Code engine hands a plugin ('claude-code' and 'claude-code/testing'): the engine's own
// claude-code.d.ts is not a package and is not in this repo, so tsc cannot resolve them. Typed `any` here, hooks/hive.ts and
// hooks/hive.test.ts are still checked strictly for what they do themselves (nulls, unused values, wrong returns, bad shapes);
// what is NOT checked is every call into the engine's API. Replace this file by the engine's declarations when they ship.
declare module 'claude-code' {
  export type EngineInterface = any
  export type Register = (on: any) => void
  export type SessionReceiveInput = any
  export type On = any
}
declare module 'claude-code/testing' {
  export const expect: any
  export const mock: any
  export const test: any
  export type Engine = any
}
