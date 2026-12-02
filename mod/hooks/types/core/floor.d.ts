import type { Row, Trigger } from "./module";
/** The effective floor: its rows, each row refused alone with why, and the hash of the blueprint it was read from. */
export type Floor = {
    rows: Row[];
    refused: {
        name: string;
        why: string;
    }[];
    hash?: string;
};
/** The name a judgement on the floor itself takes, when no row can be told apart: the blueprint unreadable or unread. */
export declare const FLOOR_ROW = "floor";
/** When a check row runs unless it says otherwise; a refused row is judged on the same. */
export declare const CHECK_ON: Trigger[];
/**
 * The blueprint as rows. The old `checks` list reads as `check` rows on turn-end and close; the `floor` list's rows
 * follow; one `review` row on close is implied unless a row has that name. A malformed row is refused alone. Text that
 * cannot be read at all refuses the floor as a whole, under FLOOR_ROW; no blueprint is the implied review row alone.
 */
export declare function floor(config: {
    text: string;
    hash: string;
} | null): Floor;
/** The floor when the blueprint cannot be read (`why`): the implied review row, and the floor refused as a whole. */
export declare const unread: (why: string) => Floor;
/** Every row name of the floor, refused ones too: the rows whose judgements count. */
export declare const names: (f: Floor) => string[];
