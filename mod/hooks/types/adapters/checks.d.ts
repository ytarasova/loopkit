import type { Connector, Proc, Reader } from "../core/ports";
/** What the piece of evidence at `address`, holding `text`, shows: a live run, only tests, or neither. */
export declare function proofOf(text: string, address?: string): "live" | "tests" | "other";
/** Whether a piece of evidence is only a test run. */
export declare const testRunOnly: (text: string, address?: string) => boolean;
/** One reader per check tool, keyed by the name a blueprint row gives in `with.tool`. A second tool is one more key. */
export declare const readers: {
    "bun-test": Reader;
    "exit-code": Reader;
    "result-json": Reader;
};
/**
 * Each check tool as a connector of kind "tool", named as its reader: healthy when its program runs. exit-code and
 * result-json read whatever program the row runs, so they are always healthy; a program not found is the row's own
 * unchecked judgement.
 */
export declare const toolConnectors: (proc: Proc) => Connector[];
