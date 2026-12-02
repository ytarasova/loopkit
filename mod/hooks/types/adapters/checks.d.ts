import type { Connector, Proc, Reader } from "../core/ports";
/** One reader per check tool, keyed by the name a floor row gives in `tool`. A second tool is one more key. */
export declare const readers: Record<"bun-test", Reader>;
/** Each check tool as a connector of kind "tool", named as its reader: healthy when its program runs. */
export declare const toolConnectors: (proc: Proc) => Connector[];
