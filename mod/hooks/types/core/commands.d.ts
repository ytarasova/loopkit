import type { Loopkit } from "./index";
/** Whether argv names a command that adds no record in the actor's name: its run needs no actor's name. */
export declare const recordsNothing: (argv: string[]) => boolean;
/** The one command parser. 0 ok, 1 refused or findings, 2 unchecked. doctor diagnoses and never fails: always 0. */
export declare function runCommand(lk: Loopkit, argv: string[]): Promise<{
    text: string;
    code: number;
}>;
