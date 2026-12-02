import type { Row, Trigger } from "./module";
import type { Artifacts, Store } from "./ports";
import type { LkRecord } from "./records";
import type { Style } from "./style";
/**
 * The effective floor: its rows, each row refused alone with why, the hash of the blueprint it was read from, and what a
 * style opted into found nothing to apply to ("tdd: no check rows"): applied to nothing and refused nothing.
 */
export type Floor = {
    rows: Row[];
    refused: {
        name: string;
        why: string;
    }[];
    hash?: string;
    idle?: string[];
    model?: {
        argv: string[];
    };
};
/** The name a judgement on the floor itself takes, when no row can be told apart: the blueprint unreadable or unread. */
export declare const FLOOR_ROW = "floor";
/** When a check row runs unless it says otherwise; a refused row is judged on the same. */
export declare const CHECK_ON: Trigger[];
/**
 * The blueprint as rows. The old `checks` list reads as `check` rows on turn-end and close; the `floor` list's rows
 * follow; one `review` row on close is implied unless a row has that name. The done-when review (the review module
 * with no `with.angle`, or the angle `review`) is that row's alone: another row doing it is refused, so one close never
 * asks it twice; a row with another angle (a watch) is its own. A malformed row, or one with a trigger that is not
 * usable, is refused alone. Text that cannot be read at all refuses the floor as a whole, under FLOOR_ROW; no
 * blueprint is the implied review row alone. Then each style the blueprint opts into, from `styles` (the styles known
 * here), is laid over the rows, the implied review row among them: a style row naming a row adds its triggers to it;
 * one naming none adds them to every row of its module; any other is a new row, read and refused by the same rules as
 * the blueprint's own, in observe unless it says.
 */
export declare function floor(config: {
    text: string;
    hash: string;
} | null, styles?: Style[]): Floor;
type Blueprint = {
    text: string;
    hash: string;
} | null;
/**
 * The blueprint that judges the work (spec §3, §7) and where it came from. accepted: the last blueprint a person
 * accepted by hash (`decide floor accept:<hash>`), in any work item of the repo, that can still be read. base: the
 * base's, when no floor was ever accepted (null when the base has none). work: the working folder's, when neither is
 * known. `differs`: the working blueprint when it is not the one used: its hash ("none" when the working folder has
 * none) and what it changes against the one used, in one line. An agent's decision changes nothing.
 */
export type Used = {
    config: Blueprint;
    from: "base" | "accepted" | "work";
    differs?: {
        hash: string;
        what: string;
    };
    lost?: string;
};
/**
 * The blueprint in use. `records` are the repo's records (every work item's: see `everyRecord`); a change cannot edit
 * them, so it cannot move its own floor. An accepted hash whose blueprint cannot be read is passed over, and the newest
 * such is said (`lost`). Each accepted blueprint is read by its hash, so the adapter can keep it.
 */
export declare function used(artifacts: Pick<Artifacts, "config">, records: () => Promise<LkRecord[]>, styles?: Style[]): Promise<Used>;
/**
 * The repo's records: every work item's, read once. A floor accepted in one work item is the floor of the others.
 * ponytail: one read of each item per firing; an index of acceptances in the store if the items grow many.
 */
export declare const everyRecord: (store: Pick<Store, "items" | "read">) => () => Promise<LkRecord[]>;
/** Whether a row bears on this work: it has no `when`, or one of its patterns matches a changed path. */
export declare const applies: (row: Pick<Row, "when">, changed: string[]) => boolean;
/** The floor when the blueprint cannot be read (`why`): the implied review row, and the floor refused as a whole. */
export declare const unread: (why: string) => Floor;
/**
 * The rows whose judgements count: every row of the floor that bears on the paths changed (all, when they cannot be
 * read), refused ones too. A row whose `when` stopped matching is history, as the runner no longer picks it.
 */
export declare const names: (f: Floor, changed?: string[]) => string[];
export {};
