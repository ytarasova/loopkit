import type { Module } from "../module";
import { check } from "./check";
import { review } from "./review";

/** A module that writes no judgement: listed for doctor with what it needs, never engaged by a row. */
const listed = (name: string, job: string, needs: string[]): Module => ({
  name, job, useWhen: "always: loopkit keeps these records itself", needs: () => needs,
  refuse: row => `${row.name}: ${name} writes no judgement; a row cannot use it`,
  sees: async () => [],
  run: async () => { throw new Error(`${name} writes no judgement`); },
});

/** The core's modules, in the order doctor lists them. A person's review is not here: no row engages it. */
export const CORE_MODULES: Module[] = [
  listed("outcome", "keeps the ask and its done-when lines, version by version", ["store"]),
  listed("graph", "keeps the iterations: what is part of what, what replaced what, how each closed", ["store"]),
  listed("evidence", "captures what the work points at, with its hash and who wrote it", ["store", "vcs", "provenance"]),
  check,
  review,
];
