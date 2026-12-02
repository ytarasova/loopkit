import type { Row, Trigger } from "./module";
import type { Artifacts, Store } from "./ports";
import { type LkRecord } from "./records";
import type { Style } from "./style";
/**
 * The effective blueprint: its rows, each row refused alone with why, the hash of the file it was read from, and what a
 * style opted into found nothing to apply to ("tdd: no check rows"): applied to nothing and refused nothing.
 */
export type Blueprint = {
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
/** The name a judgement on the blueprint itself takes, when no row can be told apart: the blueprint unreadable or unread. */
export declare const BLUEPRINT_ROW = "blueprint";
/** When a check row runs unless it says otherwise; a refused row is judged on the same. */
export declare const CHECK_ON: Trigger[];
/**
 * The blueprint as rows. The old `checks` list reads as `check` rows on turn-end and close; the `modules` list's rows
 * follow; one `review` row on close is implied unless a row has that name. The done-when review (the review module
 * with no `with.angle`, or the angle `review`) is that row's alone: another row doing it is refused, so one close never
 * asks it twice; a row with another angle (a watch) is its own. A malformed row, or one with a trigger that is not
 * usable, is refused alone. Text that cannot be read at all refuses the blueprint as a whole, under BLUEPRINT_ROW; no
 * blueprint is the implied review row alone. Then each style the blueprint opts into, from `styles` (the styles known
 * here), is laid over the rows, the implied review row among them: a style row naming a row adds its triggers to it;
 * one naming none adds them to every row of its module; any other is a new row, read and refused by the same rules as
 * the blueprint's own, in observe unless it says.
 */
export declare function activeBlueprint(config: {
    text: string;
    hash: string;
} | null, styles?: Style[]): Blueprint;
type BlueprintText = {
    text: string;
    hash: string;
} | null;
/**
 * The blueprint that judges the work (spec §3, §7) and where it came from. accepted: the last blueprint a person
 * accepted by hash (`decide blueprint accept:<hash>`), in any work item of the repo, that can still be read. base: the
 * base's, when no blueprint was ever accepted (null when the base has none). none: neither is known, so none is in use
 * (config null): the working folder's is never the change's own judge (d14), only feedback. `differs`: the working
 * blueprint when it is not the one used: its hash ("none" when the working folder has none) and what it changes against
 * the one used, in one line; `working`, its modules then, which run in observe
 * (`feedback`). An agent's decision changes nothing.
 * accepted, when the blueprint in use is an accepted one: when and where it was accepted, the item and the decision's path.
 * lost: the newest accepted hash whose blueprint cannot be read, when one was passed over: never silent.
 * unread: each work item whose acceptances could not be read, with why (the others still count): never silent.
 */
export type Used = {
    config: BlueprintText;
    from: "base" | "accepted" | "none";
    differs?: {
        hash: string;
        what: string;
    };
    working?: Blueprint;
    accepted?: Accepted & {
        item: string;
    };
    lost?: string;
    unread?: string[];
};
/** A person's acceptance of a blueprint: the hash, when, and the decision's path in its work item. */
export type Accepted = {
    hash: string;
    at: string;
    path: string;
};
/** A work item's blueprint acceptances, oldest first: each person's decision about the blueprint saying accept:<hash>. */
export declare function acceptancesOf(records: LkRecord[]): Accepted[];
/**
 * The repo's blueprint acceptances, per work item: the store keeps each item's by its latest write, so a firing reads the
 * records only of the items written since (a trigger no row lists then reads no records). A blueprint accepted in one work
 * item is the blueprint of the others.
 */
export declare const acceptancesIn: (store: Pick<Store, "each">) => () => Promise<{
    item: string;
    value?: Accepted[] | undefined;
    why?: string;
}[]>;
/**
 * The blueprint in use. `accepts` are the repo's acceptances (`acceptancesIn`), records a change cannot edit, so it
 * cannot move its own blueprint. An accepted hash whose blueprint cannot be read is passed over, and the newest such is said.
 * Each accepted blueprint is read by its hash, so the adapter can keep it.
 */
export declare function used(artifacts: Pick<Artifacts, "config">, accepts: () => Promise<{
    item: string;
    value?: Accepted[];
    why?: string;
}[]>, styles?: Style[]): Promise<Used>;
/**
 * Feedback before acceptance (§8.15): the working blueprint's modules that run beside the blueprint in use until a
 * person accepts it, each in observe (one that is off stays off). A module the blueprint in use has the same, and a
 * refusal it has too, are its own and run once, as its: the working blueprint's model is never asked (runner.ts).
 */
export declare function feedback(inUse: Blueprint, working: Blueprint): Blueprint;
/** Whether a row bears on this work: it has no `when`, or one of its patterns matches a changed path. */
export declare const applies: (row: Pick<Row, "when">, changed: string[]) => boolean;
/** The blueprint when the blueprint cannot be read (`why`): the implied review row, and the blueprint refused as a whole. */
export declare const unread: (why: string) => Blueprint;
/**
 * The rows whose judgements count: every row of the blueprint that bears on the paths changed (all, when they cannot be
 * read), refused ones too. A row whose `when` stopped matching is history, as the runner no longer picks it.
 */
export declare const names: (f: Blueprint, changed?: string[]) => string[];
export {};
