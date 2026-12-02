import type { Connector, Proc } from "../core/ports";
/** The Git AI release loopkit reads notes as, and its pinned install. */
export declare const GIT_AI_PINNED = "1.7.7";
export declare const GIT_AI_INSTALL: string;
/**
 * What loopkit keeps from a Git AI note, never the note itself: the agent sessions (id, tool, model), the agent's
 * "<file> <session>::<turn> <ranges>" lines, and how many humans it names. No name, email or human id is kept.
 * A note with sessions or agent lines says an agent wrote the commit; one with only humans, a human. Undefined when unreadable.
 */
export declare function factsOf(note: string): {
    note: string;
    wrote: "agent" | "human";
} | undefined;
/**
 * A commit's Git AI provenance, from its note under refs/notes/ai, or "unchecked" with no readable note. Git AI's
 * daemon writes the note a few seconds after the commit, so where this repo has notes and the commit is under ten
 * seconds old, it asks again each second until the commit is ten seconds old, ten times at most.
 */
export declare function noteFor(proc: Proc, commit: string, wait?: (ms: number) => Promise<unknown>, now?: () => number): Promise<{
    source: "git-ai";
    note: string;
    wrote: "agent" | "human";
} | "unchecked">;
/** Git AI as a connector: installed at the pinned version, hooked into Claude Code, and whether this repo has notes. */
export declare const gitAiConnector: (proc: Proc) => Connector;
