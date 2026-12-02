// A host reports triggers and carries deliveries to the channels it has (spec §6). Types only, and the core's own
// triggers; the core names no host.
import type { Delivery } from "./deliver";

/** A host: `fires`, the triggers it fires on its own; `channels`, the roles it can reach. */
export type Host = { name: string; fires: string[]; channels: Delivery["to"][] };

/** The triggers the core fires itself, under any host: someone asked; the close gate. */
export const CORE_FIRES = ["ask", "close"];
