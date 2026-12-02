import type { Artifacts, Captured, Connector, Proc } from "../core/ports";
/** git as a connector: installed, the working folder is in a work tree, and realpath can resolve its paths. */
export declare const gitConnector: (proc: Proc) => Connector;
/**
 * Artifacts in a git working folder, by address: `commit:<rev>`, `tree:` (the whole working state, untracked files
 * included), a link (anything with `://`, hashed by its text, never fetched) or a path. capture takes a path from the
 * working folder and stores it from the repo's top, and a commit by its full id; hash and read take addresses as stored.
 * `provenance` names who wrote a commit.
 */
export declare function gitArtifacts(proc: Proc, provenance: (version: string) => Promise<Captured["provenance"]>): Artifacts;
