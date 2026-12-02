import type { Row } from "./module";
export type Style = {
    name: string;
    form?: "light" | "full";
    guidance: string[];
    rows: Partial<Row>[];
};
/**
 * The rows with each opted-in style laid over them, in order. A style row naming a row merges into it; one naming none
 * merges into every row of its module (`uses`). Either adds the triggers the row lacks. A style row naming no row the
 * floor has is a new row, in observe. A style not known, or a row of it that is none of these, is refused by name.
 */
export declare function styled(rows: Row[], names: string[], known: Style[]): {
    rows: Row[];
    refused: {
        name: string;
        why: string;
    }[];
};
