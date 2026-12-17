export type HeavyCheck = {
    name: string;
    run: string[];
};
/** The named checks of a blueprint's top-level `heavy.checks`: `{ name, run }`, run a command line or a list of words. A bad row is left out. */
export declare function heavyChecks(blueprint: unknown): HeavyCheck[];
/**
 * The name of the check a Bash command runs, when it runs one outside `loopkit heavy`; else undefined. Each part of the
 * command (split at `&&`, `||`, `;`, `|`, `&`) is read after its leading `VAR=x` assignments, and matches a check when its
 * words start with the check's `run`. A part that starts `loopkit heavy ...`, `bun src/cli.ts heavy ...` or `heavy ...`
 * is the check under the lock, and an argument (`echo make pre-queue`) is not a command: neither matches.
 * ponytail: splits on the characters, not the quotes, so a quoted `&&` splits a word; a shell parser if that ever bites.
 */
export declare function runsHeavy(command: string, checks: HeavyCheck[]): string | undefined;
