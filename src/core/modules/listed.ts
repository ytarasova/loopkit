import type { Module } from "../module";

/** A module that writes no judgement: listed for doctor with what it needs, never engaged by a row. */
export const listed = (name: string, job: string, needs: string[]): Module => ({
  name, job, useWhen: "always: loopkit keeps these records itself", needs: () => needs,
  refuse: row => `${row.name}: ${name} writes no judgement; a module cannot use it`,
  sees: async () => [],
  run: async () => { throw new Error(`${name} writes no judgement`); },
});
