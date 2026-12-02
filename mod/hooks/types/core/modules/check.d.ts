import type { Module } from "../module";
/**
 * Runs the row's program on the whole working state and reads what it printed with the row's tool (a key of
 * ports.readers). A timed-out run, a program not found, or a tool with no reader is unchecked with the reason.
 */
export declare const check: Module;
