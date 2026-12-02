import type { Loopkit } from "./index";
import { type Screen } from "./screen";
/** Whether argv names a command that adds no record in the actor's name: its run needs no actor's name. */
export declare const recordsNothing: (argv: string[]) => boolean;
type Out = {
    text: string;
    code: number;
    screen?: Screen;
};
/**
 * The one command parser. 0 ok, 1 refused or findings, 2 unchecked. doctor diagnoses and never fails: always 0. `text`
 * is the plain output a program or an agent reads; `screen`, where a command has one, is the same for a person to read.
 * Both name every record by its path, never its stored id.
 */
export declare function runCommand(lk: Loopkit, argv: string[]): Promise<Out>;
export {};
