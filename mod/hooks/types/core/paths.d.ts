import type { LkRecord } from "./records";
/** A stored id: `${kind[0]}-${base36 ms}-${n}-${two random base36}` (records.ts); the first records had no random part. */
export declare const STORED: RegExp;
/** A path: 1, 1.12, 1.12.e20.k1, o1, o1.k1, d7, d7.k1 (defined in records.ts, which checks references by it). */
export { PATH } from "./records";
/**
 * Each record's path, by its stored id. A join is numbered under its first parent; a decision under what its `about`
 * names (a record or a done-when line), else under the root; usage under the root. A record whose parent has no path
 * has none.
 */
export declare function paths(records: LkRecord[]): Map<string, string>;
/**
 * The stored id an input names: a stored id, a path, or a done-when line's id. Undefined when the input is not a path at
 * all (the caller decides: a decision may be about "blueprint"); a path that names nothing throws, naming the nearest
 * prefix that exists.
 */
export declare function resolve(records: LkRecord[], input: string): string | undefined;
/** `x` (plain data) with every stored id these paths know replaced by its path, in any string value: a field or a text. */
export declare function pathed<T>(x: T, map: Map<string, string>): T;
