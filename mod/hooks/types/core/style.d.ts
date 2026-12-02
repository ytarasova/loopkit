import type { Row } from "./module";
/**
 * A style's row names a blueprint row (merged into it: its triggers are added), or names none and gives `uses` (merged
 * into every row of that module), or is a new row, read as the blueprint's rows are, in observe unless it says.
 */
export type Style = {
    name: string;
    form?: "light" | "full";
    guidance: string[];
    rows: Partial<Row>[];
};
